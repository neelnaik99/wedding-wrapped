"""
The naming queue: which unnamed face clusters to look at next, and why.

Three kinds of candidate, in the order a person should work them:
  fragment       an unlabeled cluster that is very probably one already-named person
  missing_guest  a guest-list person with no cluster, whose Household has a named member
  unknown        an unlabeled cluster with enough real photos to matter

Everything here takes dataframes and dicts and returns plain dicts. The only I/O is the
skips file (load_skips / add_skip). label_server.py serves the result at /api/naming_queue.
See docs/superpowers/specs/2026-11-27-naming-highlights-map-design.md, Part 1.
"""
import numpy as np
import pandas as pd

FRAGMENT_SIM = 0.50      # a fragment's centroid must be at least this close to a named person
FRAGMENT_MARGIN = 0.08   # ...and this much closer than to the next-closest person
MIN_PHOTOS = 3           # clusters below this never enter the queue
MAX_CROPS = 12
MAX_CONTEXT = 4
MAX_COSTARS = 6


def person_keys(labels):
    """cluster id -> person key, for every cluster that resolves to a named person.

    "g:<guest_id>" when the label carries a guest_id, else "n:<name>". Merged labels follow
    merge_into; a cycle or a dangling pointer resolves to nothing.
    """
    out = {}
    for cid in labels:
        l, hops = labels[cid], 0
        while l.get("status") == "merged" and hops < 10:
            l = labels.get(str(l.get("merge_into")), {}); hops += 1
        if l.get("status") != "labeled":
            continue
        if l.get("guest_id") is not None:
            out[int(cid)] = f"g:{l['guest_id']}"
        elif l.get("name"):
            out[int(cid)] = f"n:{l['name']}"
    return out


def centroids(faces, min_photos=MIN_PHOTOS):
    """Unit-length mean embedding per cluster with at least `min_photos` distinct photos."""
    out = {}
    for cid, g in faces.groupby("cluster_id"):
        if g.photo_id.nunique() < min_photos:
            continue
        m = np.mean(np.stack(g.emb.values), axis=0)
        n = np.linalg.norm(m)
        if n > 0:
            out[int(cid)] = m / n
    return out


def find_fragments(cent, keys, skip=frozenset()):
    """Unlabeled clusters that are clearly one named person: {cid: {person, target, sim, runner_up}}.

    Similarity to a person is the best cosine over that person's clusters, so someone split
    over several clusters never competes with themselves.
    """
    named = [c for c in cent if c in keys]
    out = {}
    for cid, v in cent.items():
        if cid in keys or cid in skip:
            continue
        best = {}   # person -> (sim, cluster)
        for c in named:
            s = float(v @ cent[c])
            if s > best.get(keys[c], (-2.0, None))[0]:
                best[keys[c]] = (s, c)
        ranked = sorted(best.items(), key=lambda kv: -kv[1][0])
        if not ranked:
            continue
        person, (sim, target) = ranked[0]
        runner_up = max(ranked[1][1][0], 0.0) if len(ranked) > 1 else 0.0
        if sim >= FRAGMENT_SIM and sim - runner_up >= FRAGMENT_MARGIN:
            out[cid] = dict(person=person, target=target, sim=sim, runner_up=runner_up)
    return out


def photos_unlocked(pp):
    """Per cluster: distinct photos where the person is not background and not blinking."""
    ok = pp[(pp.role != "background") & (pp.blink == 0)]
    return {int(c): int(n) for c, n in ok.groupby("cluster_id").photo_id.nunique().items()}


def costars(faces, cid, keys, names, top=MAX_COSTARS):
    """Named people photographed with `cid`: [{person, name, cid, n}], most shared photos first.

    A person's clusters are summed by distinct photo; unnamed clusters are left out.
    """
    mine = set(faces[faces.cluster_id == cid].photo_id)
    co = faces[faces.photo_id.isin(mine) & faces.cluster_id.isin(list(keys)) & (faces.cluster_id != cid)]
    if not len(co):
        return []
    co = co.assign(person=co.cluster_id.map(keys))
    out = []
    for person, g in co.groupby("person"):
        rep = int(g.groupby("cluster_id").photo_id.nunique().sort_values(ascending=False).index[0])
        out.append(dict(person=person, name=names.get(person, ""), cid=rep, n=int(g.photo_id.nunique())))
    out.sort(key=lambda c: (-c["n"], c["person"]))
    return out[:top]


def events_of(faces, cid):
    """Distinct photos per gallery for one cluster."""
    mine = faces[faces.cluster_id == cid]
    return {str(g): int(n) for g, n in mine.groupby("gallery").photo_id.nunique().items()}


def household_key(guest):
    """The guest list's `party`, or a solo key so party-less guests never share a Household."""
    party = (guest.get("party") or "").strip()
    return party or f"solo:{guest['id']}"


def _labeled_guest_cids(labels):
    """guest_id -> cluster ids labeled as that guest."""
    out = {}
    for cid, l in labels.items():
        if l.get("status") == "labeled" and l.get("guest_id") is not None:
            out.setdefault(l["guest_id"], []).append(int(cid))
    return out


def missing_guests(guests, labels):
    """Attending guests with no cluster whose Household has a named member.

    [{guest_id, name, household, named_cids}] in guest-list order.
    """
    by_guest = _labeled_guest_cids(labels)
    named_in = {}   # household -> cluster ids of its named members
    for g in guests:
        if g["id"] in by_guest:
            named_in.setdefault(household_key(g), []).extend(by_guest[g["id"]])
    out = []
    for g in guests:
        hh = household_key(g)
        if g["id"] in by_guest or hh not in named_in or not any((g.get("events") or {}).values()):
            continue
        out.append(dict(guest_id=g["id"], name=g["name"], household=hh, named_cids=sorted(named_in[hh])))
    return out


def clusters_near(faces, named_cids, open_cids, top=5):
    """Open clusters ranked by distinct photos shared with any of `named_cids`: [{cid, n}]."""
    theirs = set(faces[faces.cluster_id.isin(list(named_cids))].photo_id)
    near = faces[faces.photo_id.isin(theirs) & faces.cluster_id.isin(list(open_cids))]
    counts = near.groupby("cluster_id").photo_id.nunique()
    ranked = sorted(((int(c), int(n)) for c, n in counts.items()), key=lambda t: (-t[1], t[0]))
    return [dict(cid=c, n=n) for c, n in ranked[:top]]


def boost_guest_ids(costar_list, guests, labels):
    """Unassigned guests who share a Household with a named co-star, in co-star order.

    Includes members who did not RSVP: the person may have attended anyway.
    """
    by_guest = _labeled_guest_cids(labels)
    by_id = {g["id"]: g for g in guests}
    out = []
    for c in costar_list:
        if not c["person"].startswith("g:"):
            continue
        try: star = by_id.get(int(c["person"][2:]))
        except ValueError: star = None
        if star is None:
            continue
        hh = household_key(star)
        for g in guests:
            if household_key(g) == hh and g["id"] not in by_guest and g["id"] not in out:
                out.append(g["id"])
    return out

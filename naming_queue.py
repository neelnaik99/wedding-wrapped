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
import json
import time
from pathlib import Path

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


def resolve_labeled(labels, cid):
    """The cluster whose label is the real one for `cid`: itself when labeled, the end of its
    merge chain when merged, None for anything else (unlabeled, not a guest, dangling, cyclic)."""
    cid, hops = str(cid), 0
    while labels.get(cid, {}).get("status") == "merged" and hops < 10:
        cid = str(labels[cid].get("merge_into")); hops += 1
    return int(cid) if labels.get(cid, {}).get("status") == "labeled" else None


def plan_write(labels, cid, label=None, same_as=None):
    """What the naming flow may write for `cid`: (label, None) or (None, why not).

    The flow only ever names clusters that have no label at all, so it can never overwrite a
    name given elsewhere while the page was open. `same_as` (a fragment confirm) copies the
    label of the named person, resolved through any merge pointers, so builders union the
    two clusters by guest id.
    """
    if str(cid) in labels:
        return None, f"cluster #{cid} already has a label"
    if same_as is not None:
        tgt = resolve_labeled(labels, same_as)
        if tgt is None:
            return None, f"cluster #{same_as} is not a named person"
        return dict(labels[str(tgt)]), None
    if isinstance(label, dict):
        if label.get("status") == "not_guest":
            return dict(status="not_guest"), None
        if label.get("status") == "labeled" and str(label.get("name") or "").strip():
            return dict(label), None
    return None, "a label must be a name or not-a-guest"


def can_undo(labels, cid, expect):
    """True when `cid` still carries exactly the label this flow wrote — the only case its
    undo may clear. Anything else means the label changed elsewhere and must be left alone."""
    return str(cid) in labels and labels[str(cid)] == expect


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


class FaceIndex:
    """Who is in which photo, built once so the queue never rescans the faces table."""

    def __init__(self, faces):
        self.photos_of, self.clusters_in, self.events = {}, {}, {}
        has_gallery = "gallery" in faces.columns
        galleries = faces.gallery.values if has_gallery else [None] * len(faces)
        seen = set()
        for cid, pid, gal in zip(faces.cluster_id.values, faces.photo_id.values, galleries):
            cid = int(cid)
            if (cid, pid) in seen:
                continue
            seen.add((cid, pid))
            self.photos_of.setdefault(cid, set()).add(pid)
            self.clusters_in.setdefault(pid, set()).add(cid)
            if has_gallery:
                ev = self.events.setdefault(cid, {}); ev[str(gal)] = ev.get(str(gal), 0) + 1


def _index(faces):
    return faces if isinstance(faces, FaceIndex) else FaceIndex(faces)


def costars(faces, cid, keys, names, top=MAX_COSTARS):
    """Named people photographed with `cid`: [{person, name, cid, n}], most shared photos first.

    A person's clusters are summed by distinct photo; unnamed clusters are left out.
    `faces` is the faces table or a FaceIndex of it.
    """
    idx = _index(faces)
    photos, per_cluster = {}, {}   # person -> shared photos; person -> {cluster: shared photos}
    for pid in idx.photos_of.get(cid, ()):
        for c in idx.clusters_in[pid]:
            if c == cid or c not in keys:
                continue
            photos.setdefault(keys[c], set()).add(pid)
            pc = per_cluster.setdefault(keys[c], {}); pc[c] = pc.get(c, 0) + 1
    out = [dict(person=person, name=names.get(person, ""),
                cid=min(per_cluster[person], key=lambda c: (-per_cluster[person][c], c)), n=len(ph))
           for person, ph in photos.items()]
    out.sort(key=lambda c: (-c["n"], c["person"]))
    return out[:top]


def events_of(faces, cid):
    """Distinct photos per gallery for one cluster."""
    return dict(_index(faces).events.get(cid, {}))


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
    idx = _index(faces)
    theirs = set().union(*(idx.photos_of.get(int(c), set()) for c in named_cids)) if named_cids else set()
    counts = {}
    for pid in theirs:
        for c in idx.clusters_in[pid]:
            if c in open_cids:
                counts[c] = counts.get(c, 0) + 1
    ranked = sorted(counts.items(), key=lambda t: (-t[1], t[0]))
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


def load_skips(path):
    """{"<cid>": {kind, against, ts}}; a missing or unreadable file is no skips."""
    try:
        d = json.loads(Path(path).read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def add_skip(path, cid, kind, against=None):
    """Record "different person" (kind=fragment) or "skip" (kind=unknown) for a cluster."""
    path = Path(path)
    skips = load_skips(path)
    skips[str(int(cid))] = dict(kind=kind, against=against, ts=time.strftime("%Y-%m-%dT%H:%M:%S"))
    tmp = path.with_suffix(".tmp"); tmp.write_text(json.dumps(skips, indent=1)); tmp.replace(path)
    return skips


_KIND_ORDER = {"fragment": 0, "missing_guest": 1, "unknown": 2}


def build_queue(faces, pp, labels, guests, exclude, skips):
    """The whole queue: {progress, candidates}. See the module docstring for the kinds.

    faces: cluster_id, photo_id, gallery, emb. pp: cluster_id, photo_id, role, blink.
    A cluster with any label (named, merged, not a guest) or in `exclude` is never offered.
    """
    exclude = {int(c) for c in exclude}
    # an excluded cluster is nobody: never a merge target, a co-star or a Household anchor
    keys = {c: k for c, k in person_keys(labels).items() if c not in exclude}
    names = {}
    for cid, person in keys.items():
        names.setdefault(person, labels.get(str(cid), {}).get("name") or "")
    for cid, l in labels.items():   # a merged pointer has no name of its own; take the target's
        if l.get("status") == "labeled" and int(cid) in keys and l.get("name"):
            names[keys[int(cid)]] = l["name"]

    labeled = {int(c) for c in labels}
    open_cids = {int(c) for c in faces.cluster_id.unique()} - labeled - exclude
    idx = FaceIndex(faces)
    unlocked = photos_unlocked(pp)
    gone = {int(c) for c, s in skips.items() if s.get("kind") == "unknown"}

    cent = centroids(faces[faces.cluster_id.isin(list(open_cids | set(keys)))])
    frags = {c: f for c, f in find_fragments(cent, keys).items()
             if c in open_cids and c not in gone
             and not (skips.get(str(c), {}).get("kind") == "fragment" and skips[str(c)].get("against") == f["person"])}

    # the closest cluster may be a merge pointer: the target is the cluster that holds the label
    frags = {c: dict(f, target=t) for c, f in frags.items()
             if (t := resolve_labeled(labels, f["target"])) is not None}

    def evidence(cid):
        return dict(cid=cid, photos_unlocked=unlocked.get(cid, 0), events=events_of(idx, cid),
                    costars=costars(idx, cid, keys, names))

    cands = []
    for cid, f in frags.items():
        cands.append(dict(kind="fragment", **evidence(cid), person=f["person"], name=names.get(f["person"], ""),
                          target=f["target"], sim=round(f["sim"], 3), runner_up=round(f["runner_up"], 3)))
    for m in missing_guests(guests, labels):
        near = [dict(n, photos_unlocked=unlocked.get(n["cid"], 0))
                for n in clusters_near(idx, [c for c in m["named_cids"] if c not in exclude], open_cids - gone)]
        if near:
            cands.append(dict(kind="missing_guest", **m, near=near, photos_unlocked=near[0]["photos_unlocked"]))
    for cid in open_cids - set(frags) - gone:
        if unlocked.get(cid, 0) >= MIN_PHOTOS:
            ev = evidence(cid)
            cands.append(dict(kind="unknown", **ev, boost=boost_guest_ids(ev["costars"], guests, labels)))

    cands.sort(key=lambda c: (_KIND_ORDER[c["kind"]], -c["photos_unlocked"], c.get("cid", c.get("guest_id", 0))))
    n_named = len(set(keys.values()))
    n_open = sum(1 for c in open_cids if unlocked.get(c, 0) >= MIN_PHOTOS)
    return dict(progress=dict(named_guests=n_named, guests_with_clusters=n_named + n_open, left=len(cands)),
                candidates=cands)

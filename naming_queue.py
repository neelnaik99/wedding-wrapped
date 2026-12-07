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

"""The personal map: every guest at the centre of the people they were photographed with.

Pure logic, no pandas and no files (build_guests.py gathers the inputs and emits the images).
A guest's map is the first entry of `wrapped.groups`, shaped like an admin-made group so the
Deck, household_deck and photo_rule treat it the same way.

Words used here:
  shared   {cid: photos shared with the viewer}, named people only
  tie      a named person who is not one of the couple and shares MIN_SHARED+ photos
"""
MAX_PEOPLE = 12   # nodes around the viewer (the narrow-screen arc holds about this many)
MIN_SHARED = 2    # photos together before someone is on the map
MIN_TIES = 2      # ties before there is a map at all
ID, NAME = "personal", "Your people"


def n_ties(shared, couple):
    """How many ties the viewer has. The couple are in most photos, so they never count."""
    return sum(1 for c, n in shared.items() if c not in couple and n >= MIN_SHARED)


def select_people(shared, couple, household=frozenset()):
    """The cids on the viewer's map, in rank order; [] when they have fewer than MIN_TIES ties.

    Household members come first and need only one shared photo (they are nodes, not ties).
    Everyone else, the couple included, needs MIN_SHARED. Rank is photos together desc, cid asc.
    """
    if n_ties(shared, couple) < MIN_TIES:
        return []
    rank = lambda c: (-shared[c], c)
    home = sorted((c for c in shared if c in household and shared[c] >= 1), key=rank)
    rest = sorted((c for c in shared if c not in household and shared[c] >= MIN_SHARED), key=rank)
    return (home + rest)[:MAX_PEOPLE]


# ---- the photos behind a map ----
BAD = -15.0   # a score this far below a person's own bar grades "bad" (curation.GRADE_MEDIUM_BAND)


def pool(viewer, people, members_of, look_of, per_pair=8):
    """Photo ids that feed the viewer's map: every one contains the viewer and someone on the map.

    For each pair drawn from the viewer and the people, keep the best `per_pair` photos holding
    the viewer and both of the pair (look desc, photo id asc). Pairs of two other people keep the
    combinations populated, so tapping two faces still finds photos.
    members_of: {photo_id: set(cid)}; look_of: {photo_id: look}."""
    on_map = set(people)
    mine = [(pid, mem) for pid, mem in members_of.items() if viewer in mem and mem & on_map]
    keep = set()
    everyone = [viewer] + list(people)
    for i, u in enumerate(everyone):
        for v in everyone[i + 1:]:
            both = [pid for pid, mem in mine if u in mem and v in mem]
            both.sort(key=lambda pid: (-look_of.get(pid, 0.0), pid))
            keep.update(both[:per_pair])
    return sorted(keep)


def visible(viewer, photos, margin, bad_share=0.2):
    """Which map photos the viewer may see: [(photo_id, courtesy)].

    photos: [(photo_id, cids on the map in frame)]. margin(photo_id, cid) is that person's score
    minus their own bar, or None when they have no score in the photo.
    - The viewer must grade medium or better (margin >= BAD); otherwise the photo is never shown.
    - A photo where someone else grades bad is rationed to `bad_share` of the graded photos
      (at least 2), the viewer's best first, and flagged courtesy.
    Order: photos that are fine for everyone first, then by the viewer's margin desc."""
    graded = []
    for pid, mem in photos:
        mine = margin(pid, viewer)
        if mine is None or mine < BAD:
            continue
        others = [m for m in (margin(pid, c) for c in mem if c != viewer) if m is not None]
        graded.append((mine, min([0.0] + others), pid))
    graded.sort(key=lambda g: (g[1] < BAD, -g[0]))
    cap, used, out = max(2, int(bad_share * len(graded))), 0, []
    for _, worst, pid in graded:
        bad = worst < BAD
        if bad:
            if used >= cap:
                continue
            used += 1
        out.append((pid, bad))
    return out


def solos(viewer, people, members_of, clean_look, n=12):
    """The viewer's best photos with nobody else from the map in frame ("and of course yourself").
    clean_look(photo_id) is the viewer's look when they neither blink nor sit on the edge, else None."""
    on_map = set(people)
    rows = []
    for pid, mem in members_of.items():
        if viewer in mem and not mem & on_map:
            look = clean_look(pid)
            if look is not None:
                rows.append((look, pid))
    rows.sort(reverse=True)
    return [pid for _, pid in rows[:n]]


def plan(viewer, shared, couple, household, members_of, look_of, margin, has_face=lambda c: True):
    """Who is on the viewer's map and which photos it shows: (people, [(photo_id, courtesy)]),
    or None when there is no map.

    select_people counts shared photos; this also checks the photos the viewer may actually see
    (`visible`). Someone with no such photo would be a node no tap can reach, so they are left
    out, and the tie gate is applied again to who remains. Without that, a guest who grades
    below medium in every shared photo would get a map of one lone node."""
    people = [c for c in select_people(shared, couple, household) if has_face(c)]
    while True:
        if n_ties({c: shared[c] for c in people}, couple) < MIN_TIES:
            return None
        on_map = {viewer, *people}
        shown = visible(viewer, [(pid, sorted(members_of[pid] & on_map))
                                 for pid in pool(viewer, people, members_of, look_of)], margin)
        seen = set().union(*(members_of[pid] for pid, _ in shown)) if shown else set()
        kept = [c for c in people if c in seen]
        if kept == people:
            return people, shown
        people = kept


# ---- the wrapped.groups entry ----
def entry(viewer, people, info, pair_count, metas):
    """The viewer's `wrapped.groups` entry: {id, name, members, map}.

    info: {cid: {name, first, face}} for the viewer and the people. Someone with no face crop is
    left off (as on group maps), and out of every photo's `mem` so no caption names a person
    who is not a node. metas: the viewer's map photos, [{id, s, l, t, gallery, mem, courtesy}].
    Edges: viewer–person uses pair_count(viewer, person), the photos the two share. An edge
    between two other people is counted over `metas` only — photos the viewer is in. How many
    photos two other guests share elsewhere is not the viewer's to see. An edge needs MIN_SHARED.
    The entry carries no link to anyone else's Deck."""
    from group_explorer import member_map_payload
    people = [c for c in people if info.get(c, {}).get("face")]
    on_map = {viewer, *people}
    nodes = [dict(cid=c, name=info[c]["name"], first=info[c]["first"], face=info[c].get("face"))
             for c in [viewer] + people]
    photos = [dict(m, mem=[c for c in m["mem"] if c in on_map]) for m in metas]
    def weight(a, b):
        if viewer in (a, b):
            return pair_count(a, b)
        return sum(1 for m in photos if a in m["mem"] and b in m["mem"])
    ordered = sorted(on_map)
    edges = [[a, b, weight(a, b)] for i, a in enumerate(ordered) for b in ordered[i + 1:]
             if weight(a, b) >= MIN_SHARED]
    members = [dict(cid=c, name=info[c]["name"], first=info[c]["first"], face=info[c]["face"],
                    together=pair_count(viewer, c)) for c in people]
    members.sort(key=lambda m: (-m["together"], m["name"]))
    return dict(id=ID, name=NAME, members=members, map=member_map_payload(NAME, viewer, nodes, photos, edges))

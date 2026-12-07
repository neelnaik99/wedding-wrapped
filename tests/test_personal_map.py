"""personal_map: who is on a guest's map, the tie gate, and the photos behind it (synthetic ids)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import personal_map as pm

COUPLE = {15, 50}


# ---- who is on the map ----
def test_n_ties_ignores_couple_and_single_photo():
    assert pm.n_ties({15: 40, 50: 38, 7: 1, 8: 2}, COUPLE) == 1


def test_no_map_when_only_the_couple_are_strong():
    assert pm.select_people({15: 40, 50: 38, 7: 1, 8: 1}, COUPLE) == []


def test_one_tie_is_not_enough():
    assert pm.select_people({15: 40, 7: 9}, COUPLE) == []


def test_couple_are_nodes_once_the_gate_passes():
    assert pm.select_people({15: 40, 50: 1, 7: 3, 8: 2}, COUPLE) == [15, 7, 8]


def test_household_member_with_one_photo_is_a_node_not_a_tie():
    assert pm.select_people({7: 3, 8: 2, 9: 1}, set(), {9}) == [9, 7, 8]
    assert pm.select_people({7: 3, 9: 1}, set(), {9}) == []


def test_household_member_with_no_shared_photo_is_left_out():
    assert pm.select_people({7: 3, 8: 2}, set(), {9}) == [7, 8]


def test_cap_is_twelve_and_ties_break_by_cid():
    shared = {c: 2 for c in range(100, 120)}
    assert pm.select_people(shared, set()) == list(range(100, 112))
    shared[119] = 1
    assert pm.select_people(shared, set(), {119}) == [119] + list(range(100, 111))


def test_stronger_ties_come_first():
    assert pm.select_people({7: 2, 8: 9, 15: 5}, COUPLE) == [8, 15, 7]


def test_graph_tier_of():
    import build_wrapped
    assert [build_wrapped.graph_tier_of(n) for n in (0, 1, 2, 5)] == ["none", "pair", "finder", "finder"]


# ---- the photos behind a map ----
def _lib(spec):
    """spec: {pid: (members, look)} -> (members_of, look_of)"""
    return {p: set(m) for p, (m, _) in spec.items()}, {p: l for p, (_, l) in spec.items()}


def test_pool_only_holds_viewer_photos():
    mem, look = _lib({"a": ([1, 2], .9), "b": ([2, 3], .9), "c": ([1, 3], .5), "d": ([1], .9)})
    assert pm.pool(1, [2, 3], mem, look) == ["a", "c"]


def test_pool_keeps_top_eight_per_pair():
    mem, look = _lib({f"p{i:02d}": ([1, 2], i / 100) for i in range(12)})
    assert pm.pool(1, [2], mem, look) == [f"p{i:02d}" for i in range(4, 12)]


def test_pool_breaks_equal_looks_by_photo_id():
    mem, look = _lib({f"p{i:02d}": ([1, 2], .5) for i in range(12)})
    assert pm.pool(1, [2], mem, look) == [f"p{i:02d}" for i in range(8)]


def test_pool_keeps_trios():
    spec = {f"p{i:02d}": ([1, 2], .9) for i in range(8)}
    spec["trio"] = ([1, 2, 3], .1)
    mem, look = _lib(spec)
    assert "trio" in pm.pool(1, [2, 3], mem, look)


def _margin(table):
    return lambda pid, cid: table.get((pid, cid))


def test_visible_drops_photos_where_viewer_is_below_medium():
    photos = [("ok", [1, 2]), ("edge", [1, 2]), ("low", [1, 2]), ("unscored", [1, 2])]
    m = _margin({("ok", 1): 5, ("edge", 1): -15, ("low", 1): -16})
    assert [p for p, _ in pm.visible(1, photos, m)] == ["ok", "edge"]


def test_visible_caps_bad_others_at_a_fifth():
    photos, table = [], {}
    for i in range(20):
        pid = f"p{i:02d}"; photos.append((pid, [1, 2]))
        table[(pid, 1)] = float(i)                       # viewer margin: p19 is their best
        table[(pid, 2)] = -20.0 if i >= 10 else 0.0      # the other person looks bad in p10..p19
    out = pm.visible(1, photos, _margin(table))
    bad = [p for p, courtesy in out if courtesy]
    assert bad == ["p19", "p18", "p17", "p16"]            # 20% of 20, the viewer's best of them
    assert [p for p, c in out if not c] == [f"p{i:02d}" for i in range(9, -1, -1)]
    assert [p for p, _ in out][:10] == [f"p{i:02d}" for i in range(9, -1, -1)]   # clean photos first


def test_visible_keeps_at_least_two_bad():
    photos = [(p, [1, 2]) for p in "abc"]
    table = {(p, 1): 1.0 for p in "abc"} | {(p, 2): -30.0 for p in "abc"}
    assert len(pm.visible(1, photos, _margin(table))) == 2


def test_visible_ignores_members_without_scores():
    out = pm.visible(1, [("a", [1, 2, 3])], _margin({("a", 1): 0.0, ("a", 2): 4.0}))
    assert out == [("a", False)]


def test_solos_skip_blinks_and_photos_with_map_people():
    mem, _ = _lib({"alone1": ([1], 0), "alone2": ([1], 0), "blink": ([1], 0), "with2": ([1, 2], 0),
                   "stranger": ([1, 99], 0), "notme": ([2], 0)})
    clean = {"alone1": .4, "alone2": .8, "with2": .9, "stranger": .6, "notme": .9}.get
    assert pm.solos(1, [2], mem, clean) == ["alone2", "stranger", "alone1"]
    assert pm.solos(1, [2], mem, clean, n=1) == ["alone2"]


# ---- the wrapped.groups entry ----
def _info(cids, faceless=()):
    return {c: dict(name=f"Person {c}", first=f"P{c}", face=None if c in faceless else f"../img/face_{c}.jpg",
                    url=f"/tok{c}/") for c in cids}


def _pairs(table):
    return lambda a, b: table.get((min(a, b), max(a, b)), 0)


METAS = [dict(id="W/a.jpg", s="../img/s/W/a.jpg", l="../img/l/W/a.jpg", t="10:00", gallery="Wedding",
              mem=[1, 2, 3], courtesy=False)]


def test_entry_shape():
    e = pm.entry(1, [2, 3], _info([1, 2, 3]), _pairs({(1, 2): 5, (1, 3): 9, (2, 3): 2}), METAS)
    assert (e["id"], e["name"]) == ("personal", "Your people")
    assert [(m["cid"], m["together"]) for m in e["members"]] == [(3, 9), (2, 5)]      # viewer left out, strongest first
    assert e["members"][0] == dict(cid=3, name="Person 3", first="P3", face="../img/face_3.jpg", together=9)
    m = e["map"]
    assert m["me"] == 1 and m["name"] == "Your people" and m["photos"] == METAS
    assert sorted(n["cid"] for n in m["members"]) == [1, 2, 3]
    assert m["rings"] == [[3, 2]]                                                      # strongest tie at 12 o'clock


def test_entry_edges_need_two_shared_photos():
    e = pm.entry(1, [2, 3], _info([1, 2, 3]), _pairs({(1, 2): 5, (1, 3): 2, (2, 3): 1}), METAS)
    assert sorted((a, b, w) for a, b, w, _ in e["map"]["edges"]) == [(1, 2, 5), (1, 3, 2)]


def test_entry_keeps_a_household_member_with_one_photo_but_draws_no_edge():
    e = pm.entry(1, [2, 3], _info([1, 2, 3]), _pairs({(1, 2): 1, (1, 3): 4}), METAS)
    assert sorted(n["cid"] for n in e["map"]["members"]) == [1, 2, 3]
    assert [(a, b) for a, b, *_ in e["map"]["edges"]] == [(1, 3)]


def test_entry_drops_people_without_a_face():
    e = pm.entry(1, [2, 3], _info([1, 2, 3], faceless={2}), _pairs({(1, 2): 5, (1, 3): 9}), METAS)
    assert [m["cid"] for m in e["members"]] == [3]
    assert sorted(n["cid"] for n in e["map"]["members"]) == [1, 3]
    assert e["map"]["photos"][0]["mem"] == [1, 3]          # nobody is captioned who is not a node


def test_entry_layout_is_deterministic():
    args = (1, [2, 3, 4], _info([1, 2, 3, 4]), _pairs({(1, 2): 5, (1, 3): 5, (1, 4): 5, (2, 3): 3}), METAS)
    assert json.dumps(pm.entry(*args), sort_keys=True) == json.dumps(pm.entry(*args), sort_keys=True)


# ---- final review ----
def _plan(spec, margins, shared, couple=frozenset(), household=frozenset(), has_face=lambda c: True):
    mem, look = _lib(spec)
    return pm.plan(1, shared, couple, household, mem, look, _margin(margins), has_face)


def test_plan_drops_people_with_no_photo_the_viewer_may_see():
    # the viewer grades below medium in every photo with 3: 3 would be a node no tap can reach
    spec = {"a1": ([1, 2], .9), "a2": ([1, 2], .8), "b1": ([1, 3], .9), "b2": ([1, 3], .8),
            "c1": ([1, 4], .9), "c2": ([1, 4], .8)}
    margins = {(p, 1): (-30.0 if p.startswith("b") else 5.0) for p in spec}
    people, shown = _plan(spec, margins, {2: 2, 3: 2, 4: 2})
    assert people == [2, 4] and sorted(p for p, _ in shown) == ["a1", "a2", "c1", "c2"]


def test_plan_gives_no_map_when_too_few_people_survive():
    # only one tie is left once the unseeable photos go: a lone-node map must never ship
    spec = {"a1": ([1, 2], .9), "a2": ([1, 2], .8), "b1": ([1, 3], .9), "b2": ([1, 3], .8)}
    margins = {(p, 1): (-30.0 if p.startswith("b") else 5.0) for p in spec}
    assert _plan(spec, margins, {2: 2, 3: 2}) is None
    assert _plan(spec, {(p, 1): -30.0 for p in spec}, {2: 2, 3: 2}) is None


def test_plan_leaves_out_people_without_a_face_before_the_gate():
    spec = {"a1": ([1, 2], .9), "a2": ([1, 2], .8), "b1": ([1, 3], .9), "b2": ([1, 3], .8)}
    assert _plan(spec, {(p, 1): 5.0 for p in spec}, {2: 2, 3: 2}, has_face=lambda c: c != 3) is None


def test_plan_keeps_everyone_when_all_photos_are_fine():
    spec = {"a1": ([1, 2], .9), "a2": ([1, 2], .8), "b1": ([1, 3], .9), "b2": ([1, 3], .8)}
    people, shown = _plan(spec, {(p, 1): 5.0 for p in spec}, {2: 2, 3: 2})
    assert people == [2, 3] and len(shown) == 4


def test_edges_between_other_people_count_only_photos_with_the_viewer():
    # 2 and 3 share 17 photos across the wedding; the viewer is in one of them. That number is
    # not the viewer's to see: the edge is drawn from the viewer's own map photos.
    one = [dict(METAS[0], id="W/a.jpg")]
    e = pm.entry(1, [2, 3], _info([1, 2, 3]), _pairs({(1, 2): 5, (1, 3): 9, (2, 3): 17}), one)
    assert sorted((a, b, w) for a, b, w, _ in e["map"]["edges"]) == [(1, 2, 5), (1, 3, 9)]
    two = one + [dict(METAS[0], id="W/b.jpg")]
    e = pm.entry(1, [2, 3], _info([1, 2, 3]), _pairs({(1, 2): 5, (1, 3): 9, (2, 3): 17}), two)
    assert sorted((a, b, w) for a, b, w, _ in e["map"]["edges"]) == [(1, 2, 5), (1, 3, 9), (2, 3, 2)]


def test_entry_carries_no_link_to_another_guests_deck():
    e = pm.entry(1, [2, 3], _info([1, 2, 3]), _pairs({(1, 2): 5, (1, 3): 9}), METAS)
    assert "url" not in json.dumps(e)

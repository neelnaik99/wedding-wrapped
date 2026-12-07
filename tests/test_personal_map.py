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

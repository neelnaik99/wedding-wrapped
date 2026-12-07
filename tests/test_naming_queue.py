import sys
from pathlib import Path
import numpy as np, pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import naming_queue as nq


def _unit(*v):
    a = np.array(v, dtype=float); return a / np.linalg.norm(a)

def _faces(spec):
    """spec: {cid: (embedding, n_photos)} -> one face per photo."""
    rows = []
    for cid, (emb, n) in spec.items():
        rows += [dict(cluster_id=cid, photo_id=f"E/{cid}-{i}.jpg", emb=emb) for i in range(n)]
    return pd.DataFrame(rows)

LABELS = {
    "1": {"status": "labeled", "name": "Asha Rao", "guest_id": 10},
    "2": {"status": "labeled", "name": "Asha Rao", "guest_id": 10},   # same guest, second cluster
    "3": {"status": "merged", "merge_into": 1},
    "4": {"status": "labeled", "name": "Free Text"},                   # no guest_id
    "5": {"status": "not_guest"},
    "6": {"status": "merged", "merge_into": 99},                       # dangling
}

def test_person_keys_resolves_guest_id_name_and_merges():
    assert nq.person_keys(LABELS) == {1: "g:10", 2: "g:10", 3: "g:10", 4: "n:Free Text"}

def test_person_keys_survives_a_merge_cycle():
    assert nq.person_keys({"1": {"status": "merged", "merge_into": 2},
                           "2": {"status": "merged", "merge_into": 1}}) == {}

def test_centroids_are_unit_length_and_respect_min_photos():
    cent = nq.centroids(_faces({1: (_unit(1, 0, 0), 3), 2: (_unit(0, 1, 0), 2)}))
    assert set(cent) == {1}
    assert abs(np.linalg.norm(cent[1]) - 1) < 1e-9

def test_fragment_found_when_clearly_one_person():
    cent = {1: _unit(1, 0, 0), 7: _unit(0, 1, 0), 20: _unit(1, 0.2, 0)}
    out = nq.find_fragments(cent, {1: "g:10", 7: "g:11"})
    assert set(out) == {20} and out[20]["person"] == "g:10" and out[20]["target"] == 1
    assert out[20]["sim"] > 0.9 and out[20]["runner_up"] < 0.3

def test_no_fragment_when_two_people_are_equally_close():
    cent = {1: _unit(1, 0, 0), 7: _unit(0, 1, 0), 20: _unit(1, 1, 0)}
    assert nq.find_fragments(cent, {1: "g:10", 7: "g:11"}) == {}

def test_two_clusters_of_one_person_do_not_compete():
    cent = {1: _unit(1, 0, 0), 2: _unit(1, 0.1, 0), 20: _unit(1, 0.05, 0)}
    assert set(nq.find_fragments(cent, {1: "g:10", 2: "g:10"})) == {20}

def test_no_fragment_below_similarity_floor_or_when_skipped():
    cent = {1: _unit(1, 0, 0), 20: _unit(0.4, 1, 0), 21: _unit(1, 0.1, 0)}
    assert nq.find_fragments(cent, {1: "g:10"}, skip={21}) == {}


def _pp(rows):  # (cid, photo, role, blink)
    return pd.DataFrame([dict(cluster_id=c, photo_id=p, role=r, blink=b) for c, p, r, b in rows])

def test_photos_unlocked_ignores_background_and_blinks():
    pp = _pp([(20, "a", "focus", 0), (20, "a", "focus", 0), (20, "b", "background", 0),
              (20, "c", "group", 1), (20, "d", "group", 0), (21, "a", "background", 0)])
    assert nq.photos_unlocked(pp) == {20: 2}

def _ff(rows):  # (cid, photo, gallery)
    return pd.DataFrame([dict(cluster_id=c, photo_id=p, gallery=g) for c, p, g in rows])

FF = _ff([(20, "p1", "HALDI"), (20, "p2", "HALDI"), (20, "p3", "SANGEET"),
          (1, "p1", "HALDI"), (2, "p1", "HALDI"), (2, "p2", "HALDI"),   # 1 and 2 are both g:10
          (7, "p3", "SANGEET"), (5, "p1", "HALDI"), (30, "p2", "HALDI")])
KEYS = {1: "g:10", 2: "g:10", 7: "g:11"}
NAMES = {"g:10": "Asha Rao", "g:11": "Dev Shah"}

def test_costars_sum_a_persons_clusters_by_distinct_photo_and_skip_unnamed():
    out = nq.costars(FF, 20, KEYS, NAMES)
    assert [(c["person"], c["n"]) for c in out] == [("g:10", 2), ("g:11", 1)]
    assert out[0]["name"] == "Asha Rao" and out[0]["cid"] in (1, 2)

def test_events_of_counts_distinct_photos_per_gallery():
    assert nq.events_of(FF, 20) == {"HALDI": 2, "SANGEET": 1}

GUESTS = [
    dict(id=10, name="Asha Rao", party="Rao", events={"HALDI": True}),
    dict(id=12, name="Kiran Rao", party="Rao", events={"HALDI": True}),      # missing, mate named
    dict(id=13, name="Old Rao", party="Rao", events={"HALDI": False}),       # not attending
    dict(id=11, name="Dev Shah", party="", events={"HALDI": True}),          # named, solo
    dict(id=14, name="Solo One", party="", events={"HALDI": True}),          # solo, no named mate
    dict(id=15, name="Solo Two", party="  ", events={"HALDI": True}),
]
GLABELS = {"1": {"status": "labeled", "name": "Asha Rao", "guest_id": 10},
           "2": {"status": "labeled", "name": "Asha Rao", "guest_id": 10},
           "7": {"status": "labeled", "name": "Dev Shah", "guest_id": 11}}

def test_missing_guests_need_attendance_and_a_named_household_member():
    out = nq.missing_guests(GUESTS, GLABELS)
    assert [m["guest_id"] for m in out] == [12]
    assert out[0]["household"] == "Rao" and sorted(out[0]["named_cids"]) == [1, 2]

def test_guests_without_a_party_are_separate_households():
    assert nq.household_key(GUESTS[4]) != nq.household_key(GUESTS[5])

def test_clusters_near_ranks_open_clusters_by_shared_photos():
    assert nq.clusters_near(FF, [1, 2], {20, 30, 5}) == [{"cid": 20, "n": 2}, {"cid": 5, "n": 1}, {"cid": 30, "n": 1}]

def test_boost_lists_unassigned_household_members_of_costars():
    cs = nq.costars(FF, 20, KEYS, NAMES)
    assert nq.boost_guest_ids(cs, GUESTS, GLABELS) == [12, 13]


def _world():
    emb = {1: _unit(1, 0, 0), 7: _unit(0, 1, 0), 20: _unit(1, 0.2, 0), 31: _unit(0, 0, 1),
           32: _unit(0.1, 0, 1), 5: _unit(0, 1, 1), 40: _unit(1, 1, 1)}
    rows, pp = [], []
    for cid, e in emb.items():
        for i in range(4):
            pid = f"HALDI/{cid}-{i}.jpg"
            rows.append(dict(cluster_id=cid, photo_id=pid, gallery="HALDI", emb=e))
            pp.append((cid, pid, "background" if cid == 32 else "focus", 0))
    rows.append(dict(cluster_id=1, photo_id="HALDI/31-0.jpg", gallery="HALDI", emb=emb[1]))  # Asha with 31
    labels = {"1": {"status": "labeled", "name": "Asha Rao", "guest_id": 10},
              "7": {"status": "labeled", "name": "Dev Shah", "guest_id": 11},
              "5": {"status": "not_guest"}}
    return pd.DataFrame(rows), _pp(pp), labels

def test_queue_orders_fragments_then_missing_then_unknown():
    faces, pp, labels = _world()
    q = nq.build_queue(faces, pp, labels, GUESTS, exclude={40}, skips={})
    kinds = [(c["kind"], c.get("cid", c.get("guest_id"))) for c in q["candidates"]]
    assert kinds == [("fragment", 20), ("missing_guest", 12), ("unknown", 31)]
    assert q["candidates"][0]["name"] == "Asha Rao"
    assert q["candidates"][1]["near"][0]["cid"] == 31
    assert q["candidates"][2]["boost"] == [12, 13]

def test_queue_never_offers_excluded_not_guest_or_background_only_clusters():
    faces, pp, labels = _world()
    q = nq.build_queue(faces, pp, labels, GUESTS, exclude={40}, skips={})
    assert not {5, 40, 32} & {c.get("cid") for c in q["candidates"]}

def test_progress_counts_people_not_clusters():
    faces, pp, labels = _world()
    p = nq.build_queue(faces, pp, labels, GUESTS, exclude={40}, skips={})["progress"]
    assert p == {"named_guests": 2, "guests_with_clusters": 4, "left": 3}

def test_skipped_fragment_falls_through_to_unknown_and_skipped_unknown_disappears():
    faces, pp, labels = _world()
    skips = {"20": {"kind": "fragment", "against": "g:10"}, "31": {"kind": "unknown", "against": None}}
    q = nq.build_queue(faces, pp, labels, GUESTS, exclude={40}, skips=skips)
    assert [(c["kind"], c.get("cid")) for c in q["candidates"]] == [("unknown", 20)]

def test_skips_round_trip_and_tolerate_a_broken_file(tmp_path):
    f = tmp_path / "naming_skips.json"
    assert nq.load_skips(f) == {}
    nq.add_skip(f, 20, "fragment", "g:10"); nq.add_skip(f, 31, "unknown")
    got = nq.load_skips(f)
    assert got["20"]["against"] == "g:10" and got["31"]["kind"] == "unknown" and "ts" in got["20"]
    f.write_text("{not json")
    assert nq.load_skips(f) == {}


# ---- final-review fixes ----

def test_excluded_cluster_is_never_a_fragment_target_or_costar_even_when_labeled():
    faces, pp, labels = _world()
    q = nq.build_queue(faces, pp, labels, GUESTS, exclude={1, 40}, skips={})
    assert all(c.get("target") != 1 for c in q["candidates"])
    assert all(s["cid"] != 1 for c in q["candidates"] for s in c.get("costars", []))
    assert ("fragment", 20) not in [(c["kind"], c.get("cid")) for c in q["candidates"]]

def test_fragment_target_is_the_labeled_cluster_not_a_merge_pointer():
    faces, pp, labels = _world()
    # cluster 2 looks most like 20 but is only a pointer to 1
    extra = pd.DataFrame([dict(cluster_id=2, photo_id=f"HALDI/2-{i}.jpg", gallery="HALDI", emb=_unit(1, 0.2, 0)) for i in range(4)])
    labels = dict(labels, **{"2": {"status": "merged", "merge_into": 1}})
    q = nq.build_queue(pd.concat([faces, extra]), pp, labels, GUESTS, exclude={40}, skips={})
    frag = [c for c in q["candidates"] if c["kind"] == "fragment"][0]
    assert frag["cid"] == 20 and frag["target"] == 1

WL = {"1": {"status": "labeled", "name": "Asha Rao", "guest_id": 10},
      "3": {"status": "merged", "merge_into": 1},
      "6": {"status": "merged", "merge_into": 99}}

def test_plan_write_refuses_a_cluster_that_already_has_any_label():
    assert nq.plan_write(WL, 1, label={"status": "not_guest"}) == (None, "cluster #1 already has a label")
    assert nq.plan_write(WL, 3, label={"status": "not_guest"})[0] is None

def test_plan_write_same_as_copies_the_resolved_labeled_cluster():
    label, err = nq.plan_write(WL, 20, same_as=3)
    assert err is None and label == WL["1"] and label is not WL["1"]

def test_plan_write_same_as_a_dangling_pointer_is_refused():
    assert nq.plan_write(WL, 20, same_as=6) == (None, "cluster #6 is not a named person")

def test_plan_write_accepts_a_name_or_not_a_guest_and_nothing_else():
    assert nq.plan_write(WL, 20, label={"status": "labeled", "name": "Kiran Rao", "guest_id": 12})[1] is None
    assert nq.plan_write(WL, 20, label={"status": "not_guest"})[1] is None
    assert nq.plan_write(WL, 20, label={"status": "labeled", "name": " "})[0] is None
    assert nq.plan_write(WL, 20, label={"status": "merged", "merge_into": 1})[0] is None
    assert nq.plan_write(WL, 20)[0] is None

def test_can_undo_only_when_the_label_is_still_exactly_what_this_flow_wrote():
    wrote = {"status": "labeled", "name": "Kiran Rao", "guest_id": 12}
    assert nq.can_undo({"20": dict(wrote)}, 20, wrote)
    assert not nq.can_undo({"20": dict(wrote, name="Someone Else")}, 20, wrote)   # renamed elsewhere since
    assert not nq.can_undo({}, 20, wrote)                                          # already cleared

def test_queue_builds_fast_enough_to_run_on_every_page_load():
    import time
    rng = np.random.default_rng(3)
    cids = rng.integers(0, 350, 26000)
    faces = pd.DataFrame(dict(cluster_id=cids, photo_id=[f"E{c % 9}/p{i // 6}.jpg" for i, c in enumerate(cids)],
                              gallery=[f"E{c % 9}" for c in cids], emb=list(rng.normal(size=(26000, 16)))))
    pp = faces[["cluster_id", "photo_id"]].assign(role="focus", blink=0)
    labels = {str(c): {"status": "labeled", "name": f"G{c}", "guest_id": c} for c in range(140)}
    guests = [dict(id=i, name=f"G{i}", party=f"P{i // 3}", events={"E0": True}) for i in range(230)]
    t = time.time(); q = nq.build_queue(faces, pp, labels, guests, set(), {})
    assert len(q["candidates"]) > 100 and time.time() - t < 2.5

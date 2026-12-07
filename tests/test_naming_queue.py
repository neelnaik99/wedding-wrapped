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

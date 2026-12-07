"""Event highlights: the picks file, its validation, and the site payload. Synthetic ids only."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import event_highlights as eh

GAL = {"SANGEET/a.jpg": "SANGEET", "SANGEET/b.jpg": "SANGEET", "HALDI/c.jpg": "HALDI"}


def test_missing_file_is_empty(tmp_path):
    assert eh.load(tmp_path / "nope.json") == {"events": []}


def test_corrupt_file_raises(tmp_path):
    p = tmp_path / "e.json"
    p.write_text("{not json")
    with pytest.raises(ValueError):
        eh.load(p)
    p.write_text('{"events": [{"key": "SANGEET"}]}')
    with pytest.raises(ValueError):
        eh.load(p)
    p.write_text('[]')
    with pytest.raises(ValueError):
        eh.load(p)


def test_normalise_orders_events_and_drops_duplicates():
    doc = {"events": [{"key": "SANGEET", "photos": ["SANGEET/a.jpg", "SANGEET/a.jpg", "SANGEET/b.jpg"], "note": "  loud  "},
                      {"key": "HALDI", "photos": ["HALDI/c.jpg"], "note": " "},
                      {"key": "WEDDING", "photos": []}]}
    assert eh.normalise(doc, GAL) == {"events": [
        {"key": "HALDI", "photos": ["HALDI/c.jpg"]},
        {"key": "SANGEET", "note": "loud", "photos": ["SANGEET/a.jpg", "SANGEET/b.jpg"]}]}


def test_a_photo_picked_in_two_entries_is_kept_once():
    doc = {"events": [{"key": "SANGEET", "photos": ["SANGEET/a.jpg"]},
                      {"key": "SANGEET", "photos": ["SANGEET/a.jpg", "SANGEET/b.jpg"]}]}
    assert eh.normalise(doc, GAL) == {"events": [{"key": "SANGEET", "photos": ["SANGEET/a.jpg", "SANGEET/b.jpg"]}]}


def test_validate_names_a_photo_that_is_not_in_the_library():
    with pytest.raises(ValueError, match=r"SANGEET/zzz\.jpg is not in the photo library \(event SANGEET\)"):
        eh.normalise({"events": [{"key": "SANGEET", "photos": ["SANGEET/zzz.jpg"]}]}, GAL)


def test_photo_under_the_wrong_event_is_an_error():
    with pytest.raises(ValueError, match=r"HALDI/c\.jpg was taken at HALDI, not SANGEET"):
        eh.normalise({"events": [{"key": "SANGEET", "photos": ["HALDI/c.jpg"]}]}, GAL)


def test_unknown_event_is_an_error():
    with pytest.raises(ValueError, match="unknown event AFTERPARTY"):
        eh.normalise({"events": [{"key": "AFTERPARTY", "photos": []}]}, GAL)


def test_cap_is_twenty_per_event():
    gal = {f"SANGEET/{i}.jpg": "SANGEET" for i in range(25)}
    out = eh.normalise({"events": [{"key": "SANGEET", "photos": list(gal)}]}, gal)
    assert len(out["events"][0]["photos"]) == 20


def test_save_is_atomic_and_round_trips(tmp_path):
    p = tmp_path / "e.json"
    eh.save({"events": [{"key": "HALDI", "photos": ["HALDI/c.jpg"]}]}, GAL, p)
    assert eh.load(p) == {"events": [{"key": "HALDI", "photos": ["HALDI/c.jpg"]}]}
    assert not list(tmp_path.glob("*.tmp"))


def test_a_bad_save_leaves_the_old_file(tmp_path):
    p = tmp_path / "e.json"
    eh.save({"events": [{"key": "HALDI", "photos": ["HALDI/c.jpg"]}]}, GAL, p)
    with pytest.raises(ValueError):
        eh.save({"events": [{"key": "HALDI", "photos": ["HALDI/gone.jpg"]}]}, GAL, p)
    assert eh.photo_ids(eh.load(p)) == {"HALDI/c.jpg"}


def test_site_payload_has_titles_and_both_sizes():
    doc = {"events": [{"key": "SANGEET", "note": "loud", "photos": ["SANGEET/a.jpg"]},
                      {"key": "HALDI", "photos": ["HALDI/c.jpg"]}]}
    emit = lambda pid, side, sub: f"../img/{sub}/{pid}?{side}"
    assert eh.site_payload(doc, emit) == [
        {"key": "SANGEET", "title": "Sangeet", "note": "loud",
         "photos": [{"s": "../img/s/SANGEET/a.jpg?500", "l": "../img/l/SANGEET/a.jpg?1400"}]},
        {"key": "HALDI", "title": "Haldi", "note": "",
         "photos": [{"s": "../img/s/HALDI/c.jpg?500", "l": "../img/l/HALDI/c.jpg?1400"}]}]


# ---- the picker's candidate tiles ----
import pandas as pd

COUPLE = {15, 50}


def _pp(rows):
    """rows: (photo_id, cid, prom, size, score, look, blink)"""
    df = pd.DataFrame(rows, columns=["photo_id", "cluster_id", "prom", "size", "score", "look", "blink"])
    df["n_faces"] = df.groupby("photo_id").cluster_id.transform("count")
    return df


def _photos(ids):
    return pd.DataFrame(dict(photo_id=ids, gallery=[i.split("/")[0] for i in ids],
                             taken_at=pd.to_datetime(["2026-04-10 19:%02d:00" % n for n in range(len(ids))])))


def _cands(rows, names=None, not_guest=(), bars=None, event="SANGEET"):
    ids = sorted({r[0] for r in rows})
    return eh.candidates(_pp(rows), _photos(ids), names or {}, set(not_guest), bars or {}, COUPLE, event)


def test_candidates_are_one_events_photos_best_first():
    got = _cands([("SANGEET/a.jpg", 1, 1.0, 90, 70, 0.3, 0), ("SANGEET/b.jpg", 1, 1.0, 90, 70, 0.8, 0),
                  ("HALDI/c.jpg", 1, 1.0, 90, 70, 0.9, 0)])
    assert [t["photo_id"] for t in got] == ["SANGEET/b.jpg", "SANGEET/a.jpg"]
    assert got[0]["q"] == 0.8 and got[0]["t"] == "19:02" and got[0]["n_faces"] == 1


def test_people_in_frame_are_prominent_faces_only():
    got = _cands([("SANGEET/a.jpg", 1, 1.0, 90, 70, 0.5, 0), ("SANGEET/a.jpg", 2, 0.2, 90, 70, 0.5, 0),
                  ("SANGEET/a.jpg", 3, 0.9, 40, 70, 0.5, 0)], names={1: "Asha Rao", 2: "Dev Shah", 3: "Mira Shah"})
    assert [p["name"] for p in got[0]["people"]] == ["Asha Rao"]
    assert got[0]["n_faces"] == 3


def test_warning_when_a_prominent_person_is_below_their_bar_or_blinks():
    rows = [("SANGEET/a.jpg", 1, 1.0, 90, 40, 0.5, 0),    # bar 60 → 20 below: bad
            ("SANGEET/b.jpg", 1, 1.0, 90, 50, 0.5, 0),    # 10 below: medium, no warning
            ("SANGEET/c.jpg", 1, 1.0, 90, 90, 0.5, 1),    # blink
            ("SANGEET/d.jpg", 1, 0.2, 90, 10, 0.5, 1)]    # not prominent: no warning
    got = {t["photo_id"]: t for t in _cands(rows, names={1: "Asha Rao"}, bars={1: 60.0})}
    assert got["SANGEET/a.jpg"]["warn"] and got["SANGEET/a.jpg"]["people"][0]["warn"] == "below their bar"
    assert not got["SANGEET/b.jpg"]["warn"] and got["SANGEET/b.jpg"]["people"][0]["warn"] is None
    assert got["SANGEET/c.jpg"]["warn"] and got["SANGEET/c.jpg"]["people"][0]["warn"] == "blink"
    assert not got["SANGEET/d.jpg"]["warn"] and got["SANGEET/d.jpg"]["people"] == []


def test_vendors_and_unnamed_people_are_labelled_not_named():
    got = _cands([("SANGEET/a.jpg", 1, 1.0, 90, 70, 0.5, 0), ("SANGEET/a.jpg", 2, 0.9, 90, 70, 0.5, 0),
                  ("SANGEET/a.jpg", 3, 0.8, 90, 70, 0.5, 0)], names={3: "Asha Rao"}, not_guest={2})
    assert [(p["cid"], p["name"]) for p in got[0]["people"]] == [(3, "Asha Rao"), (2, "not a guest"), (1, "unnamed")]


def test_couple_flag_needs_both():
    got = {t["photo_id"]: t for t in _cands([
        ("SANGEET/a.jpg", 15, 1.0, 90, 70, 0.5, 0), ("SANGEET/a.jpg", 50, 0.3, 30, 70, 0.5, 0),
        ("SANGEET/b.jpg", 15, 1.0, 90, 70, 0.5, 0)])}
    assert got["SANGEET/a.jpg"]["couple"] and not got["SANGEET/b.jpg"]["couple"]


def test_a_photo_with_no_detected_people_is_still_offered():
    got = eh.candidates(_pp([]), _photos(["SANGEET/empty.jpg"]), {}, set(), {}, COUPLE, "SANGEET")
    assert got == [dict(photo_id="SANGEET/empty.jpg", t="19:00", n_faces=0, couple=False, q=0.0, people=[], warn=False)]


def test_import_picks_sorts_each_photo_under_its_own_event():
    assert eh.import_picks(["SANGEET/b.jpg", "HALDI/c.jpg", "GONE/x.jpg", "SANGEET/a.jpg"], GAL) == {"events": [
        {"key": "HALDI", "photos": ["HALDI/c.jpg"]}, {"key": "SANGEET", "photos": ["SANGEET/b.jpg", "SANGEET/a.jpg"]}]}


def test_face_count_falls_back_to_the_rows_when_the_column_is_absent():
    pp = _pp([("SANGEET/a.jpg", 1, 1.0, 90, 70, 0.5, 0), ("SANGEET/a.jpg", 2, 1.0, 90, 70, 0.5, 0)]).drop(columns=["n_faces"])
    assert eh.candidates(pp, _photos(["SANGEET/a.jpg"]), {}, set(), {}, COUPLE, "SANGEET")[0]["n_faces"] == 2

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

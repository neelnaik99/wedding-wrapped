"""The local review page: every Household Deck, each member's photo count and map, and a
preview that never reports telemetry."""
import json
from pathlib import Path

import deck_review


def _site(tmp_path, token="tok1", members=None, mode="full"):
    d = tmp_path / "site_guest" / "h" / token
    d.mkdir(parents=True)
    (d / "household.json").write_text(json.dumps({"title": "The Lee Family", "members": members or []}))
    (d / "index.html").write_text("<html></html>")
    return tmp_path / "site_guest", [{"key": "Lee", "token": token, "url": f"/h/{token}/", "title": "The Lee Family", "mode": mode}]


def _member(cid, name, n, groups=(), light=False):
    return {"cid": cid, "first": name.split()[0], "light": light,
            "wrapped": {"name": name, "n_photos": n, "groups": list(groups)}}


PERSONAL = {"id": "personal", "name": "Your people", "members": [7, 8, 9, 10],
            "map": {"me": 7, "photos": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}}


def test_row_lists_each_member_with_photos_and_map_size(tmp_path):
    site, hh = _site(tmp_path, members=[_member(7, "Ana Lee", 40, [PERSONAL]), _member(8, "Bo Lee", 3, light=True)])
    [row] = deck_review.rows(hh, site)
    assert row["title"] == "The Lee Family" and row["mode"] == "full"
    assert row["deck"] == "/preview/h/tok1/"
    ana, bo = row["members"]
    assert ana == {"cid": 7, "name": "Ana Lee", "n_photos": 40, "light": False, "map_people": 3, "map_photos": 3,
                   "deck": "/preview/h/tok1/#?sel=7", "map": "/preview/h/tok1/#/map?g=personal&sel=7"}
    assert bo["map_people"] == 0 and bo["map"] is None and bo["light"] is True


def test_other_groups_do_not_count_as_a_personal_map(tmp_path):
    g = {"id": "g1", "name": "College friends", "members": [7, 8], "map": {"photos": []}}
    site, hh = _site(tmp_path, members=[_member(7, "Ana Lee", 40, [g])])
    assert deck_review.rows(hh, site)[0]["members"][0]["map"] is None


def test_highlights_only_deck_has_no_members(tmp_path):
    site, hh = _site(tmp_path, mode="highlights")
    [row] = deck_review.rows(hh, site)
    assert row["members"] == [] and row["mode"] == "highlights"


def test_a_deck_missing_from_the_site_is_flagged_not_fatal(tmp_path):
    site, hh = _site(tmp_path)
    hh.append({"key": "Gone", "token": "nope", "url": "/h/nope/", "title": "Gone", "mode": "full"})
    rows = deck_review.rows(hh, site)
    assert [r["built"] for r in rows] == [True, False]


def test_rows_sort_people_with_most_photos_first(tmp_path):
    site, hh = _site(tmp_path, members=[_member(7, "Ana Lee", 4)])
    d = site / "h" / "tok2"; d.mkdir()
    (d / "household.json").write_text(json.dumps({"title": "Big", "members": [_member(1, "Cy Big", 90)]}))
    hh.append({"key": "Big", "token": "tok2", "url": "/h/tok2/", "title": "Big", "mode": "full"})
    assert [r["token"] for r in deck_review.rows(hh, site)] == ["tok2", "tok1"]


def test_strip_telemetry_removes_it_at_any_depth():
    doc = {"members": [{"wrapped": {"name": "A", "telemetry": {"url": "u", "key": "k"}}}], "telemetry": {"url": "u"}}
    assert deck_review.strip_telemetry(doc) == {"members": [{"wrapped": {"name": "A"}}]}


def test_safe_path_serves_files_and_directory_indexes(tmp_path):
    site, _ = _site(tmp_path)
    assert deck_review.safe_path(site, "h/tok1/") == site / "h" / "tok1" / "index.html"
    assert deck_review.safe_path(site, "h/tok1/household.json") == site / "h" / "tok1" / "household.json"


def test_safe_path_refuses_to_leave_the_site(tmp_path):
    site, _ = _site(tmp_path)
    (tmp_path / "secret.json").write_text("{}")
    assert deck_review.safe_path(site, "../secret.json") is None
    assert deck_review.safe_path(site, "h/../../secret.json") is None
    assert deck_review.safe_path(site, "h/missing.json") is None


def test_page_escapes_names_and_links_each_map(tmp_path):
    site, hh = _site(tmp_path, members=[_member(7, "Ana <b>Lee", 40, [PERSONAL])])
    html = deck_review.page(deck_review.rows(hh, site))
    assert "Ana &lt;b&gt;Lee" in html and "<b>Lee" not in html
    assert 'href="/preview/h/tok1/#/map?g=personal&amp;sel=7"' in html


def test_page_says_what_to_do_when_nothing_is_built():
    assert "build_guests.py" in deck_review.page([])

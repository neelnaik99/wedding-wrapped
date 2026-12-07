"""make_emails.household_rows: the operator's files carry only the Household Link."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from make_emails import household_rows

BASE = "https://wedding-wrapped.pages.dev"


def _m(name, first, token, hub, n, email="", party="p1", link=True):
    return dict(name=name, first=first, token=token, url=f"{BASE}/{token}/", email=email, party=party,
                n_photos=n, link=link, hero="../img/l/HALDI/NP-1.jpg", hub_url=f"{BASE}/h/{hub}/")


def _g(first, last, party, email="", phone=""):
    return {"first name": first, "last name": last, "party": party, "email": email,
            "phone number": phone, "envelope name": ""}


MANIFEST = [
    _m("Ann Lee", "Ann", "persontokA1", "hhtokenAB", 90, party="p1"),
    _m("Bob Lee", "Bob", "persontokB2", "hhtokenAB", 40, party="p1"),
    _m("Cy Roe", "Cy", "persontokC3", "hhtokenCC", 30, party="p2"),
    _m("Di Roe", "Di", "persontokD4", "hhtokenCC", 5, party="p2", link=False),
]
GUESTS = [_g("Ann", "Lee", "p1", email="ann@example.com"), _g("Bob", "Lee", "p1"),
          _g("Cy", "Roe", "p2", phone="555-0100"), _g("Di", "Roe", "p2")]


def _rows():
    emails, no_email = household_rows(MANIFEST, GUESTS, BASE, "subj")
    return emails, no_email


def test_no_row_carries_a_per_person_deck_url():
    emails, no_email = _rows()
    assert len(emails) == 1 and len(no_email) == 1
    for row in emails + no_email:
        for col, val in row.items():
            for m in MANIFEST:
                assert m["token"] not in str(val), f"{col} carries {m['first']}'s personal deck"
        assert "links" not in row and "urls" not in row


def test_no_email_worklist_carries_the_household_link():
    _, no_email = _rows()
    (row,) = no_email
    assert row["login_url"] == f"{BASE}/h/hhtokenCC/"
    assert row["phones"] == "555-0100"


def test_copy_speaks_of_one_shared_household_page():
    emails, _ = _rows()
    (row,) = emails
    for body in (row["html_body"], row["text_body"]):
        assert not re.search(r"personal (photo )?recap|each of you", body)
    assert "put together the photos of your family from the weekend" in row["html_body"]
    assert "put together the photos of your family from the weekend" in row["text_body"]


# --- Event highlights: every Household with a Deck gets its Link (ADR 0003) -----------------
def test_a_glimpse_only_household_now_gets_its_link():
    manifest = [_m("Di Roe", "Di", "persontokD4", "hhtokenDD", 2, party="p9", link=False)]
    emails, _ = household_rows(manifest, [_g("Di", "Roe", "p9", email="di@example.com")], BASE, "subj")
    (row,) = emails
    assert row["login_url"] == row["hub_url"] == f"{BASE}/h/hhtokenDD/"
    assert "Open your Wrapped" in row["html_body"] and f"{BASE}/h/hhtokenDD/" in row["text_body"]
    assert "one of our favorites of you" in row["html_body"]       # the inline best photo stays
    assert row["highlights_only"] is False


DECKS = [dict(key="p1", token="hhtokenAB", url=f"{BASE}/h/hhtokenAB/", title="Lees", members=["x"], mode="full"),
         dict(key="p7", token="hhtokenHL", url="/h/hhtokenHL/", title="The Shah Family", members=[], mode="highlights"),
         dict(key="p8", token="hhtokenNE", url="/h/hhtokenNE/", title="Ivy", members=[], mode="highlights")]
HL_GUESTS = GUESTS + [_g("Dev", "Shah", "p7", email="dev@example.com"), _g("Mira", "Shah", "p7", email="mira@example.com"),
                      _g("Ivy", "Iyer", "p8", phone="555-0199")]


def _hl_rows():
    return household_rows(MANIFEST, HL_GUESTS, BASE, "subj", decks=DECKS)


def test_a_highlights_only_household_gets_a_row_from_the_guest_list():
    emails, _ = _hl_rows()
    (row,) = [r for r in emails if r["household"] == "p7"]
    assert row["to"] == "dev@example.com; mira@example.com"
    assert row["login_url"] == row["hub_url"] == f"{BASE}/h/hhtokenHL/"
    assert row["highlights_only"] is True and row["n_members"] == 0 and row["greeting"] == "The Shah Family"
    assert "couldn’t find photos of you" in row["html_body"] and f"{BASE}/h/hhtokenHL/" in row["html_body"]
    assert f"{BASE}/h/hhtokenHL/" in row["text_body"]


def test_a_highlights_only_household_without_an_email_lands_in_the_phone_worklist():
    _, no_email = _hl_rows()
    (row,) = [r for r in no_email if r["household"] == "p8"]
    assert row["phones"] == "555-0199" and row["login_url"] == f"{BASE}/h/hhtokenHL/".replace("HL", "NE")


def test_highlights_only_rows_carry_no_guest_photo_and_no_per_person_url():
    emails, no_email = _hl_rows()
    for row in [r for r in emails + no_email if r["highlights_only"]]:
        assert "<img" not in row["html_body"] and "/img/" not in row["html_body"]
        for m in MANIFEST:
            assert m["token"] not in row["html_body"]


def test_households_with_members_are_unchanged_by_deck_records():
    with_decks, _ = _hl_rows()
    plain, _ = _rows()
    (a,) = [r for r in with_decks if r["household"] == "p1"]
    assert a == plain[0] and a["highlights_only"] is False
    assert len([r for r in with_decks if r["household"] == "p1"]) == 1     # the full Deck record adds no row


def test_every_row_has_the_same_columns():
    emails, no_email = _hl_rows()
    assert len({tuple(r) for r in emails}) == 1 and len({tuple(r) for r in no_email}) == 1


def test_a_shared_address_stops_before_any_file_is_written(tmp_path, monkeypatch):
    # final review 1: the send list must not be refreshed when Login can't be built from it
    import csv, json, pytest
    import make_emails
    guests = tmp_path / "guests.csv"
    with open(guests, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["first name", "last name", "party", "email", "phone number", "envelope name"])
        w.writeheader()
        w.writerow(_g("Ann", "Lee", "p1", "mum@example.com"))
        w.writerow(_g("Dev", "Shah", "Shah", "mum@example.com"))
    (tmp_path / "send_manifest.json").write_text(json.dumps([_m("Ann Lee", "Ann", "persontokA1", "hhtokenAB", 90)]))
    (tmp_path / "households.json").write_text(json.dumps(
        [dict(key="Shah", token="hhtokenSH", url=f"{BASE}/h/hhtokenSH/", title="Dev", members=[], mode="highlights")]))
    monkeypatch.setattr(make_emails, "D", tmp_path)
    monkeypatch.setattr(sys, "argv", ["make_emails.py", "--base-url", BASE, "--guests", str(guests)])
    with pytest.raises(ValueError, match="mum@example.com"):
        make_emails.main()
    assert not (tmp_path / "emails.csv").exists() and not (tmp_path / "emails.json").exists()


def test_a_guest_list_cell_with_stray_spaces_still_finds_its_household():
    # final review 3: one spelling of the Household key for a guest-list row
    rows = [{"first name": "Asha ", "last name": "", "party": "", "email": "asha@example.com",
             "phone number": "", "envelope name": ""}]
    decks = [dict(key="solo:Asha", token="hhtokenAS", url=f"{BASE}/h/hhtokenAS/", title="Asha", members=[], mode="highlights")]
    emails, no_email = household_rows([], rows, BASE, "s", decks=decks)
    assert [e["to"] for e in emails] == ["asha@example.com"] and no_email == []

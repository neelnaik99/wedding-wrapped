"""End to end: build_guests.py over a synthetic wedding (tests/fixtures/synthetic_wedding.py).

The build script reads its data next to itself, so the test copies the repo's .py files into a
temp folder, generates the data there and runs the real command. Slow next to the unit tests
(about 15 s); it is the only test that runs main()."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("cv2"); pytest.importorskip("pandas"); pytest.importorskip("PIL")
REPO = Path(__file__).resolve().parents[1]


def _run(root, *args):
    return subprocess.run([sys.executable, *args], cwd=root, capture_output=True, text=True)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("wedding")
    for f in REPO.glob("*.py"):
        shutil.copy(f, root / f.name)
    (root / "app").mkdir(); (root / "app" / "bundle.html").write_text("<!doctype html><title>bundle</title>")
    gen = _run(root, str(REPO / "tests" / "fixtures" / "synthetic_wedding.py"), str(root))
    assert gen.returncode == 0, gen.stderr[-2000:]
    out = _run(root, "build_guests.py", "--site", "site_guest", "--guests", "guests.csv", "--check")
    assert out.returncode == 0, (out.stdout[-3000:] + out.stderr[-3000:])
    return root, out.stdout


def _wrapped(root):
    site = root / "site_guest"
    return {m["cluster"]: json.loads((site / m["token"] / "wrapped.json").read_text())
            for m in json.loads((root / "data" / "send_manifest.json").read_text())}


def test_the_build_passes_its_own_checks(built):
    _, out = built
    assert "CHECK PASSED" in out and "0 rule violations" in out


def test_guests_with_two_ties_lead_with_a_personal_map(built):
    w = _wrapped(built[0])
    for cid in (1, 2, 3, 4, 5, 8, 9, 10, 15, 50):
        first = w[cid]["groups"][0]
        assert (first["id"], first["name"]) == ("personal", "Your people") and first["map"]["me"] == cid
        assert all(cid in p["mem"] for p in first["map"]["photos"]) and first["map"]["photos"]
        assert len(first["map"]["members"]) <= 13


def test_only_the_couple_or_one_tie_means_no_map(built):
    w = _wrapped(built[0])
    assert w[6]["groups"] == [] and (w[6]["n_ties"], w[6]["graph_tier"]) == (0, "none")      # Omar: couple only
    assert w[7]["groups"] == [] and (w[7]["n_ties"], w[7]["graph_tier"]) == (1, "pair")      # Zed: one tie


def test_a_single_shared_photo_does_not_put_someone_on_the_map(built):
    asha = _wrapped(built[0])[1]["groups"][0]["map"]
    assert 6 not in [n["cid"] for n in asha["members"]]          # Omar and Asha share one photo


def test_admin_made_group_maps_follow_the_personal_map(built):
    assert [g["id"] for g in _wrapped(built[0])[1]["groups"]] == ["personal", "g1"]


def test_household_decks_carry_the_map_without_links_to_other_decks(built):
    root, _ = built
    decks = {d["key"]: d for d in json.loads((root / "data" / "households.json").read_text())}
    assert decks["Unnamed"]["mode"] == "highlights" and decks["Rao"]["mode"] == "full"
    doc = json.loads((root / "site_guest" / "h" / decks["Rao"]["token"] / "household.json").read_text())
    assert doc["highlights"]
    for mem in doc["members"]:
        g = mem["wrapped"]["groups"][0]
        assert g["id"] == "personal" and not any("url" in x for x in g["members"])
        assert all(p["who"] for p in g["map"]["photos"])          # every map photo holds a Household member


def test_the_deploy_check_agrees(built):
    out = _run(built[0], "photo_rule.py", "--check", "site_guest")
    assert out.returncode == 0 and "0 problem(s)" in out.stdout, out.stdout[-2000:]


def test_a_guest_who_grades_badly_in_every_shared_photo_gets_no_lone_node_map(built):
    # Pia (11) shares 3 photos each with Asha and Ravi but is below her bar in all of them
    w = _wrapped(built[0])
    assert w[11]["groups"] == []
    assert 11 not in [n["cid"] for n in w[1]["groups"][0]["map"]["members"]] or \
        any(11 in p["mem"] for p in w[1]["groups"][0]["map"]["photos"])


def test_no_per_person_page_links_to_another_guests_deck(built):
    root, _ = built
    man = json.loads((root / "data" / "send_manifest.json").read_text())
    for m in man:
        g = json.loads((root / "site_guest" / m["token"] / "wrapped.json").read_text())["groups"]
        personal = [x for x in g if x["id"] == "personal"]
        assert all(tok["token"] not in json.dumps(personal) for tok in man if tok["token"] != m["token"])

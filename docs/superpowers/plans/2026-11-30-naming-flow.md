# Naming flow implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A guided `#/name` queue in the admin app that walks through every unnamed person who matters, in impact order, with evidence and one-key actions.

**Architecture:** All ranking logic lives in a new pure module `naming_queue.py` that takes dataframes and dicts and returns plain dicts, tested with synthetic fixtures. `label_server.py` gets two thin endpoints that call it. A new React view renders one candidate at a time and writes through the existing `/api/label` and `/api/undo`.

**Tech stack:** Python 3 (pandas, numpy, pytest), stdlib HTTP server, React + TypeScript (Vite), `node --test` for TS logic.

**Spec:** `docs/superpowers/specs/2026-11-27-naming-highlights-map-design.md`, Part 1.

## Global constraints

- Real data (`data/*.parquet`, `data/labels.json`, `cache/`, guest list) is not in this repo. Tests use synthetic fixtures only: made-up names, numeric cluster ids, hand-built embeddings.
- No automatic naming. Every label write is a person's action and goes through `set_label` (history + undo).
- Never re-cluster. Cluster ids are stable keys.
- Constants, exact values: `FRAGMENT_SIM = 0.50`, `FRAGMENT_MARGIN = 0.08`, `MIN_PHOTOS = 3`, `MAX_CROPS = 12`, `MAX_CONTEXT = 4`, `MAX_COSTARS = 6`.
- Queue order: all `fragment` candidates, then `missing_guest`, then `unknown`; within a kind, `photos_unlocked` descending, cluster id ascending as the tie-break.
- Glossary terms (`GLOSSARY.md`): Guest, Household. Never "attendee", "family", "party" in UI copy.
- Admin UI uses the light workspace theme classes already in use (`ws-btn`, `ws-input`, `text-ws-muted`).
- `python3 -m pytest -q` in this container has 25 pre-existing failures from a missing `cv2`. Run the new test files by path; do not try to fix those.

## Review focus

1. A cluster equally close to two named people (twins, siblings) must not be offered as a fragment of either. Expected: it appears as `unknown`. Test in Task 1.
2. A named person split over several clusters (same `guest_id`, or `merged` pointers) must count as one person, so a fragment near two of their clusters still passes the margin rule. Test in Task 1.
3. A cluster in `exclude.json` or labeled `not_guest` must never appear in the queue or as a fragment target. Test in Task 2.
4. An answered "Different person" or "Skip" must not come back after a server restart, and a skipped fragment must reappear as `unknown` (the person is still unnamed). Test in Task 3.
5. A guest-list row with no `party` is a one-person Household and must not crash or match every other party-less guest. Test in Task 2.

---

### Task 1: Person resolution, centroids and fragment detection

**Files:**
- Create: `naming_queue.py`
- Test: `tests/test_naming_queue.py`

**Interfaces:**
- Produces:
  - `person_keys(labels: dict[str, dict]) -> dict[int, str]` — cluster id → person key for every cluster that resolves to a named person. Key is `"g:<guest_id>"` when the label has a non-null `guest_id`, else `"n:<name>"`. A `merged` label resolves through `merge_into` (follow up to 10 hops; a cycle or dangling pointer resolves to nothing). `not_guest` and unlabeled clusters are absent.
  - `centroids(faces: pd.DataFrame, min_photos: int = MIN_PHOTOS) -> dict[int, np.ndarray]` — `faces` has columns `cluster_id`, `photo_id`, `emb` (1-D float arrays). Returns the unit-normalised mean embedding for each cluster with at least `min_photos` distinct photos.
  - `find_fragments(cent: dict[int, np.ndarray], keys: dict[int, str], skip: set[int] = frozenset()) -> dict[int, dict]` — for each cluster in `cent` that is not in `keys` and not in `skip`: similarity to a person is the max cosine over that person's clusters. Returns `{cid: {"person": key, "target": best_cid_of_that_person, "sim": float, "runner_up": float}}` only when best ≥ `FRAGMENT_SIM` and best − second-best person ≥ `FRAGMENT_MARGIN` (second-best is 0.0 when only one person exists).

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_naming_queue.py -q`
Expected: FAIL, `ModuleNotFoundError: No module named 'naming_queue'`

- [ ] **Step 3: Implement the three functions and the constants in `naming_queue.py`**

Module docstring states the purpose and that the module does no I/O. Imports: `numpy`, `pandas` only.

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_naming_queue.py -q`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add naming_queue.py tests/test_naming_queue.py
git commit -m "naming_queue: person resolution, centroids, fragment detection"
```

---

### Task 2: Unknown and missing-guest candidates, evidence

**Files:**
- Modify: `naming_queue.py`
- Test: `tests/test_naming_queue.py`

**Interfaces:**
- Consumes: `person_keys`, constants from Task 1.
- Produces:
  - `photos_unlocked(pp: pd.DataFrame) -> dict[int, int]` — `pp` has `cluster_id`, `photo_id`, `role`, `blink`. Per cluster: distinct photos where `role != "background"` and `blink == 0`.
  - `costars(faces: pd.DataFrame, cid: int, keys: dict[int, str], names: dict[str, str], top: int = MAX_COSTARS) -> list[dict]` — named people sharing photos with `cid`, as `[{"person": key, "name": str, "cid": representative_cid, "n": shared_photos}]`, `n` descending. Clusters of the same person are summed by distinct photo. `names` maps person key → display name.
  - `events_of(faces: pd.DataFrame, cid: int) -> dict[str, int]` — `faces` also has `gallery`; distinct photos per gallery.
  - `household_key(guest: dict) -> str` — `guest["party"].strip()` if non-empty, else `"solo:<guest id>"`.
  - `missing_guests(guests: list[dict], labels: dict[str, dict]) -> list[dict]` — a guest is missing when any value in `guest["events"]` is true, no `labeled` label carries their `guest_id`, and at least one other guest with the same `household_key` is labeled. Returns `[{"guest_id", "name", "household", "named_cids": [cluster ids of named Household members]}]`.
  - `clusters_near(faces: pd.DataFrame, named_cids: list[int], open_cids: set[int], top: int = 5) -> list[dict]` — unnamed clusters ranked by distinct photos shared with any of `named_cids`: `[{"cid", "n"}]`, `n ≥ 1`.
  - `boost_guest_ids(costar_list: list[dict], guests: list[dict], labels: dict[str, dict]) -> list[int]` — ids of guests who are unassigned and share a `household_key` with a co-star whose person key is `"g:<id>"`, in co-star order.

- [ ] **Step 1: Write the failing tests** (append to `tests/test_naming_queue.py`)

```python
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
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_naming_queue.py -q`
Expected: 7 passed, 7 failed with `AttributeError`

- [ ] **Step 3: Implement the seven functions**

`clusters_near` ties break on cluster id ascending. `boost_guest_ids` includes non-attending Household members (the person may have attended without an RSVP); `missing_guests` does not.

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_naming_queue.py -q`
Expected: 14 passed

- [ ] **Step 5: Commit**

```bash
git add naming_queue.py tests/test_naming_queue.py
git commit -m "naming_queue: unknown and missing-guest candidates with evidence"
```

---

### Task 3: Skips, progress and the assembled queue

**Files:**
- Modify: `naming_queue.py`
- Test: `tests/test_naming_queue.py`

**Interfaces:**
- Consumes: everything from Tasks 1–2.
- Produces:
  - `load_skips(path: Path) -> dict[str, dict]` and `add_skip(path: Path, cid: int, kind: str, against: str | None = None) -> dict` — the only I/O in the module. File shape `{"<cid>": {"kind": "fragment"|"unknown", "against": person_key|null, "ts": iso}}`. `add_skip` writes atomically (tmp file + rename). A missing or unparsable file loads as `{}`.
  - `build_queue(faces, pp, labels, guests, exclude: set[int], skips: dict[str, dict]) -> dict` returning:

```python
{"progress": {"named_guests": int,      # distinct person keys
              "guests_with_clusters": int,  # named_guests + open clusters with photos_unlocked >= MIN_PHOTOS
              "left": int},              # len(candidates)
 "candidates": [
   {"kind": "fragment", "cid": 20, "photos_unlocked": 14, "events": {...}, "costars": [...],
    "person": "g:10", "name": "Asha Rao", "target": 1, "sim": 0.71, "runner_up": 0.22},
   {"kind": "missing_guest", "guest_id": 12, "name": "Kiran Rao", "household": "Rao",
    "photos_unlocked": 9,               # of its best nearby cluster; 0 when none
    "near": [{"cid": 30, "n": 4, "photos_unlocked": 9}], "named_cids": [1, 2]},
   {"kind": "unknown", "cid": 31, "photos_unlocked": 6, "events": {...}, "costars": [...],
    "boost": [12, 13]},
 ]}
```

  Rules: open clusters are those not in `person_keys`, not labeled at all, not in `exclude`. A fragment skip (`kind == "fragment"`) removes the cluster from fragment detection only when `against` equals the detected person; the cluster then falls through to `unknown`. An `unknown` skip removes it from the queue. `unknown` requires `photos_unlocked >= MIN_PHOTOS`. A `missing_guest` with an empty `near` list is omitted. `faces` here carries `cluster_id, photo_id, gallery, emb`.

- [ ] **Step 1: Write the failing tests** (append)

```python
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
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_naming_queue.py -q`
Expected: 14 passed, 5 failed

- [ ] **Step 3: Implement `load_skips`, `add_skip`, `build_queue`**

In the fourth test, missing guest 12 drops out because cluster 31 (its only nearby cluster) is skipped as unknown: `near` is built from open clusters minus unknown-skipped ones.

- [ ] **Step 4: Run to verify pass**

Run: `python3 -m pytest tests/test_naming_queue.py -q`
Expected: 19 passed

- [ ] **Step 5: Commit**

```bash
git add naming_queue.py tests/test_naming_queue.py
git commit -m "naming_queue: skips, progress and the assembled queue"
```

---

### Task 4: Server endpoints

**Files:**
- Modify: `label_server.py` (data block near line 28–48; `do_GET` near line 592; `do_POST` near line 683)
- Modify: `.gitignore` (add `data/naming_skips.json` if `data/labels.json` is ignored there by name; if `data/` is covered by a pattern, no change)

**Interfaces:**
- Consumes: `naming_queue.build_queue`, `load_skips`, `add_skip`, `MAX_CROPS`, `MAX_CONTEXT`.
- Produces:
  - `GET /api/naming_queue` → the `build_queue` dict, with each candidate enriched server-side:
    - every candidate with a `cid`: `"faces": [{"crop", "photo", "box", "gallery"}]` (top `MAX_CROPS` by `det_score`, one per photo) and `"context"` (first `MAX_CONTEXT` of those), same shapes as `cluster_payload`;
    - `fragment`: `"target_faces"`: 6 crops of the target cluster;
    - `missing_guest`: each `near` entry gets `"face": "/api/face?cid=<cid>"`;
    - every co-star gets `"face": "/api/face?cid=<cid>"`.
  - `POST /api/naming_skip` body `{"cid": int, "kind": "fragment"|"unknown", "against": str|null}` → `{"ok": true}`; any other `kind` → HTTP 400.

- [ ] **Step 1: Lower the centroid floor and load the photo_people frame**

The server's `cl = faces[faces.cluster_id.isin(set(stats.index[stats.photos >= 5]))]` stays as is (it feeds the drawer's "similar" list). The queue computes its own centroids through `build_queue`. Add `import naming_queue` and `SKIPS = D / "naming_skips.json"`.

- [ ] **Step 2: Add `naming_queue_payload()`**

Calls `build_queue(faces, photo_people()[0], load_labels(), guests, exclude, naming_queue.load_skips(SKIPS))`, then enriches as above. `faces` already carries `emb`, `gallery`, `photo_id`, `cluster_id`. Guests passed through need keys `id, name, party, events` (the server's `guests` list has them).

- [ ] **Step 3: Wire the two routes**

`GET /api/naming_queue` next to `/api/review_queue`. `POST /api/naming_skip` next to `/api/undo`, inside `with lock:`.

- [ ] **Step 4: Verify the module still parses and the pure tests pass**

Run: `python3 -m py_compile label_server.py && python3 -m pytest tests/test_naming_queue.py -q`
Expected: no output from `py_compile`; 19 passed. (The server cannot start here: it loads parquet files at import. Endpoint behaviour is verified on Neel's laptop in Task 6.)

- [ ] **Step 5: Commit**

```bash
git add label_server.py .gitignore
git commit -m "label_server: /api/naming_queue and /api/naming_skip"
```

---

### Task 5: The `#/name` view

**Files:**
- Create: `app/src/lib/naming.ts`, `app/src/views/NameFlowView.tsx`
- Modify: `app/src/api.ts`, `app/src/router.ts`, `app/src/App.tsx`, `app/src/components/Shell.tsx`, `app/src/lib/rank.ts`
- Test: `tests/app/naming.test.ts`

**Interfaces:**
- Consumes: `GET /api/naming_queue`, `POST /api/naming_skip`, existing `api.label`, `api.undo`, `guestLabel`, `rankGuests`.
- Produces:
  - `app/src/api.ts`: types `NamingCandidate` (discriminated union on `kind`, fields as in Tasks 3–4), `NamingQueue { progress; candidates }`; `api.namingQueue()`, `api.namingSkip(body)`.
  - `app/src/router.ts`: `View` gains `"name"`; `#/name` parses to it; `buildHash("name")` → `#/name`.
  - `app/src/lib/naming.ts`:
    - `type Filter = "all" | "fragment" | "missing_guest" | "unknown"`
    - `visible(cands: NamingCandidate[], filter: Filter, done: Set<string>): NamingCandidate[]`
    - `keyOf(c: NamingCandidate): string` — `"c:<cid>"` or `"g:<guest_id>"`
    - `actionFor(e: {key: string; metaKey: boolean; ctrlKey: boolean}, kind: NamingCandidate["kind"]): "confirm" | "skip" | "not_guest" | "undo" | null` — `Enter` → confirm; `⌘/Ctrl+ArrowRight` → skip; `⌘/Ctrl+.` → not_guest (null for `missing_guest`); `z` without modifiers → undo.
    - `sessionUnlocked(done: Map<string, number>): number` — sum of `photos_unlocked` for confirmed candidates.
  - `rankGuests` gains a trailing optional `boost?: number[]`; boosted guest ids sort ahead of everything else when the query is empty.

- [ ] **Step 1: Write the failing tests** in `tests/app/naming.test.ts` (same `node:test` style as `tests/app/selection.test.ts`)

```ts
import test from "node:test"
import assert from "node:assert/strict"
import { actionFor, keyOf, sessionUnlocked, visible } from "../../app/src/lib/naming.ts"

const frag = { kind: "fragment", cid: 20, photos_unlocked: 14 } as any
const miss = { kind: "missing_guest", guest_id: 12, photos_unlocked: 9 } as any
const unk = { kind: "unknown", cid: 31, photos_unlocked: 6 } as any

test("keys separate clusters from guests", () => {
  assert.deepEqual([frag, miss, unk].map(keyOf), ["c:20", "g:12", "c:31"])
})
test("visible filters by kind and drops finished candidates, keeping order", () => {
  assert.deepEqual(visible([frag, miss, unk], "all", new Set(["g:12"])), [frag, unk])
  assert.deepEqual(visible([frag, miss, unk], "unknown", new Set()), [unk])
})
test("keyboard map", () => {
  const k = (key: string, mod = false) => ({ key, metaKey: mod, ctrlKey: false })
  assert.equal(actionFor(k("Enter"), "fragment"), "confirm")
  assert.equal(actionFor(k("ArrowRight", true), "unknown"), "skip")
  assert.equal(actionFor(k("ArrowRight"), "unknown"), null)
  assert.equal(actionFor(k(".", true), "unknown"), "not_guest")
  assert.equal(actionFor(k(".", true), "missing_guest"), null)
  assert.equal(actionFor(k("z"), "fragment"), "undo")
  assert.equal(actionFor(k("z", true), "fragment"), null)
})
test("session total sums confirmed candidates", () => {
  assert.equal(sessionUnlocked(new Map([["c:20", 14], ["c:31", 6]])), 20)
})
```

- [ ] **Step 2: Run to verify failure**

Run: `node --test tests/app/naming.test.ts`
Expected: FAIL, cannot find module `naming.ts`

- [ ] **Step 3: Implement `app/src/lib/naming.ts`, the api types and calls, the route, and the `boost` parameter**

- [ ] **Step 4: Run to verify pass**

Run: `node --test tests/app/`
Expected: all pass, including the existing selection tests

- [ ] **Step 5: Build `NameFlowView.tsx` and wire it**

Add `{ view: "name", label: "Name", hash: "#/name" }` to `Shell`'s `NAV` after Admin; render the view in `App.tsx`; title "Name · Wedding Wrapped". The view shows one candidate at a time:

- Header: "{named_guests} of {guests_with_clusters} guests with photos named · {left} left · {n} photos unlocked this session", then filter pills All / Fragments / Missing guests / Unknown with counts.
- `fragment`: two columns of face crops, "This cluster" and "{name}", with similarity shown as a percent. Buttons: "This is {name}" (Enter) posts `{cid, status: "merged", merge_into: target}`; "Different person" posts a fragment skip with `against: person`.
- `unknown`: crops, the context photos with the face boxed, events, co-stars ("with Asha ×6"). The existing `NameCommand` combobox, passed `boost`. Enter assigns the highlighted guest via `guestLabel`. Buttons: "Not a guest" (`⌘.`), "Skip" (`⌘→`) posts an unknown skip.
- `missing_guest`: "Kiran Rao — Household of Asha Rao". The `near` clusters as selectable face cards with their crops loaded on select. "This is Kiran" labels the selected cluster with that guest. "None of these" marks the candidate done for the session only (no write).
- After any action: mark the candidate done, advance, show a toast with Undo. `z` and the toast call `api.undo()` and restore the candidate. A fragment or unknown skip is not undoable from the UI; say so in the toast ("Skipped. Clear `data/naming_skips.json` to bring skips back.").
- When the list is empty: "Nothing left in this queue. Rebuild and check the new people in Review."
- Layout works at 390px wide: single column, actions in a sticky bottom bar with 44px targets.

- [ ] **Step 6: Type-check**

Run: `cd app && pnpm install --frozen-lockfile && npx tsc -b tsconfig.app.json`
Expected: no errors. If the install is blocked by the network policy, say so in the task report and rely on the `node --test` run; do not vendor dependencies.

- [ ] **Step 7: Commit**

```bash
git add app/src tests/app/naming.test.ts
git commit -m "Admin: #/name guided naming flow"
```

---

### Task 6: Docs and the laptop checklist

**Files:**
- Modify: `docs/ADMIN.md` (new section after "`#/admin` — naming table + drawer"), `README.md` (admin loop step 1), `docs/ARCHITECTURE.md` (add `data/naming_skips.json` to the data file list)

- [ ] **Step 1: Write the `#/name` section in `docs/ADMIN.md`**

Covers: the three kinds and their order, the constants and where to change them (`naming_queue.py`), the keyboard table, what a skip does and how to reset skips, and this checklist for the first real run:

```
1. cd ~/Downloads/wedding-wrapped && git pull
2. cd app && ./bundle-artifact.sh && cd ..
3. .venv/bin/python label_server.py        # --min no longer limits #/name
4. open http://localhost:8792/#/name
5. Do the first 10 fragments. If any suggestion is wrong, stop and raise FRAGMENT_SIM.
6. Work the Missing guests filter, then Unknown.
7. .venv/bin/python build_guests.py --base-url <url> --check
8. Review the new people at #/review before deploying.
```

- [ ] **Step 2: Update `README.md` and `docs/ARCHITECTURE.md`**

- [ ] **Step 3: Commit**

```bash
git add docs/ADMIN.md docs/ARCHITECTURE.md README.md
git commit -m "Docs: naming flow"
```

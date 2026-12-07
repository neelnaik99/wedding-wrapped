# Event highlights implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every attending Household gets a Deck that shows photos the couple hand-picked per event; a Household with no named member gets a Deck made of the cover and those photos.

**Architecture:** A new pure module `event_highlights.py` owns the picks file (`data/event_highlights.json`), its validation, the picker's candidate tiles and the site payload. `photo_rule.py` gains one exemption: a photo id in the published set. `build_guests.py` writes the payload into every `household.json` and builds highlights-only Decks for guest-list Households with no labeled member; `make_emails.py` and `login_map.py` read Household records so those Households get a Send row and a Login entry. The React Deck renders a new `EventHighlights` section in three modes.

**Tech stack:** Python 3 (pandas, pytest), stdlib HTTP server (`label_server.py`), React + TypeScript + Vite (`app/`), `node --test` for app logic.

**Spec:** `docs/superpowers/specs/2026-11-27-naming-highlights-map-design.md`, Part 2.

## Global constraints

- This repo is the public copy. No real data exists here. Every test uses synthetic fixtures (made-up names, drawn images). Neel runs the real build on his laptop.
- Static site. No backend beyond the existing Login function.
- Nothing is published or sent without a person confirming. The hand-pick is the only gate for Event highlights; there is no automatic selection.
- Never re-cluster. Cluster ids are primary keys.
- `data/event_highlights.json` is git-tracked and holds photo ids only: `{"events": [{"key": "SANGEET", "note": "…", "photos": ["SANGEET/NP-730.jpg"]}]}`. No names.
- Event order: `build_wrapped.EVENT_ORDER`. Titles: `build_wrapped.EVENT_NICE`. An event with no photos is omitted from the site payload.
- Hard cap 20 photos per event. Guideline 6–12 (shown in the picker, not enforced).
- Warning rule in the picker (the courtesy rule's definition): a person with `prom >= 0.4` and face `size >= 48` whose `score < bar − 15` (`curation.GRADE_MEDIUM_BAND`), or who blinks. A warned photo stays selectable.
- Tokens use the `hh:<key>` scheme and are never re-minted.
- Deploy guards are unchanged: no email address, `guest_id` or per-person token in any public file.
- Event highlights are not part of "Download all". A guest can download one from the lightbox.
- Term: **Event highlights**. Avoid "Our picks", "moments", "memories" in UI copy and docs.
- App tests run as `node --test tests/app/*.test.ts` (Node 22 rejects a directory).
- Commit trailer on every commit:
  ```
  Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>
  Claude-Session: https://claude.ai/code/session_01Vz72Gqx6EvPsvP98nqSUSw
  ```

## Review focus

1. **A picked photo no longer exists** (deleted from `cache/`, or an id that is not in `photos.parquet`). Expected: the build stops before writing any page, with a message naming the photo and the event. Test in Task 1 (`test_validate_names_a_photo_that_is_not_in_the_library`).
2. **A corrupt or hand-broken picks file.** Expected: a missing file means "no Event highlights" and the build continues; a file that exists but cannot be parsed, or has the wrong shape, stops the build. Silence would publish Decks with the section missing. Tests in Task 1 (`test_missing_file_is_empty`, `test_corrupt_file_raises`).
3. **The same photo picked twice** (twice in one event, or in two events, or under an event it was not taken at). Expected: `normalise` keeps the first occurrence and drops the rest; a photo under the wrong event is an error naming it. Test in Task 1.
4. **A Household flips between a Deck with members and a highlights-only Deck** (its only labeled member is unlabeled, or a member gets named). Expected: the Link stays the same and the page changes mode. Test in Task 4 (`test_household_keeps_its_token_when_it_becomes_highlights_only`).
5. **An email address listed under two Households**, more likely now that every attending Household gets a Login entry. Expected: one error listing every such address with both Household keys, raised before any file is written. Test in Task 5 (`test_every_shared_address_is_reported_at_once`).

---

### Task 1: Picks file, validation and the photo rule exception

**Files:**
- Create: `event_highlights.py`, `tests/test_event_highlights.py`, `docs/adr/0003-event-highlights-exception.md`
- Modify: `photo_rule.py`, `tests/test_photo_rule.py`, `docs/VISIBILITY.md`

**Interfaces:**
- Produces (`event_highlights.py`):
  - `PATH = Path(__file__).parent / "data" / "event_highlights.json"`, `MAX_PER_EVENT = 20`
  - `load(path=PATH) -> dict` — `{"events": []}` when the file is missing; `ValueError` when it exists but is not `{"events": [ {key: str, photos: [str], note?: str} ]}`.
  - `photo_ids(doc) -> set[str]`
  - `normalise(doc, gallery_of: dict[str, str]) -> dict` — events sorted by `EVENT_ORDER`; duplicate photo ids dropped (first wins, across the whole file); `note` stripped, omitted when blank; photos truncated to `MAX_PER_EVENT`; events with no photos dropped. Raises `ValueError("<pid> is not in the photo library (event <key>)")` for an unknown id, `ValueError("<pid> was taken at <gallery>, not <key>")` for a mismatch, `ValueError("unknown event <key>")` for a key outside `EVENT_ORDER`.
  - `save(doc, gallery_of, path=PATH) -> dict` — `normalise`, then atomic write (tmp + replace); returns what was written.
  - `site_payload(doc, emit: Callable[[str, int, str], str]) -> list[dict]` — `[{key, title, note, photos: [{s, l}]}]`; `emit(pid, 500, "s")` and `emit(pid, 1400, "l")` return the image url; `title` from `EVENT_NICE`; `note` is `""` when absent.
  - `EVENT_ORDER` and `EVENT_NICE` are imported from `build_wrapped` lazily inside functions or duplicated by reference via `import build_wrapped` at call time (the module must import without parquet files present).
- Produces (`photo_rule.py`):
  - `allowed(photo_cids, household, couple, pid=None, highlights=frozenset()) -> bool` — also True when `pid in highlights`.
  - `violations(site, by_photo, households, couple, highlights=frozenset())` — passes each `pid` and `highlights` to `allowed`.
  - `check(site, data="data")` — loads `event_highlights.load(Path(data) / "event_highlights.json")`; a `ValueError` from it is returned as a problem string; passes `photo_ids(...)` to `violations`.
  - `strip_wrapped` is unchanged: a member's own sections never use the exemption.

- [ ] **Step 1: Write the failing tests** in `tests/test_event_highlights.py` (fixtures: `GAL = {"SANGEET/a.jpg": "SANGEET", "SANGEET/b.jpg": "SANGEET", "HALDI/c.jpg": "HALDI"}`):

```python
def test_missing_file_is_empty(tmp_path):
    assert eh.load(tmp_path / "nope.json") == {"events": []}

def test_corrupt_file_raises(tmp_path):
    p = tmp_path / "e.json"; p.write_text("{not json")
    with pytest.raises(ValueError): eh.load(p)
    p.write_text('{"events": [{"key": "SANGEET"}]}')
    with pytest.raises(ValueError): eh.load(p)

def test_normalise_orders_events_and_drops_duplicates():
    doc = {"events": [{"key": "SANGEET", "photos": ["SANGEET/a.jpg", "SANGEET/a.jpg", "SANGEET/b.jpg"], "note": "  loud  "},
                      {"key": "HALDI", "photos": ["HALDI/c.jpg"], "note": " "},
                      {"key": "WEDDING", "photos": []}]}
    assert eh.normalise(doc, GAL) == {"events": [
        {"key": "HALDI", "photos": ["HALDI/c.jpg"]},
        {"key": "SANGEET", "note": "loud", "photos": ["SANGEET/a.jpg", "SANGEET/b.jpg"]}]}

def test_validate_names_a_photo_that_is_not_in_the_library():
    with pytest.raises(ValueError, match=r"SANGEET/zzz\.jpg is not in the photo library \(event SANGEET\)"):
        eh.normalise({"events": [{"key": "SANGEET", "photos": ["SANGEET/zzz.jpg"]}]}, GAL)

def test_photo_under_the_wrong_event_is_an_error():
    with pytest.raises(ValueError, match="HALDI/c.jpg was taken at HALDI, not SANGEET"):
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

def test_site_payload_has_titles_and_both_sizes():
    doc = {"events": [{"key": "SANGEET", "note": "loud", "photos": ["SANGEET/a.jpg"]}]}
    emit = lambda pid, side, sub: f"../img/{sub}/{pid}"
    assert eh.site_payload(doc, emit) == [{"key": "SANGEET", "title": "Sangeet", "note": "loud",
        "photos": [{"s": "../img/s/SANGEET/a.jpg", "l": "../img/l/SANGEET/a.jpg"}]}]
```

  And in `tests/test_photo_rule.py`:

```python
def test_a_published_event_highlight_is_allowed_for_any_household():
    assert not photo_rule.allowed({9}, {1}, {15, 50}, pid="SANGEET/a.jpg")
    assert photo_rule.allowed({9}, {1}, {15, 50}, pid="SANGEET/a.jpg", highlights={"SANGEET/a.jpg"})
    assert photo_rule.allowed(set(), {1}, {15, 50}, pid="SANGEET/a.jpg", highlights={"SANGEET/a.jpg"})

def test_violations_exempts_only_the_highlights_set(tmp_path):
    # household token "t" with member 1; household.json references a stranger-only photo twice
    # (one id in the highlights set, one not): only the other one is reported
    ...  # build with the file's existing site helper; assert violations(..., highlights={"SANGEET/a.jpg"}) == ["t: SANGEET/b.jpg"]

def test_strip_wrapped_ignores_the_exemption():
    # a gallery shot that is a highlight but has no member is still stripped from a member's wrapped
    ...

def test_check_reads_highlights_from_disk_and_reports_a_corrupt_file(tmp_path):
    ...  # with the file's existing check fixture: a highlight ref passes; a corrupt event_highlights.json returns one problem string
```

  Write the three `...` bodies with the fixtures already in `tests/test_photo_rule.py` (the site builder used by `test_violations_finds_a_planted_stray` and the guard fixture used by the deploy-check tests).

- [ ] **Step 2: Run** `python3 -m pytest tests/test_event_highlights.py tests/test_photo_rule.py -q`. Expected: FAIL (no module `event_highlights`; `allowed()` got an unexpected keyword).
- [ ] **Step 3: Implement** `event_highlights.py` and the `photo_rule.py` changes per the Interfaces block.
- [ ] **Step 4: Run** the same command. Expected: all pass.
- [ ] **Step 5: Write** `docs/adr/0003-event-highlights-exception.md` (context: ADR 0002's rule; decision: a photo in the published Event highlights set may be shown to every Household, the couple's hand-pick is the review gate, decided by Neel on 2026-11-27; consequences: `photo_rule.check` reads the set from disk on every deploy, any other photo still fails; a guest can ask for a photo to be removed and a rebuild removes it everywhere). Add a row to `docs/VISIBILITY.md`.
- [ ] **Step 6: Commit** — `Event highlights: picks file and the photo rule exception`.

### Task 2: Picker data and endpoints

**Files:**
- Modify: `event_highlights.py`, `tests/test_event_highlights.py`, `label_server.py`
- Delete: `picks_ui.html`; remove `/picks`, `GET /api/ourpicks`, `POST /api/ourpicks` from `label_server.py`

**Interfaces:**
- Produces (`event_highlights.py`):
  - `candidates(pp, photos, names: dict[int, str], not_guest: set[int], bars: dict[int, float], couple: set[int], event: str) -> list[dict]` — one dict per photo of `event`: `{photo_id, t, n_faces, couple: bool, q: float, people: [{cid, name, warn: "below their bar" | "blink" | None}], warn: bool}`. `pp` columns used: `photo_id, cluster_id, prom, size, score, look, blink, n_faces`; `photos` columns: `photo_id, gallery, taken_at`. `people` lists prominent people only (`prom >= 0.4` and `size >= 48`), named ones first; `name` is the label name, `"not a guest"` for `not_guest` cids, `"unnamed"` otherwise. `q` is the mean `look` of prominent faces (0 when none). `couple` is True when both couple cids are in frame. Sorted by `q` descending.
  - `import_picks(picks: list[str], gallery_of) -> dict` — a doc with each known photo under its own event; unknown ids dropped.
- Produces (`label_server.py`):
  - `GET /api/event_highlights` → `{doc, events: [{key, title, n_photos}], import_available: bool, max: 20}`; `import_available` is True when `data/our_picks.json` exists and `doc` has no events.
  - `GET /api/event_highlights/candidates?event=KEY` → `{event, candidates: [... + url: "/cache/<quoted id>"]}`; 400 for an unknown event.
  - `POST /api/event_highlights` body `{doc}` → `{ok: true, doc}` after `save`; a `ValueError` → 400 `{ok: false, msg}`.
  - `POST /api/event_highlights/import` → `{ok, doc}` with `import_picks(our_picks.json)` (not saved; the client saves).

- [ ] **Step 1: Write the failing tests** (synthetic `pp`/`photos` frames built with a small helper in the test file):

```python
def test_candidates_are_one_events_photos_best_first(): ...
    # two SANGEET photos (q 0.8, 0.3) and one HALDI photo → ["SANGEET/a.jpg", "SANGEET/b.jpg"]
def test_people_in_frame_are_prominent_faces_only(): ...
    # a face with prom 0.2 or size 40 is not listed
def test_warning_when_a_prominent_person_is_below_their_bar_or_blinks(): ...
    # score 40 vs bar 60 → warn "below their bar"; score 50 vs bar 60 → None (within 15); blink=1 → "blink"; tile warn True
def test_vendors_and_unnamed_people_are_labelled_not_named(): ...
    # not_guest cid → name "not a guest"; unlabeled → "unnamed"
def test_couple_flag_needs_both(): ...
def test_import_picks_sorts_each_photo_under_its_own_event(): ...
```

- [ ] **Step 2: Run** `python3 -m pytest tests/test_event_highlights.py -q`. Expected: the six new tests FAIL.
- [ ] **Step 3: Implement** `candidates` and `import_picks`; add the four endpoints next to the naming endpoints (reuse the server's `photo_people()`, `photos`, `load_labels()`, `curation._bars()`); delete the `/picks` page and `/api/ourpicks`. `build_wrapped.load_ctx` keeps reading `our_picks.json` for per-person `picks` (unchanged behaviour for existing Decks).
- [ ] **Step 4: Run** `python3 -m pytest tests/test_event_highlights.py -q && python3 -m py_compile label_server.py`. Expected: pass, no output from compile.
- [ ] **Step 5: Commit** — `Event highlights: picker data and endpoints`.

### Task 3: Picker view `#/event-highlights`

**Files:**
- Create: `app/src/lib/highlights.ts`, `app/src/views/EventHighlightsView.tsx`, `tests/app/highlights.test.ts`
- Modify: `app/src/api.ts`, `app/src/router.ts`, `app/src/App.tsx`, `app/src/components/Shell.tsx`

**Interfaces:**
- Consumes: Task 2's endpoints.
- Produces (`app/src/lib/highlights.ts`, pure):
  - `type HDoc = { events: { key: string; note?: string; photos: string[] }[] }`
  - `photosOf(doc, key): string[]`
  - `toggle(doc, key, pid, max = 20): HDoc` — adds at the end or removes; no-op when adding past `max`; creates the event entry when missing; removes an event left with no photos and no note.
  - `move(doc, key, pid, delta: -1 | 1): HDoc`
  - `setNote(doc, key, note): HDoc`
  - `filterTiles(tiles, { couple, crowd }): tiles` — `couple` keeps `t.couple`; `crowd` keeps `t.n_faces >= 5`.
  - `dirty(a, b): boolean` — structural inequality.
- `api.ts`: types `HighlightTile`, `EventHighlightsState`; `api.eventHighlights()`, `api.eventHighlightCandidates(key)`, `api.saveEventHighlights(doc)` (uses `postSoft`; 400 handled the same way as 409 — extend `postSoft` to treat 400 as an answer), `api.importEventHighlights()`.
- View: one tab per event with a selected count ("7 selected · aim for 6–12"); tile grid with a selected ring and order number; a "who is in frame" line per tile; a warning badge with the reason in its `title` and visible text ("Asha: below their bar"); filters "Couple in frame" and "5+ faces"; a strip of the selected photos with ← → buttons to reorder; a note field per event; Save button enabled when dirty; after a save, a banner "Saved. Rebuild and redeploy to publish."; an "Import Our picks" button when `import_available`; `beforeunload` guard when dirty. Nav label "Event highlights".

- [ ] **Step 1: Write the failing tests** in `tests/app/highlights.test.ts`: `toggle` adds then removes; `toggle` refuses a 21st photo; `toggle` on a new event creates it and removing the last photo drops it; `move` swaps neighbours and is a no-op at the ends; `setNote` keeps an event that has a note and no photos; `filterTiles` for each flag; `dirty` false for equal docs.
- [ ] **Step 2: Run** `node --test tests/app/*.test.ts`. Expected: the new file FAILS (module not found).
- [ ] **Step 3: Implement** `highlights.ts`, then the view, API client, route and nav entry.
- [ ] **Step 4: Run** `node --test tests/app/*.test.ts && (cd app && npx tsc -b tsconfig.app.json)`. Expected: all pass, no type errors.
- [ ] **Step 5: Browser check on synthetic data**: build the bundle (`./app/bundle-artifact.sh`), start `label_server.py` on synthetic parquet data, open `#/event-highlights`, select three photos, reorder, add a note, save, reload, confirm the file and the view agree; check 390px width has no horizontal scroll and the console has no errors.
- [ ] **Step 6: Commit** — `Admin: #/event-highlights picker`.

### Task 4: Build — payload on every Deck, highlights-only Decks, Household records

**Files:**
- Modify: `household.py`, `household_deck.py`, `build_guests.py`, `tests/test_households.py`, `tests/test_household_deck.py`

**Interfaces:**
- Consumes: `event_highlights.load/normalise/site_payload/photo_ids`; `photo_rule.violations(..., highlights=)`.
- Produces:
  - `household.ATTEND_COLUMNS = ["grah shanti", "haldi", "mehendi & sangeet", "wedding", "reception"]`
  - `household.attending_households(rows) -> dict[str, dict]` — `{hh_key: {"firsts": [first names of attending members, CSV order], "ids": [row indexes of every member]}}` for Households where at least one member's cell in an `ATTEND_COLUMNS` column starts with "attending" (case-insensitive). Key from `hh_key(party, "First Last")`.
  - `household_deck.highlights_only_json(title, highlights, couple, dates, gallery_link) -> dict` — `{title, couple: COUPLE_IDS, members: [], summary: {}, face_src: {}, mode: "highlights", highlights, cover: {hero, couple, dates, gallery_link}}`; `cover.hero` is the first photo's `l` of the first event, re-rooted like every other Household url.
  - `household_deck.build_household_json(..., highlights=None)` — sets `out["highlights"]` (re-rooted) when given and non-empty.
  - `build_guests.build_highlights_only_decks(site, guest_rows, manifest, tokens, base_url, envelopes, highlights, cover, bundle_html=BUNDLE) -> list[dict]` — one Deck per `attending_households` entry none of whose `ids` is a `guest_id` in `manifest` and whose key is not a key of `household.households(manifest)`; returns `[{key, token, url, title, hero, members: [], ids: [], mode: "highlights"}]`. Returns `[]` when `highlights` is empty.
  - `build_household_decks` passes `highlights` through and adds `mode: hh.get("mode", "full")` to each returned deck.
  - `data/households.json` records gain `mode` (`"full" | "light" | "highlights"`).
  - `main()`: loads and normalises the picks file once before the per-guest loop (a `ValueError` exits with the message); emits each highlight photo once with the existing `emit_img` sizes (500 → `img/s`, 1400 → `img/l`; move `emit_img` out of the `if groups:` block so it exists without groups); `cover` values (`couple`, `dates`, `gallery_link`) come from the first manifest member's `wrapped.json`; highlights-only decks join `decks` before `everyone_page`, the stale-page sweep, `households.json`, the guard (`ids: []`) and `--check`; `photo_rule.violations` gets `highlights=photo_ids(doc)`; the build prints `"<n> highlights-only Deck(s)"`. With `--guests` missing, no highlights-only Decks are built and the build says so.

- [ ] **Step 1: Write the failing tests**:

```python
# tests/test_households.py
def test_attending_households_needs_one_member_attending_one_event(): ...
    # rows: Rao party (Asha attending haldi, Kiran not attending) → in; Shah party (all blank / "declined") → out; no-party guest attending → key "solo:First Last"
def test_attending_households_lists_every_members_row_index(): ...

# tests/test_household_deck.py
def test_household_json_carries_rerooted_highlights(): ...
    # highlights=[{key, title, note, photos:[{s:"../img/s/X", l:"../img/l/X"}]}] → out["highlights"][0]["photos"][0]["l"] == "../../img/l/X"
def test_household_json_has_no_highlights_key_when_none_are_published(): ...
def test_highlights_only_json_shape(): ...
    # mode "highlights", members [], cover.hero == first photo's re-rooted l
def test_highlights_only_decks_are_built_for_attending_households_with_no_named_member(tmp_path): ...
    # manifest has the Rao household (guest_id 0); guest rows add the Shah household (attending, unlabeled) and the Iyer household (not attending)
    # → exactly one deck, key "Shah", mode "highlights", h/<token>/household.json and index.html exist, token minted as "hh:Shah"
def test_household_keeps_its_token_when_it_becomes_highlights_only(tmp_path): ...
    # tokens already holds "hh:Shah": "abc…"; the returned deck uses it and tokens is unchanged
def test_no_highlights_only_decks_without_published_highlights(tmp_path): ...
def test_a_household_with_a_named_member_never_gets_a_second_deck(tmp_path): ...
    # a no-party guest whose label name differs from the CSV name but whose guest_id matches a row → not built
def test_highlights_only_household_json_passes_the_photo_rule_only_through_the_exemption(tmp_path): ...
    # photo_rule.violations(site, by_photo, {token: set()}, couple) reports the highlight photo;
    # with highlights={pid} it reports nothing
```

- [ ] **Step 2: Run** `python3 -m pytest tests/test_households.py tests/test_household_deck.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3: Implement** per the Interfaces block.
- [ ] **Step 4: Run** `python3 -m pytest -q`. Expected: everything passes except the ten pre-existing `tests/test_deploy_guards.py` failures (they fail on the unmodified branch in this container).
- [ ] **Step 5: Commit** — `Build: Event highlights on every Deck and highlights-only Decks`.

### Task 5: Send and Login for every Household with a Deck

**Files:**
- Modify: `make_emails.py`, `login_map.py`, `tests/test_make_emails.py`, `tests/test_login_map.py`

**Interfaces:**
- Consumes: `data/households.json` records `{key, token, url, title, members, mode}`.
- Produces:
  - `login_map.login_target(base, hub) -> str` — absolute Deck URL, `""` when `hub` is empty. The `deck_members` parameter is removed.
  - `login_map.build_login_map(rows, extra=None)` — collects every address that maps to two different URLs and raises one `ValueError` listing all of them as `"<email>: <household A> / <household B>"`.
  - `make_emails.household_rows(manifest, rows, base, subject, decks=None) -> (emails, no_email)`:
    - The glimpse send rule ends: `hub` is the Household's `hub_url` from any member (no `link` filter). A glimpse member still gets the inline best photo. The recap paragraph with the Link is used whenever `hub` is set.
    - For each record in `decks` with `mode == "highlights"`: one row with `household=key`, `to` from the guest list, `greeting` = envelope name or the attending first names joined with " & ", `hub_url`/`login_url` = the record's url, `n_members=0`, `members=""`, `highlights_only=True`, and this body (copy for Neel to approve at the email review gate):
      > Dear {greeting}, / Thank you for celebrating with us in April — it meant the world. We went through every photo from the weekend. We couldn't find photos of you, so here are our favourites from each event: / Open your Wrapped → / All photos & hi-res downloads: the full gallery. / With love, Preethi & Neel
    - Every row carries `highlights_only` (False for the others).
  - `main()` reads `data/households.json` when present and passes it as `decks`; prints how many rows are highlights-only.

- [ ] **Step 1: Write the failing tests**:

```python
# tests/test_login_map.py — replace the deck_members tests
def test_a_household_link_is_made_absolute(): ...           # login_target("https://x", "/h/abc/") == "https://x/h/abc/"
def test_no_link_gets_nothing(): ...                         # login_target("https://x", "") == ""
def test_every_shared_address_is_reported_at_once():
    rows = [dict(to="a@x.com; b@x.com", login_url="u1", greeting="A", household="Rao"),
            dict(to="a@x.com", login_url="u2", greeting="B", household="Shah"),
            dict(to="b@x.com", login_url="u3", greeting="C", household="Iyer")]
    with pytest.raises(ValueError) as e: build_login_map(rows)
    assert "a@x.com: Rao / Shah" in str(e.value) and "b@x.com: Rao / Iyer" in str(e.value)

# tests/test_make_emails.py
def test_a_glimpse_only_household_now_gets_its_link(): ...
    # one member, link False, hub_url set → row.login_url == hub_url, html has "Open your Wrapped", and the inline photo
def test_a_highlights_only_household_gets_a_row_from_the_guest_list(): ...
    # decks=[{key:"Shah", url:"/h/tok/", mode:"highlights", title:"The Shahs", members:[]}], guest rows with a Shah email
    # → row.to has the email, row.login_url == base + "/h/tok/", row.highlights_only, "couldn't find photos of you" in html
def test_a_highlights_only_household_without_an_email_lands_in_the_phone_worklist(): ...
def test_highlights_only_rows_carry_no_guest_photo_and_no_per_person_url(): ...
def test_full_households_are_not_marked_highlights_only(): ...
```

  Update the existing tests that call `login_target` with three arguments.

- [ ] **Step 2: Run** `python3 -m pytest tests/test_make_emails.py tests/test_login_map.py -q`. Expected: new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same command, then `python3 -m pytest tests/functions -q` if that directory has Python tests (else `node --test tests/functions/*.test.*`). Expected: pass; the neutral Login response is untouched.
- [ ] **Step 5: Commit** — `Send and Login: every Household with a Deck gets its Link`.

### Task 6: Deck — the Event highlights section and the highlights-only mode

**Files:**
- Create: `app/src/deck/EventHighlights.tsx`, `app/src/lib/household.ts`, `tests/app/household.test.ts`
- Modify: `app/src/types.ts`, `app/src/deck/Deck.tsx`, `app/src/deck/Cover.tsx` (only if it cannot render from a cover-only object), `GLOSSARY.md`, `DESIGN.md`

**Interfaces:**
- Consumes: `household.json` from Task 4 (`highlights`, `mode: "highlights"`, `cover`).
- Produces:
  - `types.ts`: `EventHighlight = { key: string; title: string; note: string; photos: { s: string; l: string }[] }`; `Household.mode?: "light" | "highlights"`; `Household.highlights?: EventHighlight[]`; `Household.cover?: { hero: string; couple: string; dates: string; gallery_link: string }`.
  - `lib/household.ts`: `isHousehold(doc: unknown): doc is Household` — true for a doc with a string `title`, an array `members`, and either at least one member or (`mode === "highlights"` and a non-empty `highlights` and a `cover`). `Deck.fetchHousehold` uses it in place of its inline shape check. `highlightUrls(h: EventHighlight[]): string[]` — every `l`, in order, for the lightbox.
  - `EventHighlights.tsx`: props `{ events: EventHighlight[]; onOpen: (urls: string[], index: number) => void }` (adapt to the existing `OpenFn` shape in `Selection.tsx`). One `color-block-event` block per event (DESIGN.md): mono eyebrow with the event title, the note as the serif line when present, then a grid of the `s` images (`loading="lazy"`, `alt="{title} photo {n}"`), each a button that opens the shared lightbox on the `l` url. Section heading "Event highlights", sub-line "Picked by Preethi & Neel". Tiles are not selectable for "Download all".
  - `Deck.tsx`:
    - full Deck: `<EventHighlights>` after "You & the couple", before the wall, when `household.highlights` is non-empty;
    - `mode: "light"`: `<EventHighlights>` replaces the "Picked by …" `FeaturedGrid` when highlights exist (the old grid stays as the fallback when none are published);
    - `mode: "highlights"`: Cover (hero, Household title, dates) → `<EventHighlights>` → the gallery link. No member picker, no map, no All photos, no download bar; `#/map` and `#/all` fall back to the deck. Document title "`{title}`’s Wedding Wrapped · `{cover.couple}`".
  - Telemetry: `track("event_highlight_open", { event: key })` on tile open.
  - `GLOSSARY.md`: "**Event highlights** — Photos the couple hand-picked per event, shown on every Deck. _Avoid_: Our picks, moments, memories." `DESIGN.md`: one paragraph for the section and the highlights-only Deck.

- [ ] **Step 1: Write the failing tests** in `tests/app/household.test.ts`: `isHousehold` accepts a normal Household; accepts a highlights-only doc with no members; rejects a highlights-only doc with empty `highlights`; rejects a doc with no members and no mode; rejects `null` and an array; `highlightUrls` flattens in event order.
- [ ] **Step 2: Run** `node --test tests/app/*.test.ts`. Expected: new file FAILS.
- [ ] **Step 3: Implement** `lib/household.ts`, the types, `EventHighlights.tsx`, the three `Deck.tsx` branches, docs.
- [ ] **Step 4: Run** `node --test tests/app/*.test.ts && (cd app && npx tsc -b tsconfig.app.json)`. Expected: pass.
- [ ] **Step 5: Commit** — `Deck: Event highlights section and highlights-only Decks`.

### Task 7: Demo, docs, and an end-to-end check on synthetic data

**Files:**
- Modify: `demo/h/demo/household.json` (add `highlights` reusing the demo's drawn images), `app/bundle.html` via `./app/bundle-artifact.sh` if tracked, `docs/ADMIN.md`, `docs/SEND.md`, `docs/DEPLOY.md`, `docs/ARCHITECTURE.md`, `docs/PIPELINE.md`, `README.md`, `docs/OPEN-ISSUES.md` (if it lists the glimpse send rule or "Our picks")
- Create: `demo/h/highlights/household.json` + `index.html` (a highlights-only demo Deck)

- [ ] **Step 1:** Update the demo JSON by hand; add the highlights-only demo; rebuild the bundle and copy it where the demo expects it.
- [ ] **Step 2: Browser check** with Playwright against a static server on `demo/`: the full demo Deck shows the section after "You & the couple" and a tile opens the lightbox; the highlights-only demo shows Cover → Event highlights → gallery link with no picker, map or download bar; 390px width has no horizontal scroll; no console errors. Save screenshots to the scratchpad.
- [ ] **Step 3: Docs.** `docs/ADMIN.md`: a "`#/event-highlights` — picker" section (what a warning means, the 20 cap, "rebuild + redeploy to publish", the one-time import). `docs/SEND.md`: every Household with a Deck gets a row; the highlights-only template; the glimpse rule's end. `docs/DEPLOY.md` and `docs/PIPELINE.md`: the picks file as a build input and the first-run checklist (pick highlights → `build_guests.py --check --guests …` → open a full, a light and a highlights-only Deck → `make_emails.py` → review the highlights-only rows). `docs/ARCHITECTURE.md` + `README.md`: file table rows.
- [ ] **Step 4: Run** `python3 -m pytest -q`, `node --test tests/app/*.test.ts`, `(cd app && npx tsc -b tsconfig.app.json)`. Expected: all pass except the ten pre-existing `test_deploy_guards.py` failures.
- [ ] **Step 5: Commit** — `Docs and demo: Event highlights`.

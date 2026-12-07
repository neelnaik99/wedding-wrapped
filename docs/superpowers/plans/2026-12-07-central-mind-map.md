# Central mind map implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every guest with two or more ties gets a personal map, and the map renders inline as the second beat of the Deck.

**Architecture:** A pure Python module (`personal_map.py`) decides who is on a guest's map, which photos feed it and which of those the viewer may see. `build_guests.py` gathers inputs and emits the map as the first entry of `wrapped.groups` (`id: "personal"`), through the same `group_explorer.member_map_payload` the admin-made group maps use. In the app, `GroupMap` splits into a body that renders both inline (in `YourPeople`, with a two-row photo preview) and full screen (`#/map`), and pure helpers in `app/src/lib/people.ts` pick the map and read the combination from the hash.

**Tech stack:** Python 3 + pandas (build), pytest; React + TypeScript (app), `node --test`.

**Spec:** `docs/superpowers/specs/2026-11-27-naming-highlights-map-design.md`, Part 3.

## Global constraints

- No real data in this repo. Tests use synthetic fixtures. `build_guests.main()` cannot run here.
- Never re-cluster. Cluster ids are keys.
- Every map photo includes the viewer. No pairings that exclude the viewer.
- No links to other guests' Decks (household build strips `url`/`slug`; keep that).
- The map's interaction model does not change: tap faces to build a combination.
- Photo rule unchanged for maps (`photo_rule.strip_wrapped` already filters map photos).
- Personal map: viewer + up to 12 named people, each with ≥ 2 shared photos, ranked by shared-photo count. Couple are ordinary nodes. Household members are included with ≥ 1 shared photo.
- Tie: a named person, not one of the couple, sharing ≥ 2 photos with the viewer. Gate: 2+ ties → map; 1 → "most photographed with" card + chips; 0 → chips or nothing.
- Quality rules unchanged: viewer grades ≥ medium (score ≥ bar − 15); photos where another member grades bad (score < bar − 15) capped at 20% (minimum 2); top 8 photos per pair by look.
- Emitted entry: `id: "personal"`, `name: "Your people"`, first in `wrapped.groups`.
- Deck order: member picker → Cover → Your people → The Number → Your highlights → You & the couple → Event highlights → everything else.
- Inline preview requests at most 8 photo thumbnails before interaction. "See all N →" opens `#/map` with the same combination.
- `#/map` and `#people` keep working.
- No new telemetry action names (DB CHECK constraint).
- Terms from `GLOSSARY.md`; visuals from `DESIGN.md`.

## Review focus

1. A guest whose only strong ties are the couple (many photos with both, one photo each with two friends): expect no map and no three-node graph, with the fallback section.
2. A Household member who shares one photo with the viewer: expect them on the map as a node when the map exists, and not counted toward the gate.
3. More than 12 candidates with equal shared counts: expect a stable, deterministic choice (count desc, then cid asc), household members never dropped.
4. `#/map?g=<unknown>&with=<cids not on the map>` or garbage values: expect the default map and an empty combination, no crash.
5. A two-member Household where only the smaller member has a personal map, and a Selection that excludes them: expect no map section for that Selection, and no photos of the unselected member.

---

### Task 1: who is on the map, and the tie gate

**Files:**
- Create: `personal_map.py`
- Modify: `build_wrapped.py` (`n_ties`, `graph_tier_of`)
- Test: `tests/test_personal_map.py`

**Interfaces:**
- Produces:
  - `personal_map.MAX_PEOPLE = 12`, `MIN_SHARED = 2`, `MIN_TIES = 2`
  - `n_ties(shared: dict[int, int], couple: set[int]) -> int`
  - `select_people(shared: dict[int, int], couple: set[int], household: set[int] = frozenset()) -> list[int]` — `[]` when `n_ties < MIN_TIES`; otherwise household members with ≥ 1 shared photo first (count desc, cid asc), then others with ≥ `MIN_SHARED` (count desc, cid asc), `MAX_PEOPLE` in total.
  - `build_wrapped.graph_tier_of(n) -> "finder" (n ≥ 2) | "pair" (n == 1) | "none"`

- [ ] Step 1: write failing tests in `tests/test_personal_map.py`:
  - `test_n_ties_ignores_couple_and_single_photo`: `n_ties({15: 40, 50: 38, 7: 1, 8: 2}, {15, 50}) == 1`
  - `test_no_map_when_only_the_couple_are_strong`: `select_people({15: 40, 50: 38, 7: 1, 8: 1}, {15, 50}) == []`
  - `test_couple_are_nodes_once_the_gate_passes`: `select_people({15: 40, 50: 1, 7: 3, 8: 2}, {15, 50}) == [15, 7, 8]` (couple member with 1 photo left out)
  - `test_household_member_with_one_photo_is_a_node_not_a_tie`: `select_people({7: 3, 8: 2, 9: 1}, set(), {9}) == [9, 7, 8]`; `select_people({7: 3, 9: 1}, set(), {9}) == []`
  - `test_cap_is_twelve_and_ties_break_by_cid`: 20 people all with 2 shared → the 12 lowest cids; with household `{119}` (1 shared) → 119 plus the 11 lowest.
  - `test_graph_tier_of`: 0 → "none", 1 → "pair", 2 → "finder", 5 → "finder" (import `build_wrapped` lazily; skip if pandas import fails is not needed — pandas is installed).
- [ ] Step 2: run `python3 -m pytest tests/test_personal_map.py -q` → fails (module missing).
- [ ] Step 3: implement `personal_map.py` and change `build_wrapped`: `n_ties = sum(1 for c in costars if c.get("labeled") and not c.get("couple") and c.get("n", 0) >= 2)`; `graph_tier_of` as above.
- [ ] Step 4: run the tests → pass. Run `python3 -m pytest -q`.
- [ ] Step 5: commit "Personal map: who is on it, and the tie gate".

### Task 2: the photos behind a map

**Files:**
- Modify: `personal_map.py`
- Test: `tests/test_personal_map.py`

**Interfaces:**
- Produces:
  - `pool(viewer: int, people: list[int], members_of: dict[str, set[int]], look_of: dict[str, float], per_pair: int = 8) -> list[str]` — photo ids containing the viewer and at least one of `people`; for every pair `(u, v)` drawn from `[viewer] + people`, the top `per_pair` photos containing the viewer, `u` and `v`, by look desc then photo id asc; union, sorted by photo id.
  - `visible(viewer: int, photos: list[tuple[str, list[int]]], margin: Callable[[str, int], float | None], bad_share: float = 0.2) -> list[tuple[str, bool]]` — `(photo id, courtesy)` for the photos the viewer may see. `margin(pid, cid)` is score − bar, or `None` when there is no score. Rules, ported from the group loop in `build_guests.py`: drop a photo when the viewer's margin is `None` or < −15; `worst` = min(0, margins of the other members that are not `None`); order by (`worst < −15`, −viewer margin); photos with `worst < −15` are kept up to `max(2, int(bad_share * n_graded))` and flagged `courtesy=True`.
  - `solos(viewer: int, people: list[int], members_of, clean_look: Callable[[str], float | None], n: int = 12) -> list[str]` — photos containing the viewer and none of `people`, where `clean_look(pid)` (look when no blink and no edge, else `None`) is not `None`; top `n` by look desc.

- [ ] Step 1: failing tests:
  - `test_pool_only_holds_viewer_photos`: a photo of two map people without the viewer never appears.
  - `test_pool_keeps_top_eight_per_pair`: 12 photos of viewer+A with distinct looks → the 8 best.
  - `test_pool_keeps_trios`: a low-look photo of viewer+A+B survives through the (A, B) pair even when viewer+A has 8 better photos.
  - `test_visible_drops_photos_where_viewer_is_below_medium`: margin −16 → dropped; −15 → kept.
  - `test_visible_caps_bad_others_at_a_fifth`: 20 graded photos, 10 with another member at −20 → 4 of those kept, all flagged courtesy, and they are the 4 with the best viewer margin.
  - `test_visible_keeps_at_least_two_bad`: 3 graded photos, all bad-for-others → 2 kept.
  - `test_visible_ignores_members_without_scores`.
  - `test_solos_skip_blinks_and_photos_with_map_people`.
- [ ] Step 2: run → fail.
- [ ] Step 3: implement.
- [ ] Step 4: run → pass.
- [ ] Step 5: commit "Personal map: photo pool and visibility rules".

### Task 3: build wiring

**Files:**
- Modify: `build_guests.py` (the group-payload block of `main()`), `personal_map.py`
- Test: `tests/test_personal_map.py`

**Interfaces:**
- Consumes: Task 1 and 2 functions; `group_explorer.member_map_payload(name, viewer_cid, members, photos_meta, edges)`.
- Produces:
  - `personal_map.entry(viewer: int, people: list[int], info: dict[int, dict], shared: dict[int, int], pair_count: Callable[[int, int], int], metas: list[dict], viewer_info: dict) -> dict` — the `wrapped.groups` entry: `{"id": "personal", "name": "Your people", "members": [{cid, name, first, face, together, url}], "map": member_map_payload(...)}`. `info[cid]` = `{name, first, face, url}`; people without a face are left out; edges are every pair among `[viewer] + people` with count ≥ 2; `members` sorted by together desc, name asc.
  - `personal_map.ID = "personal"`, `NAME = "Your people"`.
  - In `main()`: the block runs whenever the manifest is non-empty (not only when `groups.json` exists); the group loop's grading uses `personal_map.visible` and `personal_map.solos` (one rule, one function); each manifest guest's `wrapped.json` gets `groups = [personal entry] + group entries` when `select_people` returns people; the build prints `personal maps: N guests (M with fewer than 2 ties get the fallback section)`.

- [ ] Step 1: failing tests for `entry`:
  - `test_entry_shape`: id/name, `map["me"] == viewer`, map members include the viewer and every person with a face, `groups`-style `members` exclude the viewer and are sorted by together desc.
  - `test_entry_edges_need_two_shared_photos`.
  - `test_entry_drops_people_without_a_face`.
  - `test_entry_layout_is_deterministic`: two calls give equal JSON.
- [ ] Step 2: run → fail.
- [ ] Step 3: implement `entry`; rewire `main()`:
  - build once: `members_of = {pid: set(primary cids)}`, `look_of = {pid: mean look}`, `shared_by = {cid: {other: n}}` from the existing `pair` counter, `margin(pid, cid)` and `clean_look` closures over the existing `looks` frame and `_bars_map`, `household_of = {cid: set of manifest cids sharing a non-empty party}`.
  - replace the inline grading in the group loop with `personal_map.visible` / `solos` (same inputs, same order of output: graded photos, then solos, then sort by `(gallery, t)`).
  - per manifest guest: `people = select_people(shared_by[me], set(COUPLE_IDS), household_of[me])` restricted to cids in `by_cid`; pool → metas (emit images) → visible → solos → `entry`.
  - remove the shadowing local `COUPLE_IDS = [15, 50]`.
- [ ] Step 4: `python3 -m pytest -q`; `python3 -m py_compile build_guests.py`; run `pyflakes build_guests.py` if available and read every warning in the edited block.
- [ ] Step 5: commit "Build: a personal map for every guest with two ties".

### Task 4: app helpers

**Files:**
- Create: `app/src/lib/people.ts`
- Test: `tests/app/people.test.ts`, addition to `tests/app/selection.test.ts`

**Interfaces:**
- Produces:
  - `type MapEntry = { id: string; name: string; map: GroupMap }`
  - `mapsOf(groups: GuestGroup[] | undefined): MapEntry[]` — groups that carry a map, `id === "personal"` first, others in order.
  - `pickMap(maps: MapEntry[], id: string | null): MapEntry | null` — by id, else the first, else null.
  - `cleanCombo(map: GroupMap, combo: number[]): number[]` — cids that are members of the map and not `map.me`, deduped.
  - `readMapHash(hash: string): { g: string | null; combo: number[] }` — from `#/map?g=personal&with=3,4&sel=1,2`; garbage → `{g: null, combo: []}`.
  - `mapHref(g: string, combo: number[], sel: number[] | null): string` — `#/map?g=<g>&with=<a,b>&sel=<…>`; omits empty parts.
  - `centreLabel(members: {cid: number; first: string}[], selected: number[], me: number): string` — the member's first name when more than one member is selected and `me` is one of them; otherwise `"You"`.
  - `comboHits(photos: MapPhoto[], combo: number[]): MapPhoto[]`
- Consumes: `readHash` in `app/src/lib/selection.ts` (unchanged; it ignores unknown query keys).

- [ ] Step 1: failing tests in `tests/app/people.test.ts` for each function, including Review focus 4 (`readMapHash("#/map?g=%zz&with=a,,-1,3")` → combo `[3]`; `cleanCombo` drops cids not on the map and the viewer) and `mapsOf` order. In `tests/app/selection.test.ts`: `viewFor` with two members that each carry a `personal` group returns one `personal` group first, its map taken from the bigger selected member, photos filtered to the Selection; with only the member without a map selected, no group has a map (Review focus 5).
- [ ] Step 2: run `node --test tests/app/*.test.ts` → the new tests fail.
- [ ] Step 3: implement `people.ts`. Fix `viewFor` only if the focus-5 test shows a gap.
- [ ] Step 4: run → pass; `cd app && npx tsc -b tsconfig.app.json`.
- [ ] Step 5: commit "Deck: map helpers".

### Task 5: inline map as beat 2

**Files:**
- Modify: `app/src/deck/GroupMap.tsx`, `app/src/deck/YourPeople.tsx`, `app/src/deck/Deck.tsx`
- Rebuild: `app/bundle.html` (git-ignored) via `./app/bundle-artifact.sh`

**Interfaces:**
- Consumes: Task 4 helpers.
- Produces:
  - `MapBody({ map, onOpen, inline?, initialCombo?, meLabel?, seeAllHref? })` exported from `GroupMap.tsx`: the SVG, combination chips, count line and photo grid, with no `Card` wrapper. `inline` → no "← your Wrapped" link, the grid shows `hits.slice(0, 8)` in two rows (items 5–6 hidden below `sm`, 7–8 hidden below `lg`), and a "See all N →" link to `seeAllHref(combo)` when `hits.length` exceeds what is shown. `meLabel` replaces "You" on the centre node, the chip and captions.
  - `MapPills({ maps, current, onPick })`: pill row, rendered only when `maps.length > 1`.
  - default export `GroupMap({ maps, initialId, initialCombo, onOpen, meLabel })`: the full-screen view (`Card free top`) with pills and `MapBody`.
  - `YourPeople` props gain `onOpen: OpenFn`, `meLabel: string`, `sel: number[] | null`. With a map: eyebrow "Your people", title "Who you were photographed with", `TopTie`, pills, `MapBody inline` (keyed by map id). Without a map: today's fallback (TopTie + chips), no CTA.
  - `Deck.tsx`: `YourPeople` moves directly after `Cover`; the `#/map` branch reads `readMapHash(location.hash)` and passes `initialId`/`initialCombo`; `meLabel` from `centreLabel`.

- [ ] Step 1: implement `MapBody` split with no behaviour change to the full view; `npx tsc -b`.
- [ ] Step 2: implement inline mode, pills, `YourPeople`, Deck order and hash wiring; `npx tsc -b`; `node --test tests/app/*.test.ts`.
- [ ] Step 3: rebuild the bundle; drive the demo Deck with Playwright (after Task 6's demo data): at 1280px and 390px check the section order, that the map is in the second section, that tapping a face filters the preview, that at most 8 photo thumbnails are requested before interaction, that "See all" opens `#/map` with the same faces selected, that back returns to the Deck, and that the console has no errors.
- [ ] Step 4: commit "Deck: the map inline as the second beat".

### Task 6: demo, DESIGN and docs

**Files:**
- Modify: `demo/h/demo/household.json`, `demo/h/demo/index.html`, `demo/h/highlights/index.html`, `DESIGN.md`, `docs/VISIBILITY.md` (only if it describes maps), `docs/PIPELINE.md` or `docs/ARCHITECTURE.md` (one row for `personal_map.py`), `README.md` (file table)

- [ ] Step 1: with a throwaway script (not committed), add a `personal` group as the first group of each demo member, built with `personal_map.entry` from the existing "College friends" map data (top people by shared count, photos reused). Rebuild the bundle and copy it to both demo `index.html` files.
- [ ] Step 2: run Task 5 Step 3's browser checks.
- [ ] Step 3: DESIGN.md: deck order line; connection gate (2+ ties → inline map; 1 → pair card and chips; 0 → none; the couple never count); "Guest ego graph" intro (inline in beat 2, `#/map` is the full view); tier table note for cameo.
- [ ] Step 4: `python3 -m pytest -q`, `node --test tests/app/*.test.ts`, `cd app && npx tsc -b tsconfig.app.json`.
- [ ] Step 5: commit "Docs and demo: central mind map".

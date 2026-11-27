# Naming flow, event highlights, and a central mind map — design

Date: 2026-11-27. Status: awaiting approval.

Three parts, built in this order. Each part ships on its own and gets its own plan.

1. **Naming flow** — name the people who have photos but no name.
2. **Event highlights** — photos the couple hand-picks per event, shown on every Deck.
3. **Central mind map** — photos with other people become the second thing a guest sees.

Naming goes first because every newly named person adds a node to maps and a member to Decks.

## Why

- Guests don't find their photos with other people. The map is one button at the bottom of
  "Photos with people" (`app/src/deck/YourPeople.tsx`) and opens a separate view. Only guests
  in an admin-made group (`data/groups.json`) have a map at all.
- 43 Households have no Deck, and a guest with few photos gets a thin page. The couple wants
  every Household to receive something generous: the best memories of each event.
- The clustering found 347 people. 140 are named. The naming queue only admits clusters with
  15+ photos (`label_server.py --min 15`), so many real guests never appeared in it.

## Constraints that apply to all three

- **Data location.** This repo is the public copy. `data/*.parquet`, `data/labels.json`,
  `cache/`, `photos/` and the guest list exist only on Neel's Mac. Everything here must be
  built and tested against synthetic fixtures, then run by Neel on his laptop.
- **Static site.** No backend beyond the existing Login function. Every audience is resolved
  at build time.
- **Human review gates stay.** Nothing is named, published or sent without a person confirming.
- **Existing patterns.** Pure logic in an importable Python module with pytest tests
  (like `photo_rule.py`, `household_deck.py`); thin endpoints in `label_server.py`; React views
  in `app/src/views`, deck sections in `app/src/deck`; terms from `GLOSSARY.md`; visuals from
  `DESIGN.md`.
- **Never re-cluster.** Cluster ids are the primary key of labels, thresholds and groups.

---

## Part 1 — Naming flow

### Goal
Neel (and family on the same Wi-Fi) can work through every unnamed person who matters in one
sitting per ~50 people, in impact order, and always know how much is left.

### Non-goals
- No change to clustering or embeddings.
- No automatic naming. Suggestions only; a person confirms each one.
- No remote access. LAN only, as today.

### Anti-goal
A wrong name on a guest's Deck. A fast flow that produces mislabels is a failure. Every
suggestion shows evidence, and every write goes through the existing history and undo.

### Approaches considered
- **A. Lower `--min` on the existing table.** Cheap, but the table has no order and no
  evidence beyond the drawer. 200+ extra rows, most of them fragments or strangers.
- **B. Guided queue, cluster-first.** Rank unnamed clusters by photos unlocked. Good for
  fragments; weak for "which guest is this".
- **C. Guided queue with two entry points: cluster-first and guest-first (chosen).** Adds a
  "missing guests" view that starts from the guest list. A Household with one named member
  and two unnamed ones is the easiest naming there is, and guest-first finds it directly.

### What gets built

**`naming_queue.py`** (new, pure, tested). Input: faces with cluster ids and embeddings,
`photo_people` roles, labels, the guest list, `exclude.json`. Output: a ranked list of
candidates, each one of three kinds:

| Kind | Rule | Action offered |
|---|---|---|
| `fragment` | Unlabeled cluster whose centroid cosine to a named person's centroid is ≥ 0.50 and whose runner-up is at least 0.08 lower | "This is {name}" (merge) / "Different person" |
| `unknown` | Unlabeled cluster with ≥ 3 photos where the person is not background, not a fragment | Pick a guest / Not a guest / Skip |
| `missing_guest` | Guest-list person marked attending with no cluster, whose Household has at least one named member | Shows unnamed clusters that co-occur with their named Household members, ranked by shared photos |

Thresholds 0.50, 0.08 and 3 are starting values and live as named constants; Neel tunes them
after seeing the first queue (builder's call how they are exposed: flags are fine).

Ranking within a kind: photos unlocked, descending. "Photos unlocked" for a cluster is the
count of its non-background, non-blink photos. Fragments come first (fastest, safest), then
missing guests, then unknowns.

Each candidate carries its evidence:
- up to 12 face crops and 4 full photos with the face boxed (same as today's drawer);
- named co-stars with counts ("with Asha ×6, Raj ×4");
- events the cluster appears at;
- for `unknown`: guest suggestions, using the existing ranking (name match, RSVP-event
  overlap, not yet used), with unassigned members of co-stars' Households boosted to the top;
- for `fragment`: the named person's crops side by side with the cluster's.

**Endpoints** in `label_server.py`:
- `GET /api/naming_queue` → `{progress, candidates}`. The server computes centroids for all
  clusters with ≥ 3 photos (today: ≥ 5) once at start.
- Writes reuse `POST /api/label` (`labeled`, `not_guest`, `merged`). A "Different person"
  answer on a fragment and a "Skip" are stored in a new `data/naming_skips.json`
  (`{cid: {kind, against?, ts}}`) so they don't come back; clearing the file resets them.

**`#/name` view** (new React view, linked from the admin nav). One candidate per screen,
phone-usable:
- top: progress — "{named} of {total} guests with photos named · {n} left in queue ·
  {photos} photos unlocked this session";
- middle: the evidence;
- bottom: the actions, with the same keyboard shortcuts as the namer drawer (`Enter` confirm,
  `⌘→` skip, `⌘.` not a guest), plus `Z` for undo of the last action;
- a filter for kind, and a "Missing guests" tab listing the 43 no-Deck Households and any
  Household with unnamed attending members, each row opening its candidates.

**After naming.** No new step: rebuild (`build_guests.py --check`), review the new people in
`#/review` (existing pre-send gate), deploy. The build already prints thin decks.

**Docs.** `docs/ADMIN.md` gets a "`#/name` — naming flow" section; `README.md` admin loop
gains the step.

### Left to the builder
Layout details of the view, exact API field names, how face crops are cached.

---

## Part 2 — Event highlights

### Goal
Every Household's Deck shows the couple's favourite memories of each event. A Household with
no photos of its own sees a Deck made of the cover and these memories. A Household with
photos sees them as one section among its own.

### Non-goals
- No guest uploads, comments or hearts (roadmap item 7; needs a backend).
- No automatic selection. The couple picks every photo.
- Event highlights are not added to "Download all"; a guest can still download one from the
  lightbox.

### Anti-goals
- A guest finds an unflattering photo of themselves on 72 other Households' pages.

### The photo rule exception (decided by Neel)
Today: a photo may be shown to a Household only if it includes a member of that Household or
only the couple (`photo_rule.py`, ADR 0002). New: **a photo in the published event highlights
set may be shown to every Household.** The couple's hand-pick is the review gate.
- New ADR `docs/adr/0003-event-highlights-exception.md` records this.
- `photo_rule.allowed()` takes the highlights set; `photo_rule.check()` loads it from disk on
  every deploy, so the check still fails for any other photo that breaks the rule.
- `docs/VISIBILITY.md` gets the new row.

### Approaches considered
- **A. Reuse "Our picks" as is.** One flat list of ~10 photos, already wired to light Decks.
  Rejected: no event structure, and it only passes the rule through the couple exemption.
- **B. Auto-pick the top-scoring group photos per event.** Rejected: no review gate on photos
  of other guests.
- **C. Hand-picked per event, with warnings (chosen).** The picker shows who is in each photo
  and flags any prominent guest who grades below their own bar, so the couple sees the risk
  before publishing.

### What gets built

**Data: `data/event_highlights.json`** (git-tracked: photo ids only, no names).
```json
{"events": [{"key": "SANGEET", "note": "optional one-line caption", "photos": ["SANGEET/NP-730.jpg"]}]}
```
Event order follows `build_wrapped.EVENT_ORDER`; titles from `EVENT_NICE`. An event with no
photos is omitted. Guideline 6–12 photos per event; the picker shows the count, no hard cap
below 20.

**Picker: `#/event-highlights`** (new React view; replaces the standalone `/picks` page).
- One tab per event. Candidates: that event's photos, default sort by mean look score of
  prominent faces, with filters "couple in frame" and "5+ faces".
- Click to select; drag or click-order sets the order; optional note per event.
- Each tile shows who is in frame. A warning badge appears when a prominent person
  (prominence ≥ 0.4, face ≥ 48px — the courtesy rule's definition) grades "bad" against their
  own bar, or blinks. The photo is still selectable; the couple decides.
- Every photo of the event is offered. There is no photo-level exclusion list in this
  project (`exclude.json` holds cluster ids of vendors, used only by the naming queue), and
  none is added: the hand-pick is the gate. Vendors and `not_guest` people in frame show in
  the "who is in frame" line as "not a guest".
- Save writes the JSON atomically. A banner says "rebuild + redeploy to publish".
- Existing `data/our_picks.json`, if present, is offered once as an "Unsorted" import: each
  photo lands under its own event.

**Build.**
- `build_guests.py` emits each highlight photo once into the shared `img/s` and `img/l`
  trees and writes a site-wide `highlights.json` payload into every Household dir
  (`[{key, title, note, photos: [{s, l}]}]`).
- **Highlights-only Decks.** Today a Household gets a Deck only if a member is labeled. New:
  every guest-list Household with at least one member attending at least one event gets a
  Link. If no member is labeled, `household.json` is written with `mode: "highlights"`,
  `members: []`, the envelope/first-name title, and the highlights payload. Tokens are minted
  with the same `hh:<key>` scheme and never re-minted.
- **Send and Login.** `make_emails.py` and `login_map.py` iterate `send_manifest.json`,
  which holds labeled guests only, and `login_target` returns nothing for a Household with no
  linked member. Both change: the build writes a Household-level record for every Household
  with a Deck (emails from the guest list, the Deck URL, and whether it is highlights-only),
  and Send rows and Login entries are built from those records. The neutral Login response
  and the PII guards are unchanged.
- **The glimpse send rule ends.** Today a Household whose labeled members are all glimpse
  tier gets a built Deck but no Link. With Event highlights every Deck is generous enough to
  send, so every Household with a Deck gets its Link in Send and Login. Glimpse-only
  Households get the standard email; the inline best photo stays.
- The email copy for a highlights-only Household is a separate short template ("we couldn't
  find photos of you, here are our favourites") — copy is Neel's to approve at the existing
  email review gate.
- The deploy guards (no emails, guest ids or foreign tokens in public files) are unchanged.

**Deck.**
- New section `EventHighlights.tsx`: one `color-block-event` block per event (DESIGN.md),
  mono eyebrow with the event name, the optional note as the serif line, then the photos in a
  grid that opens the shared lightbox.
- Placement on a Deck with photos: after "You & the couple", before the everything-else wall.
- `mode: "highlights"`: Cover (couple hero, Household title, dates), then Event highlights,
  then the gallery link. No member picker, no map, no download-all bar.
- `mode: "light"`: Event highlights replaces the "Picked by Preethi & Neel" grid.
- `GLOSSARY.md` adds **Event highlights**: "Photos the couple hand-picked per event, shown on
  every Deck. _Avoid_: Our picks, moments, memories."

### Left to the builder
Grid layout per block, how the couple hero for a highlights-only Cover is chosen (first
highlight of the first event is fine), telemetry event names.

---

## Part 3 — Central mind map

### Goal
A guest lands on the cover, scrolls once, and is looking at themselves in the middle of the
people they were photographed with. Tapping a face shows those photos right there.

### Non-goals
- No change to the map's interaction model (tap faces to build a combination; DESIGN.md
  § Guest ego graph).
- No pairings that exclude the viewer. Every map photo still includes the viewer.
- No links to other guests' Decks.

### Anti-goal
A sparse or broken-looking map as the second thing someone sees. A guest with too few ties
gets a simpler section, never an empty graph.

### Approaches considered
- **A. Move the button up / restyle it.** Rejected: still a detour, and guests outside a
  group still have no map.
- **B. Make the map the landing view.** Rejected: the cover is the emotional opening and the
  Send email's promise; the map needs context first.
- **C. Inline map as beat 2, and a map for everyone with enough ties (chosen).**

### What gets built

**A personal map for every guest, from co-occurrence.**
- Today `build_guests.py` builds maps only per `(group, member)` from `groups.json`. New: a
  **personal map** per labeled guest: the viewer at the centre, plus up to 12 named people
  ranked by shared-photo count, each with ≥ 2 shared photos. The couple are included as
  ordinary nodes (they are in most photos and guests look for those). Household members are
  always included when they share any photo.
- Photo pool, edges and layout reuse `group_explorer.member_map_payload` and the existing
  quality rules unchanged: viewer grades ≥ medium; photos where another member grades bad
  capped at 20%; top 8 photos per pair by look.
- The personal map is emitted as the first entry of `wrapped.groups` with
  `id: "personal"`, `name: "Your people"`. Admin-made group maps stay and follow it.
- **Connection gate (replaces the 4+ rule in DESIGN.md).** A tie is a named person who is
  not one of the couple and shares ≥ 2 photos with the viewer. The couple are nodes but never
  count toward the gate, and a Household member with one shared photo is a node but not a
  tie. So no one gets a three-node map of just themselves and the couple.
  - 2+ ties → the inline map.
  - 1 tie → today's section as it renders without a map: the "most photographed with" card
    plus face chips. It still moves up to beat 2.
  - 0 ties → today's behaviour: chips if there are any co-stars, otherwise no section.
  `build_wrapped.n_ties` currently counts the couple; it changes to this definition.
  DESIGN.md is updated.

**Deck placement.**
- New order: member picker → Cover → **Your people (map)** → The Number → Your highlights →
  You & the couple → Event highlights → everything else.
- The section renders the live map inline (the existing `GroupMap` SVG and combination
  chips) with the "most photographed with" stat above it. Below the map, the filtered photos
  show as a two-row preview with "See all N →", which opens the full view at `#/map` with the
  same combination pre-selected. `#/map` stays as the full-screen finder and keeps working
  for old links. `#people` keeps resolving to this section.
- When a guest has more than one map (personal + groups), a pill row above the map switches
  between them; personal is the default.
- The face chips list is removed from this section when a map is present (the map is the
  list). It stays as the fallback for 1-tie guests.
- **Household Decks.** `viewFor` (`app/src/lib/selection.ts`) already picks the map of the
  biggest selected member and filters its photos to the Selection. The personal map follows
  the same path. The centre node is labelled with that member's first name when more than
  one member is selected, "You" otherwise.
- A cameo-tier guest with a personal map is upgraded to the full Deck by the existing rule
  ("a cameo carrying a map needs the bundle"). Expect more upgrades; the build prints the
  count.
- Performance: the map's photo thumbnails load lazily; the inline preview requests at most
  8 images before interaction.

**Photo rule.** Unchanged for maps: `strip_wrapped` already drops map photos with no
Household member, and face crops of non-members come from Household-safe photos or fall back
to an initial.

### Left to the builder
Preview row sizing, pill styling, animation, the exact cap on nodes for narrow screens
(the existing 270° arc projection handles up to ~12).

---

## Testing

- `naming_queue.py`, the `photo_rule` change, the highlights payload and highlights-only
  Household JSON, and the personal-map selection each get pytest tests on synthetic fixtures
  (no real faces or names), in the style of `tests/test_photo_rule.py`.
- `app/` logic that is not rendering (`selection.ts` changes, map preselection from the hash)
  gets tests next to `tests/app/selection.test.ts`.
- The demo (`demo/`) is updated by hand in this repo: its synthetic JSON gains a personal map
  and a highlights payload reusing the existing drawn stand-in images, and the bundle is
  rebuilt. No anonymizer script is written.
- Real-data verification is Neel's, on his laptop: run the naming queue, pick highlights,
  `build_guests.py --check`, look at three Decks (a full one, a light one, a highlights-only
  one) before deploying.

## Calls made by the builder of this doc (not decided by Neel)

- Order of the three parts; one doc, three plans.
- The three candidate kinds and thresholds for naming; skips stored in `naming_skips.json`.
- Event highlights replace "Our picks" everywhere, including light Decks.
- Every attending guest-list Household gets a Link, even with no named member.
- Event highlights sit after "You & the couple" on Decks with photos.
- The map moves to beat 2 and the gate drops from 4 ties to 2.
- The couple appear as nodes on the personal map but do not count toward the 2-tie gate.
- No photo-level exclusion for Event highlights; the hand-pick is the only gate.
- The glimpse send rule ends: every Household with a Deck gets its Link.
- The demo is hand-updated with synthetic data.

# Event highlights may be shown to every Household

Amends ADR 0002. Decided by Neel on 2026-11-27.

ADR 0002's rule is that every photo shown to a Household includes one of its members, with one
exemption for photos of Preethi and Neel alone. That rule left 43 Households with no Deck and
gave guests with few photos a thin page. The couple wants every Household to see the best
memories of each event.

**A photo in the published Event highlights set (`data/event_highlights.json`) may be shown to
every Household.** The couple picks each photo by hand in `#/event-highlights`; that hand-pick
is the review gate. Nothing is selected automatically.

## Considered options

- **Reuse "Our picks":** rejected — one flat list with no event structure, and it only passed the rule through the couple exemption.
- **Auto-pick top-scoring group photos per event:** rejected — no person reviews photos of other guests before they are shown to everyone.
- **Hand-picked per event, with warnings (chosen):** the picker shows who is in frame and flags any prominent person who grades below their own bar or blinks. The photo stays selectable; the couple decides.

## Consequences

- `photo_rule.allowed()` takes the set. `photo_rule.check()` reads the picks file from disk on every deploy, so any other photo that breaks the rule still fails the deploy, and a photo removed from the file fails the deploy until the site is rebuilt.
- A member's own sections (highlights, wall, map, All photos) never use the exception: `strip_wrapped` and `household_pool` are unchanged.
- A Household with no named member gets a Deck made of the cover and Event highlights (`mode: "highlights"`).
- A guest who wants a photo of themselves taken down: remove it in the picker, run a full build (not `--only`), redeploy. It leaves every Deck at once, and the build deletes its image from the site unless a Household member is in it (`build_guests.retire_highlight_imgs`).
- Event highlights are not part of "Download all".

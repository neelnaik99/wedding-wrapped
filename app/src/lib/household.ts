import type { EventHighlight, Household, Wrapped } from "@/types"

/** Pure helpers for household.json — kept out of the Deck so they can be tested without a DOM. */

/**
 * Does this parsed file look like a household.json? A static host may answer a missing file
 * with an HTML page and a 200, so the Deck checks before trusting it. A Household has members,
 * or it is highlights-only (ADR 0003): no members, a cover, and at least one Event highlight.
 */
export function isHousehold(doc: unknown): doc is Household {
  if (!doc || typeof doc !== "object" || Array.isArray(doc)) return false
  const h = doc as Partial<Household>
  if (typeof h.title !== "string" || !Array.isArray(h.members)) return false
  if (h.members.length > 0) return true
  return (
    h.mode === "highlights" &&
    !!h.cover &&
    typeof h.cover.hero === "string" &&
    Array.isArray(h.highlights) &&
    h.highlights.some((e) => Array.isArray(e.photos) && e.photos.length > 0)
  )
}

/** Every Event highlight's large url, in the order the Deck shows them (the lightbox list). */
export function highlightUrls(h: EventHighlight[] | undefined): string[] {
  return (h ?? []).flatMap((e) => e.photos.map((p) => p.l))
}

/**
 * The Wrapped a highlights-only Deck renders its Cover from: the Household's title, the couple's
 * cover photo and the dates. It carries no photos, people or stats of anyone.
 */
export function coverWrapped(h: Household): Wrapped {
  const c = h.cover!
  const noEvent = { key: "", name: "", n: 0, first: "", last: "", day: "", pct: 0 }
  return {
    name: h.title,
    slug: "",
    cluster: -1,
    hero: c.hero,
    n_photos: 0,
    n_events: 0,
    n_scenes: 0,
    n_hidden: 0,
    peak: noEvent,
    events: [],
    costars: [],
    moments: [],
    gallery: [],
    picks: [],
    couple: c.couple,
    dates: c.dates,
    gallery_link: c.gallery_link,
    from_us: null,
    draft: false,
  }
}

// DESIGN.md `{colors.block-*}` — one event, one block. Sangeet, reception and greh shanti are
// inverse blocks (light ink); the rest take dark ink.
const INK = { ink: "#221b18", muted: "#5b4a3c" }
const INVERSE = { ink: "#f6f1e7", muted: "#c9bfae" }
const BLOCKS: Record<string, { bg: string; ink: string; muted: string }> = {
  "GREH SHANTI": { bg: "#c8283c", ...INVERSE },
  HALDI: { bg: "#e8b45a", ...INK },
  SANGEET: { bg: "#26365c", ...INVERSE },
  "GROOM MORNING": { bg: "#efe3cd", ...INK },
  "BRIDE MORNING": { bg: "#efe3cd", ...INK },
  "COUPLE SHOOT": { bg: "#7d915c", ...INK },
  WEDDING: { bg: "#f0dfc2", ...INK },
  "RECEPTION COUPLE": { bg: "#241631", ...INVERSE },
  "RECEPTION PARTY": { bg: "#241631", ...INVERSE },
}

/** The colour block for an event key (DESIGN.md `color-block-event`). */
export function blockFor(key: string): { bg: string; ink: string; muted: string } {
  return BLOCKS[key] ?? { bg: "#efe3cd", ...INK }
}

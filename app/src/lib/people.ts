import type { GroupMap, GuestGroup, MapPhoto } from "../types"

/** A map the guest can open: their personal one ("Your people") or an admin-made group's. */
export type MapEntry = { id: string; name: string; map: GroupMap }

export const PERSONAL = "personal"

/** The groups that carry a map, the personal map first. */
export function mapsOf(groups: GuestGroup[] | undefined): MapEntry[] {
  const maps = (groups ?? []).flatMap((g) => (g.map ? [{ id: g.id, name: g.name, map: g.map }] : []))
  return [...maps.filter((m) => m.id === PERSONAL), ...maps.filter((m) => m.id !== PERSONAL)]
}

/** The map with this id; the first one when the id is unknown; null when there is none. */
export function pickMap(maps: MapEntry[], id: string | null): MapEntry | null {
  return maps.find((m) => m.id === id) ?? maps[0] ?? null
}

/** A combination from a URL, cleaned against the map: only people on it, never the viewer, no repeats. */
export function cleanCombo(map: GroupMap, combo: number[]): number[] {
  const on = new Set(map.members.map((m) => m.cid))
  return [...new Set(combo)].filter((c) => c !== map.me && on.has(c))
}

/** `#/map?g=<map id>&with=<cids>` → the map and combination to open. Garbage reads as nothing. */
export function readMapHash(hash: string): { g: string | null; combo: number[] } {
  const q = hash.indexOf("?")
  if (q < 0) return { g: null, combo: [] }
  const query = hash.slice(q + 1)
  const g = /(?:^|&)g=([^&]*)/.exec(query)?.[1] || null
  const combo = (/(?:^|&)with=([^&]*)/.exec(query)?.[1] ?? "")
    .split(",")
    .filter((x) => /^\d{1,8}$/.test(x)) // cids are short plain digits: no decoding, nothing to throw
    .map(Number)
  return { g, combo: [...new Set(combo)] }
}

/** The full-screen map's address for a map, a combination and (on a Household Deck) the Selection. */
export function mapHref(g: string, combo: number[], sel: number[] | null): string {
  let h = `#/map?g=${g}`
  if (combo.length) h += `&with=${combo.join(",")}`
  if (sel?.length) h += `&sel=${sel.join(",")}`
  return h
}

/** What the centre node is called: the member's first name when several members of the
 *  Household are selected (so "You" is not ambiguous), "You" otherwise. */
export function centreLabel(members: { cid: number; first: string }[], selected: number[], me: number): string {
  if (selected.length < 2) return "You"
  return members.find((m) => m.cid === me)?.first || "You"
}

/** Photos holding the viewer and everyone in the combination. */
export function comboHits(photos: MapPhoto[], combo: number[]): MapPhoto[] {
  return photos.filter((p) => combo.every((c) => p.mem.includes(c)))
}

/** React key for a mounted map. Two Household members' personal maps share the id "personal",
 *  so the centre is part of the key: a combination built on one never carries to the other. */
export function mapKey(m: MapEntry): string {
  return `${m.id}:${m.map.me}`
}

/** "1 photo together", "2 photos together". */
export function photosTogether(n: number): string {
  return `${n.toLocaleString("en-US")} photo${n === 1 ? "" : "s"} together`
}

/** True when a key press on this element belongs to the element (a button, a link, or anything
 *  with role="button" such as a face on the map), so the Deck must not also page on it. */
export function controlOwnsKey(t: { tagName: string; role: string | null } | null): boolean {
  return !!t && (/^(BUTTON|A)$/.test(t.tagName) || t.role === "button")
}

/** The inline map shows a two-row preview: 2 columns on a phone, 3 from `sm`, 4 from `lg`. */
export const PREVIEW_MAX = 8
/** Tailwind classes that hide preview tile `i` where it would start a third row. A hidden
 *  lazy image is never requested, so a phone asks for 4 photos, not 8. */
export function previewClass(i: number): string {
  return i < 4 ? "" : i < 6 ? "hidden sm:block" : "hidden lg:block"
}

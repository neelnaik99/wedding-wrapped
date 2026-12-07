/** Pure logic for the #/event-highlights picker — kept out of the view so it can be tested without a DOM. */

export interface HEvent {
  key: string
  note?: string
  photos: string[]
}
export interface HDoc {
  events: HEvent[]
}

export function photosOf(doc: HDoc, key: string): string[] {
  return doc.events.find((e) => e.key === key)?.photos ?? []
}
export function noteOf(doc: HDoc, key: string): string {
  return doc.events.find((e) => e.key === key)?.note ?? ""
}

/** Replace one event's entry; an entry with no photos and no note is dropped. */
function put(doc: HDoc, key: string, photos: string[], note: string): HDoc {
  const rest = doc.events.filter((e) => e.key !== key)
  if (!photos.length && !note) return { events: rest }
  const ev: HEvent = note ? { key, note, photos } : { key, photos }
  const i = doc.events.findIndex((e) => e.key === key)
  if (i < 0) return { events: [...rest, ev] }
  return { events: doc.events.map((e) => (e.key === key ? ev : e)) }
}

/** Select (at the end) or deselect a photo. Selecting past `max` does nothing. */
export function toggle(doc: HDoc, key: string, pid: string, max = 20): HDoc {
  const cur = photosOf(doc, key)
  if (cur.includes(pid)) return put(doc, key, cur.filter((p) => p !== pid), noteOf(doc, key))
  if (cur.length >= max) return doc
  return put(doc, key, [...cur, pid], noteOf(doc, key))
}

/** Move a selected photo one place earlier (-1) or later (+1). */
export function move(doc: HDoc, key: string, pid: string, delta: -1 | 1): HDoc {
  const cur = [...photosOf(doc, key)]
  const i = cur.indexOf(pid)
  const j = i + delta
  if (i < 0 || j < 0 || j >= cur.length) return doc
  ;[cur[i], cur[j]] = [cur[j], cur[i]]
  return put(doc, key, cur, noteOf(doc, key))
}

export function setNote(doc: HDoc, key: string, note: string): HDoc {
  return put(doc, key, photosOf(doc, key), note)
}

export function filterTiles<T extends { couple: boolean; n_faces: number }>(
  tiles: T[],
  f: { couple: boolean; crowd: boolean }
): T[] {
  return tiles.filter((t) => (!f.couple || t.couple) && (!f.crowd || t.n_faces >= 5))
}

const canon = (d: HDoc) =>
  JSON.stringify(
    d.events
      .filter((e) => e.photos.length || e.note)
      .map((e) => [e.key, e.note ?? "", e.photos])
      .sort((a, b) => String(a[0]).localeCompare(String(b[0])))
  )

/** True when two docs differ in content (event order and blank notes don't count). */
export function dirty(a: HDoc, b: HDoc): boolean {
  return canon(a) !== canon(b)
}

import type { NamingCandidate } from "@/api"

/** Pure logic for the #/name flow — kept out of the view so it can be tested without a DOM. */

export type Filter = "all" | NamingCandidate["kind"]
export type Action = "confirm" | "skip" | "not_guest" | "undo"

/** Stable id for a candidate: clusters and guest-list people live in separate id spaces. */
export function keyOf(c: NamingCandidate): string {
  return c.kind === "missing_guest" ? `g:${c.guest_id}` : `c:${c.cid}`
}

/**
 * The candidates still to do under a filter, in queue order.
 *
 * `taken` is every cluster labeled this session. One cluster can be offered twice — as an
 * unknown person and as a candidate for a missing guest — so once it is named it must leave
 * every other candidate, or a later answer would overwrite the name.
 */
export function visible(
  cands: NamingCandidate[],
  filter: Filter,
  done: Set<string>,
  taken: Set<number> = new Set()
): NamingCandidate[] {
  const out: NamingCandidate[] = []
  for (const c of cands) {
    if ((filter !== "all" && c.kind !== filter) || done.has(keyOf(c))) continue
    if (c.kind !== "missing_guest") {
      if (!taken.has(c.cid)) out.push(c)
      continue
    }
    const near = c.near.filter((n) => !taken.has(n.cid))
    if (near.length) out.push(near.length === c.near.length ? c : { ...c, near })
  }
  return out
}

/**
 * Keyboard map — same chords as the namer drawer, plus plain `z` for undo.
 *
 * `targetTag` is the tag of the focused element. Enter on a button or link activates that
 * control, and plain keys typed into a field are typing; only the ⌘/Ctrl chords work everywhere.
 */
export function actionFor(
  e: { key: string; metaKey: boolean; ctrlKey: boolean },
  kind: NamingCandidate["kind"],
  targetTag = ""
): Action | null {
  const mod = e.metaKey || e.ctrlKey
  if (e.key === "ArrowRight" && mod) return "skip"
  if (e.key === "." && mod) return kind === "missing_guest" ? null : "not_guest"
  if (mod) return null
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(targetTag)
  if (e.key === "Enter") return typing || /^(BUTTON|A)$/.test(targetTag) ? null : "confirm"
  if (e.key.toLowerCase() === "z") return typing ? null : "undo"
  return null
}

/** Photos unlocked by everything confirmed this session (candidate key → its photos_unlocked). */
export function sessionUnlocked(done: Map<string, number>): number {
  let n = 0
  for (const v of done.values()) n += v
  return n
}

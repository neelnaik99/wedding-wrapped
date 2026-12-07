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

test("a cluster named through one candidate leaves every other candidate that offered it", () => {
  const missKiran = { kind: "missing_guest", guest_id: 12, photos_unlocked: 9, near: [{ cid: 31 }, { cid: 40 }] } as any
  const missMira = { kind: "missing_guest", guest_id: 13, photos_unlocked: 9, near: [{ cid: 31 }] } as any
  const out = visible([frag, missKiran, missMira, unk], "all", new Set(["g:99"]), new Set([31]))
  // unknown #31 is gone, Mira has no candidates left, Kiran keeps only #40
  assert.deepEqual(out.map(keyOf), ["c:20", "g:12"])
  assert.deepEqual((out[1] as any).near.map((n: any) => n.cid), [40])
})

test("Enter on a focused button or link is that control's own activation, never a confirm", () => {
  const enter = { key: "Enter", metaKey: false, ctrlKey: false }
  assert.equal(actionFor(enter, "fragment", "BUTTON"), null)
  assert.equal(actionFor(enter, "fragment", "A"), null)
  assert.equal(actionFor(enter, "fragment", "INPUT"), null)
  assert.equal(actionFor(enter, "fragment", "BODY"), "confirm")
  assert.equal(actionFor(enter, "fragment"), "confirm")
})
test("typing z in a text field is typing, but the chords still work there", () => {
  assert.equal(actionFor({ key: "z", metaKey: false, ctrlKey: false }, "unknown", "INPUT"), null)
  assert.equal(actionFor({ key: "ArrowRight", metaKey: true, ctrlKey: false }, "unknown", "INPUT"), "skip")
  assert.equal(actionFor({ key: ".", metaKey: false, ctrlKey: true }, "unknown", "TEXTAREA"), "not_guest")
})

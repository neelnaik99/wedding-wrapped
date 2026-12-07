import test from "node:test"
import assert from "node:assert/strict"
import { blockFor, coverWrapped, highlightUrls, isHousehold } from "../../app/src/lib/household.ts"

const HL = [
  { key: "HALDI", title: "Haldi", note: "", photos: [{ s: "s/h1", l: "l/h1" }] },
  { key: "SANGEET", title: "Sangeet", note: "loud", photos: [{ s: "s/s1", l: "l/s1" }, { s: "s/s2", l: "l/s2" }] },
]
const COVER = { hero: "l/h1", couple: "Preethi & Neel", dates: "April 2026", gallery_link: "https://g.example" }
const member = { cid: 1, first: "Asha", light: false, wrapped: { name: "Asha" } }

test("a Household with members is a Household", () => {
  assert.equal(isHousehold({ title: "Raos", members: [member], summary: {}, couple: [] }), true)
})
test("a highlights-only Household needs its cover and at least one photo", () => {
  const h = { title: "Shahs", members: [], mode: "highlights", highlights: HL, cover: COVER }
  assert.equal(isHousehold(h), true)
  assert.equal(isHousehold({ ...h, highlights: [] }), false)
  assert.equal(isHousehold({ ...h, highlights: [{ ...HL[0], photos: [] }] }), false)
  assert.equal(isHousehold({ ...h, cover: undefined }), false)
  assert.equal(isHousehold({ ...h, mode: undefined }), false)
})
test("anything else is not a Household", () => {
  for (const x of [null, undefined, [], "<!doctype html>", { members: [] }, { title: "x", members: "no" }]) assert.equal(isHousehold(x), false)
})
test("highlightUrls lists every large photo in event order", () => {
  assert.deepEqual(highlightUrls(HL), ["l/h1", "l/s1", "l/s2"])
  assert.deepEqual(highlightUrls(undefined), [])
})
test("coverWrapped is a Wrapped the Cover can render, with nothing of anyone's", () => {
  const w = coverWrapped({ title: "The Shah Family", members: [], mode: "highlights", highlights: HL, cover: COVER } as any)
  assert.equal(w.name, "The Shah Family")
  assert.equal(w.hero, "l/h1")
  assert.equal(w.couple, "Preethi & Neel")
  assert.equal(w.gallery_link, "https://g.example")
  assert.deepEqual([w.gallery, w.picks, w.costars, w.events, w.n_photos], [[], [], [], [], 0])
  assert.equal(w.draft, false)
})
test("each event has a block colour with readable ink; unknown events get a default", () => {
  assert.deepEqual(blockFor("HALDI"), { bg: "#e8b45a", ink: "#221b18", muted: "#5b4a3c" })
  assert.equal(blockFor("SANGEET").ink, "#f6f1e7")
  assert.equal(blockFor("RECEPTION PARTY").bg, blockFor("RECEPTION COUPLE").bg)
  assert.equal(blockFor("SOMETHING NEW").bg, "#efe3cd")
})

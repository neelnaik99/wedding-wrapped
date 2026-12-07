import test from "node:test"
import assert from "node:assert/strict"
import { dirty, filterTiles, move, photosOf, setNote, toggle, type HDoc } from "../../app/src/lib/highlights.ts"

const empty: HDoc = { events: [] }

test("toggle adds a photo at the end, then removes it", () => {
  const a = toggle(toggle(empty, "SANGEET", "S/a.jpg"), "SANGEET", "S/b.jpg")
  assert.deepEqual(photosOf(a, "SANGEET"), ["S/a.jpg", "S/b.jpg"])
  assert.deepEqual(photosOf(toggle(a, "SANGEET", "S/a.jpg"), "SANGEET"), ["S/b.jpg"])
  assert.deepEqual(empty, { events: [] }) // never mutates
})
test("toggle refuses a photo past the cap", () => {
  let d = empty
  for (let i = 0; i < 25; i++) d = toggle(d, "SANGEET", `S/${i}.jpg`)
  assert.equal(photosOf(d, "SANGEET").length, 20)
  assert.equal(photosOf(toggle(d, "SANGEET", "S/x.jpg", 3), "SANGEET").length, 20)
})
test("an event left with no photos and no note is dropped; a note keeps it", () => {
  const a = toggle(empty, "HALDI", "H/a.jpg")
  assert.deepEqual(toggle(a, "HALDI", "H/a.jpg"), { events: [] })
  const b = toggle(setNote(a, "HALDI", "yellow everywhere"), "HALDI", "H/a.jpg")
  assert.deepEqual(b, { events: [{ key: "HALDI", note: "yellow everywhere", photos: [] }] })
  assert.deepEqual(setNote(b, "HALDI", ""), { events: [] })
})
test("move swaps neighbours and stops at the ends", () => {
  let d = empty
  for (const p of ["a", "b", "c"]) d = toggle(d, "SANGEET", p)
  assert.deepEqual(photosOf(move(d, "SANGEET", "c", -1), "SANGEET"), ["a", "c", "b"])
  assert.deepEqual(photosOf(move(d, "SANGEET", "a", -1), "SANGEET"), ["a", "b", "c"])
  assert.deepEqual(photosOf(move(d, "SANGEET", "c", 1), "SANGEET"), ["a", "b", "c"])
  assert.deepEqual(photosOf(move(d, "SANGEET", "zzz", 1), "SANGEET"), ["a", "b", "c"])
})
test("filters: couple in frame, 5+ faces, both", () => {
  const tiles = [
    { photo_id: "a", couple: true, n_faces: 2 },
    { photo_id: "b", couple: false, n_faces: 7 },
    { photo_id: "c", couple: true, n_faces: 5 },
  ] as any
  assert.deepEqual(filterTiles(tiles, { couple: true, crowd: false }).map((t: any) => t.photo_id), ["a", "c"])
  assert.deepEqual(filterTiles(tiles, { couple: false, crowd: true }).map((t: any) => t.photo_id), ["b", "c"])
  assert.deepEqual(filterTiles(tiles, { couple: true, crowd: true }).map((t: any) => t.photo_id), ["c"])
  assert.equal(filterTiles(tiles, { couple: false, crowd: false }).length, 3)
})
test("dirty compares content, not identity or blank notes", () => {
  const a = toggle(empty, "HALDI", "H/a.jpg")
  assert.equal(dirty(a, { events: [{ key: "HALDI", photos: ["H/a.jpg"] }] }), false)
  assert.equal(dirty(a, { events: [{ key: "HALDI", note: "", photos: ["H/a.jpg"] }] }), false)
  assert.equal(dirty(a, empty), true)
  assert.equal(dirty(a, setNote(a, "HALDI", "x")), true)
})

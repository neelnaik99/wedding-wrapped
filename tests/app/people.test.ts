import test from "node:test"
import assert from "node:assert/strict"
import {
  centreLabel, cleanCombo, comboHits, mapHref, mapsOf, pickMap, previewClass, readMapHash, PREVIEW_MAX,
} from "../../app/src/lib/people.ts"

const map = (me: number, cids: number[], photos: number[][] = []) =>
  ({
    name: "m", me, edges: [], rings: [], ringR: [], W: 1, H: 1, viewR: 1,
    members: [me, ...cids].map((cid) => ({ cid, name: "n" + cid, first: "f" + cid, face: null, r: 1 })),
    photos: photos.map((mem, i) => ({ id: "p" + i, s: "", l: "", gallery: "X", mem })),
  }) as any
const group = (id: string, m: any = null) => ({ id, name: id.toUpperCase(), members: [], map: m })

test("mapsOf keeps groups that carry a map, personal first", () => {
  const maps = mapsOf([group("g1", map(1, [2])), group("nomap"), group("personal", map(1, [3])), group("g2", map(1, [4]))])
  assert.deepEqual(maps.map((m) => m.id), ["personal", "g1", "g2"])
  assert.deepEqual(mapsOf(undefined), [])
})

test("pickMap falls back to the first map for an unknown id", () => {
  const maps = mapsOf([group("personal", map(1, [3])), group("g1", map(1, [2]))])
  assert.equal(pickMap(maps, "g1")!.id, "g1")
  assert.equal(pickMap(maps, "nope")!.id, "personal")
  assert.equal(pickMap(maps, null)!.id, "personal")
  assert.equal(pickMap([], "g1"), null)
})

test("cleanCombo keeps only people on the map, never the viewer, no repeats", () => {
  assert.deepEqual(cleanCombo(map(1, [2, 3]), [3, 1, 99, 3, 2]), [3, 2])
})

test("readMapHash reads the map id and the combination", () => {
  assert.deepEqual(readMapHash("#/map?g=personal&with=3,4&sel=1,2"), { g: "personal", combo: [3, 4] })
  assert.deepEqual(readMapHash("#/map"), { g: null, combo: [] })
  assert.deepEqual(readMapHash("#/map?sel=1"), { g: null, combo: [] })
})

test("readMapHash survives garbage", () => {
  assert.deepEqual(readMapHash("#/map?g=%zz&with=a,,-1,3,3.5,1e9"), { g: "%zz", combo: [3] })
  assert.deepEqual(readMapHash("#/map?with="), { g: null, combo: [] })
  assert.deepEqual(readMapHash(""), { g: null, combo: [] })
})

test("mapHref writes only the parts that are set, and round-trips", () => {
  assert.equal(mapHref("personal", [], null), "#/map?g=personal")
  assert.equal(mapHref("personal", [3, 4], [1, 2]), "#/map?g=personal&with=3,4&sel=1,2")
  assert.deepEqual(readMapHash(mapHref("g1", [7], null)), { g: "g1", combo: [7] })
})

test("centreLabel names the member only when several are selected", () => {
  const members = [{ cid: 1, first: "Ann" }, { cid: 2, first: "Bob" }]
  assert.equal(centreLabel(members, [1, 2], 2), "Bob")
  assert.equal(centreLabel(members, [2], 2), "You")
  assert.equal(centreLabel(members, [1, 2], 9), "You")
  assert.equal(centreLabel([], [], 1), "You")
})

test("comboHits: photos holding everyone in the combination", () => {
  const m = map(1, [2, 3], [[1, 2], [1, 2, 3], [1, 3], [1]])
  assert.deepEqual(comboHits(m.photos, []).length, 4)
  assert.deepEqual(comboHits(m.photos, [2]).map((p: any) => p.id), ["p0", "p1"])
  assert.deepEqual(comboHits(m.photos, [2, 3]).map((p: any) => p.id), ["p1"])
})

test("the inline preview is two rows: 4 photos on a phone, 6 on a tablet, 8 on a desktop", () => {
  assert.equal(PREVIEW_MAX, 8)
  assert.equal(previewClass(0), "")
  assert.equal(previewClass(3), "")
  assert.equal(previewClass(4), "hidden sm:block")
  assert.equal(previewClass(5), "hidden sm:block")
  assert.equal(previewClass(6), "hidden lg:block")
  assert.equal(previewClass(7), "hidden lg:block")
})

// ---- final review ----
import { mapKey, photosTogether, controlOwnsKey } from "../../app/src/lib/people.ts"

test("a map's key changes with its centre, so a combination never carries to another member's map", () => {
  const ann = { id: "personal", name: "Your people", map: map(1, [3]) }
  const bob = { id: "personal", name: "Your people", map: map(2, [4]) }
  assert.notEqual(mapKey(ann), mapKey(bob))
  assert.equal(mapKey(ann), "personal:1")
})

test("one photo is a photo", () => {
  assert.equal(photosTogether(1), "1 photo together")
  assert.equal(photosTogether(2), "2 photos together")
  assert.equal(photosTogether(1234), "1,234 photos together")
})

test("Space on a control belongs to the control, not to the Deck's paging", () => {
  assert.equal(controlOwnsKey({ tagName: "BUTTON", role: null }), true)
  assert.equal(controlOwnsKey({ tagName: "A", role: null }), true)
  assert.equal(controlOwnsKey({ tagName: "g", role: "button" }), true)      // a face on the map
  assert.equal(controlOwnsKey({ tagName: "FIGURE", role: "button" }), true) // a preview photo
  assert.equal(controlOwnsKey({ tagName: "DIV", role: null }), false)
  assert.equal(controlOwnsKey(null), false)
})

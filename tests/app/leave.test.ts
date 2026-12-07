import { test } from "node:test"
import assert from "node:assert/strict"
import { decideLeave, UNSAVED_HIGHLIGHTS } from "../../app/src/lib/leave.ts"

// final review 5: leaving #/event-highlights with unsaved picks asks first
test("no guard: always go", () => {
  assert.equal(decideLeave("highlights", "people", null), "go")
})
test("same view (a query change) never asks", () => {
  let asked = 0
  assert.equal(decideLeave("highlights", "highlights", () => (asked++, false)), "go")
  assert.equal(asked, 0)
})
test("guard says stay", () => {
  assert.equal(decideLeave("highlights", "people", () => false), "stay")
})
test("guard says leave", () => {
  assert.equal(decideLeave("highlights", "admin", () => true), "go")
})
test("the question names what is lost", () => {
  assert.match(UNSAVED_HIGHLIGHTS, /unsaved/i)
})

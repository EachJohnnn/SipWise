import test from 'node:test'
import assert from 'node:assert/strict'
import { localTime, monday, shift, tags } from '../src/calendar.js'

test('Shanghai month starts eight hours ahead of UTC', () => {
  assert.equal(localTime('2026-10-31T16:05:00Z'), '2026-11-01T00:05')
})
test('Sunday and New Year map to the preceding Monday', () => {
  assert.equal(monday('2027-01-03'), '2026-12-28')
  assert.equal(shift('2026-12-28', 7), '2027-01-04')
})
test('Leap day and month navigation use whole calendar dates', () => {
  assert.equal(shift('2024-03-01', -1), '2024-02-29')
  assert.equal(monday('2024-02-26'), '2024-02-26')
})
test('Pantry and flavor fields accept English and Chinese commas', () => {
  assert.deepEqual(tags(' gin， lime, ,water '), ['gin','lime','water'])
})

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createCatalogSearch } from '../src/api/search.js'

test('ingredient requests publish loading before I/O and retain drink IDs and images', async () => {
  const states = []
  let complete
  const search = createCatalogSearch((url, options) => {
    assert.equal(url, '/cocktails')
    assert.deepEqual(options.params, { ingredient: 'Gin' })
    return new Promise(resolve => { complete = resolve })
  }, state => states.push(state))
  const pending = search.search('ingredient', ' Gin ', 'true')
  assert.equal(states.at(-1).status, 'loading')
  const rows = [{ id: '11003', name: 'Negroni', image_url: 'image-url' }]
  complete({ data: rows })
  await pending
  assert.deepEqual(states.at(-1), { status: 'ready', title: 'Gin', rows, coverage: null })
})

test('empty name search and API error have distinct visible states', async () => {
  let visible, fail = false
  const search = createCatalogSearch(async (url, options) => {
    assert.equal(url, '/cocktails/search')
    assert.equal(options.params.name, 'missing')
    if (fail) throw new Error('provider unavailable')
    return { data: [] }
  }, state => { visible = state })
  await search.search('name','missing','true')
  assert.equal(visible.status, 'ready')
  assert.deepEqual(visible.rows, [])
  fail = true
  await search.search('name','missing','true')
  assert.equal(visible.status, 'error')
  assert.equal(visible.error.message, 'provider unavailable')
})

test('a later alcohol filter wins even when an obsolete request finishes last', async () => {
  let complete, visible, previous
  const search = createCatalogSearch((url, { params, signal }) => {
    if (params.ingredient) {
      previous = signal
      return new Promise(resolve => { complete = resolve })
    }
    assert.deepEqual(params, { alcoholic: 'false' })
    return Promise.resolve({ data: ['new'] })
  }, state => { visible = state })
  const early = search.search('ingredient','Gin','true')
  await search.search('type','','false')
  assert.ok(previous.aborted)
  complete({ data: ['old'] })
  await early
  assert.deepEqual(visible.rows, ['new'])
  assert.equal(visible.title, 'Alcohol-free drinks')
})

test('navigating away cancels in-flight search without publishing a spurious error', async () => {
  const states = []
  let reject
  const search = createCatalogSearch(() => new Promise((_, no) => { reject = no }), s => states.push(s))
  const pending = search.search('ingredient','Gin','true')
  search.cancel()
  reject(new Error('cancelled'))
  await pending
  assert.deepEqual(states.map(s=>s.status), ['loading'])
})

test('partial ingredient coverage is visible even when the direct result is usable', async () => {
  let state
  const search = createCatalogSearch(async () => ({
    data: [{id:'123'}], headers: {'x-sipwise-search-coverage':'partial'}
  }), value => { state = value })
  await search.search('ingredient','Gin','true')
  assert.equal(state.coverage,'partial')
  assert.equal(state.rows.length,1)
})

test('cached results are distinguishable from a live search', async () => {
  let state
  const search = createCatalogSearch(async () => ({
    data: [{id:'123'}], headers: {'x-sipwise-search-coverage':'cached'}
  }), value => { state = value })
  await search.search('ingredient','Gin','true')
  assert.equal(state.coverage,'cached')
  assert.equal(state.status,'ready')
})

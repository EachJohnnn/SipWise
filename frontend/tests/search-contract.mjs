/* The Python contract test transports the browser's request parameters through ASGI. */
import assert from 'node:assert/strict'
import { createInterface } from 'node:readline/promises'
import { createCatalogSearch } from '../src/api/search.js'

const input = createInterface({input:process.stdin})
const replies = input[Symbol.asyncIterator]()
let state
const catalog = createCatalogSearch(async (path, {params}) => {
  process.stdout.write(JSON.stringify({path,params})+'\n')
  const {value} = await replies.next()
  const reply = JSON.parse(value)
  if (reply.status !== 200) throw new Error(reply.data.error.code)
  return {data:reply.data}
}, result => { state = result })
try {
  await catalog.search('ingredient',' Gin ','true')
  assert.equal(state.rows[0].name,'Negroni')
  assert.ok(state.rows[0].image_url)
  await catalog.search('name','Unmatched','true')
  assert.deepEqual(state.rows,[])
  await catalog.search('type','','false')
  assert.equal(state.rows[0].alcohol_type,'non_alcoholic')
  await catalog.search('ingredient','Failure','true')
  assert.equal(state.error.message,'UPSTREAM_UNAVAILABLE')
} finally {
  input.close()
}

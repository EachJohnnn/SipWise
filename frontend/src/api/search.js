// AI-generated frontend implementation (entire file).
/** Cancel obsolete requests and publish complete view states for the Discover page. */
export function createCatalogSearch(get, update) {
  let active
  function cancel() {
    active?.abort()
    active = undefined
  }
  async function search(mode, input, kind) {
    cancel()
    const request = new AbortController()
    active = request
    const term = input.trim()
    const title = mode === 'type' ? (kind === 'true' ? 'Alcoholic drinks' : 'Alcohol-free drinks') : term
    const path = mode === 'name' ? '/cocktails/search' : '/cocktails'
    const params = mode === 'type' ? { alcoholic: kind } : mode === 'name' ? { name: term } : { ingredient: term }
    update({ status: 'loading', title, rows: [] })
    try {
      const { data, headers } = await get(path, { params, signal: request.signal })
      if (!request.signal.aborted) update({
        status: 'ready', title, rows: data, coverage: headers?.['x-sipwise-search-coverage'] || null
      })
    } catch (error) {
      if (!request.signal.aborted) update({ status: 'error', title, rows: [], error })
    }
  }
  return { search, cancel }
}

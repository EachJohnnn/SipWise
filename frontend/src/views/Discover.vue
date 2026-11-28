<!-- AI-generated frontend implementation (entire file). -->
<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, message } from '../api/client'
import { createCatalogSearch } from '../api/search'
import RecipeCards from '../components/RecipeCards.vue'

const mode = ref('ingredient'), query = ref('Gin'), kind = ref('true')
const state = ref({ status: 'idle', rows: [], title: '' }), limit = ref(12)
const visible = computed(() => state.value.rows.slice(0, limit.value))
const catalog = createCatalogSearch((path, config) => api.get(path, config), value => { state.value = value })
const searches = { ingredient: 'Gin', name: 'Negroni' }
function selectMode(next) {
  if (mode.value === next) return
  if (mode.value !== 'type') searches[mode.value] = query.value
  mode.value = next
  query.value = searches[next] || ''
  search()
}
function chooseIngredient(value) {
  mode.value = 'ingredient'
  query.value = value
  search()
}
function search() {
  limit.value = 12
  return catalog.search(mode.value, query.value, kind.value)
}
onUnmounted(catalog.cancel)
onMounted(search)
</script>
<template>
  <section class="cover">
    <div class="cover-copy">
      <h1>The cocktail <br><em>journal.</em></h1>
      <p>Start with what’s in your cabinet. Find a recipe, save your favorites and plan the week.</p>
      <a class="button cover-action" href="#/random">Surprise me <span aria-hidden="true">↗</span></a>
    </div>
    <a class="cover-photo" href="#/recipe/11003" aria-label="Open the Negroni recipe">
      <img src="/negroni.jpg" alt="Negroni in a cut-glass tumbler with an orange wheel" width="700" height="700" fetchpriority="high">
      <span>Negroni <span aria-hidden="true">↗</span></span>
    </a>
  </section>
  <form class="panel finder" @submit.prevent="search">
    <div class="finder-head"><h2>Find a recipe</h2>
      <div class="tabs" role="group" aria-label="Search by">
        <button v-for="[key,label] in [['ingredient','Ingredient'],['name','Name'],['type','Alcohol type']]" :key="key"
          type="button" :aria-pressed="mode === key" @click="selectMode(key)">{{ label }}</button>
      </div>
    </div>
    <div class="search-row">
      <label v-if="mode !== 'type'">{{ mode === 'name' ? 'Cocktail name' : 'Ingredient name' }}
        <input v-model="query" :placeholder="mode === 'name' ? 'Negroni' : 'Gin, vodka or lime'" required maxlength="100">
      </label>
      <label v-else>Alcohol classification<select v-model="kind"><option value="true">Alcoholic</option><option value="false">Alcohol-free</option></select></label>
      <button :disabled="mode !== 'type' && !query.trim()">Search recipes</button>
    </div>
    <div v-if="mode === 'ingredient'" class="pantry"><span>Try</span>
      <button type="button" v-for="term in ['Gin','Whisky','Rum','Tequila','Lime']" :key="term" @click="chooseIngredient(term)">{{ term }}</button>
    </div>
  </form>
  <p v-if="state.status === 'loading'" role="status">Searching TheCocktailDB…</p>
  <p v-if="state.status === 'error'" role="alert">{{ message(state.error) }} <button type="button" @click="search">Try again</button></p>
  <section v-if="state.status === 'ready'" class="results">
    <div class="result-head"><h2>{{ state.title }}</h2><span>{{ state.rows.length }} {{ state.rows.length === 1 ? 'recipe' : 'recipes' }}</span></div>
    <p v-if="state.coverage === 'cached'" role="status">The live catalog is unavailable. Showing previously retrieved recipes. Full details are available for drinks saved on this device.</p>
    <p v-else-if="state.coverage === 'partial'" role="status">Some catalog lookups were unavailable. Showing the matches retrieved so far. <button class="text" @click="search">Retry search</button></p>
    <p v-if="!state.coverage && !state.rows.length" role="status">No matching recipes. Try another ingredient or spelling.</p>
    <RecipeCards v-if="state.rows.length" :recipes="visible" />
    <button v-if="limit < state.rows.length" class="secondary" @click="limit += 12">Show more recipes</button>
    <details v-if="mode === 'ingredient'" class="coverage"><summary>How ingredient search works</summary>
      <p>Results cover matches available from the free catalog. For short lists, SipWise also checks ingredients in recipes found by name and starting letter. Whisky and whiskey include bourbon and Scotch.</p>
    </details>
  </section>
</template>

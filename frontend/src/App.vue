<!-- AI-generated frontend implementation (entire file). -->
<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import Discover from './views/Discover.vue'
import Recipe from './views/Recipe.vue'
import Favorites from './views/Favorites.vue'
import Planner from './views/Planner.vue'
import Journal from './views/Journal.vue'
import Insights from './views/Insights.vue'
import { api } from './api/client'
const nav = [['discover','Discover'],['favorites','Favorites'],['planner','Planner'],['journal','Journal'],['insights','Insights']]
const pages = { discover: Discover, favorites: Favorites, planner: Planner, journal: Journal, insights: Insights, recipe: Recipe, random: Recipe }
const hash = ref(location.hash), status = ref('Connecting…')
const route = computed(() => {
  const [page = 'discover', id, extra] = hash.value.replace(/^#\/?/,'').split('/').filter(Boolean)
  const validId = /^\d{1,12}$/.test(id || '')
  const valid = Object.hasOwn(pages, page) && !extra && (!id || validId && ['recipe','planner','journal'].includes(page)) && (page !== 'recipe' || validId)
  return { page: valid ? page : '', id }
})
function navigate() { hash.value = location.hash; window.scrollTo(0,0) }
onMounted(async () => {
  window.addEventListener('hashchange',navigate)
  try {
    const { data } = await api.get('/health')
    status.value = data.catalog === 'cache_only' ? 'Using the local recipe cache' : 'Local database connected'
  } catch { status.value = 'Local service unavailable' }
})
onBeforeUnmount(() => window.removeEventListener('hashchange',navigate))
</script>
<template>
  <header class="mast"><a href="#/discover" class="brand">SipWise<span>.</span></a>
    <nav aria-label="Main navigation"><a v-for="[key,label] in nav" :key="key" :href="'#/'+key"
      :aria-current="(route.page === key || key === 'discover' && ['recipe','random'].includes(route.page)) ? 'page' : undefined">{{ label }}</a></nav>
  </header>
  <main><component v-if="route.page" :is="pages[route.page]" :key="hash"
    v-bind="route.page === 'random' ? { random: true } : route.id ? { id: route.id } : {}" />
    <section v-else><h1>Page not found</h1><a href="#/discover">Back to Discover</a></section>
  </main>
  <footer><b>SipWise</b><a href="https://www.thecocktaildb.com/" target="_blank" rel="noreferrer">Recipes and photography by TheCocktailDB ↗</a><span>{{ status }}</span></footer>
</template>

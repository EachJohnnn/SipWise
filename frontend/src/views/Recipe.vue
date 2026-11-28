<!-- AI-generated frontend implementation (entire file). -->
<script setup>
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { api, message, alcoholLabel } from '../api/client'
import RecipeImage from '../components/RecipeImage.vue'
const props = defineProps({ id: String, random: Boolean })
const recipe = ref(null), saved = ref(false), known = ref(false)
const background = computed(() => recipe.value?.story || recipe.value?.background_note)
const noteLabels = { related: 'Related cocktail tradition', ingredient: 'Ingredient history', recipe: 'Recipe notes' }
const loading = ref(false), saving = ref(false), error = ref(''), actionError = ref('')
let active = true
onUnmounted(() => { active = false })
async function load() {
  loading.value = true
  error.value = actionError.value = ''
  try {
    const { data } = await api.get(props.random ? '/cocktails/random' : '/cocktails/' + props.id,
      { params: props.random && recipe.value ? { exclude: recipe.value.id } : {} })
    if (!active) return
    recipe.value = data
    known.value = false
    await refreshFavorite()
  } catch (e) { error.value = message(e) }
  finally { loading.value = false }
}
async function refreshFavorite() {
  try {
    const list = await api.get('/favorites')
    saved.value = list.data.some(r => r.id === recipe.value.id)
    known.value = true
    actionError.value = ''
  } catch (e) { actionError.value = message(e) }
}
async function toggle() {
  saving.value = true
  try {
    const path = '/favorites/' + recipe.value.id
    await (saved.value ? api.delete(path) : api.put(path))
    saved.value = !saved.value
    actionError.value = ''
  } catch (e) { actionError.value = message(e) }
  finally { saving.value = false }
}
onMounted(load)
</script>
<template>
  <p v-if="loading" role="status">Loading recipe…</p>
  <p v-if="error" role="alert">{{ error }} <button @click="load">Try again</button></p>
  <article v-if="recipe" class="detail">
    <div class="detail-image"><RecipeImage :src="recipe.image_url" :name="recipe.name" /></div>
    <div class="detail-body"><p class="kicker">{{ recipe.category || 'Category unavailable' }} · {{ alcoholLabel[recipe.alcohol_type] }}</p>
      <h1>{{ recipe.name }}</h1><p>Glass · {{ recipe.glass || 'Unspecified' }}</p>
      <div class="toolbar"><button :disabled="!known || saving || loading" @click="toggle">{{ saved ? 'Remove from favorites' : 'Save to favorites' }}</button>
        <a class="button secondary" :href="'#/planner/' + recipe.id">Add to planner</a>
        <a class="button secondary" :href="'#/journal/' + recipe.id">Log this drink</a>
        <button v-if="random" class="secondary" :disabled="loading || saving" @click="load">Surprise me again</button>
      </div>
      <p v-if="actionError" role="alert">{{ actionError }} <button @click="refreshFavorite">Refresh saved status</button></p>
      <h2>Ingredients & measures</h2><ul class="ingredients"><li v-for="(i,n) in recipe.ingredients" :key="n"><b>{{ i.name }}</b><span>{{ i.measure || 'Measure unspecified' }}</span></li></ul>
      <p v-if="!recipe.ingredients.length">Ingredients unavailable.</p>
      <h2>Method</h2><p class="instructions">{{ recipe.instructions || 'Instructions unavailable.' }}</p>
      <a :href="recipe.recipe_source_url" target="_blank" rel="noreferrer">Recipe and photo · TheCocktailDB ↗</a>
      <section aria-labelledby="background-heading">
        <h2 id="background-heading">Behind the drink</h2>
        <template v-if="background">
          <p class="kicker">{{ recipe.story ? 'Cocktail history' : noteLabels[background.kind] }}</p>
          <h3 v-if="background.title">{{ background.title }}</h3>
          <p>{{ background.summary }}</p>
          <a :href="background.source_url" target="_blank" rel="noreferrer">{{ background.source_title }} ↗</a>
        </template>
        <p v-if="!recipe.story" class="muted">The origin of {{ recipe.name }} is undocumented in our sources.</p>
      </section>
    </div>
  </article>
</template>

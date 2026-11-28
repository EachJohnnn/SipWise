<!-- AI-generated frontend implementation (entire file). -->
<script setup>
import { onMounted, ref } from 'vue'
import { api, message } from '../api/client'
import RecipeCards from '../components/RecipeCards.vue'
const rows = ref([]), busy = ref(true), error = ref(''), removing = ref('')
async function load() {
  busy.value = true
  error.value = ''
  try { rows.value = (await api.get('/favorites')).data }
  catch (e) { error.value = message(e) }
  finally { busy.value = false }
}
async function remove(id) {
  removing.value = id
  try {
    await api.delete('/favorites/' + id)
    rows.value = rows.value.filter(row => row.id !== id)
    error.value = ''
  } catch (e) { error.value = message(e) }
  finally { removing.value = '' }
}
onMounted(load)
</script>
<template>
  <h1>Favorites</h1><p v-if="busy" role="status">Loading favorites…</p>
  <p v-if="error" role="alert">{{ error }} <button @click="load">Try again</button></p>
  <p v-if="!busy && !error && !rows.length" class="empty">Your collection is empty. <a href="#/discover">Browse recipes</a></p>
  <RecipeCards :recipes="rows"><template #default="{ recipe }"><div class="card-actions">
    <a :href="'#/planner/' + recipe.id">Schedule</a>
    <button class="text" :disabled="!!removing" @click="remove(recipe.id)">Remove from favorites</button>
  </div></template></RecipeCards>
</template>

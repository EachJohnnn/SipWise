<!-- AI-generated frontend implementation (entire file). -->
<script setup>
import { computed, onMounted, ref } from 'vue'
import { api, message } from '../api/client'
import { localTime, tags, today, weekday } from '../calendar'
const props = defineProps({ id: String })
const month = ref(today().slice(0,7)), selected = ref(''), rows = ref([])
const choices = ref([]), error = ref(''), busy = ref(false), notice = ref(''), editing = ref(null)
function blank() {
  return { cocktail_id: props.id || '', time: localTime(), servings: 1, rating: '', tags: '', notes: '' }
}
const form = ref(blank())
const visible = computed(() => rows.value.filter(r => !selected.value || localTime(r.consumed_at).startsWith(selected.value)))
const days = computed(() => {
  const [year, m] = month.value.split('-').map(Number)
  return Array.from({ length: new Date(Date.UTC(year,m,0)).getUTCDate() }, (_, i) => month.value + '-' + String(i+1).padStart(2,'0'))
})
const offset = computed(() => (new Date(month.value+'-01T12:00Z').getUTCDay()+6)%7)
const counts = computed(() => {
  const map = {}
  for (const r of rows.value) { const d = localTime(r.consumed_at).slice(0,10); map[d] = (map[d] || 0)+1 }
  return map
})
const options = computed(() => {
  const all = [...choices.value, ...rows.value.map(r => ({ id: r.cocktail_id, name: r.cocktail_name }))]
  return [...new Map(all.map(r => [r.id,r])).values()]
})
async function run(fn) {
  busy.value = true; error.value = notice.value = ''
  try { await fn() } catch (e) { error.value = message(e) } finally { busy.value = false }
}
async function reload(value = month.value) {
  const { data } = await api.get('/logs',{ params: { month: value } })
  rows.value = data; month.value = value; selected.value = ''
}
function load() {
  return run(async () => {
    await reload()
    choices.value = (await api.get('/favorites')).data
    if (props.id) choices.value.push((await api.get('/cocktails/' + props.id)).data)
  })
}
function edit(r) {
  editing.value = r.id
  form.value = { cocktail_id: r.cocktail_id, time: localTime(r.consumed_at),
    servings: r.servings, rating: r.rating ?? '', tags: r.flavor_tags.join(', '), notes: r.notes || '' }
}
function reset() { editing.value = null; form.value = blank() }
function save() {
  return run(async () => {
    const f = form.value
    const payload = { cocktail_id: f.cocktail_id, consumed_at: f.time+':00+08:00', servings: f.servings,
      rating: f.rating || null, flavor_tags: tags(f.tags), notes: f.notes || null }
    if (editing.value) await api.patch('/logs/'+editing.value,payload)
    else await api.post('/logs',payload)
    reset()
    await reload(f.time.slice(0,7)); notice.value = 'Journal entry saved.'
  })
}
function remove(id) {
  return run(async () => {
    await api.delete('/logs/'+id)
    if (editing.value === id) reset()
    await reload(); notice.value = 'Journal entry deleted.'
  })
}
onMounted(load)
</script>
<template>
  <h1>Journal</h1><p v-if="busy" role="status">Updating journal…</p>
  <p v-if="error" role="alert">{{ error }} <button @click="load">Try again</button></p><p v-if="notice" role="status">{{ notice }}</p>
  <fieldset class="page-fields" :disabled="busy">
    <label>Journal month<input type="month" :value="month" @change="$event.target.value && run(() => reload($event.target.value))"></label>
    <div class="calendar-grid"><b v-for="d in weekday" :key="d">{{ d }}</b><span v-for="n in offset" :key="'b'+n"></span>
      <button v-for="d in days" :key="d" class="cal-day" :aria-pressed="selected === d" @click="selected = selected === d ? '' : d">
        {{ Number(d.slice(-2)) }}<small v-if="counts[d]">{{ counts[d] }} entries</small>
      </button></div>
    <h2>Entries for {{ selected || month }}</h2>
    <button v-if="selected" class="text" @click="selected=''">Show entire month</button>
    <p v-if="!visible.length && !busy && !error">No entries for this period.</p>
    <ul class="records"><li v-for="r in visible" :key="r.id"><a :href="'#/recipe/'+r.cocktail_id">{{ r.cocktail_name }}</a>
      <span>{{ localTime(r.consumed_at).replace('T',' ') }} · {{ r.servings }} servings · {{ r.rating ? r.rating+'/5' : 'Unrated' }}</span>
      <p v-if="r.flavor_tags.length || r.notes">{{ r.flavor_tags.join(' · ') }} {{ r.notes }}</p>
      <button class="text" @click="edit(r)">Edit</button><button class="text" @click="remove(r.id)">Delete</button></li></ul>
    <form class="panel" @submit.prevent="save"><h2>{{ editing ? 'Edit entry' : 'Log a drink' }}</h2>
      <div class="form-grid"><label>Recipe<select v-model="form.cocktail_id" required><option value="">Choose a recipe</option>
        <option v-for="r in options" :key="r.id" :value="r.id">{{ r.name }}</option></select></label>
        <label>Date and time (Shanghai)<input v-model="form.time" type="datetime-local" required></label>
        <label>Servings<input type="number" v-model.number="form.servings" min="0.001" max="1000" step="any" required></label>
        <label>Rating (optional)<select v-model.number="form.rating"><option value="">Unrated</option><option v-for="n in 5" :value="n" :key="n">{{ n }}/5</option></select></label>
        <label>Flavor tags<input v-model="form.tags" placeholder="citrus, herbal"></label>
        <label>Notes<input v-model="form.notes" maxlength="1000"></label></div>
      <p v-if="!options.length">Open a <a href="#/discover">recipe</a> and select Log this drink, or save a favorite first.</p>
      <button :disabled="!form.cocktail_id">Save entry</button> <button v-if="editing" type="button" class="secondary" @click="reset">Cancel edit</button>
    </form>
  </fieldset>
</template>

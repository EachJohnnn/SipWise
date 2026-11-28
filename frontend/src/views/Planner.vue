<!-- AI-generated frontend implementation (entire file). -->
<script setup>
import { computed, onMounted, ref } from 'vue'
import { api, message } from '../api/client'
import { monday, shift, tags, today, weekday } from '../calendar'
const props = defineProps({ id: String })
const week = ref(monday(today())), date = ref(today()), target = ref(props.id || '')
const provider = ref(null)
const prefs = ref(null), textPrefs = ref({}), favorites = ref([]), incoming = ref(null)
const saved = ref(null), draft = ref(null), choices = ref({}), busy = ref(true)
const error = ref(''), notice = ref(''), ready = ref(false)
const days = computed(() => weekday.map((label, i) => ({ label, date: shift(week.value, i) })))
const manual = computed(() => {
  const all = [incoming.value, ...favorites.value, ...(draft.value?.candidates || [])].filter(Boolean)
  return [...new Map(all.map(r => [r.id, r])).values()]
})
const tagFields = [['preferred_flavors','Favorite flavors'],['available_ingredients','Ingredients on hand'],['disliked_ingredients','Ingredients to exclude']]
function setPrefs(value) {
  prefs.value = { ...value }
  textPrefs.value = Object.fromEntries(tagFields.map(([key]) => [key, value[key].join(', ')]))
}
async function run(action) {
  if (busy.value) return
  busy.value = true
  error.value = notice.value = ''
  try { await action() } catch (e) { error.value = message(e) }
  finally { busy.value = false }
}
async function load() {
  ready.value = false
  busy.value = false
  await run(async () => {
    const [p, f, w, selected] = await Promise.all([api.get('/preferences'), api.get('/favorites'),
      api.get('/plans', { params: { week: week.value } }),
      props.id ? api.get('/cocktails/' + props.id) : Promise.resolve({ data: null })])
    setPrefs(p.data); favorites.value = f.data; saved.value = w.data; incoming.value = selected.data
    ready.value = true
  })
}
function selectWeek(day) {
  if (!day) return
  const next = monday(day)
  run(async () => {
    const { data } = await api.get('/plans', { params: { week: next } })
    week.value = next; date.value = day; saved.value = data; draft.value = null
  })
}
function savePrefs() {
  return run(async () => {
    const payload = { ...prefs.value, max_kcal_per_drink: prefs.value.max_kcal_per_drink || null }
    for (const [key] of tagFields) payload[key] = tags(textPrefs.value[key])
    setPrefs((await api.put('/preferences', payload)).data)
    draft.value = null
    notice.value = 'Preferences saved.'
  })
}
function setDay(day, id) {
  return run(async () => {
    saved.value = (await api.put('/plans/days/' + day, { cocktail_id: id })).data
    draft.value = null; notice.value = 'Updated the plan for ' + day + '.'
  })
}
function generate() {
  return run(async () => {
    const { data } = await api.post('/plans/generate', { week_start: week.value })
    draft.value = data
    choices.value = Object.fromEntries(days.value.map(d => [d.date, data.items.find(i => i.date === d.date)?.cocktail_id || '']))
  })
}
function saveDraft() {
  return run(async () => {
    const items = days.value.map(day => {
      const id = choices.value[day.date] || null
      const r = draft.value.candidates.find(c => c.id === id)
      const original = draft.value.items.find(i => i.date === day.date && i.cocktail_id === id)
      return { date: day.date, cocktail_id: id, reason: original?.reason || null,
        type: r ? (r.alcohol_type === 'alcoholic' ? 'cocktail' : 'alcohol_free') : 'no_drink' }
    })
    saved.value = (await api.post('/plans', { draft_id: draft.value.draft_id, week_start: week.value, items })).data
    draft.value = null; notice.value = 'Weekly plan saved.'
  })
}
onMounted(() => {
  load()
  api.get('/plans/provider').then(({ data }) => { provider.value = data.configured })
    .catch(() => { provider.value = null })
})
</script>
<template>
  <h1>Weekly planner</h1>
  <p v-if="busy" role="status">Updating your planner…</p>
  <p v-if="error" role="alert">{{ error }} <button v-if="!ready" @click="load">Try again</button></p>
  <p v-if="notice" role="status">{{ notice }}</p>
  <fieldset v-if="ready" :disabled="busy" class="page-fields">
    <div class="toolbar"><button class="secondary" @click="selectWeek(shift(week,-7))">Previous week</button>
      <label>Choose a date<input type="date" :value="date" @change="selectWeek($event.target.value)"></label>
      <button class="secondary" @click="selectWeek(shift(week,7))">Next week</button></div>
    <h2>Week of {{ week }}</h2>
    <ul class="week-list"><li v-for="(day,i) in days" :key="day.date"><span><b>{{ day.label }}</b> <small>{{ day.date.slice(5) }}</small></span>
      <template v-if="saved?.items[i]?.cocktail_id"><a :href="'#/recipe/' + saved.items[i].cocktail_id">{{ saved.items[i].cocktail_name }}</a>
        <button class="text" :aria-label="'Remove the plan for ' + day.date" @click="setDay(day.date,null)">Remove</button></template>
      <span v-else class="muted">No drink scheduled</span>
      <small v-if="saved?.items[i]?.reason">{{ saved.items[i].reason }}</small>
    </li></ul>
    <div class="planner-forms"><form class="panel" @submit.prevent="setDay(date,target)"><h2>Schedule a drink</h2>
      <div class="form-grid"><label>Date<select v-model="date"><option v-for="d in days" :key="d.date" :value="d.date">{{ d.date }} {{ d.label }}</option></select></label>
        <label>Recipe<select v-model="target" required><option value="">Select a recipe</option><option v-for="r in manual" :key="r.id" :value="r.id">{{ r.name }}</option></select></label></div>
      <p v-if="!manual.length">Choose a drink from <a href="#/discover">Discover</a> or <a href="#/favorites">Favorites</a>, or generate suggestions below.</p>
      <p>Saving replaces the drink on that date. Your weekly limit for alcoholic drinks is {{ prefs.max_alcoholic_drink_days }} days.</p>
      <button :disabled="!target">Save day</button>
    </form>
    <form class="panel" @submit.prevent="savePrefs"><h2>Planning preferences</h2><div class="form-grid">
      <label v-for="[k,label] in tagFields" :key="k">{{ label }} (comma-separated)<input v-model="textPrefs[k]" placeholder="e.g. gin, lime"></label>
      <label>Maximum days with alcohol per week<input v-model.number="prefs.max_alcoholic_drink_days" type="number" required min="0" max="7" step="1"></label>
      <label>Maximum kcal per drink (optional)<input v-model.number="prefs.max_kcal_per_drink" type="number" min="1" step="1"></label>
      <label class="check"><input type="checkbox" v-model="prefs.prefer_non_alcoholic">Prefer alcohol-free drinks</label></div>
      <button>Save preferences</button>
    </form>
    </div>
    <section class="panel suggestions"><h2>Plan suggestions</h2><p>Generate suggestions using your saved preferences. Saving the draft replaces all seven days shown above.</p>
      <details class="provider-help">
        <summary>{{ provider === true ? 'Model configured' : provider === false ? 'Rule-based planner · Connect a model' : 'Model configuration' }}</summary>
        <p>Preferences are saved locally. To generate an AI draft, set <code>SIPWISE_LLM_BASE_URL</code> and <code>SIPWISE_LLM_MODEL</code> in <code>backend/.env</code>. Add <code>SIPWISE_LLM_API_KEY</code> if your provider requires one. Restart FastAPI, then generate a draft to test the connection.</p>
      </details>
      <button @click="generate">Generate weekly draft</button>
      <template v-if="draft"><h3>{{ draft.status === 'draft' ? 'AI draft' : 'Rule-ranked suggestions' }}</h3>
        <p v-if="draft.message" role="status">{{ draft.message }}</p>
        <ol v-if="draft.candidates.length" class="candidate-links"><li v-for="c in draft.candidates" :key="c.id"><a :href="'#/recipe/' + c.id" target="_blank" rel="noreferrer">{{ c.name }}</a></li></ol>
        <div class="week-list"><label v-for="d in days" :key="d.date">{{ d.label }} · {{ d.date }}
          <select v-model="choices[d.date]"><option value="">No drink scheduled</option><option v-for="r in draft.candidates" :key="r.id" :value="r.id">{{ r.name }}</option></select>
          <small v-if="draft.items.find(i => i.date === d.date && i.cocktail_id === choices[d.date])?.reason">{{ draft.items.find(i => i.date === d.date).reason }}</small>
        </label></div><button @click="saveDraft">Confirm weekly plan</button>
      </template>
    </section>
  </fieldset>
</template>

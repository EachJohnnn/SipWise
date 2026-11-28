<!-- AI-generated frontend implementation (entire file). -->
<script setup>
import { defineAsyncComponent, onMounted, ref } from 'vue'
import { api, message } from '../api/client'
import { today, monday } from '../calendar'
const FlavorChart = defineAsyncComponent(() => import('../components/FlavorChart.vue'))
const month = ref(today().slice(0,7)), stats = ref(null), recent = ref([]), suggested = ref([])
const busy = ref(false), error = ref('')
async function load() {
  busy.value = true; error.value = ''; stats.value = null
  try {
    const [s, logs, plan] = await Promise.all([api.get('/stats/summary',{params:{month:month.value}}),
      api.get('/logs',{params:{month:month.value}}), api.get('/plans',{params:{week:monday(today())}})])
    stats.value = s.data; recent.value = logs.data.slice(0,3)
    suggested.value = (plan.data?.items || []).filter(i => i.date >= today() && i.cocktail_id)
  } catch (e) { error.value = message(e) }
  finally { busy.value = false }
}
onMounted(load)
</script>
<template>
  <h1>Tasting insights</h1>
  <label>Reporting month<input type="month" v-model="month" :disabled="busy" @change="month && load()"></label>
  <p v-if="busy" role="status">Loading tasting statistics…</p>
  <p v-if="error" role="alert">{{ error }} <button @click="load">Try again</button></p>
  <template v-if="stats">
    <div class="metrics"><div><small>Journal entries</small><strong>{{ stats.log_count }}</strong></div>
      <div><small>Estimated energy</small><strong>{{ stats.estimated_kcal === null ? 'Unknown' : stats.estimated_kcal+' kcal' }}</strong><small>Coverage: {{ stats.estimated_kcal_log_count }}/{{ stats.log_count }}</small></div>
      <div><small>Estimated pure alcohol</small><strong>{{ stats.estimated_alcohol_grams === null ? 'Unknown' : stats.estimated_alcohol_grams+' g' }}</strong><small>Coverage: {{ stats.estimated_alcohol_log_count }}/{{ stats.log_count }}</small></div>
    </div>
    <p class="muted">Totals include entries with known measures and reference values. Brands, serving sizes and pours can change the estimate.</p>
    <section class="panel"><h2>Flavor profile</h2>
      <template v-if="stats.flavors.length"><FlavorChart :rows="stats.flavors" /><p>{{ stats.flavors.map(f=>f.tag+' · '+f.count+' entries').join(' · ') }}</p></template>
      <p v-else>Add flavor tags to a journal entry to see how often each one appears.</p>
    </section>
    <div class="insight-columns"><section class="panel"><h2>Recent entries this month</h2><ul><li v-for="r in recent" :key="r.id"><a :href="'#/recipe/'+r.cocktail_id">{{ r.cocktail_name }}</a> · {{ r.servings }} servings</li></ul>
      <p v-if="!recent.length">Your journal is empty. <a href="#/journal">Open journal</a></p></section>
    <section class="panel"><h2>Coming up this week</h2><ul><li v-for="i in suggested" :key="i.date">{{ i.date }} · <a :href="'#/recipe/'+i.cocktail_id">{{ i.cocktail_name }}</a></li></ul>
      <p v-if="!suggested.length">No upcoming drinks this week. <a href="#/planner">Open planner</a></p></section></div>
  </template>
</template>

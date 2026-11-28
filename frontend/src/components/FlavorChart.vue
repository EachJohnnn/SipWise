<!-- AI-generated frontend implementation (entire file). -->
<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init, use } from 'echarts/core'
import { BarChart } from 'echarts/charts'
import { GridComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
use([BarChart, GridComponent, CanvasRenderer])
const props = defineProps({ rows: Array })
const canvas = ref(null)
let chart, observer
function render() {
  if (!chart) return
  const rows = props.rows.slice(0,10).reverse()
  chart.setOption({ animation: false, grid: { left: 85, top: 8, bottom: 24, right: 24 },
    xAxis: { type: 'value', minInterval: 1 }, yAxis: { type: 'category', data: rows.map(r=>r.tag) },
    series: [{ type: 'bar', data: rows.map(r=>r.count), itemStyle: { color: '#74404b' } }]
  })
}
onMounted(() => {
  chart = init(canvas.value)
  render()
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(canvas.value)
})
watch(() => props.rows, () => nextTick(render))
onBeforeUnmount(() => { observer?.disconnect(); chart?.dispose(); chart = null })
</script>
<template><div ref="canvas" class="chart" aria-hidden="true"></div></template>

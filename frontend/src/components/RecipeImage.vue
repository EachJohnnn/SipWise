<!-- AI-generated frontend implementation (entire file). -->
<script setup>
import { ref, watch } from 'vue'
const props = defineProps({ src: String, name: String })
const failed = ref(false)
watch(() => props.src, () => { failed.value = false })
</script>
<template>
  <img v-if="src && !failed" :src="src" :alt="name" loading="lazy" decoding="async" @error="failed = true">
  <span v-else class="image-placeholder" role="img" :aria-label="name + ' image unavailable'">Image unavailable</span>
</template>

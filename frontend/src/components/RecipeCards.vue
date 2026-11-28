<!-- AI-generated frontend implementation (entire file). -->
<script setup>
import RecipeImage from './RecipeImage.vue'
import { alcoholLabel } from '../api/client'
defineProps({ recipes: Array })
</script>
<template>
  <ul class="cards">
    <li v-for="r in recipes" :key="r.id">
      <a class="card" :href="'#/recipe/' + r.id">
        <span class="card-visual"><RecipeImage :src="r.image_url" :name="r.name" /></span>
        <span class="card-body"><small>{{ r.alcohol_type === 'unknown' ? 'Recipe' : alcoholLabel[r.alcohol_type] }}</small><strong>{{ r.name }}</strong></span>
      </a>
      <slot :recipe="r" />
    </li>
  </ul>
</template>

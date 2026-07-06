<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()

onMounted(() => {
  void router.replace('/importation')
})
</script>

<template>
  <div class="sr-only" aria-live="polite">
    Redirection vers la page Collecte des besoins.
  </div>
</template>

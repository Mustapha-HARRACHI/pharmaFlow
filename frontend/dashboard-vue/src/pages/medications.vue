<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()

onMounted(() => {
  router.replace('/articles')
})
</script>

<template>
  <div class="p-4 text-sm text-dimmed">
    Redirecting to Articles...
  </div>
</template>

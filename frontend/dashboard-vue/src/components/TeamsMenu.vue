<script setup lang="ts">
const props = defineProps<{
  collapsed?: boolean
}>()
</script>

<style scoped>
.logo-main {
  color: color-mix(in oklab, var(--ui-primary) 72%, black);
}

.logo-accent {
  color: var(--ui-primary);
}

.dark .logo-main {
  color: color-mix(in oklab, var(--ui-primary) 78%, white);
}
</style>

<template>
  <div
    :class="[
      'px-4 py-3 flex items-center select-none',
      props.collapsed ? 'justify-center' : 'justify-start'
    ]"
  >
    <span
      v-if="!props.collapsed"
      class="font-bold text-2xl"
      style="font-family: 'Poppins', sans-serif;"
    >
      <span class="logo-main">pharma</span><span class="logo-accent">Flow</span>
    </span>
  </div>
</template>

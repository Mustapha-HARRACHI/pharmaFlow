<script setup lang="ts">
const props = defineProps<{
  collapsed?: boolean
}>()
</script>

<template>
  <div
    :class="[
      'px-4 py-3 flex items-center select-none',
      props.collapsed ? 'justify-center' : 'justify-start'
    ]"
  >
    <span
      v-if="props.collapsed"
      class="font-bold text-xl"
      style="font-family: 'Poppins', sans-serif; color: #0A2F73;"
    >
      p
    </span>
    <span
      v-else
      class="font-bold text-2xl"
      style="font-family: 'Poppins', sans-serif;"
    >
      <span class="text-[#0A2F73]">pharma</span><span class="text-[#49A3F0]">Flow</span>
    </span>
  </div>
</template>

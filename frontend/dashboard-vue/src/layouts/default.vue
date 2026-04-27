<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import type { NavigationMenuItem } from '@nuxt/ui'

const route = useRoute()

const open = ref(false)

const links = [[{
  label: 'Home',
  icon: 'i-lucide-house',
  to: '/',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Inbox',
  icon: 'i-lucide-inbox',
  to: '/inbox',
  badge: '4',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Medications',
  icon: 'i-lucide-pill',
  to: '/medications',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Data & Models',
  icon: 'i-lucide-database',
  to: '/data-models',
  type: 'trigger',
  children: [{
    label: 'Import',
    to: '/data-models/import',
    onSelect: () => {
      open.value = false
    }
  }, {
    label: 'Export',
    to: '/data-models/export',
    onSelect: () => {
      open.value = false
    }
  }]
}, {
  label: 'Alerts',
  icon: 'i-lucide-bell',
  to: '/alerts',
  type: 'trigger',
  children: [{
    label: 'Shortage Risk',
    to: '/alerts/shortage-risk',
    onSelect: () => {
      open.value = false
    }
  }, {
    label: 'Expiration Risk',
    to: '/alerts/expiration-risk',
    onSelect: () => {
      open.value = false
    }
  }]
}, {
  label: 'Replenishment',
  icon: 'i-lucide-refresh-ccw',
  to: '/replenishment',
  type: 'trigger',
  children: [{
    label: 'Safety Stock',
    to: '/replenishment/safety-stock',
    onSelect: () => {
      open.value = false
    }
  }, {
    label: 'Reorder Point',
    to: '/replenishment/reorder-point',
    onSelect: () => {
      open.value = false
    }
  }]
}, {
  label: 'Settings',
  to: '/settings',
  icon: 'i-lucide-settings',
  // defaultOpen: true,
  type: 'trigger',
  children: [{
    label: 'Profile',
    to: '/settings',
    exact: true,
    onSelect: () => {
      open.value = false
    }
  }, {
    label: 'Members',
    to: '/settings/members',
    onSelect: () => {
      open.value = false
    }
  }, {
    label: 'Notifications',
    to: '/settings/notifications',
    onSelect: () => {
      open.value = false
    }
  }, {
    label: 'Security',
    to: '/settings/security',
    onSelect: () => {
      open.value = false
    }
  }]
}], [{
  label: 'Feedback',
  icon: 'i-lucide-message-circle',
  to: 'https://github.com/nuxt-ui-templates/dashboard-vue',
  target: '_blank'
}, {
  label: 'Help & Support',
  icon: 'i-lucide-info',
  to: 'https://github.com/nuxt/ui',
  target: '_blank'
}]] satisfies NavigationMenuItem[][]

const groups = computed(() => [{
  id: 'links',
  label: 'Go to',
  items: links.flat()
}, {
  id: 'code',
  label: 'Code',
  items: [{
    id: 'source',
    label: 'View page source',
    icon: 'simple-icons:github',
    to: `https://github.com/nuxt-ui-templates/dashboard-vue/blob/main/src/pages${route.path === '/' ? '/index' : route.path}.vue`,
    target: '_blank'
  }]
}])
</script>

<template>
  <UDashboardGroup unit="rem" storage="local">
    <UDashboardSidebar
      id="default"
      v-model:open="open"
      collapsible
      resizable
      class="bg-elevated/25"
      :ui="{ footer: 'lg:border-t lg:border-default' }"
    >
      <template #header="{ collapsed }">
        <TeamsMenu :collapsed="collapsed" />
      </template>

      <template #default="{ collapsed }">
        <UDashboardSearchButton :collapsed="collapsed" class="bg-transparent ring-default" />

        <UNavigationMenu
          :collapsed="collapsed"
          :items="links[0]"
          orientation="vertical"
          tooltip
          popover
        />

        <UNavigationMenu
          :collapsed="collapsed"
          :items="links[1]"
          orientation="vertical"
          tooltip
          class="mt-auto"
        />
      </template>

      <template #footer="{ collapsed }">
        <UserMenu :collapsed="collapsed" />
      </template>
    </UDashboardSidebar>

    <UDashboardSearch :groups="groups" />

    <RouterView />

    <NotificationsSlideover />
  </UDashboardGroup>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { NavigationMenuItem } from '@nuxt/ui'

import { useAuth } from '../composables/useAuth'
import { canAccessAdminUsers, canAccessTraceability } from '../utils/permissions'

const auth = useAuth()
const links = computed<NavigationMenuItem[][]>(() => {
  const items: NavigationMenuItem[] = [{
    label: 'Profil',
    icon: 'i-lucide-user',
    to: '/settings',
    exact: true
  }]

  if (canAccessAdminUsers(auth.user.value)) {
    items.push({
      label: 'Utilisateurs',
      icon: 'i-lucide-users',
      to: '/settings/members'
    })
  }

  items.push({
    label: 'Configuration',
    icon: 'i-lucide-sliders-horizontal',
    to: '/settings/configuration'
  }, {
    label: 'Notifications',
    icon: 'i-lucide-bell',
    to: '/settings/notifications'
  })

  if (canAccessAdminUsers(auth.user.value)) {
    items.push({
      label: 'Sécurité',
      icon: 'i-lucide-shield',
      to: '/settings/security'
    })
  }

  if (canAccessTraceability(auth.user.value)) {
    items.push({
      label: 'Traçabilité',
      icon: 'i-lucide-clipboard-list',
      to: '/settings/audit-logs'
    })
  }

  return [items]
})
</script>

<template>
  <UDashboardPanel id="settings" :ui="{ body: 'lg:py-12' }">
    <template #header>
      <UDashboardNavbar title="Administration" class="select-none">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>

      <UDashboardToolbar class="select-none">
        <!-- NOTE: The `-mx-1` class is used to align with the `DashboardSidebarCollapse` button here. -->
        <UNavigationMenu :items="links" highlight class="-mx-1 flex-1" />
      </UDashboardToolbar>
    </template>

    <template #body>
      <div class="flex w-full max-w-6xl flex-col gap-4 sm:gap-6 lg:gap-12 mx-auto">
        <RouterView />
      </div>
    </template>
  </UDashboardPanel>
</template>

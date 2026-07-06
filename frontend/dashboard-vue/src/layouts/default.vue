<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { NavigationMenuItem } from '@nuxt/ui'

import { useAuth } from '../composables/useAuth'
import { useDataAvailability } from '../composables/useDataAvailability'
import { canAccessAdminUsers, canAccessTraceability } from '../utils/permissions'

const open = ref(false)
const sidebarCollapsed = ref(true)
const auth = useAuth()
const { hasArticles, hasConsommations, refreshDataAvailability } = useDataAvailability()

function closeSidebar(): void {
  open.value = false
}

function pageItem(label: string, icon: string, to: string): NavigationMenuItem {
  return {
    label,
    icon,
    to,
    onSelect: closeSidebar
  }
}

const homeLink = pageItem('Tableau de bord', 'i-lucide-house', '/')
const articlesLink = pageItem('Référentiel articles', 'i-lucide-pill', '/articles')
const importLink = pageItem('Collecte des besoins', 'i-lucide-file-up', '/importation')
const risksLink = pageItem('Risques & Alertes', 'i-lucide-triangle-alert', '/alerts')
const settingsLink = computed<NavigationMenuItem>(() => {
  const children: NavigationMenuItem[] = [{
    label: 'Profil',
    to: '/settings',
    exact: true,
    onSelect: closeSidebar
  }]

  if (canAccessAdminUsers(auth.user.value)) {
    children.push({
      label: 'Utilisateurs',
      to: '/settings/members',
      onSelect: closeSidebar
    })
  }

  children.push({
    label: 'Configuration',
    to: '/settings/configuration',
    onSelect: closeSidebar
  }, {
    label: 'Notifications',
    to: '/settings/notifications',
    onSelect: closeSidebar
  })

  if (canAccessAdminUsers(auth.user.value)) {
    children.push({
      label: 'Sécurité',
      to: '/settings/security',
      onSelect: closeSidebar
    })
  }

  if (canAccessTraceability(auth.user.value)) {
    children.push({
      label: 'Traçabilité',
      to: '/settings/audit-logs',
      onSelect: closeSidebar
    })
  }

  return {
    label: 'Administration',
    to: '/settings',
    icon: 'i-lucide-settings',
    type: 'trigger',
    children
  }
})

const links = computed<NavigationMenuItem[][]>(() => {
  const primaryLinks: NavigationMenuItem[] = []

  if (hasArticles.value || hasConsommations.value) {
    primaryLinks.push(homeLink)
  }

  if (hasArticles.value) {
    primaryLinks.push(articlesLink)
  }

  primaryLinks.push(importLink)

  if (hasArticles.value && hasConsommations.value) {
    primaryLinks.push(risksLink)
  }

  primaryLinks.push(settingsLink.value)

  return [primaryLinks]
})

const groups = computed(() => [{
  id: 'links',
  label: 'Aller à',
  items: links.value.flat().map((item) => ({
    label: typeof item.label === 'string' ? item.label : '',
    icon: item.icon,
    to: item.to
  }))
}])

onMounted(refreshDataAvailability)
</script>

<template>
  <UDashboardGroup unit="rem" storage="local">
    <UDashboardSidebar
      id="default"
      v-model:open="open"
      v-model:collapsed="sidebarCollapsed"
      collapsible
      resizable
      class="bg-elevated/25"
      :ui="{ footer: 'lg:border-t lg:border-default' }"
    >
      <template #header="{ collapsed }">
        <TeamsMenu :collapsed="collapsed" />
      </template>

      <template #default="{ collapsed }">
        <UDashboardSearchButton
          :collapsed="collapsed"
          label="Rechercher..."
          class="bg-transparent ring-default"
        />

        <UNavigationMenu
          :collapsed="collapsed"
          :items="links[0]"
          orientation="vertical"
          tooltip
          popover
        />
      </template>

      <template #footer="{ collapsed }">
        <UserMenu :collapsed="collapsed" />
      </template>
    </UDashboardSidebar>

    <UDashboardSearch
      :groups="groups"
      placeholder="Rechercher une page..."
    />

    <RouterView />

    <NotificationsSlideover />
  </UDashboardGroup>
</template>

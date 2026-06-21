<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { NavigationMenuItem } from '@nuxt/ui'

import { useDataAvailability } from '../composables/useDataAvailability'

const open = ref(false)
const sidebarCollapsed = ref(true)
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

const homeLink = pageItem('Accueil', 'i-lucide-house', '/')
const articlesLink = pageItem('Articles', 'i-lucide-pill', '/articles')
const importLink = pageItem('Importation', 'i-lucide-file-up', '/import-export')
const risksLink = pageItem('Risques', 'i-lucide-triangle-alert', '/alerts')
const settingsLink: NavigationMenuItem = {
  label: 'Paramètres',
  to: '/settings',
  icon: 'i-lucide-settings',
  type: 'trigger',
  children: [{
    label: 'Profil',
    to: '/settings',
    exact: true,
    onSelect: closeSidebar
  }, {
    label: 'Utilisateurs',
    to: '/settings/members',
    onSelect: closeSidebar
  }, {
    label: 'Notifications',
    to: '/settings/notifications',
    onSelect: closeSidebar
  }, {
    label: 'Sécurité',
    to: '/settings/security',
    onSelect: closeSidebar
  }]
}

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

  primaryLinks.push(settingsLink)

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

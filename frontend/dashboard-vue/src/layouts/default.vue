<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import type { NavigationMenuItem } from '@nuxt/ui'

const route = useRoute()

const open = ref(false)
const sidebarCollapsed = ref(true)

const links = [[{
  label: 'Accueil',
  icon: 'i-lucide-house',
  to: '/',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Articles',
  icon: 'i-lucide-pill',
  to: '/articles',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Import / Export',
  icon: 'i-lucide-file-up',
  to: '/import-export',
  onSelect: () => {
    open.value = false
  }
}, {
  label: 'Alertes',
  icon: 'i-lucide-bell',
  to: '/alerts/',
  type: 'trigger',
  children: [{
    label: 'Risque de rupture',
    to: '/alerts/shortage-risk',
    onSelect: () => {
      open.value = false
    }
  }, {
    label: 'Risque de péremption',
    to: '/alerts/expiration-risk',
    onSelect: () => {
      open.value = false
    }
  }]
}, {
  label: 'Réapprovisionnement',
  icon: 'i-lucide-refresh-ccw',
  to: '/replenishment/',
  type: 'trigger',
  children: [{
    label: 'Stock de sécurité',
    to: '/replenishment/safety-stock',
    onSelect: () => {
      open.value = false
    }
  }, {
    label: 'Point de commande',
    to: '/replenishment/reorder-point',
    onSelect: () => {
      open.value = false
    }
  }]
}, {
  label: 'Paramètres',
  to: '/settings',
  icon: 'i-lucide-settings',
  type: 'trigger',
  children: [{
    label: 'Profil',
    to: '/settings',
    exact: true,
    onSelect: () => {
      open.value = false
    }
  }, {
    label: 'Membres',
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
    label: 'Sécurité',
    to: '/settings/security',
    onSelect: () => {
      open.value = false
    }
  }]
}], [{
  label: 'Retour',
  icon: 'i-lucide-message-circle',
  to: 'https://github.com/nuxt-ui-templates/dashboard-vue',
  target: '_blank'
}, {
  label: 'Aide et support',
  icon: 'i-lucide-info',
  to: 'https://github.com/nuxt/ui',
  target: '_blank'
}]] satisfies NavigationMenuItem[][]

const groups = computed(() => [{
  id: 'links',
  label: 'Aller à',
  items: links.flat()
}, {
  id: 'code',
  label: 'Code',
  items: [{
    id: 'source',
    label: 'Voir le code source de la page',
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

    <UDashboardSearch
      :groups="groups"
      placeholder="Rechercher une page..."
    />

    <RouterView />

    <NotificationsSlideover />
  </UDashboardGroup>
</template>
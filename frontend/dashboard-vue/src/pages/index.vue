<script setup lang="ts">
import { useDashboard } from '../composables/useDashboard'

interface DashboardPreviewCard {
  title: string
  value: string
  description: string
  icon: string
}

interface DashboardModule {
  title: string
  description: string
  icon: string
}

const { isNotificationsSlideoverOpen } = useDashboard()

const previewCards: DashboardPreviewCard[] = [
  {
    title: 'Articles',
    value: 'À connecter',
    description: 'Référentiel logique des articles normalisés.',
    icon: 'i-lucide-package'
  },
  {
    title: 'Commercials',
    value: 'À connecter',
    description: 'Articles commerciaux importés depuis le SIH.',
    icon: 'i-lucide-tags'
  },
  {
    title: 'Consommations',
    value: 'À connecter',
    description: 'Quantités agrégées par article et par date.',
    icon: 'i-lucide-activity'
  },
  {
    title: 'Audit logs',
    value: 'À connecter',
    description: "Historique des imports et actions utilisateur.",
    icon: 'i-lucide-clipboard-list'
  }
]

const plannedModules: DashboardModule[] = [
  {
    title: 'Suivi des stocks',
    description: 'Indicateurs issus des tables articles et commercials.',
    icon: 'i-lucide-warehouse'
  },
  {
    title: 'Historique des imports',
    description: 'Synthèse alimentée par les entrées audit_logs.',
    icon: 'i-lucide-history'
  },
  {
    title: 'Consommation hospitalière',
    description: 'Tendances calculées depuis la table consommations.',
    icon: 'i-lucide-chart-line'
  }
]
</script>

<template>
  <UDashboardPanel id="home">
    <template #header>
      <UDashboardNavbar title="Tableau de bord" :ui="{ right: 'gap-2' }">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>

        <template #right>
          <UTooltip text="Notifications" :shortcuts="['N']">
            <UButton
              color="neutral"
              variant="ghost"
              square
              @click="isNotificationsSlideoverOpen = true"
            >
              <UChip color="error" inset>
                <UIcon name="i-lucide-bell" class="size-5 shrink-0" />
              </UChip>
            </UButton>
          </UTooltip>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-6">
        <UCard class="bg-primary/5">
          <div class="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div class="max-w-3xl">
              <div class="mb-3 inline-flex items-center gap-2 rounded-full bg-primary/10 px-3 py-1 text-xs font-semibold text-primary">
                <UIcon name="i-lucide-layout-dashboard" class="size-4" />
                Tableau de bord en préparation
              </div>
              <h1 class="text-2xl font-semibold text-highlighted">
                Les statistiques seront connectées après finalisation des endpoints dashboard.
              </h1>
              <p class="mt-3 text-sm text-muted">
                Les données affichées ici seront alimentées par les tables articles, commercials, consommations et audit_logs.
              </p>
            </div>
            <UButton
              label="Ouvrir Import / Export"
              icon="i-lucide-upload"
              to="/import-export"
            />
          </div>
        </UCard>

        <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <UCard
            v-for="card in previewCards"
            :key="card.title"
          >
            <div class="flex items-start gap-3">
              <div class="rounded-lg bg-primary/10 p-2 text-primary">
                <UIcon :name="card.icon" class="size-5" />
              </div>
              <div>
                <p class="text-xs uppercase tracking-wide text-dimmed">
                  {{ card.title }}
                </p>
                <p class="mt-1 text-lg font-semibold text-highlighted">
                  {{ card.value }}
                </p>
                <p class="mt-1 text-xs text-muted">
                  {{ card.description }}
                </p>
              </div>
            </div>
          </UCard>
        </div>

        <div class="grid gap-4 lg:grid-cols-3">
          <UCard class="lg:col-span-2">
            <template #header>
              <h2 class="text-base font-semibold text-highlighted">
                Modules prévus
              </h2>
            </template>
            <div class="space-y-3">
              <div
                v-for="module in plannedModules"
                :key="module.title"
                class="flex items-start gap-3 rounded-lg border border-default px-4 py-3"
              >
                <UIcon :name="module.icon" class="mt-0.5 size-5 text-primary" />
                <div>
                  <p class="text-sm font-medium text-highlighted">
                    {{ module.title }}
                  </p>
                  <p class="text-sm text-muted">
                    {{ module.description }}
                  </p>
                </div>
              </div>
            </div>
          </UCard>

          <UCard>
            <template #header>
              <h2 class="text-base font-semibold text-highlighted">
                Historique des imports
              </h2>
            </template>
            <div class="rounded-lg border border-dashed border-default p-4 text-sm text-muted">
              Aucun historique d’import disponible pour le moment.
            </div>
          </UCard>
        </div>
      </div>
    </template>
  </UDashboardPanel>
</template>

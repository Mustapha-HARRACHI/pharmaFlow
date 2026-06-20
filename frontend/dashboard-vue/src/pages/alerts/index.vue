<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import {
  evaluateRisks,
  type RiskArticleItem,
  type RiskEvaluateResponse,
  type RiskLevel,
  type RiskSortBy,
  type RiskSortDirection
} from '../../services/risksApi'

interface SummaryCard {
  label: string
  value: number | null
  description: string
  icon: string
  colorClass: string
}

const DEFAULT_PAGE_SIZE = 10
const SEARCH_DEBOUNCE_MS = 350

const response = ref<RiskEvaluateResponse | null>(null)
const page = ref(1)
const pageSize = ref(DEFAULT_PAGE_SIZE)
const search = ref('')
const sortBy = ref<RiskSortBy | null>(null)
const sortDir = ref<RiskSortDirection | null>(null)
const isLoading = ref(false)
const errorMessage = ref('')
const expandedArticleIds = ref<Set<number>>(new Set())
const requestVersion = ref(0)
let searchTimer: ReturnType<typeof setTimeout> | undefined
let suppressSearchWatcher = false

const items = computed(() => response.value?.items ?? [])
const total = computed(() => response.value?.total ?? 0)
const pageCount = computed(() => Math.max(1, response.value?.pages ?? 1))
const initialLoading = computed(() => isLoading.value && response.value === null)
const formattedReferenceDate = computed(() => formatDate(response.value?.reference_date))
const hasActiveFilters = computed(() => (
  search.value.trim() !== ''
  || sortBy.value !== null
  || sortDir.value !== null
))

const summaryCards = computed<SummaryCard[]>(() => [
  {
    label: 'Articles évalués',
    value: response.value?.total ?? null,
    description: 'Articles famille 900 prévisionnables',
    icon: 'i-lucide-package-check',
    colorClass: 'bg-primary/10 text-primary'
  },
  {
    label: 'Cache forecast',
    value: response.value?.cache_hits ?? null,
    description: 'Prévisions déjà en cache',
    icon: 'i-lucide-database',
    colorClass: 'bg-info/10 text-info'
  },
  {
    label: 'Prévisions générées',
    value: response.value?.forecasts_generated ?? null,
    description: 'Générées pendant cette requête',
    icon: 'i-lucide-sparkles',
    colorClass: 'bg-success/10 text-success'
  },
  {
    label: 'Articles ignorés',
    value: response.value?.skipped ?? null,
    description: 'Ignorés pendant cette requête',
    icon: 'i-lucide-eye-off',
    colorClass: 'bg-warning/10 text-warning'
  },
  {
    label: 'Erreurs',
    value: response.value?.errors_count ?? null,
    description: 'Erreurs pendant cette requête',
    icon: 'i-lucide-circle-alert',
    colorClass: 'bg-error/10 text-error'
  }
])

function numericValue(value: number | string | null | undefined): number | null {
  if (value == null || value === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function formatInteger(value: number | string | null | undefined): string {
  const parsed = numericValue(value)
  if (parsed == null) return '—'
  return Math.round(parsed).toLocaleString('fr-FR')
}

function formatPercent(value: number | string | null | undefined): string {
  const parsed = numericValue(value)
  if (parsed == null) return '—'
  return `${Math.max(0, Math.round(parsed)).toLocaleString('fr-FR')}%`
}

function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const dateOnly = value.slice(0, 10)
  const parts = dateOnly.split('-')
  if (parts.length !== 3) return value
  return `${parts[2]}/${parts[1]}/${parts[0]}`
}

function shortageLabel(level: RiskLevel): string {
  const labels: Record<RiskLevel, string> = {
    high: 'Élevé',
    medium: 'Moyen',
    low: 'Faible'
  }
  return labels[level]
}

function shortageBadgeClass(level: RiskLevel): string {
  const classes: Record<RiskLevel, string> = {
    high: 'border-red-200 bg-red-50 text-red-600',
    medium: 'border-amber-200 bg-amber-50 text-amber-700',
    low: 'border-green-200 bg-green-50 text-green-700'
  }
  return classes[level]
}

function expiryBadgeClass(value: number | string | null | undefined): string {
  const parsed = numericValue(value)
  if (parsed == null || parsed <= 0) {
    return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  }
  if (parsed <= 30) return 'border-amber-200 bg-amber-50 text-amber-700'
  if (parsed <= 70) return 'border-orange-200 bg-orange-50 text-orange-700'
  return 'border-red-200 bg-red-50 text-red-600'
}

function manqueBadgeClass(value: number | string | null | undefined): string {
  return (numericValue(value) ?? 0) > 0
    ? 'border-pink-200 bg-pink-50 text-pink-700'
    : 'border-emerald-200 bg-emerald-50 text-emerald-700'
}

function isExpanded(articleId: number): boolean {
  return expandedArticleIds.value.has(articleId)
}

function toggleExpanded(articleId: number): void {
  const next = new Set(expandedArticleIds.value)
  if (next.has(articleId)) {
    next.delete(articleId)
  } else {
    next.add(articleId)
  }
  expandedArticleIds.value = next
}

function retainVisibleExpandedRows(articles: RiskArticleItem[]): void {
  const visibleIds = new Set(
    articles
      .filter(article => article.commercial_lines_count > 1)
      .map(article => article.article_id)
  )
  expandedArticleIds.value = new Set(
    Array.from(expandedArticleIds.value).filter(articleId => visibleIds.has(articleId))
  )
}

async function loadRisks(): Promise<void> {
  const version = requestVersion.value + 1
  requestVersion.value = version
  isLoading.value = true
  errorMessage.value = ''

  try {
    const result = await evaluateRisks({
      page: page.value,
      page_size: pageSize.value,
      search: search.value.trim() || undefined,
      sort_by: sortBy.value || undefined,
      sort_dir: sortBy.value ? sortDir.value || 'asc' : undefined
    })
    if (version !== requestVersion.value) return

    response.value = result
    page.value = result.page
    pageSize.value = result.page_size
    retainVisibleExpandedRows(result.items)
  } catch (error) {
    if (version !== requestVersion.value) return
    errorMessage.value = error instanceof Error
      ? error.message
      : 'Impossible de calculer les risques. Veuillez réessayer.'
  } finally {
    if (version === requestVersion.value) {
      isLoading.value = false
    }
  }
}

function runSearch(): void {
  if (searchTimer) clearTimeout(searchTimer)
  if (page.value !== 1) {
    page.value = 1
    return
  }
  void loadRisks()
}

function toggleSort(column: RiskSortBy): void {
  requestVersion.value += 1
  if (sortBy.value === column) {
    sortDir.value = sortDir.value === 'asc' ? 'desc' : 'asc'
  } else {
    sortBy.value = column
    sortDir.value = 'asc'
  }

  if (page.value !== 1) {
    page.value = 1
    return
  }
  void loadRisks()
}

function sortIcon(column: RiskSortBy): string {
  if (sortBy.value !== column) return 'i-lucide-arrow-up-down'
  return sortDir.value === 'desc' ? 'i-lucide-arrow-down' : 'i-lucide-arrow-up'
}

function ariaSort(column: RiskSortBy): 'ascending' | 'descending' | 'none' {
  if (sortBy.value !== column) return 'none'
  return sortDir.value === 'desc' ? 'descending' : 'ascending'
}

function resetFilters(): void {
  requestVersion.value += 1
  if (searchTimer) clearTimeout(searchTimer)

  suppressSearchWatcher = true
  search.value = ''
  suppressSearchWatcher = false
  sortBy.value = null
  sortDir.value = null

  if (page.value !== 1) {
    page.value = 1
    return
  }
  void loadRisks()
}

function setPage(nextPage: number): void {
  if (isLoading.value || nextPage < 1 || nextPage > pageCount.value || nextPage === page.value) return
  page.value = nextPage
}

watch(search, () => {
  if (suppressSearchWatcher) return
  requestVersion.value += 1
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(runSearch, SEARCH_DEBOUNCE_MS)
}, { flush: 'sync' })

watch(page, () => {
  void loadRisks()
})

onMounted(() => {
  void loadRisks()
})

onBeforeUnmount(() => {
  if (searchTimer) clearTimeout(searchTimer)
  requestVersion.value += 1
})
</script>

<template>
  <UDashboardPanel id="alerts">
    <template #header>
      <UDashboardNavbar title="Risques" class="select-none">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-6">
        <section class="space-y-3">
          <div>
            <div class="mb-2 inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-primary">
              <UIcon name="i-lucide-shield-alert" class="size-4" />
              Analyse prédictive
            </div>
            <h1 class="text-2xl font-semibold text-highlighted sm:text-3xl">
              Risques
            </h1>
          </div>

          <div class="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <p class="mt-2 text-sm leading-6 text-muted sm:text-base">
              Cette page évalue les risques de rupture et de péremption pour les articles de famille 900 à partir des prévisions générées.
            </p>

            <div
              v-if="response?.reference_date"
              class="inline-flex w-fit shrink-0 items-center gap-2 rounded-lg border border-default bg-elevated/40 px-3 py-2 text-sm text-toned"
            >
              <UIcon name="i-lucide-calendar-check" class="size-4 text-primary" />
              Calcul basé sur les données jusqu’au
              <span class="font-semibold text-highlighted">{{ formattedReferenceDate }}</span>
            </div>
          </div>
        </section>

        <div
          v-if="isLoading"
          class="flex items-center gap-3 rounded-lg border border-primary/20 bg-primary/5 px-4 py-3 text-sm text-toned"
          role="status"
          aria-live="polite"
        >
          <UIcon name="i-lucide-loader-circle" class="size-5 animate-spin text-primary" />
          <span>Calcul des risques et prévisions en cours...</span>
        </div>

        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          title="Impossible de charger l’évaluation des risques"
          :description="errorMessage"
        />

        <section class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          <UCard
            v-for="card in summaryCards"
            :key="card.label"
            class="overflow-hidden"
          >
            <div class="flex items-start gap-3">
              <div class="rounded-lg p-2.5" :class="card.colorClass">
                <UIcon :name="card.icon" class="size-5" />
              </div>
              <div class="min-w-0">
                <p class="text-xs font-semibold uppercase tracking-wide text-dimmed">
                  {{ card.label }}
                </p>
                <USkeleton v-if="initialLoading" class="mt-2 h-8 w-16" />
                <p v-else class="mt-1 text-2xl font-semibold text-highlighted">
                  {{ card.value == null ? '—' : card.value.toLocaleString('fr-FR') }}
                </p>
                <p class="mt-1 text-xs leading-5 text-muted">
                  {{ card.description }}
                </p>
              </div>
            </div>
          </UCard>
        </section>

        <section class="space-y-4">
          <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div class="flex w-full gap-2 sm:max-w-xl">
              <UInput
                v-model="search"
                class="min-w-0 flex-1"
                icon="i-lucide-search"
                placeholder="Rechercher une nomenclature"
                aria-label="Rechercher une nomenclature"
                @keyup.enter="runSearch"
              />
              <UButton
                v-if="hasActiveFilters"
                label="Réinitialiser les filtres"
                icon="i-lucide-rotate-ccw"
                color="primary"
                @click="resetFilters"
              />
            </div>
          </div>

          <div class="overflow-hidden rounded-xl border border-default bg-default shadow-sm">
            <div class="overflow-x-auto">
              <table class="min-w-[1544px] w-full table-fixed border-separate border-spacing-0 text-sm">
                <colgroup>
                  <col class="w-14">
                  <col class="w-72">
                  <col class="w-64">
                  <col class="w-48">
                  <col class="w-28">
                  <col class="w-28">
                  <col class="w-40">
                  <col class="w-32">
                  <col class="w-28">
                  <col class="w-28">
                </colgroup>
                <thead class="bg-elevated/60">
                  <tr class="text-left text-toned">
                    <th class="w-14 border-b border-default px-3 py-4" aria-label="Développer" />
                    <th class="min-w-72 border-b border-default px-4 py-4 font-semibold">
                      Nomenclature
                    </th>
                    <th
                      class="min-w-64 border-b border-default px-4 py-4 font-semibold"
                      :aria-sort="ariaSort('stock_securite')"
                    >
                      <button
                        type="button"
                        class="inline-flex items-center gap-1.5 hover:text-highlighted"
                        @click="toggleSort('stock_securite')"
                      >
                        Stock sécurité
                        <UIcon :name="sortIcon('stock_securite')" class="size-3.5" />
                      </button>
                    </th>
                    <th
                      class="min-w-48 border-b border-default px-4 py-4 font-semibold"
                      :aria-sort="ariaSort('point_cmd')"
                    >
                      <button
                        type="button"
                        class="inline-flex items-center gap-1.5 hover:text-highlighted"
                        @click="toggleSort('point_cmd')"
                      >
                        Point de commande
                        <UIcon :name="sortIcon('point_cmd')" class="size-3.5" />
                      </button>
                    </th>
                    <th
                      class="w-28 border-b border-default px-4 py-4 font-semibold"
                      :aria-sort="ariaSort('stock_total')"
                    >
                      <button
                        type="button"
                        class="inline-flex items-center gap-1.5 hover:text-highlighted"
                        @click="toggleSort('stock_total')"
                      >
                        Stock
                        <UIcon :name="sortIcon('stock_total')" class="size-3.5" />
                      </button>
                    </th>
                    <th
                      class="w-28 border-b border-default px-4 py-4 font-semibold"
                      :aria-sort="ariaSort('prevision_qte')"
                    >
                      <button
                        type="button"
                        class="inline-flex items-center gap-1.5 hover:text-highlighted"
                        @click="toggleSort('prevision_qte')"
                      >
                        Prévision
                        <UIcon :name="sortIcon('prevision_qte')" class="size-3.5" />
                      </button>
                    </th>
                    <th
                      class="w-40 border-b border-default px-4 py-4 font-semibold"
                      :aria-sort="ariaSort('nearest_expiry_date')"
                    >
                      <button
                        type="button"
                        class="inline-flex items-center gap-1.5 hover:text-highlighted"
                        @click="toggleSort('nearest_expiry_date')"
                      >
                        Date péremption
                        <UIcon :name="sortIcon('nearest_expiry_date')" class="size-3.5" />
                      </button>
                    </th>
                    <th
                      class="w-32 border-b border-default px-4 py-4 font-semibold"
                      :aria-sort="ariaSort('expiry_percent')"
                    >
                      <button
                        type="button"
                        class="inline-flex items-center gap-1.5 hover:text-highlighted"
                        @click="toggleSort('expiry_percent')"
                      >
                        % péremption
                        <UIcon :name="sortIcon('expiry_percent')" class="size-3.5" />
                      </button>
                    </th>
                    <th class="w-28 border-b border-default px-4 py-4 font-semibold">
                      Manque
                    </th>
                    <th
                      class="w-28 border-b border-default px-4 py-4 font-semibold"
                      :aria-sort="ariaSort('shortage_level')"
                    >
                      <button
                        type="button"
                        class="inline-flex items-center gap-1.5 hover:text-highlighted"
                        @click="toggleSort('shortage_level')"
                      >
                        Rupture
                        <UIcon :name="sortIcon('shortage_level')" class="size-3.5" />
                      </button>
                    </th>
                  </tr>
                </thead>

                <tbody>
                  <template v-if="initialLoading">
                    <tr v-for="index in 5" :key="`skeleton-${index}`">
                      <td class="border-b border-default px-3 py-4">
                        <USkeleton class="size-8 rounded-md" />
                      </td>
                      <td class="border-b border-default px-4 py-4">
                        <USkeleton class="h-5 w-56" />
                        <USkeleton class="mt-2 h-3 w-32" />
                      </td>
                      <td v-for="cell in 8" :key="cell" class="border-b border-default px-4 py-4">
                        <USkeleton class="h-6 w-20" />
                      </td>
                    </tr>
                  </template>

                  <template v-else-if="items.length">
                    <template v-for="item in items" :key="item.article_id">
                      <tr class="transition-colors hover:bg-elevated/30">
                        <td class="border-b border-default px-3 py-4">
                          <UButton
                            v-if="item.commercial_lines_count > 1"
                            :icon="isExpanded(item.article_id) ? 'i-lucide-chevron-down' : 'i-lucide-chevron-right'"
                            color="neutral"
                            variant="ghost"
                            size="sm"
                            square
                            :aria-label="isExpanded(item.article_id) ? `Réduire ${item.nomenclature}` : `Développer ${item.nomenclature}`"
                            :aria-expanded="isExpanded(item.article_id)"
                            @click="toggleExpanded(item.article_id)"
                          />
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <p class="font-semibold text-highlighted">
                            {{ item.nomenclature }}
                          </p>
                          <p class="mt-1 text-xs text-muted">
                            {{ item.dci || 'DCI non renseignée' }} · {{ item.commercial_lines_count }} ligne(s) commerciale(s)
                          </p>
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <div class="flex items-center gap-1 whitespace-nowrap">
                            <UTooltip text="Stock min traditionnel : consommation moyenne mensuelle × 12">
                              <UBadge color="neutral" variant="outline" size="xs" class="min-w-9 justify-center border-red-200 bg-red-50 px-1 text-[10px] text-red-600">
                                {{ formatInteger(item.traditional.stock_min_trad) }}
                              </UBadge>
                            </UTooltip>
                            <UTooltip text="Stock sécurité calculé par prévision et variabilité">
                              <span class="min-w-10 text-center font-semibold text-highlighted">
                                {{ formatInteger(item.forecast.stock_securite) }}
                              </span>
                            </UTooltip>
                            <UTooltip text="Stock max traditionnel : consommation moyenne mensuelle × 15">
                              <UBadge color="neutral" variant="outline" size="xs" class="min-w-9 justify-center border-blue-200 bg-blue-50 px-1 text-[10px] text-blue-600">
                                {{ formatInteger(item.traditional.stock_max_trad) }}
                              </UBadge>
                            </UTooltip>
                          </div>
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <div class="flex items-center gap-1 whitespace-nowrap">
                            <UTooltip text="Point de commande calculé par prévision + stock sécurité">
                              <span class="min-w-10 font-semibold text-highlighted">
                                {{ formatInteger(item.forecast.point_cmd) }}
                              </span>
                            </UTooltip>
                            <UTooltip text="Point de commande traditionnel : consommation moyenne mensuelle × 4">
                              <UBadge color="neutral" variant="outline" size="xs" class="min-w-9 justify-center border-cyan-200 bg-cyan-50 px-1 text-[10px] text-cyan-700">
                                {{ formatInteger(item.traditional.point_cmd_trad) }}
                              </UBadge>
                            </UTooltip>
                          </div>
                        </td>
                        <td class="border-b border-default px-4 py-4 font-medium text-highlighted">
                          {{ formatInteger(item.stock_total) }}
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <UTooltip text="Demande prévue de l’article sur la période utilisée pour cette ligne.">
                            <span :class="item.prevision_qte == null ? 'text-muted' : 'font-medium text-highlighted'">
                              {{ formatInteger(item.prevision_qte) }}
                            </span>
                          </UTooltip>
                        </td>
                        <td class="border-b border-default px-4 py-4 whitespace-nowrap">
                          {{ formatDate(item.nearest_expiry_date) }}
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <UTooltip text="Pourcentage du stock qui risque de périmer.">
                            <span v-if="item.expiry.worst_percent == null" class="text-muted">—</span>
                            <UBadge
                              v-else
                              color="neutral"
                              variant="outline"
                              class="min-w-14 justify-center"
                              :class="expiryBadgeClass(item.expiry.worst_percent)"
                            >
                              {{ formatPercent(item.expiry.worst_percent) }}
                            </UBadge>
                          </UTooltip>
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <UTooltip text="Quantité manquante pour couvrir la demande prévue.">
                            <span v-if="item.manque_qte == null" class="text-muted">—</span>
                            <UBadge
                              v-else
                              color="neutral"
                              variant="outline"
                              class="min-w-14 justify-center"
                              :class="manqueBadgeClass(item.manque_qte)"
                            >
                              {{ formatInteger(item.manque_qte) }}
                            </UBadge>
                          </UTooltip>
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <UBadge
                            color="neutral"
                            variant="outline"
                            class="min-w-16 justify-center"
                            :class="shortageBadgeClass(item.shortage.level)"
                          >
                            {{ shortageLabel(item.shortage.level) }}
                          </UBadge>
                        </td>
                      </tr>

                      <tr
                        v-if="item.commercial_lines_count > 1 && isExpanded(item.article_id)"
                        class="bg-elevated/25"
                      >
                        <td colspan="10" class="border-b border-default p-0">
                          <div class="border-y border-default bg-default">
                            <div class="flex items-center justify-between gap-3 border-b border-default bg-elevated/40 px-4 py-3">
                              <div>
                                <p class="text-sm font-semibold text-highlighted">
                                  Lignes commerciales
                                </p>
                                <p class="text-xs text-muted">
                                  Répartition FEFO et exposition à la péremption
                                </p>
                              </div>
                              <UBadge color="neutral" variant="subtle">
                                {{ item.commercial_lines.length }}
                              </UBadge>
                            </div>

                            <table class="w-full table-fixed text-sm">
                              <colgroup>
                                <col class="w-14">
                                <col class="w-72">
                                <col class="w-64">
                                <col class="w-48">
                                <col class="w-28">
                                <col class="w-28">
                                <col class="w-40">
                                <col class="w-32">
                                <col class="w-28">
                                <col class="w-28">
                              </colgroup>
                              <thead class="bg-elevated/20 text-left text-muted">
                                <tr>
                                  <th colspan="4" class="px-4 py-3 font-medium">Nom commercial</th>
                                  <th class="px-4 py-3 font-medium">Stock</th>
                                  <th class="px-4 py-3 font-medium">Prévision</th>
                                  <th class="px-4 py-3 font-medium">Date péremption</th>
                                  <th class="px-4 py-3 font-medium">% péremption</th>
                                  <th class="px-4 py-3 font-medium">Manque</th>
                                  <th class="px-4 py-3 font-medium">Rupture</th>
                                </tr>
                              </thead>
                              <tbody>
                                <tr
                                  v-for="line in item.commercial_lines"
                                  :key="line.idarticulo"
                                  class="border-t border-default first:border-t-0"
                                >
                                  <td colspan="4" class="px-4 py-3">
                                    <p class="font-medium text-highlighted">
                                      {{ line.articulo }}
                                    </p>
                                    <p v-if="line.lot || line.depot_label" class="mt-1 text-xs text-muted">
                                      <span v-if="line.lot">Lot {{ line.lot }}</span>
                                      <span v-if="line.lot && line.depot_label"> · </span>
                                      <span v-if="line.depot_label">{{ line.depot_label }}</span>
                                    </p>
                                  </td>
                                  <td class="px-4 py-3">
                                    <span class="font-medium">
                                      {{ formatInteger(line.stock_initial) }}
                                    </span>
                                  </td>
                                  <td class="px-4 py-3">
                                    <UTooltip text="Demande prévue de l’article sur la période utilisée pour cette ligne.">
                                      <span :class="line.prevision_qte == null ? 'text-muted' : 'font-medium text-highlighted'">
                                        {{ formatInteger(line.prevision_qte) }}
                                      </span>
                                    </UTooltip>
                                  </td>
                                  <td class="px-4 py-3 whitespace-nowrap">
                                    {{ formatDate(line.expiry_date) }}
                                  </td>
                                  <td class="px-4 py-3">
                                    <UTooltip text="Pourcentage du stock qui risque de périmer.">
                                      <span v-if="line.expiry_risk_percent == null" class="text-muted">—</span>
                                      <UBadge
                                        v-else
                                        color="neutral"
                                        variant="outline"
                                        class="min-w-14 justify-center"
                                        :class="expiryBadgeClass(line.expiry_risk_percent)"
                                      >
                                        {{ formatPercent(line.expiry_risk_percent) }}
                                      </UBadge>
                                    </UTooltip>
                                  </td>
                                  <td class="px-4 py-3">
                                    <UTooltip text="Quantité manquante pour couvrir la demande prévue.">
                                      <span v-if="line.manque_qte == null" class="text-muted">—</span>
                                      <UBadge
                                        v-else
                                        color="neutral"
                                        variant="outline"
                                        class="min-w-14 justify-center"
                                        :class="manqueBadgeClass(line.manque_qte)"
                                      >
                                        {{ formatInteger(line.manque_qte) }}
                                      </UBadge>
                                    </UTooltip>
                                  </td>
                                  <td class="px-4 py-3">
                                    <UTooltip text="Rupture calculée selon le stock de cette ligne, le manque transmis et la demande prévue de l’article sur son intervalle FEFO.">
                                      <span v-if="line.rupture_level == null" class="text-muted">—</span>
                                      <UBadge
                                        v-else
                                        color="neutral"
                                        variant="outline"
                                        class="min-w-16 justify-center"
                                        :class="shortageBadgeClass(line.rupture_level)"
                                      >
                                        {{ shortageLabel(line.rupture_level) }}
                                      </UBadge>
                                    </UTooltip>
                                  </td>
                                </tr>
                              </tbody>
                            </table>
                          </div>
                        </td>
                      </tr>
                    </template>
                  </template>

                  <tr v-else-if="response">
                    <td colspan="10" class="px-4 py-14 text-center">
                      <div class="mx-auto flex max-w-md flex-col items-center">
                        <div class="rounded-full bg-elevated p-3 text-muted">
                          <UIcon name="i-lucide-search-x" class="size-6" />
                        </div>
                        <p class="mt-3 font-medium text-highlighted">
                          Aucun article à risque trouvé.
                        </p>
                        <p class="mt-1 text-sm text-muted">
                          Modifiez votre recherche pour afficher d’autres articles.
                        </p>
                      </div>
                    </td>
                  </tr>

                  <tr v-else>
                    <td colspan="10" class="px-4 py-14 text-center text-muted">
                      Les données de risque ne sont pas disponibles.
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div class="flex flex-col gap-3 border-t border-default pt-4 sm:flex-row sm:items-center sm:justify-between">
            <p class="text-sm text-muted">
              Page {{ page }} sur {{ pageCount }} — {{ total.toLocaleString('fr-FR') }} articles
            </p>

            <UPagination
              :page="page"
              :items-per-page="pageSize"
              :total="total"
              :disabled="isLoading || total === 0"
              :show-controls="false"
              :sibling-count="1"
              size="sm"
              @update:page="setPage"
            >
              <template #prev>
                <UButton
                  label="Précédent"
                  icon="i-lucide-chevron-left"
                  color="neutral"
                  variant="outline"
                  size="sm"
                  :disabled="page <= 1 || isLoading"
                />
              </template>
              <template #next>
                <UButton
                  label="Suivant"
                  trailing-icon="i-lucide-chevron-right"
                  color="neutral"
                  variant="outline"
                  size="sm"
                  :disabled="page >= pageCount || isLoading"
                />
              </template>
            </UPagination>
          </div>
        </section>
      </div>
    </template>
  </UDashboardPanel>
</template>

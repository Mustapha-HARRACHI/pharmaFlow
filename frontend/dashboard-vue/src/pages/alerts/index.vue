<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import {
  evaluateRisks,
  getRiskCoverageStatus,
  type RiskArticleItem,
  type RiskCoverageStatusResponse,
  type RiskEvaluateResponse,
  type RiskSortBy,
  type RiskSortDirection
} from '../../services/risksApi'

type PaginationItem = number | 'ellipsis'

const DEFAULT_PAGE_SIZE = 10
const SEARCH_DEBOUNCE_MS = 350
const COVERAGE_POLL_INTERVAL_MS = 2500
const COVERAGE_POLL_TIMEOUT_MS = 120000
const RISK_RESULTS_TIMEOUT_MESSAGE = 'Les résultats de risques ne sont pas encore disponibles. Veuillez réessayer.'

const response = ref<RiskEvaluateResponse | null>(null)
const coverageStatus = ref<RiskCoverageStatusResponse | null>(null)
const page = ref(1)
const pageSize = ref(DEFAULT_PAGE_SIZE)
const search = ref('')
const sortBy = ref<RiskSortBy | null>(null)
const sortDir = ref<RiskSortDirection | null>(null)
const isLoading = ref(false)
const isInitialStatusLoading = ref(true)
const isCoveragePolling = ref(false)
const coverageTimedOut = ref(false)
const errorMessage = ref('')
const coverageMessage = ref('')
const coverageErrorMessage = ref('')
const requestVersion = ref(0)
const coverageRunVersion = ref(0)
const expandedArticleIds = ref<Set<number>>(new Set())
let searchTimer: ReturnType<typeof setTimeout> | undefined
let coverageTimer: ReturnType<typeof setTimeout> | undefined
let suppressSearchWatcher = false
let coverageRunStartedAt = 0

const items = computed(() => response.value?.items ?? [])
const total = computed(() => response.value?.total ?? 0)
const pageCount = computed(() => Math.max(1, response.value?.pages ?? 1))
const formattedReferenceDate = computed(() => formatDate(response.value?.reference_date))
const coverageCachedArticles = computed(() => coverageStatus.value?.cached_articles ?? 0)
const coverageRiskCachedArticles = computed(() => coverageStatus.value?.risk_cached_articles ?? 0)
const coverageForecastableArticles = computed(() => coverageStatus.value?.forecastable_articles ?? 0)
const coveragePercentValue = computed(() => coverageStatus.value?.coverage_percent ?? 0)
const isRiskCacheReady = computed(() => coverageStatus.value?.risk_cache_ready === true)
const isForecastCoverageComplete = computed(() =>
  coverageForecastableArticles.value > 0
  && coverageCachedArticles.value >= coverageForecastableArticles.value
  && coveragePercentValue.value >= 100
)
const isCoverageComplete = computed(() => coverageStatus.value?.results_ready === true && isRiskCacheReady.value)
const isCoveragePartial = computed(() =>
  coverageForecastableArticles.value > 0 && !isForecastCoverageComplete.value
)
const hasMissingCoverageData = computed(() =>
  coverageStatus.value != null
  && (!coverageStatus.value.has_articles || !coverageStatus.value.has_consumptions)
)
const coverageStatusLabel = computed(() => {
  if (coverageErrorMessage.value) return 'Erreur'
  if (isCoverageComplete.value) return 'Terminée'
  if (isForecastCoverageComplete.value && !isRiskCacheReady.value) return 'Préparation'
  if (hasMissingCoverageData.value) return 'Données manquantes'
  if (coverageStatus.value?.running || isCoveragePartial.value) return 'En cours'
  return 'En attente'
})
const coverageStatusColor = computed(() => {
  if (coverageErrorMessage.value) return 'error'
  if (isCoverageComplete.value) return 'success'
  if (hasMissingCoverageData.value) return 'error'
  if (coverageStatus.value?.running || isCoveragePartial.value) return 'warning'
  return 'neutral'
})
const shouldShowRiskTable = computed(() => isCoverageComplete.value && response.value != null)
const shouldShowCoverageCard = computed(() =>
  coverageStatus.value != null && !isForecastCoverageComplete.value && !isCoverageComplete.value
)
const shouldShowPreparingResults = computed(() =>
  coverageStatus.value != null
  && isForecastCoverageComplete.value
  && !isRiskCacheReady.value
  && !coverageErrorMessage.value
)
const shouldShowRiskPreparationError = computed(() =>
  coverageStatus.value != null
  && isForecastCoverageComplete.value
  && !isRiskCacheReady.value
  && !!coverageErrorMessage.value
)
const coverageDisplayMessage = computed(() => {
  if (coverageErrorMessage.value) return coverageErrorMessage.value
  if (hasMissingCoverageData.value) {
    return 'Importez d’abord les articles et les consommations pour lancer l’analyse des risques.'
  }
  if (isCoverageComplete.value) return 'Analyse des risques terminée.'
  if (coveragePercentValue.value >= 100 && !isRiskCacheReady.value) {
    return 'Préparation des résultats de risques...'
  }
  if (coverageStatus.value?.running || isCoveragePartial.value) {
    return 'Analyse des risques en cours. Les résultats seront disponibles lorsque la couverture atteindra 100 %.'
  }
  return coverageMessage.value || coverageStatus.value?.message || 'Analyse des risques en attente.'
})
const hasActiveFilters = computed(() => (
  search.value.trim() !== ''
  || sortBy.value !== null
  || sortDir.value !== null
))

const paginationItems = computed<PaginationItem[]>(() => buildPaginationItems(page.value, pageCount.value))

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

function formatCoverageCount(value: number | string | null | undefined): string {
  return formatInteger(value)
}

function shortageBadgeClass(level: RiskArticleItem['shortage_level']): string {
  const classes: Record<RiskArticleItem['shortage_level'], string> = {
    Élevé: 'border-red-200 bg-red-50 text-red-600',
    Moyen: 'border-amber-200 bg-amber-50 text-amber-700',
    Faible: 'border-green-200 bg-green-50 text-green-700',
    Inconnu: 'border-slate-200 bg-slate-50 text-slate-700'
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

function isArticleExpanded(articleId: number): boolean {
  return expandedArticleIds.value.has(articleId)
}

function hasMultipleCommercialLines(item: RiskArticleItem): boolean {
  return item.commercial_lines_count >= 2
}

function toggleArticleExpansion(item: RiskArticleItem): void {
  if (!hasMultipleCommercialLines(item)) return
  const next = new Set(expandedArticleIds.value)
  if (next.has(item.article_id)) {
    next.delete(item.article_id)
  } else {
    next.add(item.article_id)
  }
  expandedArticleIds.value = next
}

function parentLotSubtitle(item: RiskArticleItem): string {
  const count = item.commercial_lines_count
  if (count > 1) return `Lots multiples · ${count} lignes commerciales`
  if (count <= 0) return 'Lot non renseigné · 0 ligne commerciale'

  const lot = item.commercial_lines[0]?.lot?.trim()
  return `${lot ? `Lot ${lot}` : 'Lot non renseigné'} · 1 ligne commerciale`
}

function commercialLineShortageLabel(line: RiskArticleItem['commercial_lines'][number]): RiskArticleItem['shortage_level'] {
  return line.shortage_level || 'Inconnu'
}

async function loadRisks(): Promise<void> {
  if (!isCoverageComplete.value) return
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
    expandedArticleIds.value = new Set()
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

function clearCoverageTimer(): void {
  if (coverageTimer) {
    clearTimeout(coverageTimer)
    coverageTimer = undefined
  }
}

function hasCoveragePollingTimedOut(): boolean {
  return coverageRunStartedAt > 0 && Date.now() - coverageRunStartedAt >= COVERAGE_POLL_TIMEOUT_MS
}

function markCoverageTimeout(): void {
  coverageTimedOut.value = true
  coverageErrorMessage.value = RISK_RESULTS_TIMEOUT_MESSAGE
  clearCoverageTimer()
}

function scheduleCoveragePoll(version: number): void {
  clearCoverageTimer()
  if (
    version !== coverageRunVersion.value
    || isCoveragePolling.value
    || isCoverageComplete.value
    || hasMissingCoverageData.value
    || coverageTimedOut.value
    || coverageErrorMessage.value
  ) {
    return
  }
  if (hasCoveragePollingTimedOut()) {
    markCoverageTimeout()
    return
  }
  coverageTimer = setTimeout(() => {
    coverageTimer = undefined
    void pollCoverageStatus(version)
  }, COVERAGE_POLL_INTERVAL_MS)
}

async function pollCoverageStatus(version: number): Promise<void> {
  if (
    version !== coverageRunVersion.value
    || isCoveragePolling.value
    || isCoverageComplete.value
    || hasMissingCoverageData.value
    || coverageTimedOut.value
  ) {
    return
  }
  if (hasCoveragePollingTimedOut()) {
    markCoverageTimeout()
    return
  }

  isCoveragePolling.value = true
  coverageErrorMessage.value = ''
  try {
    const status = await getRiskCoverageStatus()
    if (version !== coverageRunVersion.value) return

    coverageStatus.value = status
    coverageMessage.value = status.message
    if (status.risk_cache_status === 'error') {
      coverageErrorMessage.value = status.risk_cache_error || status.message || RISK_RESULTS_TIMEOUT_MESSAGE
      return
    }
    if (status.risk_cache_ready) {
      await loadRisks()
    }
  } catch (error) {
    if (version !== coverageRunVersion.value) return
    coverageErrorMessage.value = error instanceof Error
      ? error.message
      : 'Impossible de vérifier la couverture prévisionnelle.'
  } finally {
    if (version === coverageRunVersion.value) {
      isCoveragePolling.value = false
      isInitialStatusLoading.value = false
    }
  }

  if (!isCoverageComplete.value && !coverageErrorMessage.value && !hasMissingCoverageData.value) {
    scheduleCoveragePoll(version)
  }
}

async function initializeCoverageAutomation(retry = false): Promise<void> {
  const version = coverageRunVersion.value + 1
  coverageRunVersion.value = version
  coverageRunStartedAt = Date.now()
  clearCoverageTimer()
  coverageTimedOut.value = false
  coverageErrorMessage.value = ''
  coverageMessage.value = ''
  response.value = null

  try {
    const status = await getRiskCoverageStatus({ retry })
    if (version !== coverageRunVersion.value) return

    coverageStatus.value = status
    coverageMessage.value = status.message
    isInitialStatusLoading.value = false
    if (status.risk_cache_status === 'error') {
      coverageErrorMessage.value = status.risk_cache_error || status.message || RISK_RESULTS_TIMEOUT_MESSAGE
      return
    }
    if (status.risk_cache_ready) {
      await loadRisks()
      return
    }

    if (!status.has_articles || !status.has_consumptions || status.forecastable_articles <= 0) return
    scheduleCoveragePoll(version)
  } catch (error) {
    if (version !== coverageRunVersion.value) return
    coverageErrorMessage.value = error instanceof Error
      ? error.message
      : 'Impossible de vérifier la couverture prévisionnelle.'
  } finally {
    if (version === coverageRunVersion.value) {
      isInitialStatusLoading.value = false
    }
  }
}

function retryCoverageAutomation(): void {
  void initializeCoverageAutomation(true)
}

function runSearch(): void {
  if (!isCoverageComplete.value) return
  if (searchTimer) clearTimeout(searchTimer)
  if (page.value !== 1) {
    page.value = 1
    return
  }
  void loadRisks()
}

function toggleSort(column: RiskSortBy): void {
  if (!isCoverageComplete.value) return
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
  if (!isCoverageComplete.value) return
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
  if (!isCoverageComplete.value || isLoading.value || nextPage < 1 || nextPage > pageCount.value || nextPage === page.value) return
  page.value = nextPage
}

function buildPaginationItems(currentPage: number, totalPages: number): PaginationItem[] {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, index) => index + 1)
  }

  const pages = new Set<number>([1, totalPages])
  for (let candidate = currentPage - 1; candidate <= currentPage + 1; candidate += 1) {
    if (candidate > 1 && candidate < totalPages) {
      pages.add(candidate)
    }
  }

  if (currentPage <= 3) {
    pages.add(2)
    pages.add(3)
    pages.add(4)
  }

  if (currentPage >= totalPages - 2) {
    pages.add(totalPages - 1)
    pages.add(totalPages - 2)
    pages.add(totalPages - 3)
  }

  const sortedPages = Array.from(pages)
    .filter(candidate => candidate >= 1 && candidate <= totalPages)
    .sort((a, b) => a - b)

  const items: PaginationItem[] = []
  for (const candidate of sortedPages) {
    const previous = items[items.length - 1]
    if (typeof previous === 'number' && candidate - previous > 1) {
      items.push('ellipsis')
    }
    items.push(candidate)
  }

  return items
}

watch(search, () => {
  if (suppressSearchWatcher) return
  requestVersion.value += 1
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(runSearch, SEARCH_DEBOUNCE_MS)
}, { flush: 'sync' })

watch(page, () => {
  if (!isCoverageComplete.value) return
  void loadRisks()
})

onMounted(() => {
  void initializeCoverageAutomation()
})

onBeforeUnmount(() => {
  if (searchTimer) clearTimeout(searchTimer)
  clearCoverageTimer()
  requestVersion.value += 1
  coverageRunVersion.value += 1
})
</script>

<template>
  <UDashboardPanel id="alerts">
    <template #header>
      <UDashboardNavbar title="Risques & Alertes" class="select-none">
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
              Risques & Alertes
            </h1>
          </div>

          <div class="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <p class="mt-2 text-sm leading-6 text-muted sm:text-base">
              Cette page évalue les risques de rupture et de péremption pour les articles à partir des prévisions générées.
            </p>

            <div v-if="response?.reference_date" class="flex w-fit shrink-0 flex-wrap items-center gap-2">
              <div class="inline-flex items-center gap-2 rounded-lg border border-default bg-elevated/40 px-3 py-2 text-sm text-toned">
                <UIcon name="i-lucide-calendar-check" class="size-4 text-primary" />
                Calcul basé sur les données jusqu’au
                <span class="font-semibold text-highlighted">{{ formattedReferenceDate }}</span>
              </div>
              <UButton
                v-if="hasActiveFilters"
                label="Réinitialiser les filtres"
                icon="i-lucide-rotate-ccw"
                color="primary"
                class="shrink-0"
                @click="resetFilters"
              />
            </div>
          </div>
        </section>

        <UAlert
          v-if="errorMessage && isCoverageComplete"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          title="Impossible de charger l’évaluation des risques"
          :description="errorMessage"
        />

        <section v-if="isInitialStatusLoading" class="rounded-lg border border-default bg-default px-4 py-12 text-center text-muted">
          Chargement des résultats de risques...
        </section>

        <section v-else-if="coverageErrorMessage && coverageStatus == null" class="rounded-lg border border-default bg-default px-4 py-12 text-center">
          <p class="text-sm font-medium text-error">
            {{ coverageErrorMessage }}
          </p>
          <UButton
            label="Réessayer"
            icon="i-lucide-refresh-cw"
            color="primary"
            class="mt-4"
            @click="retryCoverageAutomation"
          />
        </section>

        <section v-else-if="shouldShowCoverageCard" class="rounded-lg border border-default bg-default p-5">
          <div class="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div class="min-w-0">
              <div class="flex flex-wrap items-center gap-2">
                <h2 class="select-none text-base font-semibold text-highlighted">
                  Couverture prévisionnelle/cache
                </h2>
                <UBadge :color="coverageStatusColor" variant="subtle" class="select-none">
                  {{ coverageStatusLabel }}
                </UBadge>
              </div>
              <p class="mt-2 select-text text-4xl font-bold text-highlighted">
                {{ coveragePercentValue }}%
              </p>
              <p class="mt-1 select-text text-xs text-muted">
                  {{ formatCoverageCount(coverageCachedArticles) }} / {{ formatCoverageCount(coverageForecastableArticles) }} articles forecastables couverts.
                  <span v-if="coverageForecastableArticles > 0">
                    Cache risques : {{ formatCoverageCount(coverageRiskCachedArticles) }} / {{ formatCoverageCount(coverageForecastableArticles) }}.
                  </span>
              </p>
            </div>

            <div class="w-full lg:max-w-xl">
              <div class="h-3 overflow-hidden rounded-full bg-primary/15 dark:bg-primary/25">
                <div
                  class="h-full rounded-full bg-primary motion-safe:transition-all motion-safe:duration-500 motion-reduce:transition-none"
                  :style="{ width: `${coveragePercentValue}%` }"
                />
              </div>
              <div class="mt-3 flex items-center gap-2 text-xs text-muted">
                <span class="select-none">
                  {{ coverageDisplayMessage }}
                </span>
              </div>
              <p v-if="coverageErrorMessage" class="mt-2 select-none text-xs text-error">
                {{ coverageErrorMessage }}
              </p>
              <UButton
                v-if="coverageErrorMessage"
                label="Réessayer"
                icon="i-lucide-refresh-cw"
                color="primary"
                size="sm"
                class="mt-3"
                @click="retryCoverageAutomation"
              />
            </div>
          </div>
        </section>

        <section v-else-if="shouldShowRiskPreparationError" class="rounded-lg border border-default bg-default px-4 py-12 text-center">
          <p class="text-sm font-medium text-error">
            {{ coverageErrorMessage }}
          </p>
          <UButton
            label="Réessayer"
            icon="i-lucide-refresh-cw"
            color="primary"
            class="mt-4"
            @click="retryCoverageAutomation"
          />
        </section>

        <section v-else-if="shouldShowPreparingResults" class="rounded-lg border border-default bg-default px-4 py-12 text-center text-muted">
          Préparation des résultats de risques...
        </section>

        <section v-else-if="isCoverageComplete && isLoading && response == null" class="rounded-lg border border-default bg-default px-4 py-12 text-center text-muted">
          Chargement des résultats de risques...
        </section>

        <section v-if="shouldShowRiskTable" class="space-y-4">

          <div class="overflow-hidden rounded-lg border border-default bg-default">
            <div class="overflow-x-auto">
              <table class="min-w-[1280px] w-full table-fixed border-separate border-spacing-0 text-sm">
                <colgroup>
                  <col class="w-12">
                  <col class="w-72">
                  <col class="w-32">
                  <col class="w-36">
                  <col class="w-28">
                  <col class="w-28">
                  <col class="w-40">
                  <col class="w-32">
                  <col class="w-28">
                  <col class="w-28">
                </colgroup>
                <thead class="bg-elevated/60">
                  <tr class="text-left text-toned">
                    <th class="w-12 border-b border-default px-3 py-4">
                      <span class="sr-only">Détails</span>
                    </th>
                    <th class="min-w-80 border-b border-default px-4 py-3 font-semibold">
                      <div class="flex flex-nowrap items-center gap-2">
                        <span class="shrink-0">Nomenclature</span>
                        <UInput
                          v-model="search"
                          size="xs"
                          icon="i-lucide-search"
                          placeholder="Rechercher"
                          aria-label="Rechercher une nomenclature"
                          class="w-40 min-w-0 font-normal"
                          @keyup.enter="runSearch"
                        />
                      </div>
                    </th>
                    <th
                      class="min-w-64 border-b border-default px-4 py-4 font-semibold"
                      :aria-sort="ariaSort('stock_securite')"
                    >
                      <button
                        type="button"
                        class="inline-flex cursor-pointer items-center gap-1.5 hover:text-highlighted"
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
                        class="inline-flex cursor-pointer items-center gap-1.5 hover:text-highlighted"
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
                        class="inline-flex cursor-pointer items-center gap-1.5 hover:text-highlighted"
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
                        class="inline-flex cursor-pointer items-center gap-1.5 hover:text-highlighted"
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
                        class="inline-flex cursor-pointer items-center gap-1.5 hover:text-highlighted"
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
                        class="inline-flex cursor-pointer items-center gap-1.5 hover:text-highlighted"
                        @click="toggleSort('expiry_percent')"
                      >
                        % péremption
                        <UIcon :name="sortIcon('expiry_percent')" class="size-3.5" />
                      </button>
                    </th>
                    <th
                      class="w-28 border-b border-default px-4 py-4 font-semibold"
                      :aria-sort="ariaSort('manque_qte')"
                    >
                      <button
                        type="button"
                        class="inline-flex cursor-pointer items-center gap-1.5 hover:text-highlighted"
                        @click="toggleSort('manque_qte')"
                      >
                        Manque
                        <UIcon :name="sortIcon('manque_qte')" class="size-3.5" />
                      </button>
                    </th>
                    <th
                      class="w-28 border-b border-default px-4 py-4 font-semibold"
                      :aria-sort="ariaSort('shortage_level')"
                    >
                      <button
                        type="button"
                        class="inline-flex cursor-pointer items-center gap-1.5 hover:text-highlighted"
                        @click="toggleSort('shortage_level')"
                      >
                        Rupture
                        <UIcon :name="sortIcon('shortage_level')" class="size-3.5" />
                      </button>
                    </th>
                  </tr>
                </thead>

                <tbody>
                  <template v-if="items.length">
                    <template v-for="item in items" :key="item.article_id">
                      <tr class="transition-colors hover:bg-elevated/30">
                        <td class="border-b border-default px-3 py-4 align-top">
                          <UButton
                            v-if="hasMultipleCommercialLines(item)"
                            :icon="isArticleExpanded(item.article_id) ? 'i-lucide-chevron-down' : 'i-lucide-chevron-right'"
                            color="neutral"
                            variant="ghost"
                            size="xs"
                            square
                            :aria-label="isArticleExpanded(item.article_id) ? 'Masquer les lignes commerciales' : 'Afficher les lignes commerciales'"
                            @click="toggleArticleExpansion(item)"
                          />
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <p class="font-semibold text-highlighted">
                            {{ item.nomenclature }}
                          </p>
                          <p class="mt-1 text-xs text-muted">
                            {{ parentLotSubtitle(item) }}
                          </p>
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <div class="flex items-center gap-1 whitespace-nowrap">
                            <UTooltip v-if="item.stock_min_trad != null" text="Stock min traditionnel : consommation moyenne mensuelle × 12">
                              <UBadge color="neutral" variant="outline" size="xs" class="min-w-9 justify-center border-red-200 bg-red-50 px-1 text-[10px] text-red-600">
                                {{ formatInteger(item.stock_min_trad) }}
                              </UBadge>
                            </UTooltip>
                            <UTooltip text="Stock sécurité calculé par prévision et variabilité">
                              <span class="min-w-10 text-center font-semibold text-highlighted">
                                {{ formatInteger(item.safety_stock) }}
                              </span>
                            </UTooltip>
                            <UTooltip v-if="item.stock_max_trad != null" text="Stock max traditionnel : consommation moyenne mensuelle × 15">
                              <UBadge color="neutral" variant="outline" size="xs" class="min-w-9 justify-center border-blue-200 bg-blue-50 px-1 text-[10px] text-blue-600">
                                {{ formatInteger(item.stock_max_trad) }}
                              </UBadge>
                            </UTooltip>
                          </div>
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <div class="flex items-center gap-1 whitespace-nowrap">
                            <UTooltip text="Point de commande calculé par prévision + stock sécurité">
                              <span class="min-w-10 font-semibold text-highlighted">
                                {{ formatInteger(item.reorder_point) }}
                              </span>
                            </UTooltip>
                            <UTooltip v-if="item.point_cmd_trad != null" text="Point de commande traditionnel : consommation moyenne mensuelle × 4">
                              <UBadge color="neutral" variant="outline" size="xs" class="min-w-9 justify-center border-cyan-200 bg-cyan-50 px-1 text-[10px] text-cyan-700">
                                {{ formatInteger(item.point_cmd_trad) }}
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
                            <span v-if="item.risk_expiration_percentage == null" class="text-muted">—</span>
                            <UBadge
                              v-else
                              color="neutral"
                              variant="outline"
                              class="min-w-14 justify-center"
                              :class="expiryBadgeClass(item.risk_expiration_percentage)"
                            >
                              {{ formatPercent(item.risk_expiration_percentage) }}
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
                            :class="shortageBadgeClass(item.shortage_level)"
                          >
                            {{ item.shortage_level }}
                          </UBadge>
                        </td>
                      </tr>
                      <tr
                        v-for="line in isArticleExpanded(item.article_id) && hasMultipleCommercialLines(item) ? item.commercial_lines : []"
                        :key="`${item.article_id}-${line.idarticulo}-${line.lot ?? 'sans-lot'}`"
                        class="bg-elevated/20 text-sm text-toned"
                      >
                        <td class="border-b border-default px-3 py-4" />
                        <td class="border-b border-default px-4 py-4">
                          <span class="block whitespace-normal break-words font-medium leading-5 text-highlighted">
                            {{ line.articulo || '—' }}
                          </span>
                        </td>
                        <td class="border-b border-default px-4 py-4" />
                        <td class="border-b border-default px-4 py-4" />
                        <td class="border-b border-default px-4 py-4 font-medium text-highlighted">
                          {{ formatInteger(line.stock_initial) }}
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          {{ formatInteger(line.prevision_qte) }}
                        </td>
                        <td class="border-b border-default px-4 py-4 whitespace-nowrap">
                          {{ formatDate(line.expiry_date) }}
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <UBadge
                            v-if="line.expiry_risk_percent != null"
                            color="neutral"
                            variant="outline"
                            class="min-w-14 justify-center"
                            :class="expiryBadgeClass(line.expiry_risk_percent)"
                          >
                            {{ formatPercent(line.expiry_risk_percent) }}
                          </UBadge>
                          <span v-else class="text-muted">—</span>
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <UBadge
                            v-if="line.manque_qte != null"
                            color="neutral"
                            variant="outline"
                            class="min-w-14 justify-center"
                            :class="manqueBadgeClass(line.manque_qte)"
                          >
                            {{ formatInteger(line.manque_qte) }}
                          </UBadge>
                          <span v-else class="text-muted">—</span>
                        </td>
                        <td class="border-b border-default px-4 py-4">
                          <UBadge
                            color="neutral"
                            variant="outline"
                            class="min-w-16 justify-center"
                            :class="shortageBadgeClass(commercialLineShortageLabel(line))"
                          >
                            {{ commercialLineShortageLabel(line) }}
                          </UBadge>
                        </td>
                      </tr>
                    </template>
                  </template>

                  <tr v-else-if="response && hasActiveFilters">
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

                  <tr v-else-if="response">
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

            <nav class="flex flex-wrap items-center gap-1.5 select-none" aria-label="Pagination des risques">
              <UButton
                label="Précédent"
                icon="i-lucide-chevron-left"
                color="neutral"
                variant="outline"
                size="sm"
                :disabled="page <= 1 || isLoading || total === 0"
                @click="setPage(page - 1)"
              />

              <template v-for="(paginationItem, index) in paginationItems" :key="`${paginationItem}-${index}`">
                <span
                  v-if="paginationItem === 'ellipsis'"
                  class="px-2 text-sm text-muted"
                  aria-hidden="true"
                >
                  …
                </span>
                <UButton
                  v-else
                  :label="String(paginationItem)"
                  color="neutral"
                  :variant="paginationItem === page ? 'solid' : 'ghost'"
                  size="sm"
                  square
                  :disabled="isLoading || total === 0"
                  :aria-current="paginationItem === page ? 'page' : undefined"
                  @click="setPage(paginationItem)"
                />
              </template>

              <UButton
                label="Suivant"
                trailing-icon="i-lucide-chevron-right"
                color="neutral"
                variant="outline"
                size="sm"
                :disabled="page >= pageCount || isLoading || total === 0"
                @click="setPage(page + 1)"
              />
            </nav>
          </div>
        </section>
      </div>
    </template>
  </UDashboardPanel>
</template>

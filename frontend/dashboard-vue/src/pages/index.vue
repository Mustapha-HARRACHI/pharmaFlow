<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useTemplateRef } from 'vue'
import {
  VisArea,
  VisAxis,
  VisCrosshair,
  VisLine,
  VisTooltip,
  VisXYContainer
} from '@unovis/vue'
import { useElementSize } from '@vueuse/core'

import { useDashboard } from '../composables/useDashboard'
import { useNotifications } from '../composables/useNotifications'
import {
  getDashboardOverview,
  type DashboardOverviewResponse,
  type DashboardRiskLevel,
  type DashboardTopStockValueItem
} from '../services/dashboardApi'

interface DashboardKpiCard {
  label: string
  value: string
  description: string
  icon: string
  tone: 'cyan' | 'green' | 'amber' | 'violet' | 'red' | 'orange'
}

interface OperationalNotice {
  title: string
  description: string
  value?: string
  icon: string
  tone: 'success' | 'warning' | 'neutral' | 'error'
}

interface DistributionItem {
  label: string
  value: number
  colorClass: string
  dotClass: string
}

interface ForecastStat {
  label: string
  value: string
  icon: string
}

interface ExpiryHorizonItem {
  label: string
  value: number
  description: string
  colorClass: string
}

interface MonthlyChartPoint {
  month: string
  quantity: number
}

const { isNotificationsSlideoverOpen } = useDashboard()
const { unreadCount } = useNotifications()

const overview = ref<DashboardOverviewResponse | null>(null)
const isLoading = ref(false)
const errorMessage = ref('')
const requestVersion = ref(0)
const monthlyChartRef = useTemplateRef<HTMLElement | null>('monthlyChartRef')
const { width: monthlyChartWidth } = useElementSize(monthlyChartRef)

const initialLoading = computed(() => isLoading.value && overview.value === null)
const forecastCoveragePercent = computed(() => {
  const forecasting = overview.value?.forecasting
  if (!forecasting || forecasting.forecastable_articles <= 0) return 0
  return Math.min(
    100,
    Math.round(
      (forecasting.cached_articles / forecasting.forecastable_articles) * 100
    )
  )
})

const missingForecastCount = computed(() => {
  const data = overview.value
  if (!data) return 0
  return Math.max(
    data.risks.unevaluated_articles,
    data.forecasting.forecastable_articles - data.forecasting.cached_articles,
    0
  )
})

const imminentExpiryCount = computed(() => {
  const horizons = overview.value?.expiry_horizons
  if (!horizons) return 0
  return horizons.expired_or_due + horizons.less_30_days
})

const kpiCards = computed<DashboardKpiCard[]>(() => {
  const data = overview.value
  if (!data) return []

  return [
    {
      label: 'Total articles',
      value: formatNumber(data.inventory.total_articles),
      description: `${formatNumber(data.inventory.family_900_articles)} articles famille 900`,
      icon: 'i-lucide-package',
      tone: 'cyan'
    },
    {
      label: 'Stock total',
      value: formatQuantity(data.inventory.stock_total),
      description: `${formatNumber(data.inventory.commercial_lines)} lignes commerciales`,
      icon: 'i-lucide-warehouse',
      tone: 'green'
    },
    {
      label: 'Valeur du stock',
      value: formatCurrencyMAD(data.inventory.stock_value_total),
      description: 'Valeur estimée du stock',
      icon: 'i-lucide-coins',
      tone: 'amber'
    },
    {
      label: 'Couverture prévision',
      value: `${forecastCoveragePercent.value}%`,
      description: `${formatNumber(data.forecasting.cached_articles)}/${formatNumber(data.forecasting.forecastable_articles)} articles forecastables`,
      icon: 'i-lucide-chart-no-axes-combined',
      tone: 'violet'
    },
    {
      label: 'Ruptures élevées',
      value: formatNumber(data.risks.shortage.high),
      description: 'Articles en risque élevé',
      icon: 'i-lucide-triangle-alert',
      tone: 'red'
    },
    {
      label: 'Péremptions élevées',
      value: formatNumber(data.risks.expiry.high),
      description: 'Articles ou lignes à surveiller',
      icon: 'i-lucide-calendar-clock',
      tone: 'orange'
    }
  ]
})

const operationalNotices = computed<OperationalNotice[]>(() => {
  const data = overview.value
  if (!data) return []

  const coverage = data.status.risk_coverage
  const coverageNotice: OperationalNotice = coverage === 'complete'
    ? {
        title: 'Couverture complète',
        description: 'Tous les articles forecastables disposent d’un risque calculable en cache.',
        icon: 'i-lucide-circle-check',
        tone: 'success'
      }
    : coverage === 'partial'
      ? {
          title: 'Couverture partielle',
          description: 'Certains articles n’ont pas de prévision en cache.',
          icon: 'i-lucide-circle-alert',
          tone: 'warning'
        }
      : {
          title: 'Risques non couverts',
          description: 'Aucun risque en cache n’est actuellement calculable.',
          icon: 'i-lucide-circle-dashed',
          tone: 'neutral'
        }

  return [
    coverageNotice,
    {
      title: 'Prévisions manquantes',
      description: 'Articles forecastables sans risque calculable.',
      value: formatNumber(missingForecastCount.value),
      icon: 'i-lucide-database-zap',
      tone: missingForecastCount.value > 0 ? 'warning' : 'success'
    },
    {
      title: 'Péremptions imminentes',
      description: 'Lignes expirées, dues ou à moins de 30 jours.',
      value: formatNumber(imminentExpiryCount.value),
      icon: 'i-lucide-timer',
      tone: imminentExpiryCount.value > 0 ? 'error' : 'success'
    }
  ]
})

const monthlyConsumptionData = computed<MonthlyChartPoint[]>(() =>
  (overview.value?.charts.monthly_consumption ?? [])
    .map(point => ({
      month: point.month,
      quantity: numericValue(point.quantity) ?? 0
    }))
)

const monthlyConsumptionTotal = computed(() =>
  monthlyConsumptionData.value.reduce(
    (total, point) => total + point.quantity,
    0
  )
)

const shortageDistribution = computed<DistributionItem[]>(() => {
  const counts = overview.value?.risks.shortage
  if (!counts) return []
  return [
    {
      label: 'Élevé',
      value: counts.high,
      colorClass: 'bg-red-500',
      dotClass: 'bg-red-500'
    },
    {
      label: 'Moyen',
      value: counts.medium,
      colorClass: 'bg-amber-500',
      dotClass: 'bg-amber-500'
    },
    {
      label: 'Faible',
      value: counts.low,
      colorClass: 'bg-emerald-500',
      dotClass: 'bg-emerald-500'
    }
  ]
})

const expiryDistribution = computed<DistributionItem[]>(() => {
  const counts = overview.value?.risks.expiry
  if (!counts) return []
  return [
    {
      label: 'Élevé',
      value: counts.high,
      colorClass: 'bg-red-500',
      dotClass: 'bg-red-500'
    },
    {
      label: 'Moyen',
      value: counts.medium,
      colorClass: 'bg-amber-500',
      dotClass: 'bg-amber-500'
    },
    {
      label: 'Faible',
      value: counts.low,
      colorClass: 'bg-emerald-500',
      dotClass: 'bg-emerald-500'
    },
    {
      label: 'Inconnu',
      value: counts.unknown,
      colorClass: 'bg-slate-400',
      dotClass: 'bg-slate-400'
    }
  ]
})

const shortageDistributionTotal = computed(() =>
  shortageDistribution.value.reduce((total, item) => total + item.value, 0)
)

const expiryDistributionTotal = computed(() =>
  expiryDistribution.value.reduce((total, item) => total + item.value, 0)
)

const topStockValue = computed(() =>
  (overview.value?.charts.top_stock_value ?? []).slice(0, 10)
)

const maximumStockValue = computed(() =>
  Math.max(
    0,
    ...topStockValue.value.map(item => numericValue(item.stock_value) ?? 0)
  )
)

const forecastStats = computed<ForecastStat[]>(() => {
  const forecasting = overview.value?.forecasting
  if (!forecasting) return []
  return [
    {
      label: 'Articles forecastables',
      value: formatNumber(forecasting.forecastable_articles),
      icon: 'i-lucide-chart-spline'
    },
    {
      label: 'Prévisions en cache',
      value: formatNumber(forecasting.cached_articles),
      icon: 'i-lucide-database'
    },
    {
      label: 'Historique insuffisant',
      value: formatNumber(forecasting.insufficient_history_articles),
      icon: 'i-lucide-hourglass'
    },
    {
      label: 'Sans historique',
      value: formatNumber(forecasting.no_history_articles),
      icon: 'i-lucide-file-question'
    },
    {
      label: 'Lignes en cache',
      value: formatNumber(forecasting.forecast_cache_rows),
      icon: 'i-lucide-rows-3'
    },
    {
      label: 'Dernière prévision',
      value: formatDateTime(forecasting.latest_forecast_at),
      icon: 'i-lucide-clock-3'
    }
  ]
})

const expiryHorizonItems = computed<ExpiryHorizonItem[]>(() => {
  const horizons = overview.value?.expiry_horizons
  if (!horizons) return []
  return [
    {
      label: 'Expiré / dû',
      value: horizons.expired_or_due,
      description: 'Date atteinte',
      colorClass: 'border-red-200 bg-red-50 text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300'
    },
    {
      label: '< 30 jours',
      value: horizons.less_30_days,
      description: 'Action rapide',
      colorClass: 'border-orange-200 bg-orange-50 text-orange-700 dark:border-orange-900/60 dark:bg-orange-950/30 dark:text-orange-300'
    },
    {
      label: '30–90 jours',
      value: horizons.between_30_90_days,
      description: 'À anticiper',
      colorClass: 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-300'
    },
    {
      label: '> 90 jours',
      value: horizons.more_90_days,
      description: 'Horizon long',
      colorClass: 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-300'
    },
    {
      label: 'Date manquante',
      value: horizons.missing_expiry,
      description: 'Donnée à compléter',
      colorClass: 'border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-300'
    }
  ]
})

const shortagePriorities = computed(() =>
  (overview.value?.priority_items.shortage ?? []).slice(0, 5)
)

const expiryPriorities = computed(() =>
  (overview.value?.priority_items.expiry ?? []).slice(0, 5)
)

const monthlyChartX = (_point: MonthlyChartPoint, index: number) => index
const monthlyChartY = (point: MonthlyChartPoint) => point.quantity

function numericValue(value: number | string | null | undefined): number | null {
  if (value == null || value === '') return null
  const normalized = typeof value === 'string' ? value.replace(',', '.') : value
  const parsed = Number(normalized)
  return Number.isFinite(parsed) ? parsed : null
}

function formatNumber(value: number | string | null | undefined): string {
  const parsed = numericValue(value)
  if (parsed == null) return '—'
  return Math.round(parsed).toLocaleString('fr-FR')
}

function formatQuantity(value: number | string | null | undefined): string {
  return formatNumber(value)
}

function formatCurrencyMAD(value: number | string | null | undefined): string {
  const parsed = numericValue(value)
  if (parsed == null) return '—'
  return `${Math.round(parsed).toLocaleString('fr-FR')} MAD`
}

function formatPercent(value: number | string | null | undefined): string {
  const parsed = numericValue(value)
  if (parsed == null) return '—'
  return `${Math.max(0, Math.round(parsed)).toLocaleString('fr-FR')}%`
}

function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const dateOnly = value.slice(0, 10)
  const [year, month, day] = dateOnly.split('-')
  if (!year || !month || !day) return value
  return `${day}/${month}/${year}`
}

function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return '—'
  return new Intl.DateTimeFormat('fr-FR', {
    dateStyle: 'medium',
    timeStyle: 'short'
  }).format(parsed)
}

function formatMonth(value: string): string {
  const [year, month] = value.split('-').map(Number)
  if (!year || !month) return value
  return new Intl.DateTimeFormat('fr-FR', {
    month: 'short',
    year: '2-digit'
  }).format(new Date(year, month - 1, 1))
}

function formatCompactQuantity(value: number): string {
  return new Intl.NumberFormat('fr-FR', {
    notation: 'compact',
    maximumFractionDigits: 1
  }).format(value)
}

function monthlyChartTicks(index: number): string {
  const point = monthlyConsumptionData.value[index]
  if (!point) return ''
  const interval = Math.max(1, Math.ceil(monthlyConsumptionData.value.length / 6))
  if (
    index !== 0
    && index !== monthlyConsumptionData.value.length - 1
    && index % interval !== 0
  ) {
    return ''
  }
  return formatMonth(point.month)
}

function monthlyChartTooltip(point: MonthlyChartPoint): string {
  return `${formatMonth(point.month)} : ${formatQuantity(point.quantity)} unités`
}

function distributionWidth(value: number, total: number): string {
  if (total <= 0 || value <= 0) return '0%'
  return `${Math.max(3, (value / total) * 100)}%`
}

function topStockBarWidth(item: DashboardTopStockValueItem): string {
  const value = numericValue(item.stock_value) ?? 0
  if (maximumStockValue.value <= 0 || value <= 0) return '0%'
  return `${Math.max(2, (value / maximumStockValue.value) * 100)}%`
}

function kpiToneClasses(tone: DashboardKpiCard['tone']): string {
  const classes: Record<DashboardKpiCard['tone'], string> = {
    cyan: 'bg-cyan-100 text-cyan-700 ring-cyan-200 dark:bg-cyan-950/40 dark:text-cyan-300 dark:ring-cyan-900',
    green: 'bg-emerald-100 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900',
    amber: 'bg-amber-100 text-amber-700 ring-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:ring-amber-900',
    violet: 'bg-violet-100 text-violet-700 ring-violet-200 dark:bg-violet-950/40 dark:text-violet-300 dark:ring-violet-900',
    red: 'bg-red-100 text-red-700 ring-red-200 dark:bg-red-950/40 dark:text-red-300 dark:ring-red-900',
    orange: 'bg-orange-100 text-orange-700 ring-orange-200 dark:bg-orange-950/40 dark:text-orange-300 dark:ring-orange-900'
  }
  return classes[tone]
}

function noticeClasses(tone: OperationalNotice['tone']): string {
  const classes: Record<OperationalNotice['tone'], string> = {
    success: 'border-emerald-200 bg-emerald-50/70 text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/20 dark:text-emerald-300',
    warning: 'border-amber-200 bg-amber-50/70 text-amber-700 dark:border-amber-900/60 dark:bg-amber-950/20 dark:text-amber-300',
    neutral: 'border-default bg-elevated/40 text-toned',
    error: 'border-red-200 bg-red-50/70 text-red-700 dark:border-red-900/60 dark:bg-red-950/20 dark:text-red-300'
  }
  return classes[tone]
}

function shortageLabel(level: DashboardRiskLevel): string {
  const labels: Record<DashboardRiskLevel, string> = {
    high: 'Élevé',
    medium: 'Moyen',
    low: 'Faible'
  }
  return labels[level]
}

function shortageBadgeClass(level: DashboardRiskLevel): string {
  const classes: Record<DashboardRiskLevel, string> = {
    high: 'border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300',
    medium: 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300',
    low: 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300'
  }
  return classes[level]
}

function expiryBadgeClass(value: number | string | null | undefined): string {
  const percent = numericValue(value)
  if (percent == null) return 'border-default bg-elevated text-muted'
  if (percent > 70) {
    return 'border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300'
  }
  if (percent > 30) {
    return 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300'
  }
  return 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300'
}

async function loadDashboard(): Promise<void> {
  const version = requestVersion.value + 1
  requestVersion.value = version
  isLoading.value = true
  errorMessage.value = ''

  try {
    const response = await getDashboardOverview()
    if (version !== requestVersion.value) return
    overview.value = response
  } catch (error) {
    if (version !== requestVersion.value) return
    errorMessage.value = error instanceof Error
      ? error.message
      : 'Impossible de charger le tableau de bord.'
  } finally {
    if (version === requestVersion.value) {
      isLoading.value = false
    }
  }
}

onMounted(() => {
  void loadDashboard()
})

onBeforeUnmount(() => {
  requestVersion.value += 1
})
</script>

<template>
  <UDashboardPanel id="home">
    <template #header>
      <UDashboardNavbar title="Dashboard" class="select-none" :ui="{ right: 'gap-2' }">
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
              <UChip
                color="error"
                inset
                :show="unreadCount > 0"
              >
                <UIcon name="i-lucide-bell" class="size-5 shrink-0" />
              </UChip>
            </UButton>
          </UTooltip>
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div class="space-y-6">
        <section class="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <div class="mb-2 inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-primary">
              <UIcon name="i-lucide-layout-dashboard" class="size-4" />
              Pilotage opérationnel
            </div>
            <h1 class="text-2xl font-semibold text-highlighted sm:text-3xl">
              Dashboard
            </h1>
            <p class="mt-2 max-w-2xl text-sm leading-6 text-muted sm:text-base">
              Vue globale du stock, des prévisions et des risques opérationnels.
            </p>
          </div>

          <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div class="grid gap-2 text-sm sm:grid-cols-2">
              <div class="rounded-lg border border-default bg-elevated/40 px-3 py-2">
                <p class="text-xs text-muted">
                  Données jusqu’au
                </p>
                <p class="mt-0.5 font-semibold text-highlighted">
                  {{ formatDate(overview?.reference_date) }}
                </p>
              </div>
              <div class="rounded-lg border border-default bg-elevated/40 px-3 py-2">
                <p class="text-xs text-muted">
                  Mis à jour
                </p>
                <p class="mt-0.5 font-semibold text-highlighted">
                  {{ formatDateTime(overview?.generated_at) }}
                </p>
              </div>
            </div>

            <UButton
              label="Actualiser"
              icon="i-lucide-refresh-cw"
              color="primary"
              :loading="isLoading"
              :disabled="isLoading"
              @click="loadDashboard"
            />
          </div>
        </section>

        <div v-if="initialLoading" class="space-y-6" role="status" aria-live="polite">
          <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
            <USkeleton v-for="index in 6" :key="index" class="h-32 rounded-xl" />
          </div>
          <div class="grid gap-4 xl:grid-cols-3">
            <USkeleton class="h-80 rounded-xl xl:col-span-2" />
            <USkeleton class="h-80 rounded-xl" />
            <USkeleton class="h-80 rounded-xl" />
            <USkeleton class="h-80 rounded-xl xl:col-span-2" />
          </div>
          <div class="grid gap-4 xl:grid-cols-2">
            <USkeleton class="h-72 rounded-xl" />
            <USkeleton class="h-72 rounded-xl" />
          </div>
        </div>

        <div v-else-if="errorMessage && !overview" class="py-10">
          <UAlert
            color="error"
            variant="subtle"
            icon="i-lucide-circle-alert"
            title="Impossible de charger le Dashboard"
            :description="errorMessage"
          >
            <template #actions>
              <UButton
                label="Réessayer"
                icon="i-lucide-refresh-cw"
                color="error"
                variant="soft"
                :loading="isLoading"
                @click="loadDashboard"
              />
            </template>
          </UAlert>
        </div>

        <template v-else-if="overview">
          <UAlert
            v-if="errorMessage"
            color="error"
            variant="subtle"
            icon="i-lucide-circle-alert"
            title="Actualisation impossible"
            :description="errorMessage"
          />

          <section class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
            <UCard
              v-for="card in kpiCards"
              :key="card.label"
              class="overflow-hidden"
            >
              <div class="flex h-full items-start gap-3">
                <div
                  class="flex size-11 shrink-0 items-center justify-center rounded-xl ring-1 ring-inset"
                  :class="kpiToneClasses(card.tone)"
                >
                  <UIcon :name="card.icon" class="size-5" />
                </div>
                <div class="min-w-0">
                  <p class="text-xs font-semibold uppercase tracking-wide text-dimmed">
                    {{ card.label }}
                  </p>
                  <p class="mt-1 break-words text-2xl font-semibold text-highlighted">
                    {{ card.value }}
                  </p>
                  <p class="mt-1 text-xs leading-5 text-muted">
                    {{ card.description }}
                  </p>
                </div>
              </div>
            </UCard>
          </section>

          <section class="grid gap-3 md:grid-cols-3">
            <div
              v-for="notice in operationalNotices"
              :key="notice.title"
              class="flex items-start gap-3 rounded-xl border px-4 py-3"
              :class="noticeClasses(notice.tone)"
            >
              <UIcon :name="notice.icon" class="mt-0.5 size-5 shrink-0" />
              <div class="min-w-0 flex-1">
                <div class="flex items-start justify-between gap-3">
                  <p class="text-sm font-semibold">
                    {{ notice.title }}
                  </p>
                  <span v-if="notice.value" class="text-lg font-bold">
                    {{ notice.value }}
                  </span>
                </div>
                <p class="mt-1 text-xs leading-5 opacity-80">
                  {{ notice.description }}
                </p>
              </div>
            </div>
          </section>

          <section class="grid gap-4 xl:grid-cols-3">
            <UCard
              ref="monthlyChartRef"
              class="xl:col-span-2"
              :ui="{ root: 'overflow-visible', body: 'pt-0!' }"
            >
              <template #header>
                <div class="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h2 class="text-base font-semibold text-highlighted">
                      Consommation mensuelle
                    </h2>
                    <p class="mt-1 text-sm text-muted">
                      Évolution sur les 12 derniers mois disponibles
                    </p>
                  </div>
                  <div class="text-left sm:text-right">
                    <p class="text-xs uppercase tracking-wide text-dimmed">
                      Total période
                    </p>
                    <p class="mt-1 text-lg font-semibold text-highlighted">
                      {{ formatQuantity(monthlyConsumptionTotal) }} unités
                    </p>
                  </div>
                </div>
              </template>

              <div
                v-if="monthlyConsumptionData.length === 0"
                class="flex h-64 flex-col items-center justify-center rounded-lg border border-dashed border-default text-center"
              >
                <UIcon name="i-lucide-chart-no-axes-column" class="size-7 text-muted" />
                <p class="mt-3 text-sm font-medium text-highlighted">
                  Aucune consommation disponible
                </p>
                <p class="mt-1 text-xs text-muted">
                  La tendance apparaîtra après l’import de consommations.
                </p>
              </div>

              <VisXYContainer
                v-else
                :data="monthlyConsumptionData"
                :padding="{ top: 24, right: 12, bottom: 38, left: 50 }"
                :y-domain="[0, undefined]"
                class="h-64"
                :width="monthlyChartWidth"
              >
                <VisLine
                  :x="monthlyChartX"
                  :y="monthlyChartY"
                  color="var(--ui-primary)"
                  :line-width="2.5"
                />
                <VisArea
                  :x="monthlyChartX"
                  :y="monthlyChartY"
                  color="var(--ui-primary)"
                  :opacity="0.12"
                />
                <VisAxis
                  type="x"
                  :x="monthlyChartX"
                  :tick-format="monthlyChartTicks"
                />
                <VisAxis
                  type="y"
                  :y="monthlyChartY"
                  :tick-format="formatCompactQuantity"
                />
                <VisCrosshair
                  color="var(--ui-primary)"
                  :template="monthlyChartTooltip"
                />
                <VisTooltip />
              </VisXYContainer>
            </UCard>

            <UCard>
              <template #header>
                <div>
                  <h2 class="text-base font-semibold text-highlighted">
                    Répartition des ruptures
                  </h2>
                  <p class="mt-1 text-sm text-muted">
                    {{ formatNumber(overview.risks.evaluated_articles) }} articles évalués en cache
                  </p>
                </div>
              </template>

              <div
                v-if="shortageDistributionTotal === 0"
                class="flex h-56 flex-col items-center justify-center rounded-lg border border-dashed border-default text-center"
              >
                <UIcon name="i-lucide-shield-question" class="size-7 text-muted" />
                <p class="mt-3 text-sm text-muted">
                  Aucun risque de rupture calculable en cache.
                </p>
              </div>

              <div v-else class="space-y-5">
                <div
                  v-for="item in shortageDistribution"
                  :key="item.label"
                  class="space-y-2"
                >
                  <div class="flex items-center justify-between gap-3 text-sm">
                    <span class="inline-flex items-center gap-2 font-medium text-toned">
                      <span class="size-2.5 rounded-full" :class="item.dotClass" />
                      {{ item.label }}
                    </span>
                    <span class="font-semibold text-highlighted">
                      {{ formatNumber(item.value) }}
                    </span>
                  </div>
                  <div class="h-2 overflow-hidden rounded-full bg-elevated">
                    <div
                      class="h-full rounded-full transition-all"
                      :class="item.colorClass"
                      :style="{ width: distributionWidth(item.value, shortageDistributionTotal) }"
                    />
                  </div>
                  <p class="text-right text-xs text-muted">
                    {{ formatPercent((item.value / shortageDistributionTotal) * 100) }}
                  </p>
                </div>
              </div>
            </UCard>

            <UCard>
              <template #header>
                <div>
                  <h2 class="text-base font-semibold text-highlighted">
                    Répartition des péremptions
                  </h2>
                  <p class="mt-1 text-sm text-muted">
                    Exposition estimée à partir des prévisions en cache
                  </p>
                </div>
              </template>

              <div
                v-if="expiryDistributionTotal === 0"
                class="flex h-56 flex-col items-center justify-center rounded-lg border border-dashed border-default text-center"
              >
                <UIcon name="i-lucide-calendar-question" class="size-7 text-muted" />
                <p class="mt-3 text-sm text-muted">
                  Aucun risque de péremption calculable en cache.
                </p>
              </div>

              <div v-else class="space-y-4">
                <div
                  v-for="item in expiryDistribution"
                  :key="item.label"
                  class="space-y-2"
                >
                  <div class="flex items-center justify-between gap-3 text-sm">
                    <span class="inline-flex items-center gap-2 font-medium text-toned">
                      <span class="size-2.5 rounded-full" :class="item.dotClass" />
                      {{ item.label }}
                    </span>
                    <span class="font-semibold text-highlighted">
                      {{ formatNumber(item.value) }}
                    </span>
                  </div>
                  <div class="h-2 overflow-hidden rounded-full bg-elevated">
                    <div
                      class="h-full rounded-full transition-all"
                      :class="item.colorClass"
                      :style="{ width: distributionWidth(item.value, expiryDistributionTotal) }"
                    />
                  </div>
                </div>
              </div>
            </UCard>

            <UCard class="xl:col-span-2">
              <template #header>
                <div>
                  <h2 class="text-base font-semibold text-highlighted">
                    Top valeur du stock
                  </h2>
                  <p class="mt-1 text-sm text-muted">
                    Articles classés par valeur de stock estimée
                  </p>
                </div>
              </template>

              <div
                v-if="topStockValue.length === 0"
                class="flex h-56 flex-col items-center justify-center rounded-lg border border-dashed border-default text-center"
              >
                <UIcon name="i-lucide-package-open" class="size-7 text-muted" />
                <p class="mt-3 text-sm text-muted">
                  Aucune valeur de stock disponible.
                </p>
              </div>

              <div v-else class="space-y-4">
                <div
                  v-for="(item, index) in topStockValue"
                  :key="item.article_id"
                  class="grid gap-2 sm:grid-cols-[2rem_minmax(0,1fr)_auto] sm:items-center"
                >
                  <span class="text-sm font-semibold text-dimmed">
                    {{ index + 1 }}
                  </span>
                  <div class="min-w-0">
                    <div class="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
                      <RouterLink
                        :to="`/articles/${item.article_id}`"
                        class="truncate text-sm font-medium text-highlighted hover:text-primary hover:underline"
                      >
                        {{ item.nomenclature }}
                      </RouterLink>
                      <span class="text-xs text-muted">
                        {{ formatQuantity(item.stock_quantity) }} unités
                      </span>
                    </div>
                    <div class="mt-2 h-2 overflow-hidden rounded-full bg-elevated">
                      <div
                        class="h-full rounded-full bg-primary transition-all"
                        :style="{ width: topStockBarWidth(item) }"
                      />
                    </div>
                  </div>
                  <span class="text-sm font-semibold text-highlighted">
                    {{ formatCurrencyMAD(item.stock_value) }}
                  </span>
                </div>
              </div>
            </UCard>
          </section>

          <section class="grid gap-4 xl:grid-cols-2">
            <UCard>
              <template #header>
                <div class="flex items-start justify-between gap-4">
                  <div>
                    <h2 class="text-base font-semibold text-highlighted">
                      État des prévisions
                    </h2>
                    <p class="mt-1 text-sm text-muted">
                      Couverture du cache sans génération automatique
                    </p>
                  </div>
                  <span class="text-2xl font-semibold text-violet-600 dark:text-violet-300">
                    {{ forecastCoveragePercent }}%
                  </span>
                </div>
              </template>

              <div class="h-2 overflow-hidden rounded-full bg-violet-100 dark:bg-violet-950/50">
                <div
                  class="h-full rounded-full bg-violet-600 transition-all"
                  :style="{ width: `${forecastCoveragePercent}%` }"
                />
              </div>
              <p class="mt-2 text-xs text-muted">
                {{ formatNumber(overview.forecasting.cached_articles) }} articles en cache sur
                {{ formatNumber(overview.forecasting.forecastable_articles) }} forecastables.
              </p>

              <div class="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <div
                  v-for="item in forecastStats"
                  :key="item.label"
                  class="rounded-lg border border-default bg-elevated/30 p-3"
                >
                  <UIcon :name="item.icon" class="size-4 text-violet-600 dark:text-violet-300" />
                  <p class="mt-3 text-xs text-muted">
                    {{ item.label }}
                  </p>
                  <p class="mt-1 text-sm font-semibold text-highlighted">
                    {{ item.value }}
                  </p>
                </div>
              </div>
            </UCard>

            <UCard>
              <template #header>
                <div>
                  <h2 class="text-base font-semibold text-highlighted">
                    Échéances de péremption
                  </h2>
                  <p class="mt-1 text-sm text-muted">
                    Nombre de lignes commerciales par horizon
                  </p>
                </div>
              </template>

              <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
                <div
                  v-for="item in expiryHorizonItems"
                  :key="item.label"
                  class="rounded-lg border p-3"
                  :class="item.colorClass"
                >
                  <p class="text-xs font-semibold uppercase tracking-wide">
                    {{ item.label }}
                  </p>
                  <p class="mt-2 text-2xl font-bold">
                    {{ formatNumber(item.value) }}
                  </p>
                  <p class="mt-1 text-xs opacity-75">
                    {{ item.description }}
                  </p>
                </div>
              </div>
            </UCard>
          </section>

          <section class="grid gap-4 min-[1800px]:grid-cols-2">
            <UCard :ui="{ body: 'p-0! sm:p-0!' }">
              <template #header>
                <div>
                  <h2 class="text-base font-semibold text-highlighted">
                    Priorités de rupture
                  </h2>
                  <p class="mt-1 text-sm text-muted">
                    Articles à traiter en priorité selon les calculs en cache
                  </p>
                </div>
              </template>

              <div
                v-if="shortagePriorities.length === 0"
                class="px-5 py-12 text-center"
              >
                <UIcon name="i-lucide-shield-check" class="mx-auto size-7 text-muted" />
                <p class="mx-auto mt-3 max-w-md text-sm text-muted">
                  Aucune priorité de rupture calculable avec les prévisions en cache.
                </p>
              </div>

              <div v-else class="overflow-x-auto">
                <table class="min-w-[680px] w-full text-sm">
                  <thead class="bg-elevated/50 text-left text-muted">
                    <tr>
                      <th class="px-4 py-3 font-medium">Nomenclature</th>
                      <th class="px-4 py-3 text-right font-medium">Stock</th>
                      <th class="px-4 py-3 text-right font-medium">Prévision</th>
                      <th class="px-4 py-3 text-right font-medium">Manque</th>
                      <th class="px-4 py-3 text-center font-medium">Niveau</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="item in shortagePriorities"
                      :key="item.article_id"
                      class="border-t border-default transition-colors hover:bg-elevated/30"
                    >
                      <td class="px-4 py-3">
                        <RouterLink
                          :to="`/articles/${item.article_id}`"
                          class="font-medium text-highlighted hover:text-primary hover:underline"
                        >
                          {{ item.nomenclature }}
                        </RouterLink>
                        <p class="mt-1 text-xs text-muted">
                          Péremption : {{ formatDate(item.nearest_expiry_date) }}
                        </p>
                      </td>
                      <td class="px-4 py-3 text-right text-toned">
                        {{ formatQuantity(item.stock_total) }}
                      </td>
                      <td class="px-4 py-3 text-right text-toned">
                        {{ formatQuantity(item.prevision_qte) }}
                      </td>
                      <td class="px-4 py-3 text-right font-semibold text-highlighted">
                        {{ formatQuantity(item.manque_qte) }}
                      </td>
                      <td class="px-4 py-3 text-center">
                        <UBadge
                          color="neutral"
                          variant="outline"
                          :class="shortageBadgeClass(item.shortage_level)"
                        >
                          {{ shortageLabel(item.shortage_level) }}
                        </UBadge>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </UCard>

            <UCard :ui="{ body: 'p-0! sm:p-0!' }">
              <template #header>
                <div>
                  <h2 class="text-base font-semibold text-highlighted">
                    Priorités de péremption
                  </h2>
                  <p class="mt-1 text-sm text-muted">
                    Lignes commerciales avec la plus forte exposition estimée
                  </p>
                </div>
              </template>

              <div
                v-if="expiryPriorities.length === 0"
                class="px-5 py-12 text-center"
              >
                <UIcon name="i-lucide-calendar-check" class="mx-auto size-7 text-muted" />
                <p class="mx-auto mt-3 max-w-md text-sm text-muted">
                  Aucune priorité de péremption calculable avec les prévisions en cache.
                </p>
              </div>

              <div v-else class="overflow-x-auto">
                <table class="min-w-[760px] w-full text-sm">
                  <thead class="bg-elevated/50 text-left text-muted">
                    <tr>
                      <th class="px-4 py-3 font-medium">Article / ligne commerciale</th>
                      <th class="px-4 py-3 font-medium">Péremption</th>
                      <th class="px-4 py-3 text-right font-medium">Stock</th>
                      <th class="px-4 py-3 text-center font-medium">% péremption</th>
                      <th class="px-4 py-3 text-right font-medium">Valeur exposée</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="(item, index) in expiryPriorities"
                      :key="`${item.article_id}-${item.commercial_article}-${index}`"
                      class="border-t border-default transition-colors hover:bg-elevated/30"
                    >
                      <td class="px-4 py-3">
                        <RouterLink
                          :to="`/articles/${item.article_id}`"
                          class="font-medium text-highlighted hover:text-primary hover:underline"
                        >
                          {{ item.nomenclature }}
                        </RouterLink>
                        <p class="mt-1 text-xs text-muted">
                          {{ item.commercial_article }}
                          <span v-if="item.lot"> · Lot {{ item.lot }}</span>
                        </p>
                      </td>
                      <td class="px-4 py-3 whitespace-nowrap text-toned">
                        {{ formatDate(item.expiry_date) }}
                      </td>
                      <td class="px-4 py-3 text-right text-toned">
                        {{ formatQuantity(item.stock_quantity) }}
                      </td>
                      <td class="px-4 py-3 text-center">
                        <UBadge
                          color="neutral"
                          variant="outline"
                          :class="expiryBadgeClass(item.expiry_percent)"
                        >
                          {{ formatPercent(item.expiry_percent) }}
                        </UBadge>
                      </td>
                      <td class="px-4 py-3 text-right font-semibold text-highlighted">
                        {{ formatCurrencyMAD(item.estimated_value_exposed) }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </UCard>
          </section>
        </template>
      </div>
    </template>
  </UDashboardPanel>
</template>

<style scoped>
.unovis-xy-container {
  --vis-crosshair-line-stroke-color: var(--ui-primary);
  --vis-crosshair-circle-stroke-color: var(--ui-bg);
  --vis-axis-grid-color: var(--ui-border);
  --vis-axis-tick-color: var(--ui-border);
  --vis-axis-tick-label-color: var(--ui-text-dimmed);
  --vis-tooltip-background-color: var(--ui-bg);
  --vis-tooltip-border-color: var(--ui-border);
  --vis-tooltip-text-color: var(--ui-text-highlighted);
}
</style>

<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef, watch } from 'vue'
import { subMonths, subYears } from 'date-fns'
import { useRoute, useRouter } from 'vue-router'
import { useElementSize } from '@vueuse/core'
import {
  VisArea,
  VisAxis,
  VisCrosshair,
  VisLine,
  VisScatter,
  VisTooltip,
  VisXYContainer
} from '@unovis/vue'

import {
  forecastArticle,
  getArticleView,
  type ArticleForecastHorizonMode,
  type ArticleForecastHistoryWeeklyPoint,
  type ArticleForecastResponse,
  type ArticleForecastWeeklyPoint,
  type ArticleViewConsumptionChartPoint,
  type ArticleViewConsumptionRow,
  type ArticleViewDemandClass,
  type ArticleViewResponse
} from '../../services/articlesApi'

type PeriodValue = 'last_month' | 'three_months' | 'six_months' | 'last_year' | 'history'
type ForecastHorizonValue =
  | 'next_month'
  | 'three_months'
  | 'six_months'
  | 'next_year'
  | 'expiry_date'

interface SummaryCard {
  label: string
  value: string
  suffix?: string
  icon: string
  tone: 'green' | 'blue' | 'amber' | 'mint' | 'teal' | 'purple'
}

interface ConsumptionTableRow {
  date: Date
  dateLabel: string
  dayLabel: string
  monthLabel: string
  quantity: number
}

interface ChartPoint {
  date: Date
  quantity: number
}

interface ForecastWeeklyPointData {
  weekStart: Date
  weekEnd: Date
  quantity: number
  isForecast: boolean
}

interface ForecastChartPoint {
  index: number
  weekStart: Date
  weekEnd: Date
  historical_qte: number | null
  forecast_qte: number | null
  isForecast: boolean
  isExpiryWeek: boolean
}

interface ForecastTableRow {
  key: string
  weekStart: Date
  weekEnd: Date
  monthLabel: string
  quantity: number
  isForecast: boolean
  isExpiryWeek: boolean
}

const route = useRoute('/articles/[id]')
const router = useRouter()
const toast = useToast()

const articleView = ref<ArticleViewResponse | null>(null)
const defaultForecastResponse = ref<ArticleForecastResponse | null>(null)
const expiryForecastResponse = ref<ArticleForecastResponse | null>(null)
const isLoading = ref(true)
const isForecastLoading = ref(false)
const errorMessage = ref('')
const forecastErrorMessage = ref('')
const selectedPeriod = ref<PeriodValue>('last_month')
const selectedForecastHorizon = ref<ForecastHorizonValue>('next_month')
const chartCardRef = useTemplateRef<HTMLElement | null>('chartCardRef')
const { width } = useElementSize(chartCardRef)

const periodOptions: { label: string, value: PeriodValue }[] = [
  { label: 'Dernier mois', value: 'last_month' },
  { label: '3 mois', value: 'three_months' },
  { label: '6 mois', value: 'six_months' },
  { label: 'Dernière année', value: 'last_year' },
  { label: 'Historique', value: 'history' }
]

const historyWeekCounts: Record<PeriodValue, number | null> = {
  last_month: 4,
  three_months: 13,
  six_months: 26,
  last_year: 52,
  history: null
}

const forecastHorizonWeekCounts: Record<
  Exclude<ForecastHorizonValue, 'expiry_date'>,
  number
> = {
  next_month: 4,
  three_months: 13,
  six_months: 26,
  next_year: 52
}

const FAMILY_LABELS: Record<number, string> = {
  900: 'F-MEDICAMENTS',
  901: 'F-FONGIBLES',
  902: 'LAIT MEDICAL',
  903: 'PAMP',
  904: 'PRESTATION DE DESINFECTION',
  905: 'OSTEOSYNTHESE ET PROTHESE',
  906: 'R-RADIO-ACTIF PHARMACEUTIQUES',
  907: 'GAZ MEDICAUX',
  908: 'PRÉPARATION&MATIÈRE PREMIÈRE',
  909: 'PREPARATOIRE DE LA PHARMACIE',
  910: 'F-PRODUITS SANGUINS LABILES',
  920: 'ARTICLES DU LABORATOIRE'
}

const dayLabels = ['Dimanche', 'Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi']
const monthLabels = [
  'Janvier',
  'Février',
  'Mars',
  'Avril',
  'Mai',
  'Juin',
  'Juillet',
  'Août',
  'Septembre',
  'Octobre',
  'Novembre',
  'Décembre'
]

const articleId = computed(() => Number(route.params.id))
const article = computed(() => articleView.value?.article ?? null)
const canShowDemandClass = computed(() => article.value?.famille_code === 900)
const canShowForecast = computed(() => articleView.value?.can_forecast === true)
const isForecastMode = computed(() => (
  defaultForecastResponse.value !== null
  || expiryForecastResponse.value !== null
))
const summaryGridClass = computed(() => canShowDemandClass.value ? 'xl:grid-cols-3 2xl:grid-cols-6' : 'xl:grid-cols-5')

const pageTitle = computed(() => {
  const currentArticle = article.value
  if (!currentArticle) return 'Article'
  return currentArticle.nomenclature
})

const summaryCards = computed<SummaryCard[]>(() => {
  const data = articleView.value
  if (!data) return []

  const cards: SummaryCard[] = [
    {
      label: 'Total consommation historique',
      value: formatQuantity(selectedHistoricalConsumptionTotal()),
      suffix: 'unités',
      icon: 'i-lucide-package',
      tone: 'green'
    },
    {
      label: 'Chaîne du froid',
      value: data.article.chaine_froid ? 'Oui' : 'Non',
      icon: 'i-lucide-snowflake',
      tone: 'blue'
    },
    {
      label: 'ABC',
      value: displayText(data.abc_class),
      icon: 'i-lucide-tag',
      tone: 'amber'
    },
    {
      label: 'DCI',
      value: displayText(data.article.dci),
      icon: 'i-lucide-pill',
      tone: 'mint'
    },
    {
      label: 'Famille',
      value: familyLabel(data.article.famille_code, data.article.famille_label),
      icon: 'i-lucide-tags',
      tone: 'teal'
    }
  ]

  if (canShowDemandClass.value) {
    cards.push({
      label: 'Classe',
      value: data.demand_profile
        ? demandClassLabel(data.demand_profile.demand_class)
        : 'Données insuffisantes',
      icon: 'i-lucide-chart-scatter',
      tone: 'purple'
    })
  }

  return cards
})

const commercialLines = computed(() => articleView.value?.commercial_lines ?? [])
const consumptionRows = computed(() => articleView.value?.consumptions.rows ?? [])
const chartSource = computed(() => articleView.value?.consumptions.chart ?? [])
const latestCommercialExpiryDate = computed(() => {
  const dates = commercialLines.value
    .map((line) => parseDate(line.date_peremption))
    .filter((value): value is Date => value !== null)

  return dates.length > 0
    ? new Date(Math.max(...dates.map((value) => value.getTime())))
    : null
})
const forecastHorizonOptions = computed<{ label: string, value: ForecastHorizonValue }[]>(() => {
  const options: { label: string, value: ForecastHorizonValue }[] = [
    { label: 'Mois suivant', value: 'next_month' },
    { label: '3 mois', value: 'three_months' },
    { label: '6 mois', value: 'six_months' },
    { label: 'Année suivante', value: 'next_year' }
  ]
  if (latestCommercialExpiryDate.value) {
    options.push({ label: 'Date Péremption', value: 'expiry_date' })
  }
  return options
})
const forecastResponse = computed(() => (
  selectedForecastHorizon.value === 'expiry_date'
    ? expiryForecastResponse.value
    : defaultForecastResponse.value
))
const selectedLatestExpiryDate = computed(() => (
  selectedForecastHorizon.value === 'expiry_date'
    ? parseDate(expiryForecastResponse.value?.latest_expiry_date)
    : null
))
const selectedLatestExpiryDateLabel = computed(() => (
  formatDailyDate(expiryForecastResponse.value?.latest_expiry_date)
))

const lastConsumptionDate = computed(() => {
  const explicitLastDate = parseDate(articleView.value?.consumptions.last_date)
  if (explicitLastDate) return explicitLastDate

  const dates = [
    ...chartSource.value.map((point) => parseDate(point.date)),
    ...consumptionRows.value.map((row) => parseDate(row.date_consommation))
  ].filter((date): date is Date => Boolean(date))

  return dates.length > 0
    ? new Date(Math.max(...dates.map((date) => date.getTime())))
    : null
})

const periodStartDate = computed(() => {
  const endDate = lastConsumptionDate.value
  if (!endDate || selectedPeriod.value === 'history') return null
  if (selectedPeriod.value === 'last_month') return subMonths(endDate, 1)
  if (selectedPeriod.value === 'three_months') return subMonths(endDate, 3)
  if (selectedPeriod.value === 'six_months') return subMonths(endDate, 6)
  return subYears(endDate, 1)
})

const filteredChartData = computed<ChartPoint[]>(() =>
  chartSource.value
    .map((point) => toChartPoint(point))
    .filter((point): point is ChartPoint => Boolean(point))
    .filter((point) => isInsideSelectedPeriod(point.date))
    .sort((a, b) => a.date.getTime() - b.date.getTime())
)

const filteredTableRows = computed<ConsumptionTableRow[]>(() =>
  consumptionRows.value
    .map((row) => toConsumptionTableRow(row))
    .filter((row): row is ConsumptionTableRow => Boolean(row))
    .filter((row) => isInsideSelectedPeriod(row.date))
    .sort((a, b) => a.date.getTime() - b.date.getTime())
)

const selectedHistoricalWeeklyPoints = computed(() => {
  const response = forecastResponse.value
  if (!response) return []

  const points = response.history_weekly
    .map((point) => toForecastHistoryPoint(point))
    .filter((point): point is ForecastWeeklyPointData => Boolean(point))
    .sort((a, b) => a.weekStart.getTime() - b.weekStart.getTime())

  const weekCount = historyWeekCounts[selectedPeriod.value]
  return weekCount == null ? points : points.slice(-weekCount)
})

const selectedForecastWeeklyPoints = computed(() => {
  const response = forecastResponse.value
  if (!response) return []

  const points = selectedForecastHorizon.value === 'expiry_date'
    ? response.forecast_weekly
    : response.forecast_weekly.slice(
        0,
        forecastHorizonWeekCounts[selectedForecastHorizon.value]
      )
  return points
    .map((point) => toForecastWeeklyPoint(point))
    .filter((point): point is ForecastWeeklyPointData => Boolean(point))
    .sort((a, b) => a.weekStart.getTime() - b.weekStart.getTime())
})

const forecastChartData = computed<ForecastChartPoint[]>(() => {
  const historicalPoints = selectedHistoricalWeeklyPoints.value
  const forecastPoints = selectedForecastWeeklyPoints.value
  const lastHistoricalIndex = historicalPoints.length - 1
  const hasConnector = lastHistoricalIndex >= 0 && forecastPoints.length > 0

  const latestExpiryDate = selectedLatestExpiryDate.value

  return [
    ...historicalPoints,
    ...forecastPoints
  ].map((point, index) => ({
    index,
    weekStart: point.weekStart,
    weekEnd: point.weekEnd,
    historical_qte: point.isForecast ? null : point.quantity,
    forecast_qte: point.isForecast || (hasConnector && index === lastHistoricalIndex)
      ? point.quantity
      : null,
    isForecast: point.isForecast,
    isExpiryWeek: point.isForecast
      && latestExpiryDate !== null
      && dateIsWithinWeek(latestExpiryDate, point.weekStart, point.weekEnd)
  }))
})

const forecastTableRows = computed<ForecastTableRow[]>(() =>
  forecastChartData.value.map((point) => ({
    key: `${point.isForecast ? 'forecast' : 'history'}-${point.weekStart.toISOString()}`,
    weekStart: point.weekStart,
    weekEnd: point.weekEnd,
    monthLabel: monthLabels[point.weekStart.getMonth()] ?? '',
    quantity: point.historical_qte ?? point.forecast_qte ?? 0,
    isForecast: point.isForecast,
    isExpiryWeek: point.isExpiryWeek
  }))
)

const chartX = (_point: ChartPoint, index: number) => index
const chartY = (point: ChartPoint) => point.quantity
const forecastChartX = (point: ForecastChartPoint) => point.index
const forecastHistoricalY = (point: ForecastChartPoint) => point.historical_qte ?? undefined
const forecastPredictionY = (point: ForecastChartPoint) => point.forecast_qte ?? undefined
const forecastExpiryY = (point: ForecastChartPoint) => (
  point.isExpiryWeek
    ? point.forecast_qte ?? undefined
    : undefined
)
const forecastChartY = (point: ForecastChartPoint) =>
  point.historical_qte ?? point.forecast_qte ?? 0

function toneClasses(tone: SummaryCard['tone']): string {
  const classes: Record<SummaryCard['tone'], string> = {
    green: 'bg-green-100 text-green-600 ring-green-200',
    blue: 'bg-sky-100 text-sky-600 ring-sky-200',
    amber: 'bg-amber-100 text-amber-700 ring-amber-200',
    mint: 'bg-emerald-100 text-emerald-600 ring-emerald-200',
    teal: 'bg-teal-100 text-teal-700 ring-teal-200',
    purple: 'bg-purple-100 text-purple-600 ring-purple-200'
  }
  return classes[tone]
}

function familyLabel(familyCode: number, backendLabel: string | null | undefined): string {
  const normalizedBackendLabel = backendLabel?.trim()
  if (normalizedBackendLabel) return normalizedBackendLabel
  return FAMILY_LABELS[familyCode] ?? 'Famille inconnue'
}

function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? null : parsed
}

function toNumber(value: number | string | null | undefined): number {
  if (value == null || value === '') return 0
  const normalized = typeof value === 'string' ? value.replace(',', '.') : value
  const parsed = Number(normalized)
  return Number.isFinite(parsed) ? parsed : 0
}

function toChartPoint(point: ArticleViewConsumptionChartPoint): ChartPoint | null {
  const date = parseDate(point.date)
  if (!date) return null
  return {
    date,
    quantity: toNumber(point.quantity)
  }
}

function toConsumptionTableRow(row: ArticleViewConsumptionRow): ConsumptionTableRow | null {
  const date = parseDate(row.date_consommation)
  if (!date) return null

  return {
    date,
    dateLabel: formatDate(date),
    dayLabel: dayLabels[date.getDay()] ?? '',
    monthLabel: monthLabels[date.getMonth()] ?? '',
    quantity: toNumber(row.quantity)
  }
}

function toForecastHistoryPoint(
  point: ArticleForecastHistoryWeeklyPoint
): ForecastWeeklyPointData | null {
  const weekStart = parseDate(point.week_start)
  const weekEnd = parseDate(point.week_end)
  if (!weekStart || !weekEnd) return null

  return {
    weekStart,
    weekEnd,
    quantity: toNumber(point.qte),
    isForecast: false
  }
}

function toForecastWeeklyPoint(
  point: ArticleForecastWeeklyPoint
): ForecastWeeklyPointData | null {
  const weekStart = parseDate(point.week_start)
  const weekEnd = parseDate(point.week_end)
  if (!weekStart || !weekEnd) return null

  return {
    weekStart,
    weekEnd,
    quantity: toNumber(point.qte_prevue),
    isForecast: true
  }
}

function isInsideSelectedPeriod(date: Date): boolean {
  const startDate = periodStartDate.value
  const endDate = lastConsumptionDate.value
  if (!endDate) return true
  if (date.getTime() > endDate.getTime()) return false
  if (!startDate) return true
  return date.getTime() >= startDate.getTime()
}

function dateIsWithinWeek(date: Date, weekStart: Date, weekEnd: Date): boolean {
  const value = date.getTime()
  return value >= weekStart.getTime() && value <= weekEnd.getTime()
}

function formatDate(value: Date | string | null | undefined): string {
  const date = value instanceof Date ? value : parseDate(value)
  if (!date) return '-'
  const day = String(date.getDate()).padStart(2, '0')
  const month = String(date.getMonth() + 1).padStart(2, '0')
  return `${day}-${month}-${date.getFullYear()}`
}

function formatDailyDate(value: string | null | undefined): string {
  if (!value) return ''
  const [year, month, day] = value.slice(0, 10).split('-')
  if (!year || !month || !day) return ''
  return `${day}/${month}/${year}`
}

function formatShortDate(value: Date): string {
  const day = value.getDate()
  const month = monthLabels[value.getMonth()]?.slice(0, 3).toLowerCase() ?? ''
  return `${day} ${month}`
}

function formatLongDate(value: Date): string {
  const day = String(value.getDate()).padStart(2, '0')
  const month = monthLabels[value.getMonth()]?.toLowerCase() ?? ''
  return `${day} ${month} ${value.getFullYear()}`
}

function formatWeekRange(weekStart: Date, weekEnd: Date): string {
  return `${formatShortDate(weekStart)} – ${formatShortDate(weekEnd)}`
}

function formatQuantity(value: number | string | null | undefined): string {
  return new Intl.NumberFormat('fr-FR', {
    maximumFractionDigits: 3
  }).format(toNumber(value))
}

function formatIntegerQuantity(value: number | string | null | undefined): string {
  return new Intl.NumberFormat('fr-FR', {
    maximumFractionDigits: 0
  }).format(Math.round(toNumber(value)))
}

function formatCompactQuantity(value: number): string {
  return new Intl.NumberFormat('fr-FR', {
    notation: 'compact',
    maximumFractionDigits: 1
  }).format(value)
}

function formatPrice(value: number | string | null | undefined, maximumFractionDigits = 3): string {
  return `${new Intl.NumberFormat('fr-FR', {
    minimumFractionDigits: 0,
    maximumFractionDigits
  }).format(toNumber(value))} MAD`
}

function selectedHistoricalConsumptionTotal(): number {
  return filteredChartData.value.reduce(
    (total, point) => total + point.quantity,
    0
  )
}

function displayText(value: string | number | null | undefined): string {
  if (value == null || value === '') return '-'
  return String(value)
}

function demandClassLabel(value: ArticleViewDemandClass): string {
  const labels: Record<ArticleViewDemandClass, string> = {
    smooth: 'Smooth',
    erratic: 'Erratic',
    intermittent: 'Intermittent',
    lumpy: 'Lumpy'
  }
  return labels[value]
}

function xTicks(index: number): string {
  const data = filteredChartData.value
  if (!data[index]) return ''
  if (index === 0 || index === data.length - 1) return formatShortDate(data[index].date)
  const step = Math.max(1, Math.floor(data.length / 6))
  return index % step === 0 ? formatShortDate(data[index].date) : ''
}

function chartTooltip(point: ChartPoint): string {
  return `${formatDate(point.date)} : ${formatQuantity(point.quantity)} unités`
}

function forecastXTicks(value: number): string {
  const index = Math.round(value)
  if (Math.abs(value - index) > 0.01) return ''

  const data = forecastChartData.value
  const point = data[index]
  if (!point) return ''

  const step = Math.max(1, Math.ceil(data.length / 6))
  if (index !== 0 && index !== data.length - 1 && index % step !== 0) return ''
  return formatWeekRange(point.weekStart, point.weekEnd)
}

function forecastChartTooltip(point: ForecastChartPoint): string {
  const label = point.isForecast ? 'Prévision' : 'Historique'
  const quantity = point.historical_qte ?? point.forecast_qte
  return `${formatWeekRange(point.weekStart, point.weekEnd)} — ${label} : ${formatIntegerQuantity(quantity)} unités`
}

async function loadForecast(
  horizonMode: ArticleForecastHorizonMode,
): Promise<boolean> {
  if (isForecastLoading.value || !canShowForecast.value) return false
  if (
    (horizonMode === 'next_year' && defaultForecastResponse.value)
    || (horizonMode === 'expiry_date' && expiryForecastResponse.value)
  ) {
    return true
  }

  isForecastLoading.value = true
  forecastErrorMessage.value = ''

  try {
    const response = await forecastArticle(articleId.value, {
      horizon_mode: horizonMode
    })
    if (horizonMode === 'expiry_date') {
      expiryForecastResponse.value = response
    } else {
      defaultForecastResponse.value = response
    }
    return true
  } catch (error) {
    forecastErrorMessage.value = error instanceof Error
      ? error.message
      : 'Impossible de générer la prévision.'
    return false
  } finally {
    isForecastLoading.value = false
  }
}

async function handleForecastClick(): Promise<void> {
  const loaded = await loadForecast('next_year')
  if (loaded) selectedForecastHorizon.value = 'next_month'
}

async function loadArticleView(): Promise<void> {
  if (!Number.isFinite(articleId.value) || articleId.value <= 0) {
    errorMessage.value = 'Identifiant article invalide.'
    isLoading.value = false
    return
  }

  isLoading.value = true
  errorMessage.value = ''
  try {
    articleView.value = await getArticleView(articleId.value)
  } catch (error) {
    errorMessage.value = error instanceof Error
      ? error.message
      : 'Impossible de charger cet article.'
    toast.add({
      title: 'Chargement impossible',
      description: errorMessage.value,
      color: 'error'
    })
  } finally {
    isLoading.value = false
  }
}

onMounted(() => {
  void loadArticleView()
})

watch(selectedForecastHorizon, async (value, previousValue) => {
  if (value !== 'expiry_date') {
    forecastErrorMessage.value = ''
    return
  }
  const loaded = await loadForecast('expiry_date')
  if (!loaded) selectedForecastHorizon.value = previousValue
})
</script>

<template>
  <UDashboardPanel id="article-view">
    <template #header>
      <UDashboardNavbar title="Voir article" class="select-none" :ui="{ right: 'gap-2' }">
        <template #leading>
          <UDashboardSidebarCollapse />
        </template>

        <template #right>
          <UButton
            label="Retour"
            color="neutral"
            variant="outline"
            icon="i-lucide-arrow-left"
            @click="router.push('/articles')"
          />
          <UButton
            v-if="article"
            label="Modifier"
            icon="i-lucide-pencil"
            @click="router.push(`/articles/${article.id_article}/edit`)"
          />
        </template>
      </UDashboardNavbar>
    </template>

    <template #body>
      <div v-if="isLoading" class="space-y-5">
        <USkeleton class="h-12 w-80 max-w-full" />
        <div class="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
          <USkeleton v-for="index in 5" :key="index" class="h-28 rounded-lg" />
        </div>
        <USkeleton class="h-44 rounded-lg" />
        <USkeleton class="h-72 rounded-lg" />
      </div>

      <div v-else-if="errorMessage" class="space-y-4">
        <UAlert
          color="error"
          variant="subtle"
          title="Article introuvable ou indisponible"
          :description="errorMessage"
        />
        <UButton
          label="Retour aux articles"
          color="neutral"
          variant="outline"
          icon="i-lucide-arrow-left"
          @click="router.push('/articles')"
        />
      </div>

      <div v-else-if="articleView" class="space-y-5">
        <h1 class="text-3xl font-bold tracking-normal text-highlighted md:text-4xl">
          {{ pageTitle }}
        </h1>

        <div class="grid gap-4 md:grid-cols-2" :class="summaryGridClass">
          <div
            v-for="card in summaryCards"
            :key="card.label"
            class="rounded-lg border border-default bg-default p-5 shadow-sm"
          >
            <div class="flex items-center gap-4">
              <div
                class="flex size-14 shrink-0 items-center justify-center rounded-full ring-1"
                :class="toneClasses(card.tone)"
              >
                <UIcon :name="card.icon" class="size-7" />
              </div>

              <div class="min-w-0">
                <p class="text-sm font-semibold text-toned">
                  {{ card.label }}
                </p>
                <p class="mt-1 truncate text-xl font-bold text-highlighted">
                  {{ card.value }}
                  <span v-if="card.suffix" class="ml-1 text-sm font-semibold text-muted">
                    {{ card.suffix }}
                  </span>
                </p>
              </div>
            </div>
          </div>
        </div>

        <section class="rounded-lg border border-default bg-default p-4 shadow-sm">
          <h2 class="text-xl font-bold text-highlighted">
            Articles commerciaux
          </h2>

          <div class="mt-3 overflow-hidden rounded-lg border border-default">
            <div class="overflow-x-auto">
              <table class="min-w-full table-fixed border-separate border-spacing-0 text-sm">
                <thead class="bg-elevated/40">
                  <tr class="text-left text-primary">
                    <th class="w-32 border-b border-default px-4 py-3 font-bold">
                      Id
                    </th>
                    <th class="min-w-64 border-b border-default px-4 py-3 font-bold">
                      Article
                    </th>
                    <th class="w-52 border-b border-default px-4 py-3 font-bold">
                      Dépôt
                    </th>
                    <th class="w-44 border-b border-default px-4 py-3 font-bold">
                      Date Péremption
                    </th>
                    <th class="w-36 border-b border-default px-4 py-3 text-right font-bold">
                      Quantité
                    </th>
                    <th class="w-36 border-b border-default px-4 py-3 text-right font-bold">
                      Prix
                    </th>
                    <th class="w-44 border-b border-default px-4 py-3 text-right font-bold">
                      Valeur du stock
                    </th>
                  </tr>
                </thead>

                <tbody>
                  <tr v-if="commercialLines.length === 0">
                    <td colspan="7" class="px-4 py-8 text-center text-muted">
                      Aucun article commercial lié.
                    </td>
                  </tr>
                  <tr
                    v-for="line in commercialLines"
                    v-else
                    :key="line.idarticulo"
                    class="transition-colors hover:bg-elevated/30"
                  >
                    <td class="border-b border-default px-4 py-3 font-semibold text-toned">
                      {{ line.idarticulo }}
                    </td>
                    <td class="border-b border-default px-4 py-3 font-semibold text-toned">
                      {{ displayText(line.articulo) }}
                    </td>
                    <td class="border-b border-default px-4 py-3 text-toned">
                      {{ displayText(line.depot_label) }}
                    </td>
                    <td class="border-b border-default px-4 py-3 text-toned">
                      {{ formatDate(line.date_peremption) }}
                    </td>
                    <td class="border-b border-default px-4 py-3 text-right text-toned">
                      {{ formatQuantity(line.stock) }}
                    </td>
                    <td class="border-b border-default px-4 py-3 text-right text-toned">
                      {{ formatPrice(line.prix, 4) }}
                    </td>
                    <td class="border-b border-default px-4 py-3 text-right text-toned">
                      {{ formatPrice(line.valeur_stock, 2) }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div class="mt-3 flex items-center gap-2 text-sm font-semibold text-toned">
            <UIcon name="i-lucide-table" class="size-4" />
            {{ commercialLines.length }} lignes au total
          </div>
        </section>

        <section
          ref="chartCardRef"
          class="rounded-lg border border-default bg-default p-4 shadow-sm"
        >
          <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 class="text-xl font-bold text-highlighted">
                Consommation historique
              </h2>
              <p class="mt-2 text-sm text-toned">
                Évolution de la consommation sur la période sélectionnée
              </p>
            </div>

            <div class="flex flex-wrap items-center gap-2">
              <USelect
                v-model="selectedPeriod"
                :items="periodOptions"
                icon="i-lucide-clock"
                class="w-44"
              />
              <UButton
                v-if="canShowForecast && !isForecastMode"
                label="Prévision"
                icon="i-lucide-chart-no-axes-combined"
                color="primary"
                :loading="isForecastLoading"
                :disabled="isForecastLoading"
                @click="handleForecastClick"
              />
              <USelect
                v-else-if="isForecastMode"
                v-model="selectedForecastHorizon"
                :items="forecastHorizonOptions"
                icon="i-lucide-calendar-range"
                class="w-48"
              />
            </div>
          </div>

          <UAlert
            v-if="forecastErrorMessage"
            class="mt-4"
            color="error"
            variant="subtle"
            title="Prévision indisponible"
            :description="forecastErrorMessage"
          />

          <div
            v-if="isForecastMode && isForecastLoading"
            class="mt-4 flex h-72 items-center justify-center gap-2 rounded-lg border border-dashed border-default text-sm text-muted"
          >
            <UIcon name="i-lucide-loader-circle" class="size-5 animate-spin text-primary" />
            Chargement de la prévision...
          </div>

          <div
            v-else-if="isForecastMode && forecastChartData.length === 0"
            class="mt-4 flex h-72 items-center justify-center rounded-lg border border-dashed border-default text-sm text-muted"
          >
            Aucune donnée hebdomadaire disponible sur cette période.
          </div>

          <VisXYContainer
            v-else-if="isForecastMode"
            :data="forecastChartData"
            :padding="{ top: 24, right: 12, bottom: 44, left: 44 }"
            :y-domain="[0, undefined]"
            class="mt-4 h-72"
            :width="width"
          >
            <VisLine
              :x="forecastChartX"
              :y="forecastHistoricalY"
              color="var(--ui-primary)"
              :line-width="2.5"
            />
            <VisScatter
              :x="forecastChartX"
              :y="forecastHistoricalY"
              color="var(--ui-primary)"
              :size="8"
              stroke-color="var(--ui-bg)"
              :stroke-width="1.5"
            />
            <VisLine
              :x="forecastChartX"
              :y="forecastPredictionY"
              color="#6d28d9"
              :line-width="2.5"
            />
            <VisScatter
              :x="forecastChartX"
              :y="forecastPredictionY"
              color="#6d28d9"
              :size="8"
              stroke-color="var(--ui-bg)"
              :stroke-width="1.5"
            />
            <VisScatter
              v-if="selectedForecastHorizon === 'expiry_date' && selectedLatestExpiryDate"
              :x="forecastChartX"
              :y="forecastExpiryY"
              color="#d97706"
              :size="18"
              stroke-color="var(--ui-bg)"
              :stroke-width="2"
            />
            <VisAxis
              type="x"
              :x="forecastChartX"
              :tick-format="forecastXTicks"
            />
            <VisAxis
              type="y"
              :y="forecastChartY"
              :tick-format="formatCompactQuantity"
            />
            <VisCrosshair
              color="#6d28d9"
              :template="forecastChartTooltip"
            />
            <VisTooltip />
          </VisXYContainer>

          <div
            v-else-if="filteredChartData.length === 0"
            class="mt-4 flex h-72 items-center justify-center rounded-lg border border-dashed border-default text-sm text-muted"
          >
            Aucune consommation disponible sur cette période.
          </div>

          <VisXYContainer
            v-else
            :data="filteredChartData"
            :padding="{ top: 24, right: 12, bottom: 36, left: 44 }"
            class="mt-4 h-72"
            :width="width"
          >
            <VisLine
              :x="chartX"
              :y="chartY"
              color="var(--ui-primary)"
            />
            <VisArea
              :x="chartX"
              :y="chartY"
              color="var(--ui-primary)"
              :opacity="0.12"
            />
            <VisAxis
              type="x"
              :x="chartX"
              :tick-format="xTicks"
            />
            <VisAxis
              type="y"
              :y="chartY"
              :tick-format="formatCompactQuantity"
            />
            <VisCrosshair
              color="var(--ui-primary)"
              :template="chartTooltip"
            />
            <VisTooltip />
          </VisXYContainer>

          <div
            v-if="isForecastMode && forecastChartData.length > 0"
            class="mt-3 flex flex-col gap-3 text-sm font-semibold text-toned lg:flex-row lg:items-center lg:justify-between"
          >
            <div class="flex flex-wrap items-center gap-x-5 gap-y-2">
              <span class="inline-flex items-center gap-2">
                <span class="h-1 w-6 rounded-full bg-primary" />
                Historique
              </span>
              <span class="inline-flex items-center gap-2">
                <span class="h-1 w-6 rounded-full bg-violet-700" />
                Prévision
              </span>
              <span
                v-if="selectedForecastHorizon === 'expiry_date' && selectedLatestExpiryDate"
                class="inline-flex items-center gap-2"
              >
                <span class="size-3 rounded-full bg-amber-600 ring-2 ring-default" />
                Date péremption : {{ selectedLatestExpiryDateLabel }}
              </span>
            </div>
          </div>

          <div
            v-else-if="filteredChartData.length > 0"
            class="mt-2 flex justify-end text-sm font-semibold text-toned"
          >
            <span class="inline-flex items-center gap-2">
              <span class="h-1 w-6 rounded-full bg-primary" />
              Quantité (unités)
            </span>
          </div>
        </section>

        <section class="rounded-lg border border-default bg-default p-4 shadow-sm">
          <h2 class="text-xl font-bold text-highlighted">
            Consommations
          </h2>

          <div class="mt-3 overflow-hidden rounded-lg border border-default">
            <div class="overflow-x-auto">
              <table class="min-w-full table-fixed border-separate border-spacing-0 text-sm">
                <thead class="bg-elevated/40">
                  <tr v-if="isForecastMode" class="text-left text-primary">
                    <th class="w-56 border-b border-default px-4 py-3 font-bold">
                      Semaine début
                    </th>
                    <th class="w-56 border-b border-default px-4 py-3 text-center font-bold">
                      Semaine fin
                    </th>
                    <th class="w-56 border-b border-default px-4 py-3 text-center font-bold">
                      Mois
                    </th>
                    <th class="w-56 border-b border-default px-4 py-3 text-center font-bold">
                      Quantité
                    </th>
                  </tr>
                  <tr v-else class="text-left text-primary">
                    <th class="w-56 border-b border-default px-4 py-3 font-bold">
                      Date de consommation
                    </th>
                    <th class="w-56 border-b border-default px-4 py-3 text-center font-bold">
                      Jour
                    </th>
                    <th class="w-56 border-b border-default px-4 py-3 text-center font-bold">
                      Mois
                    </th>
                    <th class="w-56 border-b border-default px-4 py-3 text-center font-bold">
                      Quantité
                    </th>
                  </tr>
                </thead>

                <tbody v-if="isForecastMode">
                  <tr v-if="forecastTableRows.length === 0">
                    <td colspan="4" class="px-4 py-8 text-center text-muted">
                      Aucune donnée hebdomadaire disponible sur cette période.
                    </td>
                  </tr>
                  <tr
                    v-for="row in forecastTableRows"
                    v-else
                    :key="row.key"
                    class="transition-colors hover:bg-elevated/30"
                    :class="{ 'bg-violet-50/70 dark:bg-violet-950/20': row.isForecast }"
                  >
                    <td class="border-b border-default px-4 py-3 text-toned">
                      {{ formatLongDate(row.weekStart) }}
                    </td>
                    <td class="border-b border-default px-4 py-3 text-center text-toned">
                      {{ formatLongDate(row.weekEnd) }}
                      <UBadge
                        v-if="row.isExpiryWeek"
                        class="ml-2"
                        color="warning"
                        variant="subtle"
                        size="xs"
                      >
                        Date péremption
                      </UBadge>
                    </td>
                    <td class="border-b border-default px-4 py-3 text-center text-toned">
                      {{ row.monthLabel }}
                    </td>
                    <td class="border-b border-default px-4 py-3 text-center text-toned">
                      {{ formatIntegerQuantity(row.quantity) }}
                    </td>
                  </tr>
                </tbody>

                <tbody v-else>
                  <tr v-if="filteredTableRows.length === 0">
                    <td colspan="4" class="px-4 py-8 text-center text-muted">
                      Aucune consommation disponible sur cette période.
                    </td>
                  </tr>
                  <tr
                    v-for="row in filteredTableRows"
                    v-else
                    :key="row.dateLabel"
                    class="transition-colors hover:bg-elevated/30"
                  >
                    <td class="border-b border-default px-4 py-3 text-toned">
                      {{ row.dateLabel }}
                    </td>
                    <td class="border-b border-default px-4 py-3 text-center text-toned">
                      {{ row.dayLabel }}
                    </td>
                    <td class="border-b border-default px-4 py-3 text-center text-toned">
                      {{ row.monthLabel }}
                    </td>
                    <td class="border-b border-default px-4 py-3 text-center text-toned">
                      {{ formatQuantity(row.quantity) }}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div class="mt-3 flex items-center gap-2 text-sm font-semibold text-toned">
            <UIcon name="i-lucide-table" class="size-4" />
            {{ isForecastMode ? forecastTableRows.length : filteredTableRows.length }} lignes au total
          </div>
        </section>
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

<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef, watch } from 'vue'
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
  resolveArticleImageUrl,
  type ArticleForecastHorizonMode,
  type ArticleForecastHistoryWeeklyPoint,
  type ArticleForecastResponse,
  type ArticleForecastWeeklyPoint,
  type ArticleViewConsumptionRow,
  type ArticleViewDemandClass,
  type ArticleViewResponse
} from '../../services/articlesApi'

type ChartMode = 'continuous' | 'comparison'
type SummaryCardTone = 'green' | 'blue' | 'amber' | 'mint' | 'teal' | 'purple'

interface SummaryCard {
  label: string
  value: string
  suffix?: string
  icon: string
  tone: SummaryCardTone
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

interface WeeklyQuantityRow {
  key: string
  weekStart: Date
  weekEnd: Date
  monthLabel: string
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

interface ComparisonChartPoint {
  index: number
  historicalWeekStart: Date | null
  historicalWeekEnd: Date | null
  forecastWeekStart: Date | null
  forecastWeekEnd: Date | null
  historical_qte: number | null
  forecast_qte: number | null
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
const imageLoadFailed = ref(false)
const chartMode = ref<ChartMode>('continuous')
const historyStartDateInput = ref('')
const historyEndDateInput = ref('')
const forecastStartDateInput = ref('')
const forecastEndDateInput = ref('')
const dailyHistoricalTablePage = ref(1)
const historicalTablePage = ref(1)
const forecastTablePage = ref(1)
const chartCardRef = useTemplateRef<HTMLElement | null>('chartCardRef')
const { width } = useElementSize(chartCardRef)

const REFERENCE_DATE = new Date('2026-04-29T00:00:00')
const TABLE_PAGE_SIZE = 7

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
const articleDescription = computed(() => article.value?.description?.trim() || '')
const canShowForecast = computed(() => articleView.value?.can_forecast === true)
const isForecastMode = computed(() => (
  defaultForecastResponse.value !== null
  || expiryForecastResponse.value !== null
))
const articleImageSrc = computed(() => toBrowserImageSrc(article.value?.image_path))
const canDisplayArticleImage = computed(() => Boolean(articleImageSrc.value) && !imageLoadFailed.value)

const pageTitle = computed(() => {
  const currentArticle = article.value
  if (!currentArticle) return 'Article'
  return currentArticle.nomenclature
})

const identityCards = computed<SummaryCard[]>(() => {
  const data = articleView.value
  if (!data) return []

  return [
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
    },
    {
      label: 'Classe thérapeutique',
      value: displayText(data.article.classe),
      icon: 'i-lucide-stethoscope',
      tone: 'purple'
    },
    {
      label: 'ABC',
      value: displayText(data.abc_class),
      icon: 'i-lucide-tag',
      tone: 'amber'
    }
  ]
})

const managementCards = computed<SummaryCard[]>(() => {
  const data = articleView.value
  if (!data) return []

  return [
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
      label: 'Stock total',
      value: formatQuantity(data.stock_summary.total_stock),
      suffix: 'unités',
      icon: 'i-lucide-boxes',
      tone: 'mint'
    },
    {
      label: 'Valeur stock',
      value: formatPrice(data.stock_summary.stock_value, 2),
      icon: 'i-lucide-coins',
      tone: 'teal'
    },
    {
      label: 'Profil de demande',
      value: data.demand_profile
        ? demandProfileLabel(data.demand_profile.demand_class)
        : 'Données insuffisantes',
      icon: 'i-lucide-chart-line',
      tone: 'purple'
    }
  ]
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
const sortedCommercialExpiryDates = computed(() =>
  commercialLines.value
    .map((line) => parseDate(line.date_peremption))
    .filter((value): value is Date => value !== null)
    .sort((a, b) => a.getTime() - b.getTime())
)
const valuationUnitPrice = computed(() => {
  if (commercialLines.value.length === 1) {
    return toNumber(commercialLines.value[0]?.prix)
  }
  return toNumber(articleView.value?.stock_summary.prix_moy)
})
const valuationPriceLabel = computed(() =>
  commercialLines.value.length === 1 ? 'Prix' : 'Prix moyen'
)
const forecastResponse = computed(() => expiryForecastResponse.value ?? defaultForecastResponse.value)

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

const firstPositiveConsumptionDate = computed(() => {
  const dates = consumptionRows.value
    .filter((row) => toNumber(row.quantity) > 0)
    .map((row) => parseDate(row.date_consommation))
    .filter((value): value is Date => value !== null)
  return dates.length > 0
    ? new Date(Math.min(...dates.map((date) => date.getTime())))
    : null
})
const historyMinDate = computed(() => firstPositiveConsumptionDate.value ?? lastConsumptionDate.value ?? REFERENCE_DATE)
const historyMaxDate = computed(() => REFERENCE_DATE)
const forecastMinDate = computed(() => REFERENCE_DATE)
const forecastMaxDate = computed(() =>
  latestCommercialExpiryDate.value
    ?? parseDate(forecastResponse.value?.forecast_until_week_end)
    ?? REFERENCE_DATE
)
const historyMinDateIso = computed(() => toDateInputValue(historyMinDate.value))
const historyMaxDateIso = computed(() => toDateInputValue(historyMaxDate.value))
const forecastMinDateIso = computed(() => toDateInputValue(forecastMinDate.value))
const forecastMaxDateIso = computed(() => toDateInputValue(forecastMaxDate.value))

const filteredTableRows = computed<ConsumptionTableRow[]>(() =>
  consumptionRows.value
    .map((row) => toConsumptionTableRow(row))
    .filter((row): row is ConsumptionTableRow => Boolean(row))
    .filter((row) => isInsideDateRange(row.date, historyStartDateInput.value, historyEndDateInput.value))
    .sort((a, b) => a.date.getTime() - b.date.getTime())
)
const hasConsumptionHistory = computed(() => consumptionRows.value.length > 0)
const dailyHistoricalChartData = computed<ChartPoint[]>(() =>
  filteredTableRows.value.map((row) => ({
    date: row.date,
    quantity: row.quantity,
  }))
)
const historicalWeeklyRows = computed<WeeklyQuantityRow[]>(() =>
  buildWeeklyRows(filteredTableRows.value.map((row) => ({
    date: row.date,
    quantity: row.quantity,
  })))
)
const historicalTotalQuantity = computed(() =>
  historicalWeeklyRows.value.reduce((total, row) => total + row.quantity, 0)
)
const historicalTotalValue = computed(() => historicalTotalQuantity.value * valuationUnitPrice.value)
const historicalTablePageCount = computed(() =>
  Math.max(1, Math.ceil(historicalWeeklyRows.value.length / TABLE_PAGE_SIZE))
)
const dailyHistoricalTablePageCount = computed(() =>
  Math.max(1, Math.ceil(filteredTableRows.value.length / TABLE_PAGE_SIZE))
)
const forecastTablePageCount = computed(() =>
  Math.max(1, Math.ceil(forecastTableRows.value.length / TABLE_PAGE_SIZE))
)
const paginatedDailyHistoricalRows = computed(() =>
  paginateRows(filteredTableRows.value, dailyHistoricalTablePage.value)
)
const paginatedHistoricalWeeklyRows = computed(() =>
  paginateRows(historicalWeeklyRows.value, historicalTablePage.value)
)
const paginatedForecastTableRows = computed(() =>
  paginateRows(forecastTableRows.value, forecastTablePage.value)
)

const selectedHistoricalWeeklyPoints = computed(() => {
  const response = forecastResponse.value
  if (!response) return []

  return response.history_weekly
    .map((point) => toForecastHistoryPoint(point))
    .filter((point): point is ForecastWeeklyPointData => Boolean(point))
    .filter((point) => weekOverlapsRange(point.weekStart, point.weekEnd, historyStartDateInput.value, historyEndDateInput.value))
    .sort((a, b) => a.weekStart.getTime() - b.weekStart.getTime())
})

const selectedForecastWeeklyPoints = computed(() => {
  const response = forecastResponse.value
  if (!response) return []

  return response.forecast_weekly
    .map((point) => toForecastWeeklyPoint(point))
    .filter((point): point is ForecastWeeklyPointData => Boolean(point))
    .filter((point) => weekOverlapsRange(point.weekStart, point.weekEnd, forecastStartDateInput.value, forecastEndDateInput.value))
    .sort((a, b) => a.weekStart.getTime() - b.weekStart.getTime())
})

const forecastChartData = computed<ForecastChartPoint[]>(() => {
  const historicalPoints = selectedHistoricalWeeklyPoints.value
  const forecastPoints = selectedForecastWeeklyPoints.value
  const lastHistoricalIndex = historicalPoints.length - 1
  const hasConnector = lastHistoricalIndex >= 0 && forecastPoints.length > 0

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
      && sortedCommercialExpiryDates.value.some((date) => dateIsWithinWeek(date, point.weekStart, point.weekEnd))
  }))
})

const comparisonChartData = computed<ComparisonChartPoint[]>(() => {
  const historicalPoints = selectedHistoricalWeeklyPoints.value
  const forecastPoints = selectedForecastWeeklyPoints.value
  const length = Math.max(historicalPoints.length, forecastPoints.length)

  return Array.from({ length }, (_, index) => {
    const historicalPoint = historicalPoints[index] ?? null
    const forecastPoint = forecastPoints[index] ?? null

    return {
      index,
      historicalWeekStart: historicalPoint?.weekStart ?? null,
      historicalWeekEnd: historicalPoint?.weekEnd ?? null,
      forecastWeekStart: forecastPoint?.weekStart ?? null,
      forecastWeekEnd: forecastPoint?.weekEnd ?? null,
      historical_qte: historicalPoint?.quantity ?? null,
      forecast_qte: forecastPoint?.quantity ?? null,
      isExpiryWeek: forecastPoint
        ? sortedCommercialExpiryDates.value.some((date) =>
            dateIsWithinWeek(date, forecastPoint.weekStart, forecastPoint.weekEnd)
          )
        : false
    }
  })
})

const forecastTableRows = computed<ForecastTableRow[]>(() =>
  selectedForecastWeeklyPoints.value.map((point) => ({
    key: `forecast-${point.weekStart.toISOString()}`,
    weekStart: point.weekStart,
    weekEnd: point.weekEnd,
    monthLabel: monthLabels[point.weekStart.getMonth()] ?? '',
    quantity: point.quantity,
    isForecast: true,
    isExpiryWeek: sortedCommercialExpiryDates.value.some((date) =>
      dateIsWithinWeek(date, point.weekStart, point.weekEnd)
    )
  }))
)
const forecastTotalQuantity = computed(() =>
  forecastTableRows.value.reduce((total, row) => total + row.quantity, 0)
)
const forecastTotalValue = computed(() => forecastTotalQuantity.value * valuationUnitPrice.value)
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
const comparisonChartX = (point: ComparisonChartPoint) => point.index
const comparisonHistoricalY = (point: ComparisonChartPoint) => point.historical_qte ?? undefined
const comparisonPredictionY = (point: ComparisonChartPoint) => point.forecast_qte ?? undefined
const comparisonExpiryY = (point: ComparisonChartPoint) => (
  point.isExpiryWeek
    ? point.forecast_qte ?? undefined
    : undefined
)
const comparisonChartY = (point: ComparisonChartPoint) =>
  point.historical_qte ?? point.forecast_qte ?? 0

function toneClasses(tone: SummaryCardTone): string {
  const classes: Record<SummaryCardTone, string> = {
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

function demandProfileLabel(value: ArticleViewDemandClass): string {
  const labels: Record<ArticleViewDemandClass, string> = {
    smooth: 'Régulière',
    erratic: 'Erratique',
    intermittent: 'Intermittente',
    lumpy: 'Sporadique'
  }

  return labels[value] ?? 'Non disponible'
}

function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    const [year, month, day] = value.split('-').map(Number)
    if (!year || !month || !day) return null
    return new Date(year, month - 1, day)
  }
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? null : parsed
}

function toNumber(value: number | string | null | undefined): number {
  if (value == null || value === '') return 0
  const normalized = typeof value === 'string' ? value.replace(',', '.') : value
  const parsed = Number(normalized)
  return Number.isFinite(parsed) ? parsed : 0
}

function toBrowserImageSrc(value: string | null | undefined): string {
  const path = value?.trim()
  if (!path) return ''
  if (/^(https?:|data:|blob:)/i.test(path)) return path
  if (path.startsWith('/static/')) return resolveArticleImageUrl(path)
  if (path.startsWith('/')) return ''
  if (/^[a-zA-Z]:[\\/]/.test(path)) {
    return ''
  }
  return encodeURI(path)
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

function startOfWeek(value: Date): Date {
  const date = new Date(value)
  const dayOffset = (date.getDay() + 6) % 7
  date.setDate(date.getDate() - dayOffset)
  date.setHours(0, 0, 0, 0)
  return date
}

function endOfWeek(value: Date): Date {
  const date = startOfWeek(value)
  date.setDate(date.getDate() + 6)
  return date
}

function buildWeeklyRows(points: { date: Date, quantity: number }[]): WeeklyQuantityRow[] {
  const rowsByWeek = new Map<string, WeeklyQuantityRow>()

  for (const point of points) {
    const weekStart = startOfWeek(point.date)
    const key = weekStart.toISOString()
    const existing = rowsByWeek.get(key)
    if (existing) {
      existing.quantity += point.quantity
      continue
    }
    rowsByWeek.set(key, {
      key,
      weekStart,
      weekEnd: endOfWeek(point.date),
      monthLabel: monthLabels[weekStart.getMonth()] ?? '',
      quantity: point.quantity,
    })
  }

  return Array.from(rowsByWeek.values()).sort((a, b) => a.weekStart.getTime() - b.weekStart.getTime())
}

function toDateInputValue(value: Date | null): string {
  if (!value) return ''
  const year = value.getFullYear()
  const month = String(value.getMonth() + 1).padStart(2, '0')
  const day = String(value.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function fromDateInputValue(value: string): Date | null {
  if (!value) return null
  const [year, month, day] = value.split('-').map(Number)
  if (!year || !month || !day) return null
  return new Date(year, month - 1, day)
}

function clampDateInput(value: string, min: string, max: string): string {
  if (!value) return min || max
  if (min && value < min) return min
  if (max && value > max) return max
  return value
}

function resetHistoryDateRange(): void {
  historyStartDateInput.value = historyMinDateIso.value
  historyEndDateInput.value = historyMaxDateIso.value
}

function resetForecastDateRange(): void {
  forecastStartDateInput.value = forecastMinDateIso.value
  forecastEndDateInput.value = forecastMaxDateIso.value
}

function isInsideDateRange(date: Date, startValue: string, endValue: string): boolean {
  const start = fromDateInputValue(startValue)
  const end = fromDateInputValue(endValue)
  if (start && date.getTime() < start.getTime()) return false
  if (end && date.getTime() > end.getTime()) return false
  return true
}

function weekOverlapsRange(weekStart: Date, weekEnd: Date, startValue: string, endValue: string): boolean {
  const start = fromDateInputValue(startValue)
  const end = fromDateInputValue(endValue)
  if (start && weekEnd.getTime() < start.getTime()) return false
  if (end && weekStart.getTime() > end.getTime()) return false
  return true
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
  return historicalTotalQuantity.value
}

function displayText(value: string | number | null | undefined): string {
  if (value == null || value === '') return '-'
  return String(value)
}

function xTicks(index: number): string {
  const data = dailyHistoricalChartData.value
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

function comparisonXTicks(value: number): string {
  const index = Math.round(value)
  if (Math.abs(value - index) > 0.01) return ''

  const data = comparisonChartData.value
  if (!data[index]) return ''

  const step = Math.max(1, Math.ceil(data.length / 6))
  if (index !== 0 && index !== data.length - 1 && index % step !== 0) return ''
  return `S${index + 1}`
}

function comparisonChartTooltip(point: ComparisonChartPoint): string {
  const parts: string[] = [`Semaine comparable ${point.index + 1}`]
  if (point.historical_qte != null && point.historicalWeekStart && point.historicalWeekEnd) {
    parts.push(`Historique ${formatWeekRange(point.historicalWeekStart, point.historicalWeekEnd)} : ${formatIntegerQuantity(point.historical_qte)} unités`)
  }
  if (point.forecast_qte != null && point.forecastWeekStart && point.forecastWeekEnd) {
    parts.push(`Prévision ${formatWeekRange(point.forecastWeekStart, point.forecastWeekEnd)} : ${formatIntegerQuantity(point.forecast_qte)} unités`)
  }
  return parts.join('<br>')
}

function paginateRows<T>(rows: T[], currentPage: number): T[] {
  const safePage = Math.max(1, currentPage)
  const start = (safePage - 1) * TABLE_PAGE_SIZE
  return rows.slice(start, start + TABLE_PAGE_SIZE)
}

function setHistoricalTablePage(nextPage: number): void {
  historicalTablePage.value = Math.min(Math.max(1, nextPage), historicalTablePageCount.value)
}

function setDailyHistoricalTablePage(nextPage: number): void {
  dailyHistoricalTablePage.value = Math.min(Math.max(1, nextPage), dailyHistoricalTablePageCount.value)
}

function setForecastTablePage(nextPage: number): void {
  forecastTablePage.value = Math.min(Math.max(1, nextPage), forecastTablePageCount.value)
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
    resetForecastDateRange()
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
  const horizonMode: ArticleForecastHorizonMode = latestCommercialExpiryDate.value ? 'expiry_date' : 'next_year'
  await loadForecast(horizonMode)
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
    resetHistoryDateRange()
    resetForecastDateRange()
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

watch(
  () => article.value?.image_path,
  () => {
    imageLoadFailed.value = false
  }
)

watch(
  [historyMinDateIso, historyMaxDateIso, forecastMinDateIso, forecastMaxDateIso],
  () => {
    historyStartDateInput.value = clampDateInput(
      historyStartDateInput.value,
      historyMinDateIso.value,
      historyMaxDateIso.value,
    )
    historyEndDateInput.value = clampDateInput(
      historyEndDateInput.value,
      historyMinDateIso.value,
      historyMaxDateIso.value,
    )
    forecastStartDateInput.value = clampDateInput(
      forecastStartDateInput.value,
      forecastMinDateIso.value,
      forecastMaxDateIso.value,
    )
    forecastEndDateInput.value = clampDateInput(
      forecastEndDateInput.value,
      forecastMinDateIso.value,
      forecastMaxDateIso.value,
    )
  },
  { immediate: true },
)

watch(historicalWeeklyRows, () => {
  setHistoricalTablePage(1)
})

watch(filteredTableRows, () => {
  setDailyHistoricalTablePage(1)
})

watch(forecastTableRows, () => {
  setForecastTablePage(1)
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
        <h1 class="select-text text-3xl font-bold tracking-normal text-highlighted md:text-4xl">
          {{ pageTitle }}
        </h1>

        <section class="space-y-3">
          <div class="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
            <div class="rounded-lg border border-default bg-default p-3 shadow-sm">
              <div class="flex h-full min-h-28 items-center justify-center overflow-hidden rounded-lg border border-default bg-muted/20">
                <img
                  v-if="canDisplayArticleImage"
                  :src="articleImageSrc"
                  :alt="article?.nomenclature || 'Image article'"
                  class="h-full max-h-32 w-full object-contain"
                  @error="imageLoadFailed = true"
                >
                <div v-else class="flex flex-col items-center gap-2 px-3 py-5 text-center text-muted">
                  <UIcon name="i-lucide-image-off" class="size-7 select-none" />
                  <span class="select-none text-sm font-medium">Aucune image disponible</span>
                </div>
              </div>
            </div>

            <div
              v-for="card in identityCards"
              :key="card.label"
              class="rounded-lg border border-default bg-default p-5 shadow-sm"
            >
              <div class="flex h-full min-h-28 items-center gap-4">
                <div
                  class="flex size-14 shrink-0 items-center justify-center rounded-full ring-1"
                  :class="toneClasses(card.tone)"
                >
                  <UIcon :name="card.icon" class="size-7 select-none" />
                </div>

                <div class="min-w-0">
                  <p class="select-none text-sm font-semibold text-toned">
                    {{ card.label }}
                  </p>
                  <p class="mt-1 line-clamp-2 select-text text-xl font-bold text-highlighted">
                    {{ card.value }}
                    <span v-if="card.suffix" class="ml-1 select-none text-sm font-semibold text-muted">
                      {{ card.suffix }}
                    </span>
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section class="space-y-3">
          <div class="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
            <div
              v-for="card in managementCards"
              :key="card.label"
              class="rounded-lg border border-default bg-default p-5 shadow-sm"
            >
              <div class="flex h-full min-h-28 items-center gap-4">
                <div
                  class="flex size-14 shrink-0 items-center justify-center rounded-full ring-1"
                  :class="toneClasses(card.tone)"
                >
                  <UIcon :name="card.icon" class="size-7 select-none" />
                </div>

                <div class="min-w-0">
                  <p class="select-none text-sm font-semibold text-toned">
                    {{ card.label }}
                  </p>
                  <p class="mt-1 line-clamp-2 select-text text-xl font-bold text-highlighted">
                    {{ card.value }}
                    <span v-if="card.suffix" class="ml-1 select-none text-sm font-semibold text-muted">
                      {{ card.suffix }}
                    </span>
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section class="rounded-lg border border-default bg-default p-4 shadow-sm">
          <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 class="select-none text-xl font-bold text-highlighted">
                Articles commerciaux
              </h2>
              <div class="mt-2 flex flex-wrap items-center gap-2 text-sm text-toned">
                <span class="select-none font-semibold">Péremptions :</span>
                <template v-if="sortedCommercialExpiryDates.length">
                  <UBadge
                    v-for="expiryDate in sortedCommercialExpiryDates"
                    :key="expiryDate.toISOString()"
                    color="neutral"
                    variant="subtle"
                  >
                    {{ formatDailyDate(toDateInputValue(expiryDate)) }}
                  </UBadge>
                </template>
                <span v-else class="select-none text-muted">Aucune date renseignée</span>
              </div>
            </div>
          </div>

          <div class="mt-3 overflow-hidden rounded-lg border border-default">
            <div class="overflow-x-auto">
              <table class="min-w-full table-fixed border-separate border-spacing-0 text-sm">
                <thead class="bg-elevated/40">
                  <tr class="text-left text-primary">
                    <th class="w-32 select-none border-b border-default px-4 py-3 font-bold">
                      Id
                    </th>
                    <th class="min-w-64 select-none border-b border-default px-4 py-3 font-bold">
                      Article
                    </th>
                    <th class="w-52 select-none border-b border-default px-4 py-3 font-bold">
                      Dépôt
                    </th>
                    <th class="w-44 select-none border-b border-default px-4 py-3 font-bold">
                      Date Péremption
                    </th>
                    <th class="w-36 select-none border-b border-default px-4 py-3 text-right font-bold">
                      Stock
                    </th>
                    <th class="w-36 select-none border-b border-default px-4 py-3 text-right font-bold">
                      Prix
                    </th>
                    <th class="w-44 select-none border-b border-default px-4 py-3 text-right font-bold">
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
            <UIcon name="i-lucide-table" class="size-4 select-none" />
            {{ commercialLines.length }} lignes au total
          </div>
        </section>

        <UAlert
          v-if="!hasConsumptionHistory"
          color="neutral"
          variant="subtle"
          icon="i-lucide-history"
          title="Aucune consommation historique disponible pour cet article."
        />

        <section
          v-if="hasConsumptionHistory"
          ref="chartCardRef"
          class="rounded-lg border border-default bg-default p-4 shadow-sm"
        >
          <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 class="select-none text-xl font-bold text-highlighted">
                {{ isForecastMode ? 'Consommation et prévision' : 'Consommation historique' }}
              </h2>
              <p class="select-none mt-2 text-sm text-toned">
                {{ isForecastMode ? 'Historique et projection selon les intervalles sélectionnés.' : 'Consommation journalière historique de l’article.' }}
              </p>
            </div>

            <div class="flex flex-wrap items-center gap-2">
              <div v-if="isForecastMode" class="flex items-center gap-2">
                <UButton
                  icon="i-lucide-chart-no-axes-combined"
                  title="Continue"
                  aria-label="Mode continue"
                  color="neutral"
                  :variant="chartMode === 'continuous' ? 'solid' : 'outline'"
                  @click="chartMode = 'continuous'"
                />
                <UButton
                  icon="i-lucide-chart-spline"
                  title="Comparaison"
                  aria-label="Mode comparaison"
                  color="neutral"
                  :variant="chartMode === 'comparison' ? 'solid' : 'outline'"
                  @click="chartMode = 'comparison'"
                />
              </div>
              <UButton
                v-if="canShowForecast && hasConsumptionHistory && !isForecastMode"
                label="Prévision"
                icon="i-lucide-chart-no-axes-combined"
                color="primary"
                :loading="isForecastLoading"
                :disabled="isForecastLoading"
                @click="handleForecastClick"
              />
            </div>
          </div>

          <div class="mt-4 grid gap-4" :class="isForecastMode ? 'lg:grid-cols-2' : 'lg:grid-cols-1'">
            <div class="rounded-lg border border-default bg-muted/10 p-3">
              <div class="mb-3 flex select-none items-center gap-2 text-sm font-semibold text-highlighted">
                <UIcon name="i-lucide-history" class="size-4 text-primary" />
                Intervalle historique
              </div>
              <div class="grid gap-3 sm:grid-cols-2">
                <UFormField label="Date début">
                  <UInput
                    v-model="historyStartDateInput"
                    type="date"
                    :min="historyMinDateIso"
                    :max="historyEndDateInput || historyMaxDateIso"
                  />
                </UFormField>
                <UFormField label="Date fin">
                  <UInput
                    v-model="historyEndDateInput"
                    type="date"
                    :min="historyStartDateInput || historyMinDateIso"
                    :max="historyMaxDateIso"
                  />
                </UFormField>
              </div>
              <p class="select-none mt-2 text-xs text-muted">
                Autorisé : {{ formatDailyDate(historyMinDateIso) }} à {{ formatDailyDate(historyMaxDateIso) }}.
              </p>
            </div>

            <div v-if="isForecastMode" class="rounded-lg border border-default bg-muted/10 p-3">
              <div class="mb-3 flex select-none items-center gap-2 text-sm font-semibold text-highlighted">
                <UIcon name="i-lucide-chart-no-axes-combined" class="size-4 text-violet-700" />
                Intervalle prévision
              </div>
              <div class="grid gap-3 sm:grid-cols-2">
                <UFormField label="Date début">
                  <UInput
                    v-model="forecastStartDateInput"
                    type="date"
                    :min="forecastMinDateIso"
                    :max="forecastEndDateInput || forecastMaxDateIso"
                    :disabled="!isForecastMode"
                  />
                </UFormField>
                <UFormField label="Date fin">
                  <UInput
                    v-model="forecastEndDateInput"
                    type="date"
                    :min="forecastStartDateInput || forecastMinDateIso"
                    :max="forecastMaxDateIso"
                    :disabled="!isForecastMode"
                  />
                </UFormField>
              </div>
              <p class="select-none mt-2 text-xs text-muted">
                Autorisé : {{ formatDailyDate(forecastMinDateIso) }} à {{ formatDailyDate(forecastMaxDateIso) }}.
              </p>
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
            class="mt-4 flex h-72 select-none items-center justify-center gap-2 rounded-lg border border-dashed border-default text-sm text-muted"
          >
            <UIcon name="i-lucide-loader-circle" class="size-5 animate-spin text-primary" />
            Chargement de la prévision...
          </div>

          <div
            v-else-if="isForecastMode && forecastChartData.length === 0"
            class="mt-4 flex h-72 select-none items-center justify-center rounded-lg border border-dashed border-default text-sm text-muted"
          >
            Aucune donnée hebdomadaire disponible sur cette période.
          </div>

          <VisXYContainer
            v-else-if="isForecastMode && chartMode === 'comparison'"
            :data="comparisonChartData"
            :padding="{ top: 24, right: 12, bottom: 44, left: 44 }"
            :y-domain="[0, undefined]"
            class="mt-4 h-72"
            :width="width"
          >
            <VisLine
              :x="comparisonChartX"
              :y="comparisonHistoricalY"
              color="var(--ui-primary)"
              :line-width="2.5"
            />
            <VisScatter
              :x="comparisonChartX"
              :y="comparisonHistoricalY"
              color="var(--ui-primary)"
              :size="8"
              stroke-color="var(--ui-bg)"
              :stroke-width="1.5"
            />
            <VisLine
              :x="comparisonChartX"
              :y="comparisonPredictionY"
              color="#6d28d9"
              :line-width="2.5"
            />
            <VisScatter
              :x="comparisonChartX"
              :y="comparisonPredictionY"
              color="#6d28d9"
              :size="8"
              stroke-color="var(--ui-bg)"
              :stroke-width="1.5"
            />
            <VisScatter
              :x="comparisonChartX"
              :y="comparisonExpiryY"
              color="#d97706"
              :size="18"
              stroke-color="var(--ui-bg)"
              :stroke-width="2"
            />
            <VisAxis type="x" :x="comparisonChartX" :tick-format="comparisonXTicks" />
            <VisAxis type="y" :y="comparisonChartY" :tick-format="formatCompactQuantity" />
            <VisCrosshair color="#6d28d9" :template="comparisonChartTooltip" />
            <VisTooltip />
          </VisXYContainer>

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
            v-else-if="dailyHistoricalChartData.length === 0"
            class="mt-4 flex h-72 select-none items-center justify-center rounded-lg border border-dashed border-default text-sm text-muted"
          >
            Aucune consommation disponible sur cette période.
          </div>

          <VisXYContainer
            v-else
            :data="dailyHistoricalChartData"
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
            <div class="flex select-none flex-wrap items-center gap-x-5 gap-y-2">
              <span class="inline-flex items-center gap-2">
                <span class="h-1 w-6 rounded-full bg-primary" />
                Historique
              </span>
              <span class="inline-flex items-center gap-2">
                <span class="h-1 w-6 rounded-full bg-violet-700" />
                Prévision
              </span>
              <span
                v-if="sortedCommercialExpiryDates.length"
                class="inline-flex items-center gap-2"
              >
                <span class="size-3 rounded-full bg-amber-600 ring-2 ring-default" />
                Date péremption
              </span>
            </div>
          </div>

          <div
            v-else-if="dailyHistoricalChartData.length > 0"
            class="mt-2 flex select-none justify-end text-sm font-semibold text-toned"
          >
            <span class="inline-flex items-center gap-2">
              <span class="h-1 w-6 rounded-full bg-primary" />
              Quantité (unités)
            </span>
          </div>
        </section>

        <section
          v-if="hasConsumptionHistory && !isForecastMode"
          class="rounded-lg border border-default bg-default p-4 shadow-sm"
        >
          <h2 class="select-none text-xl font-bold text-highlighted">
            Consommation historique
          </h2>

          <div class="mt-3 overflow-hidden rounded-lg border border-default">
            <div class="overflow-x-auto">
              <table class="min-w-full table-fixed border-separate border-spacing-0 text-sm">
                <thead class="bg-elevated/40">
                  <tr class="text-left text-primary">
                    <th class="w-56 select-none border-b border-default px-4 py-3 font-bold">
                      Date Consommation
                    </th>
                    <th class="w-48 select-none border-b border-default px-4 py-3 text-center font-bold">
                      Jour
                    </th>
                    <th class="w-48 select-none border-b border-default px-4 py-3 text-center font-bold">
                      Mois
                    </th>
                    <th class="w-48 select-none border-b border-default px-4 py-3 text-center font-bold">
                      Quantité
                    </th>
                  </tr>
                </thead>

                <tbody>
                  <tr v-if="filteredTableRows.length === 0">
                    <td colspan="4" class="select-none px-4 py-8 text-center text-muted">
                      Aucune consommation disponible sur cette période.
                    </td>
                  </tr>
                  <tr
                    v-for="row in paginatedDailyHistoricalRows"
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

          <div class="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm font-semibold text-toned">
            <span class="inline-flex items-center gap-2">
              <UIcon name="i-lucide-table" class="size-4 select-none" />
              {{ filteredTableRows.length }} consommations journalières.
            </span>
            <div v-if="dailyHistoricalTablePageCount > 1" class="flex select-none items-center gap-1">
              <UButton
                icon="i-lucide-chevron-left"
                color="neutral"
                variant="ghost"
                size="xs"
                :disabled="dailyHistoricalTablePage <= 1"
                @click="setDailyHistoricalTablePage(dailyHistoricalTablePage - 1)"
              />
              <span class="px-2 text-xs text-muted">{{ dailyHistoricalTablePage }} / {{ dailyHistoricalTablePageCount }}</span>
              <UButton
                icon="i-lucide-chevron-right"
                color="neutral"
                variant="ghost"
                size="xs"
                :disabled="dailyHistoricalTablePage >= dailyHistoricalTablePageCount"
                @click="setDailyHistoricalTablePage(dailyHistoricalTablePage + 1)"
              />
            </div>
          </div>
        </section>

        <section
          v-if="hasConsumptionHistory && isForecastMode"
          class="grid gap-4 lg:grid-cols-2"
        >
          <div class="rounded-lg border border-default bg-default p-4 shadow-sm">
            <div class="flex flex-col gap-1">
              <h2 class="select-none text-xl font-bold text-highlighted">
                Consommation historique
              </h2>
              <p class="select-none text-sm text-muted">
                Valorisation avec {{ valuationPriceLabel.toLowerCase() }} : {{ formatPrice(valuationUnitPrice, 4) }}.
              </p>
            </div>

            <div class="mt-3 overflow-hidden rounded-lg border border-default">
              <div class="overflow-x-auto">
                <table class="min-w-full table-fixed border-separate border-spacing-0 text-sm">
                  <thead class="bg-elevated/40">
                    <tr class="text-left text-primary">
                      <th class="w-44 select-none border-b border-default px-4 py-3 font-bold">
                        Semaine début
                      </th>
                      <th class="w-44 select-none border-b border-default px-4 py-3 text-center font-bold">
                        Semaine fin
                      </th>
                      <th class="w-36 select-none border-b border-default px-4 py-3 text-center font-bold">
                        Quantité
                      </th>
                      <th class="w-44 select-none border-b border-default px-4 py-3 text-center font-bold">
                        Valeur estimée
                      </th>
                    </tr>
                  </thead>

                  <tbody>
                    <tr
                      v-for="row in paginatedHistoricalWeeklyRows"
                      :key="row.key"
                      class="transition-colors hover:bg-elevated/30"
                    >
                      <td class="border-b border-default px-4 py-3 text-toned">
                        {{ formatLongDate(row.weekStart) }}
                      </td>
                      <td class="border-b border-default px-4 py-3 text-center text-toned">
                        {{ formatLongDate(row.weekEnd) }}
                      </td>
                      <td class="border-b border-default px-4 py-3 text-center text-toned">
                        {{ formatIntegerQuantity(row.quantity) }}
                      </td>
                      <td class="border-b border-default px-4 py-3 text-center text-toned">
                        {{ formatPrice(row.quantity * valuationUnitPrice, 2) }}
                      </td>
                    </tr>
                    <tr class="bg-elevated/30 font-bold text-highlighted">
                      <td class="select-none border-b border-default px-4 py-3" colspan="2">
                        Total
                      </td>
                      <td class="border-b border-default px-4 py-3 text-center">
                        {{ formatIntegerQuantity(historicalTotalQuantity) }}
                      </td>
                      <td class="border-b border-default px-4 py-3 text-center">
                        {{ formatPrice(historicalTotalValue, 2) }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <div class="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm font-semibold text-toned">
              <span class="select-none">{{ historicalWeeklyRows.length }} semaines historiques.</span>
              <div v-if="historicalTablePageCount > 1" class="flex select-none items-center gap-1">
                <UButton
                  icon="i-lucide-chevron-left"
                  color="neutral"
                  variant="ghost"
                  size="xs"
                  :disabled="historicalTablePage <= 1"
                  @click="setHistoricalTablePage(historicalTablePage - 1)"
                />
                <span class="px-2 text-xs text-muted">{{ historicalTablePage }} / {{ historicalTablePageCount }}</span>
                <UButton
                  icon="i-lucide-chevron-right"
                  color="neutral"
                  variant="ghost"
                  size="xs"
                  :disabled="historicalTablePage >= historicalTablePageCount"
                  @click="setHistoricalTablePage(historicalTablePage + 1)"
                />
              </div>
            </div>
          </div>

          <div class="rounded-lg border border-default bg-default p-4 shadow-sm">
            <div class="flex flex-col gap-1">
              <h2 class="select-none text-xl font-bold text-highlighted">
                Consommation prévue
              </h2>
              <p class="select-none text-sm text-muted">
                Prévision filtrée entre {{ formatDailyDate(forecastStartDateInput) }} et {{ formatDailyDate(forecastEndDateInput) }}.
              </p>
            </div>

            <div class="mt-3 overflow-hidden rounded-lg border border-default">
              <div class="overflow-x-auto">
                <table class="min-w-full table-fixed border-separate border-spacing-0 text-sm">
                  <thead class="bg-elevated/40">
                    <tr class="text-left text-primary">
                      <th class="w-44 select-none border-b border-default px-4 py-3 font-bold">
                        Semaine début
                      </th>
                      <th class="w-44 select-none border-b border-default px-4 py-3 text-center font-bold">
                        Semaine fin
                      </th>
                      <th class="w-36 select-none border-b border-default px-4 py-3 text-center font-bold">
                        Quantité
                      </th>
                      <th class="w-44 select-none border-b border-default px-4 py-3 text-center font-bold">
                        Valeur estimée
                      </th>
                    </tr>
                  </thead>

                  <tbody>
                    <tr v-if="forecastTableRows.length === 0">
                      <td colspan="4" class="select-none px-4 py-8 text-center text-muted">
                        Aucune prévision disponible sur cette période.
                      </td>
                    </tr>
                    <tr
                      v-for="row in paginatedForecastTableRows"
                      v-else
                      :key="row.key"
                      class="bg-violet-50/70 transition-colors hover:bg-violet-50 dark:bg-violet-950/20"
                    >
                      <td class="border-b border-default px-4 py-3 text-toned">
                        {{ formatLongDate(row.weekStart) }}
                      </td>
                      <td class="border-b border-default px-4 py-3 text-center text-toned">
                        {{ formatLongDate(row.weekEnd) }}
                      </td>
                      <td class="border-b border-default px-4 py-3 text-center text-toned">
                        {{ formatIntegerQuantity(row.quantity) }}
                      </td>
                      <td class="border-b border-default px-4 py-3 text-center text-toned">
                        {{ formatPrice(row.quantity * valuationUnitPrice, 2) }}
                      </td>
                    </tr>
                    <tr
                      v-if="forecastTableRows.length > 0"
                      class="bg-elevated/30 font-bold text-highlighted"
                    >
                      <td class="select-none border-b border-default px-4 py-3" colspan="2">
                        Total
                      </td>
                      <td class="border-b border-default px-4 py-3 text-center">
                        {{ formatIntegerQuantity(forecastTotalQuantity) }}
                      </td>
                      <td class="border-b border-default px-4 py-3 text-center">
                        {{ formatPrice(forecastTotalValue, 2) }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <div class="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm font-semibold text-toned">
              <span class="select-none">{{ forecastTableRows.length }} semaines prévues.</span>
              <div v-if="forecastTablePageCount > 1" class="flex select-none items-center gap-1">
                <UButton
                  icon="i-lucide-chevron-left"
                  color="neutral"
                  variant="ghost"
                  size="xs"
                  :disabled="forecastTablePage <= 1"
                  @click="setForecastTablePage(forecastTablePage - 1)"
                />
                <span class="px-2 text-xs text-muted">{{ forecastTablePage }} / {{ forecastTablePageCount }}</span>
                <UButton
                  icon="i-lucide-chevron-right"
                  color="neutral"
                  variant="ghost"
                  size="xs"
                  :disabled="forecastTablePage >= forecastTablePageCount"
                  @click="setForecastTablePage(forecastTablePage + 1)"
                />
              </div>
            </div>
          </div>
        </section>

        <section
          v-if="articleDescription"
          class="rounded-lg border border-default bg-default p-4 shadow-sm"
        >
          <h2 class="select-none text-xl font-bold text-highlighted">
            Description
          </h2>
          <p class="mt-3 whitespace-pre-line select-text text-sm leading-6 text-toned">
            {{ articleDescription }}
          </p>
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

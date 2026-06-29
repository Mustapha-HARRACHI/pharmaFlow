<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from 'vue'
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
  generateNextDashboardCoverage,
  getDashboardDetail,
  getDashboardOverview,
  type DashboardDetailKind,
  type DashboardDetailRow,
  type DashboardDistributionPoint,
  type DashboardOverviewResponse,
  type DashboardTopConsumptionValueItem,
  type DashboardTopStockValueItem
} from '../services/dashboardApi'

type DistributionMetric =
  | 'article_count'
  | 'global_value'
  | 'commercial_lines'
  | 'stock_value'
  | 'consumption_value'
  | 'consumption_quantity'

type DetailListType = DashboardDetailKind
type Tone = 'red' | 'orange' | 'amber' | 'emerald' | 'slate'

interface DashboardMetricCard {
  label: string
  value: string
  description: string
  icon: string
  tone: 'cyan' | 'green' | 'amber' | 'violet'
}

interface ExpiryHorizonCard {
  label: string
  value: number
  description: string
  toneClass: string
  countClass: string
  detailType?: DetailListType
}

interface PieSegment {
  label: string
  value: number
  percent: number
  color: string
}

interface RiskDistributionItem {
  label: string
  value: number
  colorClass: string
  dotClass: string
  countClass: string
  detailType?: DetailListType
}

const { isNotificationsSlideoverOpen } = useDashboard()
const { unreadCount } = useNotifications()
const toast = useToast()

const overview = ref<DashboardOverviewResponse | null>(null)
const isLoading = ref(false)
const isCoverageGenerating = ref(false)
const errorMessage = ref('')
const coverageErrorMessage = ref('')
const coverageMessage = ref('')
const requestVersion = ref(0)
const familyDistributionMetric = ref<DistributionMetric>('article_count')
const depotDistributionMetric = ref<DistributionMetric>('article_count')
const chartStartMonth = ref('')
const chartEndMonth = ref('')
const topStockPage = ref(1)
const topConsumptionPage = ref(1)
const detailModalOpen = ref(false)
const detailType = ref<DetailListType>('shortage_high')
const detailRows = ref<DashboardDetailRow[]>([])
const detailPage = ref(1)
const isDetailLoading = ref(false)
const detailErrorMessage = ref('')
const monthlyChartRef = useTemplateRef<HTMLElement | null>('monthlyChartRef')
const { width: monthlyChartWidth } = useElementSize(monthlyChartRef)

const TOP_PAGE_SIZE = 10
const DETAIL_PAGE_SIZE = 25
const PIE_COLORS = [
  '#0891b2',
  '#7c3aed',
  '#059669',
  '#d97706',
  '#dc2626',
  '#2563eb',
  '#9333ea',
  '#64748b'
]

const distributionOptions: { label: string, value: DistributionMetric }[] = [
  { label: 'Nombre d’articles', value: 'article_count' },
  { label: 'Valeur globale', value: 'global_value' },
  { label: 'Nombre de lignes commerciales', value: 'commercial_lines' },
  { label: 'Valeur du stock', value: 'stock_value' },
  { label: 'Valeur de consommation', value: 'consumption_value' },
  { label: 'Quantité consommée', value: 'consumption_quantity' }
]

const initialLoading = computed(() => isLoading.value && overview.value === null)
const cachedArticles = computed(() => overview.value?.forecasting.cached_articles ?? 0)
const forecastableArticles = computed(() => overview.value?.forecasting.forecastable_articles ?? 0)
const forecastCoveragePercent = computed(() =>
  coveragePercent(cachedArticles.value, forecastableArticles.value)
)
const canGenerateCoverage = computed(() =>
  forecastableArticles.value > 0 && cachedArticles.value < forecastableArticles.value
)

const coveredMetricCards = computed<DashboardMetricCard[]>(() => {
  const covered = overview.value?.covered
  if (!covered) return []
  return [
    {
      label: 'Total d’articles',
      value: formatNumber(covered.total_articles),
      description: 'Articles couverts par le cache de prévision',
      icon: 'i-lucide-package-check',
      tone: 'cyan'
    },
    {
      label: 'Valeur du stock',
      value: formatCurrencyMAD(covered.stock_value),
      description: `${formatNumber(covered.commercial_lines)} lignes commerciales couvertes`,
      icon: 'i-lucide-warehouse',
      tone: 'green'
    },
    {
      label: 'Total de consommation',
      value: formatQuantity(covered.consumption_quantity),
      description: 'Quantité historique des articles couverts',
      icon: 'i-lucide-activity',
      tone: 'amber'
    },
    {
      label: 'Valeur de consommation',
      value: formatCurrencyMAD(covered.consumption_value),
      description: 'Quantité consommée × prix commercial',
      icon: 'i-lucide-coins',
      tone: 'violet'
    }
  ]
})

const expiryHorizonCards = computed<ExpiryHorizonCard[]>(() => {
  const horizons = overview.value?.expiry_horizons
  if (!horizons) return []
  return [
    {
      label: 'Expiré / dû',
      value: horizons.expired_or_due,
      description: 'Date atteinte ou dépassée',
      detailType: 'expired_or_due',
      countClass: countBadgeClasses('red'),
      toneClass: 'border-red-200 bg-red-50 text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300'
    },
    {
      label: '< 30 jours',
      value: horizons.less_30_days,
      description: 'Action rapide',
      detailType: 'less_30_days',
      countClass: countBadgeClasses('orange'),
      toneClass: 'border-orange-200 bg-orange-50 text-orange-700 dark:border-orange-900/60 dark:bg-orange-950/30 dark:text-orange-300'
    },
    {
      label: '30–90 jours',
      value: horizons.between_30_90_days,
      description: 'À anticiper',
      detailType: 'between_30_90_days',
      countClass: countBadgeClasses('amber'),
      toneClass: 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-300'
    },
    {
      label: '> 90 jours',
      value: horizons.more_90_days,
      description: 'Horizon long',
      detailType: 'more_90_days',
      countClass: countBadgeClasses('emerald'),
      toneClass: 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/30 dark:text-emerald-300'
    },
    {
      label: 'Date manquante',
      value: horizons.missing_expiry,
      description: 'Donnée à compléter',
      detailType: 'missing_expiry',
      countClass: countBadgeClasses('slate'),
      toneClass: 'border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-300'
    }
  ]
})

const monthlyConsumptionData = computed(() =>
  (overview.value?.charts.monthly_consumption ?? [])
    .map(point => ({
      month: point.month,
      quantity: numericValue(point.quantity) ?? 0,
      value: numericValue(point.value) ?? 0
    }))
    .filter(point => isMonthInsideRange(point.month))
)

const chartMinMonth = computed(() => overview.value?.charts.monthly_consumption[0]?.month ?? '')
const chartMaxMonth = computed(() => {
  const points = overview.value?.charts.monthly_consumption ?? []
  return points[points.length - 1]?.month ?? ''
})
const monthlyConsumptionValueTotal = computed(() =>
  monthlyConsumptionData.value.reduce((total, point) => total + point.value, 0)
)

const familyPieSegments = computed(() =>
  buildPieSegments(
    overview.value?.charts.families_distribution ?? [],
    familyDistributionMetric.value
  )
)
const depotPieSegments = computed(() =>
  buildPieSegments(
    overview.value?.charts.depots_distribution ?? [],
    depotDistributionMetric.value
  )
)

const shortageDistribution = computed<RiskDistributionItem[]>(() => {
  const counts = overview.value?.risks.shortage
  if (!counts) return []
  return [
    {
      label: 'Élevé',
      value: counts.high,
      colorClass: 'bg-red-500',
      dotClass: 'bg-red-500',
      countClass: countBadgeClasses('red'),
      detailType: 'shortage_high'
    },
    {
      label: 'Moyen',
      value: counts.medium,
      colorClass: 'bg-amber-500',
      dotClass: 'bg-amber-500',
      countClass: countBadgeClasses('amber'),
      detailType: 'shortage_medium'
    },
    {
      label: 'Faible',
      value: counts.low,
      colorClass: 'bg-emerald-500',
      dotClass: 'bg-emerald-500',
      countClass: countBadgeClasses('emerald'),
      detailType: 'shortage_low'
    }
  ]
})

const expiryDistribution = computed<RiskDistributionItem[]>(() => {
  const counts = overview.value?.risks.expiry
  if (!counts) return []
  return [
    {
      label: 'Élevé',
      value: counts.high,
      colorClass: 'bg-red-500',
      dotClass: 'bg-red-500',
      countClass: countBadgeClasses('red'),
      detailType: 'expiry_high'
    },
    {
      label: 'Moyen',
      value: counts.medium,
      colorClass: 'bg-amber-500',
      dotClass: 'bg-amber-500',
      countClass: countBadgeClasses('amber'),
      detailType: 'expiry_medium'
    },
    {
      label: 'Faible',
      value: counts.low,
      colorClass: 'bg-emerald-500',
      dotClass: 'bg-emerald-500',
      countClass: countBadgeClasses('emerald'),
      detailType: 'expiry_low'
    },
    {
      label: 'Inconnu',
      value: counts.unknown,
      colorClass: 'bg-slate-400',
      dotClass: 'bg-slate-400',
      countClass: countBadgeClasses('slate'),
      detailType: 'expiry_unknown'
    }
  ]
})

const shortageDistributionTotal = computed(() =>
  shortageDistribution.value.reduce((total, item) => total + item.value, 0)
)
const expiryDistributionTotal = computed(() =>
  expiryDistribution.value.reduce((total, item) => total + item.value, 0)
)

const topStockRows = computed<DashboardTopStockValueItem[]>(() =>
  paginateRows(overview.value?.charts.top_stock_value ?? [], topStockPage.value)
)
const topConsumptionRows = computed<DashboardTopConsumptionValueItem[]>(() =>
  paginateRows(overview.value?.charts.top_consumption_value ?? [], topConsumptionPage.value)
)
const topStockPageCount = computed(() =>
  pageCount(overview.value?.charts.top_stock_value.length ?? 0)
)
const topConsumptionPageCount = computed(() =>
  pageCount(overview.value?.charts.top_consumption_value.length ?? 0)
)
const detailRowsPageCount = computed(() => pageCount(detailRows.value.length, DETAIL_PAGE_SIZE))
const paginatedDetailRows = computed(() =>
  paginateRows(detailRows.value, detailPage.value, DETAIL_PAGE_SIZE)
)

const selectedDetailTitle = computed(() => {
  const labels: Record<DetailListType, string> = {
    shortage_high: 'Articles avec rupture élevée',
    shortage_medium: 'Articles avec rupture moyenne',
    shortage_low: 'Articles avec rupture faible',
    expiry_high: 'Articles avec risque de péremption élevé',
    expiry_medium: 'Articles avec risque de péremption moyen',
    expiry_low: 'Articles avec risque de péremption faible',
    expiry_unknown: 'Articles avec risque de péremption inconnu',
    expired_or_due: 'Articles expirés / dus',
    less_30_days: 'Articles avec péremption < 30 jours',
    between_30_90_days: 'Articles avec péremption entre 30 et 90 jours',
    more_90_days: 'Articles avec péremption > 90 jours',
    missing_expiry: 'Articles avec date de péremption manquante'
  }
  return labels[detailType.value]
})

const monthlyChartX = (_point: { month: string, value: number }, index: number) => index
const monthlyChartY = (point: { value: number }) => point.value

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

function formatCompactCurrency(value: number): string {
  return `${new Intl.NumberFormat('fr-FR', {
    notation: 'compact',
    maximumFractionDigits: 1
  }).format(value)} MAD`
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

function formatFullMonth(value: string): string {
  const [year, month] = value.split('-').map(Number)
  if (!year || !month) return value || '—'
  return new Intl.DateTimeFormat('fr-FR', {
    month: 'long',
    year: 'numeric'
  }).format(new Date(year, month - 1, 1))
}

function coveragePercent(cached: number, total: number): number {
  if (total <= 0) return 0
  return Math.min(100, Math.round((cached / total) * 100))
}

function isMonthInsideRange(month: string): boolean {
  if (chartStartMonth.value && month < chartStartMonth.value) return false
  if (chartEndMonth.value && month > chartEndMonth.value) return false
  return true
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

function monthlyChartTooltip(point: { month: string, value: number, quantity: number }): string {
  return `${formatMonth(point.month)} : ${formatCurrencyMAD(point.value)}<br>${formatQuantity(point.quantity)} unités`
}

function distributionMetricValue(
  item: DashboardDistributionPoint,
  metric: DistributionMetric
): number {
  if (metric === 'article_count') return item.article_count
  if (metric === 'commercial_lines') return item.commercial_lines
  if (metric === 'stock_value') return numericValue(item.stock_value) ?? 0
  if (metric === 'consumption_value') return numericValue(item.consumption_value) ?? 0
  if (metric === 'consumption_quantity') return numericValue(item.consumption_quantity) ?? 0
  return (numericValue(item.stock_value) ?? 0) + (numericValue(item.consumption_value) ?? 0)
}

function distributionMetricLabel(value: number, metric: DistributionMetric): string {
  if (
    metric === 'global_value'
    || metric === 'stock_value'
    || metric === 'consumption_value'
  ) {
    return formatCurrencyMAD(value)
  }
  return formatNumber(value)
}

function buildPieSegments(
  items: DashboardDistributionPoint[],
  metric: DistributionMetric
): PieSegment[] {
  const measured = items
    .map(item => ({
      label: item.label,
      value: distributionMetricValue(item, metric)
    }))
    .filter(item => item.value > 0)
    .sort((a, b) => b.value - a.value)

  if (measured.length === 0) return []

  const visible = measured.slice(0, 7)
  const rest = measured.slice(7)
  if (rest.length > 0) {
    visible.push({
      label: 'Autres',
      value: rest.reduce((total, item) => total + item.value, 0)
    })
  }

  const total = visible.reduce((sum, item) => sum + item.value, 0)
  return visible.map((item, index) => ({
    ...item,
    percent: total > 0 ? (item.value / total) * 100 : 0,
    color: PIE_COLORS[index % PIE_COLORS.length]
  }))
}

function pieBackground(segments: PieSegment[]): string {
  if (segments.length === 0) return 'conic-gradient(var(--ui-bg-elevated) 0 360deg)'
  let cursor = 0
  const stops = segments.map((segment) => {
    const start = cursor
    const end = cursor + segment.percent
    cursor = end
    return `${segment.color} ${start}% ${end}%`
  })
  return `conic-gradient(${stops.join(', ')})`
}

function distributionWidth(value: number, total: number): string {
  if (total <= 0 || value <= 0) return '0%'
  return `${Math.max(3, (value / total) * 100)}%`
}

function kpiToneClasses(tone: DashboardMetricCard['tone']): string {
  const classes: Record<DashboardMetricCard['tone'], string> = {
    cyan: 'bg-cyan-100 text-cyan-700 ring-cyan-200 dark:bg-cyan-950/40 dark:text-cyan-300 dark:ring-cyan-900',
    green: 'bg-emerald-100 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900',
    amber: 'bg-amber-100 text-amber-700 ring-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:ring-amber-900',
    violet: 'bg-violet-100 text-violet-700 ring-violet-200 dark:bg-violet-950/40 dark:text-violet-300 dark:ring-violet-900'
  }
  return classes[tone]
}

function countBadgeClasses(tone: Tone): string {
  const classes: Record<Tone, string> = {
    red: 'border-red-200 bg-white/70 text-red-700 hover:bg-red-100 focus-visible:ring-red-500 dark:border-red-900/70 dark:bg-red-950/40 dark:text-red-300 dark:hover:bg-red-950/70',
    orange: 'border-orange-200 bg-white/70 text-orange-700 hover:bg-orange-100 focus-visible:ring-orange-500 dark:border-orange-900/70 dark:bg-orange-950/40 dark:text-orange-300 dark:hover:bg-orange-950/70',
    amber: 'border-amber-200 bg-white/70 text-amber-700 hover:bg-amber-100 focus-visible:ring-amber-500 dark:border-amber-900/70 dark:bg-amber-950/40 dark:text-amber-300 dark:hover:bg-amber-950/70',
    emerald: 'border-emerald-200 bg-white/70 text-emerald-700 hover:bg-emerald-100 focus-visible:ring-emerald-500 dark:border-emerald-900/70 dark:bg-emerald-950/40 dark:text-emerald-300 dark:hover:bg-emerald-950/70',
    slate: 'border-slate-200 bg-white/70 text-slate-700 hover:bg-slate-100 focus-visible:ring-slate-500 dark:border-slate-700 dark:bg-slate-900/60 dark:text-slate-300 dark:hover:bg-slate-900'
  }
  return [
    'inline-flex min-w-16 cursor-pointer items-center justify-center rounded-lg border px-3 py-1 text-xl font-bold shadow-sm outline-none transition focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-offset-default sm:text-2xl',
    classes[tone]
  ].join(' ')
}

function riskLevelLabel(level: string | null | undefined): string {
  const labels: Record<string, string> = {
    high: 'Élevé',
    medium: 'Moyen',
    low: 'Faible',
    unknown: 'Inconnu',
    expired_or_due: 'Expiré / dû',
    less_30_days: '< 30 jours',
    between_30_90_days: '30–90 jours',
    more_90_days: '> 90 jours',
    missing_expiry: 'Date manquante'
  }
  return level ? labels[level] ?? level : '—'
}

function riskBadgeClass(level: string | null | undefined): string {
  const classes: Record<string, string> = {
    high: 'border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300',
    medium: 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300',
    low: 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300',
    unknown: 'border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-300',
    expired_or_due: 'border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300',
    less_30_days: 'border-orange-200 bg-orange-50 text-orange-700 dark:border-orange-900 dark:bg-orange-950/40 dark:text-orange-300',
    between_30_90_days: 'border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300',
    more_90_days: 'border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300',
    missing_expiry: 'border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-700 dark:bg-slate-900/50 dark:text-slate-300'
  }
  return level ? classes[level] ?? classes.unknown : classes.unknown
}

function detailRowKey(row: DashboardDetailRow, index: number): string {
  return [
    row.article_id ?? 'unlinked',
    row.commercial_article ?? 'article',
    row.depot ?? 'depot',
    row.expiry_date ?? 'no-date',
    index
  ].join('-')
}

async function openDetail(type: DetailListType): Promise<void> {
  detailType.value = type
  detailModalOpen.value = true
  detailPage.value = 1
  detailRows.value = []
  detailErrorMessage.value = ''
  isDetailLoading.value = true

  try {
    const response = await getDashboardDetail(type)
    if (detailType.value === type) {
      detailRows.value = response.items
    }
  } catch (error) {
    if (detailType.value === type) {
      detailErrorMessage.value = error instanceof Error
        ? error.message
        : 'Impossible de charger les détails.'
    }
  } finally {
    if (detailType.value === type) {
      isDetailLoading.value = false
    }
  }
}

function pageCount(total: number, size = TOP_PAGE_SIZE): number {
  return Math.max(1, Math.ceil(total / size))
}

function paginateRows<T>(rows: T[], page: number, size = TOP_PAGE_SIZE): T[] {
  const safePage = Math.max(1, page)
  const start = (safePage - 1) * size
  return rows.slice(start, start + size)
}

function paginationItems(currentPage: number, totalPages: number): (number | 'ellipsis')[] {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, index) => index + 1)
  }
  const pages = new Set([1, totalPages, currentPage - 1, currentPage, currentPage + 1])
  const ordered = [...pages]
    .filter(page => page >= 1 && page <= totalPages)
    .sort((a, b) => a - b)
  const result: (number | 'ellipsis')[] = []
  for (const page of ordered) {
    const previous = result[result.length - 1]
    if (typeof previous === 'number' && page - previous > 1) {
      result.push('ellipsis')
    }
    result.push(page)
  }
  return result
}

function setTopStockPage(page: number): void {
  topStockPage.value = Math.min(Math.max(1, page), topStockPageCount.value)
}

function setTopConsumptionPage(page: number): void {
  topConsumptionPage.value = Math.min(Math.max(1, page), topConsumptionPageCount.value)
}

function setDetailPage(page: number): void {
  detailPage.value = Math.min(Math.max(1, page), detailRowsPageCount.value)
}

function normalizeSelectedMonths(): void {
  const first = chartMinMonth.value
  const last = chartMaxMonth.value
  if (!first || !last) return

  if (!chartStartMonth.value || chartStartMonth.value < first) {
    chartStartMonth.value = first
  }
  if (chartStartMonth.value > last) {
    chartStartMonth.value = last
  }
  if (!chartEndMonth.value || chartEndMonth.value > last) {
    chartEndMonth.value = last
  }
  if (chartEndMonth.value < first) {
    chartEndMonth.value = first
  }
  if (chartStartMonth.value > chartEndMonth.value) {
    chartEndMonth.value = chartStartMonth.value
  }
}

function syncMonthRange(data: DashboardOverviewResponse): void {
  const points = data.charts.monthly_consumption
  if (points.length === 0) {
    chartStartMonth.value = ''
    chartEndMonth.value = ''
    return
  }
  const first = points[0].month
  const last = points[points.length - 1].month
  if (!chartStartMonth.value || chartStartMonth.value < first || chartStartMonth.value > last) {
    chartStartMonth.value = first
  }
  if (!chartEndMonth.value || chartEndMonth.value > last || chartEndMonth.value < first) {
    chartEndMonth.value = last
  }
  if (chartStartMonth.value > chartEndMonth.value) {
    chartStartMonth.value = first
    chartEndMonth.value = last
  }
  normalizeSelectedMonths()
}

async function loadDashboard(options: { silent?: boolean } = {}): Promise<void> {
  const version = requestVersion.value + 1
  requestVersion.value = version
  if (!options.silent) isLoading.value = true
  errorMessage.value = ''

  try {
    const response = await getDashboardOverview()
    if (version !== requestVersion.value) return
    overview.value = response
    syncMonthRange(response)
  } catch (error) {
    if (version !== requestVersion.value) return
    errorMessage.value = error instanceof Error
      ? error.message
      : 'Impossible de charger le tableau de bord.'
  } finally {
    if (version === requestVersion.value && !options.silent) {
      isLoading.value = false
    }
  }
}

async function handleCoverageGeneration(): Promise<void> {
  if (isCoverageGenerating.value || !canGenerateCoverage.value) return
  isCoverageGenerating.value = true
  coverageErrorMessage.value = ''
  coverageMessage.value = 'Génération de la couverture en cours...'

  try {
    let completed = false
    while (!completed) {
      const progress = await generateNextDashboardCoverage()
      coverageMessage.value = progress.message
      if (overview.value) {
        overview.value = {
          ...overview.value,
          forecasting: {
            ...overview.value.forecasting,
            cached_articles: progress.cached_articles
          }
        }
      }
      completed = progress.completed
      await loadDashboard({ silent: true })
      if (!completed) await new Promise(resolve => window.setTimeout(resolve, 250))
    }
  } catch (error) {
    coverageErrorMessage.value = error instanceof Error
      ? error.message
      : 'Impossible de compléter la couverture prévisionnelle.'
  } finally {
    isCoverageGenerating.value = false
  }
}

function handleExportClick(): void {
  toast.add({
    title: 'Export à venir',
    description: 'Le bouton est prêt côté interface. Le workflow d’export sera branché plus tard.',
    color: 'neutral'
  })
}

onMounted(() => {
  void loadDashboard()
})

onBeforeUnmount(() => {
  requestVersion.value += 1
})

watch([topStockPageCount, topConsumptionPageCount], () => {
  setTopStockPage(topStockPage.value)
  setTopConsumptionPage(topConsumptionPage.value)
})

watch([detailRowsPageCount], () => {
  setDetailPage(detailPage.value)
})

watch([chartStartMonth, chartEndMonth, chartMinMonth, chartMaxMonth], () => {
  normalizeSelectedMonths()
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
              <UChip color="error" inset :show="unreadCount > 0">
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
          <div class="select-none">
            <div class="mb-2 inline-flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-emerald-700 ring-1 ring-emerald-200 dark:bg-emerald-950/30 dark:text-emerald-300 dark:ring-emerald-900/70">
              <UIcon name="i-lucide-radio-tower" class="size-4" />
              Pilotage opérationnel
            </div>
            <h1 class="text-2xl font-semibold text-highlighted sm:text-3xl">
              Dashboard
            </h1>
            <p class="mt-2 max-w-2xl text-sm leading-6 text-muted sm:text-base">
              Vue globale du stock, des prévisions et des risques opérationnels.
            </p>
          </div>

          <div class="grid gap-3 sm:grid-cols-3 lg:min-w-[34rem]">
            <div class="flex min-h-14 flex-col justify-center rounded-lg border border-default bg-elevated/40 px-4 py-2">
              <p class="select-none text-xs text-muted">
                Données jusqu’au
              </p>
              <p class="mt-0.5 select-text font-semibold text-highlighted">
                {{ formatDate(overview?.reference_date) }}
              </p>
            </div>
            <div class="flex min-h-14 flex-col justify-center rounded-lg border border-default bg-elevated/40 px-4 py-2">
              <p class="select-none text-xs text-muted">
                Mis à jour le
              </p>
              <p class="mt-0.5 select-text font-semibold text-highlighted">
                {{ formatDateTime(overview?.generated_at) }}
              </p>
            </div>
            <UButton
              class="min-h-14 justify-center select-none"
              label="Exporter"
              icon="i-lucide-download"
              color="primary"
              @click="handleExportClick"
            />
          </div>
        </section>

        <div v-if="initialLoading" class="space-y-6" role="status" aria-live="polite">
          <USkeleton class="h-40 rounded-xl" />
          <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <USkeleton v-for="index in 4" :key="index" class="h-32 rounded-xl" />
          </div>
          <div class="grid gap-4 xl:grid-cols-2">
            <USkeleton class="h-80 rounded-xl" />
            <USkeleton class="h-80 rounded-xl" />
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
                @click="() => loadDashboard()"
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

          <section class="rounded-xl border border-default bg-default p-5 shadow-sm">
            <div class="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div class="min-w-0">
                <p class="select-none text-sm font-semibold text-primary">
                  Couverture prévisionnelle/cache*
                </p>
                <p class="mt-2 select-text text-4xl font-bold text-highlighted">
                  {{ forecastCoveragePercent }}%
                </p>
                <p class="mt-1 select-text text-sm text-muted">
                  Articles couverts par le cache de prévision.
                </p>
                <p class="mt-1 select-text text-xs text-muted">
                  {{ formatNumber(cachedArticles) }} / {{ formatNumber(forecastableArticles) }} articles forecastables couverts.
                </p>
              </div>

              <div class="w-full lg:max-w-xl">
                <div class="h-3 overflow-hidden rounded-full bg-primary/15 dark:bg-primary/25">
                  <div
                    class="h-full rounded-full bg-primary motion-safe:transition-all motion-safe:duration-500 motion-reduce:transition-none"
                    :style="{ width: `${forecastCoveragePercent}%` }"
                  />
                </div>
                <div class="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <p class="min-h-5 select-none text-xs text-muted">
                    {{ coverageMessage || 'La couverture pilote les KPI, risques et analyses ci-dessous.' }}
                  </p>
                  <UButton
                    v-if="canGenerateCoverage"
                    class="coverage-action select-none"
                    label="Couverture totale 100%"
                    icon="i-lucide-database-zap"
                    color="primary"
                    :loading="isCoverageGenerating"
                    :disabled="isCoverageGenerating"
                    @click="handleCoverageGeneration"
                  />
                  <UBadge v-else color="success" variant="subtle" class="select-none">
                    Couverture totale 100%
                  </UBadge>
                </div>
                <p v-if="coverageErrorMessage" class="mt-2 select-none text-xs text-error">
                  {{ coverageErrorMessage }}
                </p>
                <p class="mt-3 select-none text-xs text-muted">
                  * Calculé sur les articles couverts par le cache de prévision.
                </p>
              </div>
            </div>
          </section>

          <section class="space-y-3">
            <div>
              <h2 class="select-none text-base font-semibold text-highlighted">
                KPI couverts*
              </h2>
              <p class="mt-1 select-none text-sm text-muted">
                Indicateurs calculés sur les articles couverts.
              </p>
            </div>
            <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <UCard v-for="card in coveredMetricCards" :key="card.label" class="overflow-hidden">
                <div class="flex h-full items-start gap-3">
                  <div
                    class="flex size-11 shrink-0 select-none items-center justify-center rounded-xl ring-1 ring-inset"
                    :class="kpiToneClasses(card.tone)"
                  >
                    <UIcon :name="card.icon" class="size-5" />
                  </div>
                  <div class="min-w-0">
                    <p class="select-none text-xs font-semibold uppercase tracking-wide text-dimmed">
                      {{ card.label }}
                    </p>
                    <p class="mt-1 break-words select-text text-2xl font-semibold text-highlighted">
                      {{ card.value }}
                    </p>
                    <p class="mt-1 select-none text-xs leading-5 text-muted">
                      {{ card.description }}
                    </p>
                  </div>
                </div>
              </UCard>
            </div>
          </section>

          <section class="rounded-xl border border-default bg-default p-5 shadow-sm">
            <div class="mb-4">
              <h2 class="select-none text-base font-semibold text-highlighted">
                Échéances de péremption*
              </h2>
              <p class="mt-1 select-none text-sm text-muted">
                Lignes commerciales liées aux articles couverts.
              </p>
            </div>
            <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
              <div
                v-for="card in expiryHorizonCards"
                :key="card.label"
                class="rounded-lg border p-4"
                :class="card.toneClass"
              >
                <p class="select-none text-xs font-semibold uppercase tracking-wide opacity-80">
                  {{ card.label }}
                </p>
                <button
                  v-if="card.detailType"
                  type="button"
                  class="mt-2 select-text"
                  :class="card.countClass"
                  @click="openDetail(card.detailType)"
                >
                  {{ formatNumber(card.value) }}
                </button>
                <p v-else class="mt-2 select-text text-3xl font-bold">
                  {{ formatNumber(card.value) }}
                </p>
                <p class="mt-1 select-none text-xs opacity-80">
                  {{ card.description }}
                </p>
              </div>
            </div>
          </section>

          <section
            ref="monthlyChartRef"
            class="rounded-xl border border-default bg-default p-5 shadow-sm"
          >
            <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div>
                <h2 class="select-none text-base font-semibold text-highlighted">
                  Courbe de consommation valorisée
                </h2>
                <p class="mt-1 select-none text-sm text-muted">
                  Somme mensuelle des consommations valorisées sur toute la data.
                </p>
              </div>
              <div class="grid gap-3 sm:grid-cols-2">
                <UFormField label="Date début" class="select-none">
                  <UInput
                    v-model="chartStartMonth"
                    type="month"
                    :min="chartMinMonth"
                    :max="chartEndMonth || chartMaxMonth"
                  />
                </UFormField>
                <UFormField label="Date fin" class="select-none">
                  <UInput
                    v-model="chartEndMonth"
                    type="month"
                    :min="chartStartMonth || chartMinMonth"
                    :max="chartMaxMonth"
                  />
                </UFormField>
              </div>
            </div>
            <div class="mt-4 flex flex-wrap items-center justify-between gap-3">
              <p class="select-none text-sm text-muted">
                Période sélectionnée : {{ formatFullMonth(chartStartMonth) }} → {{ formatFullMonth(chartEndMonth) }}.
                Intervalle autorisé : {{ chartMinMonth ? formatFullMonth(chartMinMonth) : '—' }} à {{ chartMaxMonth ? formatFullMonth(chartMaxMonth) : '—' }}.
              </p>
              <p class="select-text text-lg font-semibold text-highlighted">
                {{ formatCurrencyMAD(monthlyConsumptionValueTotal) }}
              </p>
            </div>

            <div
              v-if="monthlyConsumptionData.length === 0"
              class="mt-4 flex h-72 flex-col items-center justify-center rounded-lg border border-dashed border-default text-center"
            >
              <UIcon name="i-lucide-chart-no-axes-column" class="size-7 text-muted" />
              <p class="mt-3 select-none text-sm font-medium text-highlighted">
                Aucune consommation valorisée disponible
              </p>
            </div>

            <VisXYContainer
              v-else
              :data="monthlyConsumptionData"
              :padding="{ top: 24, right: 12, bottom: 38, left: 70 }"
              :y-domain="[0, undefined]"
              class="mt-4 h-72"
              :width="monthlyChartWidth"
            >
              <VisLine :x="monthlyChartX" :y="monthlyChartY" color="var(--ui-primary)" :line-width="2.5" />
              <VisArea :x="monthlyChartX" :y="monthlyChartY" color="var(--ui-primary)" :opacity="0.12" />
              <VisAxis type="x" :x="monthlyChartX" :tick-format="monthlyChartTicks" />
              <VisAxis type="y" :y="monthlyChartY" :tick-format="formatCompactCurrency" />
              <VisCrosshair color="var(--ui-primary)" :template="monthlyChartTooltip" />
              <VisTooltip />
            </VisXYContainer>
          </section>

          <section class="grid gap-4 xl:grid-cols-2">
            <UCard>
              <template #header>
                <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h2 class="select-none text-base font-semibold text-highlighted">
                      Répartition des familles
                    </h2>
                    <p class="mt-1 select-none text-sm text-muted">
                      Répartition calculée sur toute la data.
                    </p>
                  </div>
                  <USelect
                    v-model="familyDistributionMetric"
                    :items="distributionOptions"
                    class="w-full select-none sm:w-64"
                  />
                </div>
              </template>
              <div class="grid gap-5 md:grid-cols-[13rem_minmax(0,1fr)] md:items-center">
                <div
                  class="mx-auto flex size-52 items-center justify-center rounded-full"
                  :style="{ background: pieBackground(familyPieSegments) }"
                >
                  <div class="flex size-28 items-center justify-center rounded-full bg-default text-center shadow-sm">
                    <span class="select-none text-xs font-semibold text-muted">Familles</span>
                  </div>
                </div>
                <div class="space-y-3">
                  <div
                    v-for="segment in familyPieSegments"
                    :key="segment.label"
                    class="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2 text-sm"
                  >
                    <span class="size-3 rounded-full" :style="{ backgroundColor: segment.color }" />
                    <span class="truncate select-text text-toned">{{ segment.label }}</span>
                    <span class="select-text font-semibold text-highlighted">{{ distributionMetricLabel(segment.value, familyDistributionMetric) }}</span>
                  </div>
                </div>
              </div>
            </UCard>

            <UCard>
              <template #header>
                <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h2 class="select-none text-base font-semibold text-highlighted">
                      Répartition des dépôts
                    </h2>
                    <p class="mt-1 select-none text-sm text-muted">
                      Répartition calculée sur toute la data.
                    </p>
                  </div>
                  <USelect
                    v-model="depotDistributionMetric"
                    :items="distributionOptions"
                    class="w-full select-none sm:w-64"
                  />
                </div>
              </template>
              <div class="grid gap-5 md:grid-cols-[13rem_minmax(0,1fr)] md:items-center">
                <div
                  class="mx-auto flex size-52 items-center justify-center rounded-full"
                  :style="{ background: pieBackground(depotPieSegments) }"
                >
                  <div class="flex size-28 items-center justify-center rounded-full bg-default text-center shadow-sm">
                    <span class="select-none text-xs font-semibold text-muted">Dépôts</span>
                  </div>
                </div>
                <div class="space-y-3">
                  <div
                    v-for="segment in depotPieSegments"
                    :key="segment.label"
                    class="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2 text-sm"
                  >
                    <span class="size-3 rounded-full" :style="{ backgroundColor: segment.color }" />
                    <span class="truncate select-text text-toned">{{ segment.label }}</span>
                    <span class="select-text font-semibold text-highlighted">{{ distributionMetricLabel(segment.value, depotDistributionMetric) }}</span>
                  </div>
                </div>
              </div>
            </UCard>
          </section>

          <section class="grid gap-4 xl:grid-cols-2">
            <UCard>
              <template #header>
                <div>
                  <h2 class="select-none text-base font-semibold text-highlighted">
                    Répartition des ruptures*
                  </h2>
                  <p class="mt-1 select-none text-sm text-muted">
                    Articles couverts évalués.
                  </p>
                </div>
              </template>
              <div v-if="shortageDistributionTotal === 0" class="flex h-56 items-center justify-center rounded-lg border border-dashed border-default text-center">
                <p class="select-none text-sm text-muted">Aucun risque de rupture calculable.</p>
              </div>
              <div v-else class="space-y-5">
                <div v-for="item in shortageDistribution" :key="item.label" class="space-y-2">
                  <div class="flex items-center justify-between gap-3 text-sm">
                    <span class="inline-flex select-none items-center gap-2 font-medium text-toned">
                      <span class="size-2.5 rounded-full" :class="item.dotClass" />
                      {{ item.label }}
                    </span>
                    <button
                      v-if="item.detailType"
                      type="button"
                      class="select-text"
                      :class="item.countClass"
                      @click="openDetail(item.detailType)"
                    >
                      {{ formatNumber(item.value) }}
                    </button>
                    <span v-else class="select-text font-semibold text-highlighted">
                      {{ formatNumber(item.value) }}
                    </span>
                  </div>
                  <div class="h-2 overflow-hidden rounded-full bg-elevated">
                    <div class="h-full rounded-full transition-all" :class="item.colorClass" :style="{ width: distributionWidth(item.value, shortageDistributionTotal) }" />
                  </div>
                </div>
              </div>
            </UCard>

            <UCard>
              <template #header>
                <div>
                  <h2 class="select-none text-base font-semibold text-highlighted">
                    Répartition des péremptions*
                  </h2>
                  <p class="mt-1 select-none text-sm text-muted">
                    Exposition estimée sur articles couverts.
                  </p>
                </div>
              </template>
              <div v-if="expiryDistributionTotal === 0" class="flex h-56 items-center justify-center rounded-lg border border-dashed border-default text-center">
                <p class="select-none text-sm text-muted">Aucun risque de péremption calculable.</p>
              </div>
              <div v-else class="space-y-5">
                <div v-for="item in expiryDistribution" :key="item.label" class="space-y-2">
                  <div class="flex items-center justify-between gap-3 text-sm">
                    <span class="inline-flex select-none items-center gap-2 font-medium text-toned">
                      <span class="size-2.5 rounded-full" :class="item.dotClass" />
                      {{ item.label }}
                    </span>
                    <button
                      v-if="item.detailType"
                      type="button"
                      class="select-text"
                      :class="item.countClass"
                      @click="openDetail(item.detailType)"
                    >
                      {{ formatNumber(item.value) }}
                    </button>
                    <span v-else class="select-text font-semibold text-highlighted">
                      {{ formatNumber(item.value) }}
                    </span>
                  </div>
                  <div class="h-2 overflow-hidden rounded-full bg-elevated">
                    <div class="h-full rounded-full transition-all" :class="item.colorClass" :style="{ width: distributionWidth(item.value, expiryDistributionTotal) }" />
                  </div>
                </div>
              </div>
            </UCard>
          </section>

          <section class="grid gap-4 xl:grid-cols-2">
            <UCard>
              <template #header>
                <div>
                  <h2 class="select-none text-base font-semibold text-highlighted">
                    Top valeur du stock
                  </h2>
                  <p class="mt-1 select-none text-sm text-muted">
                    Classement sur toute la data.
                  </p>
                </div>
              </template>
              <div class="overflow-hidden rounded-lg border border-default">
                <div class="overflow-x-auto">
                  <table class="min-w-full table-fixed border-separate border-spacing-0 text-sm">
                    <thead class="bg-elevated/40">
                      <tr class="text-left text-primary">
                        <th class="w-12 select-none border-b border-default px-3 py-3 font-semibold">#</th>
                        <th class="w-72 select-none border-b border-default px-3 py-3 font-semibold">Article</th>
                        <th class="w-32 select-none border-b border-default px-3 py-3 text-right font-semibold">Stock</th>
                        <th class="w-40 select-none border-b border-default px-3 py-3 text-right font-semibold">Valeur</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-if="topStockRows.length === 0">
                        <td colspan="4" class="select-none px-3 py-8 text-center text-muted">
                          Aucune valeur de stock disponible.
                        </td>
                      </tr>
                      <tr v-for="(item, index) in topStockRows" :key="item.article_id" class="hover:bg-elevated/30">
                        <td class="border-b border-default px-3 py-3 text-muted">{{ (topStockPage - 1) * TOP_PAGE_SIZE + index + 1 }}</td>
                        <td class="border-b border-default px-3 py-3">
                          <RouterLink :to="`/articles/${item.article_id}`" class="select-text font-medium text-highlighted hover:text-primary hover:underline">
                            {{ item.nomenclature }}
                          </RouterLink>
                        </td>
                        <td class="border-b border-default px-3 py-3 text-right text-toned">{{ formatQuantity(item.stock_quantity) }}</td>
                        <td class="border-b border-default px-3 py-3 text-right font-semibold text-highlighted">{{ formatCurrencyMAD(item.stock_value) }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
              <div v-if="topStockPageCount > 1" class="mt-3 flex select-none flex-wrap items-center justify-end gap-1">
                <UButton icon="i-lucide-chevrons-left" color="neutral" variant="ghost" size="xs" :disabled="topStockPage <= 1" @click="setTopStockPage(1)" />
                <UButton icon="i-lucide-chevron-left" color="neutral" variant="ghost" size="xs" :disabled="topStockPage <= 1" @click="setTopStockPage(topStockPage - 1)" />
                <template v-for="(page, index) in paginationItems(topStockPage, topStockPageCount)" :key="`${page}-${index}`">
                  <span v-if="page === 'ellipsis'" class="px-2 text-xs text-muted">…</span>
                  <UButton v-else :label="String(page)" color="neutral" :variant="page === topStockPage ? 'solid' : 'ghost'" size="xs" @click="setTopStockPage(page)" />
                </template>
                <UButton icon="i-lucide-chevron-right" color="neutral" variant="ghost" size="xs" :disabled="topStockPage >= topStockPageCount" @click="setTopStockPage(topStockPage + 1)" />
                <UButton icon="i-lucide-chevrons-right" color="neutral" variant="ghost" size="xs" :disabled="topStockPage >= topStockPageCount" @click="setTopStockPage(topStockPageCount)" />
              </div>
            </UCard>

            <UCard>
              <template #header>
                <div>
                  <h2 class="select-none text-base font-semibold text-highlighted">
                    Top valeur de consommation
                  </h2>
                  <p class="mt-1 select-none text-sm text-muted">
                    Classement sur toute la data, indépendant de la période de la courbe.
                  </p>
                </div>
              </template>
              <div class="overflow-hidden rounded-lg border border-default">
                <div class="overflow-x-auto">
                  <table class="min-w-full table-fixed border-separate border-spacing-0 text-sm">
                    <thead class="bg-elevated/40">
                      <tr class="text-left text-primary">
                        <th class="w-12 select-none border-b border-default px-3 py-3 font-semibold">#</th>
                        <th class="w-72 select-none border-b border-default px-3 py-3 font-semibold">Article</th>
                        <th class="w-36 select-none border-b border-default px-3 py-3 text-right font-semibold">Quantité</th>
                        <th class="w-44 select-none border-b border-default px-3 py-3 text-right font-semibold">Valeur</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-if="topConsumptionRows.length === 0">
                        <td colspan="4" class="select-none px-3 py-8 text-center text-muted">
                          Aucune valeur de consommation disponible.
                        </td>
                      </tr>
                      <tr v-for="(item, index) in topConsumptionRows" :key="item.article_id" class="hover:bg-elevated/30">
                        <td class="border-b border-default px-3 py-3 text-muted">{{ (topConsumptionPage - 1) * TOP_PAGE_SIZE + index + 1 }}</td>
                        <td class="border-b border-default px-3 py-3">
                          <RouterLink :to="`/articles/${item.article_id}`" class="select-text font-medium text-highlighted hover:text-primary hover:underline">
                            {{ item.nomenclature }}
                          </RouterLink>
                        </td>
                        <td class="border-b border-default px-3 py-3 text-right text-toned">{{ formatQuantity(item.consumption_quantity) }}</td>
                        <td class="border-b border-default px-3 py-3 text-right font-semibold text-highlighted">{{ formatCurrencyMAD(item.consumption_value) }}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
              <div v-if="topConsumptionPageCount > 1" class="mt-3 flex select-none flex-wrap items-center justify-end gap-1">
                <UButton icon="i-lucide-chevrons-left" color="neutral" variant="ghost" size="xs" :disabled="topConsumptionPage <= 1" @click="setTopConsumptionPage(1)" />
                <UButton icon="i-lucide-chevron-left" color="neutral" variant="ghost" size="xs" :disabled="topConsumptionPage <= 1" @click="setTopConsumptionPage(topConsumptionPage - 1)" />
                <template v-for="(page, index) in paginationItems(topConsumptionPage, topConsumptionPageCount)" :key="`${page}-${index}`">
                  <span v-if="page === 'ellipsis'" class="px-2 text-xs text-muted">…</span>
                  <UButton v-else :label="String(page)" color="neutral" :variant="page === topConsumptionPage ? 'solid' : 'ghost'" size="xs" @click="setTopConsumptionPage(page)" />
                </template>
                <UButton icon="i-lucide-chevron-right" color="neutral" variant="ghost" size="xs" :disabled="topConsumptionPage >= topConsumptionPageCount" @click="setTopConsumptionPage(topConsumptionPage + 1)" />
                <UButton icon="i-lucide-chevrons-right" color="neutral" variant="ghost" size="xs" :disabled="topConsumptionPage >= topConsumptionPageCount" @click="setTopConsumptionPage(topConsumptionPageCount)" />
              </div>
            </UCard>
          </section>
        </template>
      </div>

      <UModal
        v-model:open="detailModalOpen"
        :title="selectedDetailTitle"
        :ui="{ content: 'w-[95vw] max-w-6xl' }"
      >
        <template #body>
          <div class="max-h-[80vh] space-y-4 overflow-auto">
            <div class="flex flex-wrap items-center justify-between gap-3">
              <p class="select-none text-sm text-muted">
                {{ formatNumber(detailRows.length) }} ligne(s)
              </p>
              <UButton
                label="Actualiser"
                icon="i-lucide-refresh-cw"
                color="neutral"
                variant="ghost"
                size="sm"
                :loading="isDetailLoading"
                @click="openDetail(detailType)"
              />
            </div>

            <UAlert
              v-if="detailErrorMessage"
              color="error"
              variant="subtle"
              icon="i-lucide-circle-alert"
              title="Détails indisponibles"
              :description="detailErrorMessage"
            />

            <div v-if="isDetailLoading" class="space-y-3">
              <USkeleton v-for="index in 6" :key="index" class="h-12 rounded-lg" />
            </div>

            <div
              v-else-if="detailRows.length === 0"
              class="flex min-h-48 flex-col items-center justify-center rounded-lg border border-dashed border-default text-center"
            >
              <UIcon name="i-lucide-list-x" class="size-7 text-muted" />
              <p class="mt-3 select-none text-sm font-medium text-highlighted">
                Aucun détail disponible.
              </p>
            </div>

            <div v-else class="overflow-hidden rounded-lg border border-default">
              <div class="overflow-x-auto">
                <table class="min-w-[72rem] table-fixed border-separate border-spacing-0 text-sm">
                  <thead class="sticky top-0 z-10 bg-default">
                    <tr class="text-left text-primary">
                      <th class="w-72 select-none border-b border-default px-3 py-3 font-semibold">Nomenclature</th>
                      <th class="w-72 select-none border-b border-default px-3 py-3 font-semibold">Article commercial</th>
                      <th class="w-24 select-none border-b border-default px-3 py-3 font-semibold">Famille</th>
                      <th class="w-32 select-none border-b border-default px-3 py-3 font-semibold">Dépôt</th>
                      <th class="w-28 select-none border-b border-default px-3 py-3 text-right font-semibold">Stock</th>
                      <th class="w-32 select-none border-b border-default px-3 py-3 text-right font-semibold">Prévision</th>
                      <th class="w-32 select-none border-b border-default px-3 py-3 text-right font-semibold">Manque</th>
                      <th class="w-36 select-none border-b border-default px-3 py-3 font-semibold">Péremption</th>
                      <th class="w-36 select-none border-b border-default px-3 py-3 font-semibold">Statut</th>
                      <th class="w-40 select-none border-b border-default px-3 py-3 text-right font-semibold">Valeur exposée</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="(row, index) in paginatedDetailRows"
                      :key="detailRowKey(row, index)"
                      class="hover:bg-elevated/30"
                    >
                      <td class="border-b border-default px-3 py-3">
                        <RouterLink
                          v-if="row.article_id"
                          :to="`/articles/${row.article_id}`"
                          class="select-text font-medium text-highlighted hover:text-primary hover:underline"
                        >
                          {{ row.nomenclature }}
                        </RouterLink>
                        <span v-else class="select-text text-toned">{{ row.nomenclature }}</span>
                      </td>
                      <td class="border-b border-default px-3 py-3 select-text text-toned">
                        {{ row.commercial_article || '—' }}
                      </td>
                      <td class="border-b border-default px-3 py-3 select-text text-toned">
                        {{ row.famille_code ?? '—' }}
                      </td>
                      <td class="border-b border-default px-3 py-3 select-text text-toned">
                        {{ row.depot || '—' }}
                      </td>
                      <td class="border-b border-default px-3 py-3 text-right text-toned">
                        {{ formatQuantity(row.stock_quantity) }}
                      </td>
                      <td class="border-b border-default px-3 py-3 text-right text-toned">
                        {{ formatQuantity(row.prevision_qte) }}
                      </td>
                      <td class="border-b border-default px-3 py-3 text-right font-semibold text-highlighted">
                        {{ formatQuantity(row.manque_qte) }}
                      </td>
                      <td class="border-b border-default px-3 py-3 text-toned">
                        {{ formatDate(row.expiry_date) }}
                      </td>
                      <td class="border-b border-default px-3 py-3">
                        <span class="rounded-full border px-2 py-0.5 text-xs font-semibold" :class="riskBadgeClass(row.level || row.category)">
                          {{ riskLevelLabel(row.level || row.category) }}
                        </span>
                      </td>
                      <td class="border-b border-default px-3 py-3 text-right font-semibold text-highlighted">
                        {{ formatCurrencyMAD(row.estimated_value_exposed) }}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <div
              v-if="!isDetailLoading && detailRowsPageCount > 1"
              class="flex select-none flex-wrap items-center justify-end gap-1"
            >
              <UButton icon="i-lucide-chevrons-left" color="neutral" variant="ghost" size="xs" :disabled="detailPage <= 1" @click="setDetailPage(1)" />
              <UButton icon="i-lucide-chevron-left" color="neutral" variant="ghost" size="xs" :disabled="detailPage <= 1" @click="setDetailPage(detailPage - 1)" />
              <template v-for="(page, index) in paginationItems(detailPage, detailRowsPageCount)" :key="`${page}-${index}`">
                <span v-if="page === 'ellipsis'" class="px-2 text-xs text-muted">…</span>
                <UButton v-else :label="String(page)" color="neutral" :variant="page === detailPage ? 'solid' : 'ghost'" size="xs" @click="setDetailPage(page)" />
              </template>
              <UButton icon="i-lucide-chevron-right" color="neutral" variant="ghost" size="xs" :disabled="detailPage >= detailRowsPageCount" @click="setDetailPage(detailPage + 1)" />
              <UButton icon="i-lucide-chevrons-right" color="neutral" variant="ghost" size="xs" :disabled="detailPage >= detailRowsPageCount" @click="setDetailPage(detailRowsPageCount)" />
            </div>
          </div>
        </template>
      </UModal>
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

.coverage-action {
  animation: coverage-pulse 2.4s ease-in-out infinite;
}

@keyframes coverage-pulse {
  0%,
  100% {
    box-shadow: 0 0 0 0 color-mix(in srgb, var(--ui-primary) 26%, transparent);
  }

  50% {
    box-shadow: 0 0 0 8px color-mix(in srgb, var(--ui-primary) 0%, transparent);
  }
}

@media (prefers-reduced-motion: reduce) {
  .coverage-action {
    animation: none;
  }
}
</style>

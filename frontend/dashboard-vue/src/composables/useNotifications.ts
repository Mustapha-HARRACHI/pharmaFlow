import { computed, ref } from 'vue'
import { createSharedComposable } from '@vueuse/core'

import { getDashboardOverview } from '../services/dashboardApi'
import { useNotificationSettings } from './useNotificationSettings'
import type {
  DashboardOverviewResponse,
  NotificationFilter,
  NotificationItem
} from '../types'

const MAX_SHORTAGE_NOTIFICATIONS = 5
const MAX_EXPIRY_NOTIFICATIONS = 5
export const NOTIFICATION_READ_IDS_STORAGE_KEY
  = 'pharmaflow:notifications:read-ids:v1'

function loadReadIds(): string[] {
  if (typeof window === 'undefined') return []

  try {
    const storedValue = window.localStorage.getItem(
      NOTIFICATION_READ_IDS_STORAGE_KEY
    )
    if (!storedValue) return []

    const parsedValue: unknown = JSON.parse(storedValue)
    if (!Array.isArray(parsedValue)) return []

    return [...new Set(
      parsedValue.filter(
        (value): value is string => typeof value === 'string' && value.length > 0
      )
    )]
  } catch {
    return []
  }
}

function storeReadIds(ids: string[]): void {
  if (typeof window === 'undefined') return

  try {
    window.localStorage.setItem(
      NOTIFICATION_READ_IDS_STORAGE_KEY,
      JSON.stringify(ids)
    )
  } catch {
    // Keep the in-memory state when storage is unavailable.
  }
}

function numericValue(
  value: number | string | null | undefined
): number | null {
  if (value == null || value === '') return null
  const normalized = typeof value === 'string'
    ? value.replace(',', '.')
    : value
  const parsed = Number(normalized)
  return Number.isFinite(parsed) ? parsed : null
}

function formatQuantity(
  value: number | string | null | undefined
): string {
  const parsed = numericValue(value)
  if (parsed == null) return '—'
  return Math.max(0, Math.round(parsed)).toLocaleString('fr-FR')
}

function formatPercent(
  value: number | string | null | undefined
): string {
  const parsed = numericValue(value)
  if (parsed == null) return '—'
  return Math.max(0, Math.round(parsed)).toLocaleString('fr-FR')
}

function notificationDate(overview: DashboardOverviewResponse): string {
  return overview.generated_at
}

function referenceKey(overview: DashboardOverviewResponse): string {
  return overview.reference_date ?? 'sans-reference'
}

function isMissingDataNotification(notification: NotificationItem): boolean {
  if (notification.type === 'data') return true
  if (notification.id.includes(':missing')) return true
  if (notification.id.includes(':no-history')) return true
  if (notification.id.includes(':insufficient')) return true

  return Object.keys(notification.metadata ?? {}).some(key =>
    key.startsWith('missing_') || key.includes('no_history')
  )
}

export function deriveNotifications(
  overview: DashboardOverviewResponse
): NotificationItem[] {
  const items: NotificationItem[] = []
  const createdAt = notificationDate(overview)
  const reference = referenceKey(overview)

  for (
    const shortage
    of overview.priority_items.shortage.slice(0, MAX_SHORTAGE_NOTIFICATIONS)
  ) {
    const highRisk = shortage.shortage_level === 'high'
    items.push({
      id: `shortage:${shortage.article_id}:${reference}`,
      type: 'shortage',
      severity: highRisk ? 'critical' : 'warning',
      title: highRisk
        ? 'Risque de rupture élevé'
        : 'Risque de rupture',
      message: `${shortage.nomenclature} — manque estimé : ${formatQuantity(shortage.manque_qte)} unités`,
      created_at: createdAt,
      read: false,
      article_id: shortage.article_id,
      action_label: 'Voir l’article',
      action_to: `/articles/${shortage.article_id}`,
      metadata: {
        shortage_level: shortage.shortage_level,
        manque_qte: shortage.manque_qte,
        reference_date: overview.reference_date
      }
    })
  }

  for (
    const expiry
    of overview.priority_items.expiry.slice(0, MAX_EXPIRY_NOTIFICATIONS)
  ) {
    const percent = numericValue(expiry.expiry_percent)
    const highRisk = percent != null && percent > 70
    const commercialKey = encodeURIComponent(expiry.commercial_article)
    const lotKey = encodeURIComponent(expiry.lot ?? 'sans-lot')
    items.push({
      id: `expiry:${expiry.article_id}:${commercialKey}:${lotKey}:${reference}`,
      type: 'expiry',
      severity: highRisk ? 'critical' : 'warning',
      title: highRisk
        ? 'Risque de péremption élevé'
        : 'Risque de péremption',
      message: `${expiry.nomenclature} — ${formatPercent(expiry.expiry_percent)}% du stock risque de périmer`,
      created_at: createdAt,
      read: false,
      article_id: expiry.article_id,
      action_label: 'Voir l’article',
      action_to: `/articles/${expiry.article_id}`,
      metadata: {
        commercial_article: expiry.commercial_article,
        expiry_percent: expiry.expiry_percent,
        expiry_date: expiry.expiry_date,
        reference_date: overview.reference_date
      }
    })
  }

  const missingForecasts = Math.max(
    0,
    overview.forecasting.forecastable_articles
      - overview.forecasting.cached_articles
  )
  if (missingForecasts > 0) {
    items.push({
      id: `forecast:missing:${reference}`,
      type: 'forecast',
      severity: 'warning',
      title: 'Prévisions manquantes',
      message: `${formatQuantity(missingForecasts)} articles forecastables n'ont pas encore de prévision en cache.`,
      created_at: createdAt,
      read: false,
      action_label: 'Voir le dashboard',
      action_to: '/',
      metadata: {
        missing_forecasts: missingForecasts,
        reference_date: overview.reference_date
      }
    })
  } else if (overview.forecasting.insufficient_history_articles > 0) {
    const count = overview.forecasting.insufficient_history_articles
    items.push({
      id: `forecast:insufficient:${reference}`,
      type: 'forecast',
      severity: 'info',
      title: 'Historique insuffisant',
      message: `${formatQuantity(count)} articles n'ont pas assez d'historique pour une prévision fiable.`,
      created_at: createdAt,
      read: false,
      metadata: {
        insufficient_history_articles: count,
        reference_date: overview.reference_date
      }
    })
  } else if (overview.forecasting.no_history_articles > 0) {
    const count = overview.forecasting.no_history_articles
    items.push({
      id: `forecast:no-history:${reference}`,
      type: 'forecast',
      severity: 'info',
      title: 'Articles sans historique',
      message: `${formatQuantity(count)} articles famille 900 n'ont aucun historique de consommation.`,
      created_at: createdAt,
      read: false,
      metadata: {
        no_history_articles: count,
        reference_date: overview.reference_date
      }
    })
  }

  if (overview.expiry_horizons.missing_expiry > 0) {
    const count = overview.expiry_horizons.missing_expiry
    items.push({
      id: `data:missing-expiry:${reference}`,
      type: 'data',
      severity: 'info',
      title: 'Dates de péremption manquantes',
      message: `${formatQuantity(count)} lignes commerciales n'ont pas de date de péremption.`,
      created_at: createdAt,
      read: false,
      metadata: {
        missing_expiry: count,
        reference_date: overview.reference_date
      }
    })
  }

  if (overview.inventory.unlinked_commercial_lines > 0) {
    const count = overview.inventory.unlinked_commercial_lines
    items.push({
      id: `data:unlinked-commercials:${reference}`,
      type: 'data',
      severity: 'info',
      title: 'Articles commerciaux non rattachés',
      message: `${formatQuantity(count)} lignes commerciales ne sont pas rattachées à un article logique.`,
      created_at: createdAt,
      read: false,
      action_label: 'Voir les articles',
      action_to: '/articles',
      metadata: {
        unlinked_commercial_lines: count,
        reference_date: overview.reference_date
      }
    })
  }

  const imminentExpiryCount = Math.max(
    0,
    overview.expiry_horizons.expired_or_due
      + overview.expiry_horizons.less_30_days
  )
  if (imminentExpiryCount > 0) {
    items.push({
      id: `expiry:soon:${reference}`,
      type: 'expiry',
      severity: 'warning',
      title: 'Péremptions proches',
      message: `${formatQuantity(imminentExpiryCount)} lignes commerciales sont expirées ou arrivent à échéance sous 30 jours.`,
      created_at: createdAt,
      read: false,
      action_label: 'Voir les risques',
      action_to: '/alerts',
      metadata: {
        expired_or_due: overview.expiry_horizons.expired_or_due,
        less_30_days: overview.expiry_horizons.less_30_days,
        reference_date: overview.reference_date
      }
    })
  }

  if (overview.status.risk_coverage === 'partial') {
    items.push({
      id: `system:risk-coverage:${reference}`,
      type: 'system',
      severity: 'warning',
      title: 'Couverture de risque partielle',
      message: 'Certains articles ne disposent pas encore de prévisions en cache.',
      created_at: createdAt,
      read: false,
      action_label: 'Voir le dashboard',
      action_to: '/',
      metadata: {
        risk_coverage: overview.status.risk_coverage,
        reference_date: overview.reference_date
      }
    })
  }

  if (items.length === 0) {
    items.push({
      id: `system:no-priority-alert:${reference}`,
      type: 'system',
      severity: 'success',
      title: 'Aucune alerte prioritaire',
      message: 'Aucun risque prioritaire n’a été détecté avec les données disponibles.',
      created_at: createdAt,
      read: false,
      metadata: {
        reference_date: overview.reference_date
      }
    })
  }

  return items
}

const _useNotifications = () => {
  const notifications = ref<NotificationItem[]>([])
  const readIds = ref<string[]>(loadReadIds())
  const activeFilter = ref<NotificationFilter>('all')
  const isLoading = ref(false)
  const error = ref('')
  const lastUpdated = ref<string | null>(null)
  const { settings } = useNotificationSettings()
  let hasLoaded = false
  let pendingRequest: Promise<void> | null = null

  const visibleNotifications = computed(() => {
    const filtered = notifications.value.filter((notification) => {
      if (!settings.value.shortageEnabled && notification.type === 'shortage') {
        return false
      }
      if (!settings.value.expiryEnabled && notification.type === 'expiry') {
        return false
      }
      if (!settings.value.forecastEnabled && notification.type === 'forecast') {
        return false
      }
      if (!settings.value.dataQualityEnabled && notification.type === 'data') {
        return false
      }
      if (!settings.value.systemEnabled && notification.type === 'system') {
        return false
      }
      if (
        settings.value.showCriticalOnly
        && notification.severity !== 'critical'
      ) {
        return false
      }
      if (
        !settings.value.showMissingDataAlerts
        && isMissingDataNotification(notification)
      ) {
        return false
      }

      return true
    })

    return filtered.slice(0, settings.value.maxVisibleNotifications)
  })

  const unreadCount = computed(
    () => visibleNotifications.value.filter(notification => !notification.read).length
  )
  const filteredNotifications = computed(() => {
    if (activeFilter.value === 'all') return visibleNotifications.value
    if (activeFilter.value === 'critical') {
      return visibleNotifications.value.filter(
        notification => notification.severity === 'critical'
      )
    }
    return visibleNotifications.value.filter(
      notification => notification.type === activeFilter.value
    )
  })
  const filterCounts = computed<Record<NotificationFilter, number>>(() => ({
    all: visibleNotifications.value.length,
    critical: visibleNotifications.value.filter(
      notification => notification.severity === 'critical'
    ).length,
    shortage: visibleNotifications.value.filter(
      notification => notification.type === 'shortage'
    ).length,
    expiry: visibleNotifications.value.filter(
      notification => notification.type === 'expiry'
    ).length,
    forecast: visibleNotifications.value.filter(
      notification => notification.type === 'forecast'
    ).length
  }))

  function syncNotificationReadState(): void {
    const readIdSet = new Set(readIds.value)
    notifications.value = notifications.value.map(notification => ({
      ...notification,
      read: readIdSet.has(notification.id)
    }))
  }

  function updateReadIds(nextIds: Iterable<string>): void {
    readIds.value = [...new Set(nextIds)]
    storeReadIds(readIds.value)
    syncNotificationReadState()
  }

  function markAsRead(id: string): void {
    if (readIds.value.includes(id)) return
    updateReadIds([...readIds.value, id])
  }

  function markAsUnread(id: string): void {
    if (!readIds.value.includes(id)) return
    updateReadIds(readIds.value.filter(readId => readId !== id))
  }

  function markAllAsRead(): void {
    updateReadIds([
      ...readIds.value,
      ...visibleNotifications.value.map(notification => notification.id)
    ])
  }

  function setActiveFilter(filter: NotificationFilter): void {
    activeFilter.value = filter
  }

  async function refreshNotifications(): Promise<void> {
    if (pendingRequest) return pendingRequest

    pendingRequest = (async () => {
      isLoading.value = true
      error.value = ''

      try {
        const overview = await getDashboardOverview()
        notifications.value = deriveNotifications(overview)
        syncNotificationReadState()
        lastUpdated.value = overview.generated_at
        hasLoaded = true
      } catch {
        error.value = 'Impossible de charger les notifications.'
      } finally {
        isLoading.value = false
        pendingRequest = null
      }
    })()

    return pendingRequest
  }

  function ensureNotifications(): Promise<void> {
    if (hasLoaded) return Promise.resolve()
    return refreshNotifications()
  }

  return {
    notifications: visibleNotifications,
    filteredNotifications,
    filterCounts,
    activeFilter,
    setActiveFilter,
    readIds,
    unreadCount,
    markAsRead,
    markAsUnread,
    markAllAsRead,
    isLoading,
    error,
    refreshNotifications,
    ensureNotifications,
    lastUpdated
  }
}

export const useNotifications = createSharedComposable(_useNotifications)

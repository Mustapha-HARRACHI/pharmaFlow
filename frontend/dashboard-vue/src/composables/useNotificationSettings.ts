import { computed, ref } from 'vue'
import { createSharedComposable } from '@vueuse/core'

export const NOTIFICATION_SETTINGS_STORAGE_KEY
  = 'pharmaflow:notification-settings:v1'

export interface NotificationSettings {
  shortageEnabled: boolean
  expiryEnabled: boolean
  forecastEnabled: boolean
  dataQualityEnabled: boolean
  systemEnabled: boolean
  showCriticalOnly: boolean
  showMissingDataAlerts: boolean
  maxVisibleNotifications: number
}

export const DEFAULT_NOTIFICATION_SETTINGS: NotificationSettings = {
  shortageEnabled: true,
  expiryEnabled: true,
  forecastEnabled: true,
  dataQualityEnabled: true,
  systemEnabled: true,
  showCriticalOnly: false,
  showMissingDataAlerts: true,
  maxVisibleNotifications: 15
}

const MIN_VISIBLE_NOTIFICATIONS = 5
const MAX_VISIBLE_NOTIFICATIONS = 50

function sanitizeMaxVisibleNotifications(value: unknown): number {
  const parsed = Number(value)
  if (!Number.isFinite(parsed)) {
    return DEFAULT_NOTIFICATION_SETTINGS.maxVisibleNotifications
  }

  return Math.min(
    MAX_VISIBLE_NOTIFICATIONS,
    Math.max(MIN_VISIBLE_NOTIFICATIONS, Math.round(parsed))
  )
}

function sanitizeSettings(value: unknown): NotificationSettings {
  if (!value || typeof value !== 'object') {
    return { ...DEFAULT_NOTIFICATION_SETTINGS }
  }

  const candidate = value as Partial<NotificationSettings>

  return {
    shortageEnabled: typeof candidate.shortageEnabled === 'boolean'
      ? candidate.shortageEnabled
      : DEFAULT_NOTIFICATION_SETTINGS.shortageEnabled,
    expiryEnabled: typeof candidate.expiryEnabled === 'boolean'
      ? candidate.expiryEnabled
      : DEFAULT_NOTIFICATION_SETTINGS.expiryEnabled,
    forecastEnabled: typeof candidate.forecastEnabled === 'boolean'
      ? candidate.forecastEnabled
      : DEFAULT_NOTIFICATION_SETTINGS.forecastEnabled,
    dataQualityEnabled: typeof candidate.dataQualityEnabled === 'boolean'
      ? candidate.dataQualityEnabled
      : DEFAULT_NOTIFICATION_SETTINGS.dataQualityEnabled,
    systemEnabled: typeof candidate.systemEnabled === 'boolean'
      ? candidate.systemEnabled
      : DEFAULT_NOTIFICATION_SETTINGS.systemEnabled,
    showCriticalOnly: typeof candidate.showCriticalOnly === 'boolean'
      ? candidate.showCriticalOnly
      : DEFAULT_NOTIFICATION_SETTINGS.showCriticalOnly,
    showMissingDataAlerts: typeof candidate.showMissingDataAlerts === 'boolean'
      ? candidate.showMissingDataAlerts
      : DEFAULT_NOTIFICATION_SETTINGS.showMissingDataAlerts,
    maxVisibleNotifications: sanitizeMaxVisibleNotifications(
      candidate.maxVisibleNotifications
    )
  }
}

function loadSettings(): NotificationSettings {
  if (typeof window === 'undefined') {
    return { ...DEFAULT_NOTIFICATION_SETTINGS }
  }

  try {
    const storedValue = window.localStorage.getItem(
      NOTIFICATION_SETTINGS_STORAGE_KEY
    )
    if (!storedValue) return { ...DEFAULT_NOTIFICATION_SETTINGS }

    return sanitizeSettings(JSON.parse(storedValue))
  } catch {
    return { ...DEFAULT_NOTIFICATION_SETTINGS }
  }
}

function storeSettings(settings: NotificationSettings): void {
  if (typeof window === 'undefined') return

  try {
    window.localStorage.setItem(
      NOTIFICATION_SETTINGS_STORAGE_KEY,
      JSON.stringify(settings)
    )
  } catch {
    // Preferences remain available in memory when localStorage is unavailable.
  }
}

const _useNotificationSettings = () => {
  const settings = ref<NotificationSettings>(loadSettings())

  function replaceSettings(nextSettings: NotificationSettings): void {
    settings.value = sanitizeSettings(nextSettings)
    storeSettings(settings.value)
  }

  function updatePreference<K extends keyof NotificationSettings>(
    key: K,
    value: NotificationSettings[K]
  ): void {
    replaceSettings({
      ...settings.value,
      [key]: value
    })
  }

  function resetToDefaults(): void {
    replaceSettings({ ...DEFAULT_NOTIFICATION_SETTINGS })
  }

  return {
    settings: computed(() => settings.value),
    updatePreference,
    resetToDefaults
  }
}

export const useNotificationSettings = createSharedComposable(
  _useNotificationSettings
)

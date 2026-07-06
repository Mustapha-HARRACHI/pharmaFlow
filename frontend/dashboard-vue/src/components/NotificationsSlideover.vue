<script setup lang="ts">
import { computed, onMounted } from 'vue'

import { useDashboard } from '../composables/useDashboard'
import { useNotifications } from '../composables/useNotifications'
import type {
  NotificationFilter,
  NotificationSeverity
} from '../types'

const { isNotificationsSlideoverOpen } = useDashboard()
const {
  notifications,
  filteredNotifications,
  filterCounts,
  activeFilter,
  setActiveFilter,
  unreadCount,
  markAsRead,
  markAllAsRead,
  isLoading,
  error,
  refreshNotifications,
  ensureNotifications,
  lastUpdated
} = useNotifications()

const initialLoading = computed(
  () => isLoading.value && notifications.value.length === 0
)

const severityIcons: Record<NotificationSeverity, string> = {
  critical: 'i-lucide-circle-alert',
  warning: 'i-lucide-triangle-alert',
  info: 'i-lucide-info',
  success: 'i-lucide-circle-check'
}

const severityClasses: Record<NotificationSeverity, string> = {
  critical: 'border-red-200 bg-red-50/70 text-red-700 dark:border-red-900/60 dark:bg-red-950/20 dark:text-red-300',
  warning: 'border-amber-200 bg-amber-50/70 text-amber-700 dark:border-amber-900/60 dark:bg-amber-950/20 dark:text-amber-300',
  info: 'border-cyan-200 bg-cyan-50/70 text-cyan-700 dark:border-cyan-900/60 dark:bg-cyan-950/20 dark:text-cyan-300',
  success: 'border-emerald-200 bg-emerald-50/70 text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/20 dark:text-emerald-300'
}

const filters: Array<{
  label: string
  value: NotificationFilter
}> = [
  { label: 'Toutes', value: 'all' },
  { label: 'Critiques', value: 'critical' },
  { label: 'Risques & Alertes', value: 'shortage' },
  { label: 'Péremptions', value: 'expiry' },
  { label: 'Prévisions', value: 'forecast' }
]

const unreadLabel = computed(() => {
  if (unreadCount.value === 0) return 'Tout est lu'
  return `${unreadCount.value} ${unreadCount.value === 1 ? 'non lue' : 'non lues'}`
})

function formatRelativeDate(dateValue: string): string {
  const date = new Date(dateValue)

  if (Number.isNaN(date.getTime())) {
    return '—'
  }

  const formatter = new Intl.RelativeTimeFormat('fr', {
    numeric: 'auto'
  })

  const diffInMs = date.getTime() - Date.now()

  const units: Array<[Intl.RelativeTimeFormatUnit, number]> = [
    ['year', 1000 * 60 * 60 * 24 * 365],
    ['month', 1000 * 60 * 60 * 24 * 30],
    ['week', 1000 * 60 * 60 * 24 * 7],
    ['day', 1000 * 60 * 60 * 24],
    ['hour', 1000 * 60 * 60],
    ['minute', 1000 * 60],
    ['second', 1000]
  ]

  for (const [unit, value] of units) {
    if (Math.abs(diffInMs) >= value || unit === 'second') {
      return formatter.format(Math.round(diffInMs / value), unit)
    }
  }

  return ''
}

onMounted(() => {
  void ensureNotifications()
})
</script>

<template>
  <USlideover
    v-model:open="isNotificationsSlideoverOpen"
    title="Notifications"
    :ui="{ body: 'p-4 sm:p-5' }"
  >
    <template #title>
      <div class="flex items-center gap-2">
        <span>Notifications</span>
        <UBadge
          v-if="!initialLoading"
          :color="unreadCount > 0 ? 'error' : 'neutral'"
          variant="subtle"
          size="sm"
          class="whitespace-nowrap"
        >
          {{ unreadLabel }}
        </UBadge>
      </div>
    </template>

    <template #actions>
      <UTooltip text="Actualiser les notifications">
        <UButton
          icon="i-lucide-refresh-cw"
          color="neutral"
          variant="ghost"
          size="sm"
          square
          aria-label="Actualiser les notifications"
          :loading="isLoading"
          @click="refreshNotifications"
        />
      </UTooltip>
      <UButton
        v-if="unreadCount > 0"
        icon="i-lucide-check-check"
        color="neutral"
        variant="soft"
        size="xs"
        aria-label="Tout marquer comme lu"
        @click="markAllAsRead"
      >
        <span class="hidden sm:inline">Tout marquer comme lu</span>
      </UButton>
    </template>

    <template #body>
      <div v-if="initialLoading" class="space-y-3" role="status" aria-live="polite">
        <div v-for="index in 5" :key="index" class="flex gap-3 rounded-xl border border-default p-4">
          <USkeleton class="size-10 shrink-0 rounded-lg" />
          <div class="flex-1 space-y-2">
            <USkeleton class="h-4 w-2/3" />
            <USkeleton class="h-3 w-full" />
            <USkeleton class="h-3 w-1/3" />
          </div>
        </div>
      </div>

      <div
        v-else-if="error && notifications.length === 0"
        class="flex min-h-64 flex-col items-center justify-center text-center"
      >
        <div class="flex size-12 items-center justify-center rounded-xl bg-red-50 text-red-600 ring-1 ring-red-200 dark:bg-red-950/30 dark:text-red-300 dark:ring-red-900">
          <UIcon name="i-lucide-circle-alert" class="size-6" />
        </div>
        <p class="mt-4 text-sm font-semibold text-highlighted">
          Impossible de charger les notifications.
        </p>
        <p class="mt-1 max-w-xs text-xs leading-5 text-muted">
          Vérifiez la disponibilité du backend puis réessayez.
        </p>
        <UButton
          label="Réessayer"
          icon="i-lucide-refresh-cw"
          color="error"
          variant="soft"
          class="mt-4"
          :loading="isLoading"
          @click="refreshNotifications"
        />
      </div>

      <div
        v-else-if="notifications.length === 0"
        class="flex min-h-64 flex-col items-center justify-center text-center"
      >
        <div class="flex size-12 items-center justify-center rounded-xl bg-elevated text-muted ring-1 ring-default">
          <UIcon name="i-lucide-bell-off" class="size-6" />
        </div>
        <p class="mt-4 text-sm font-semibold text-highlighted">
          Aucune notification pour le moment.
        </p>
      </div>

      <div v-else class="space-y-3">
        <UAlert
          v-if="error"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          title="Actualisation impossible"
          description="Les dernières notifications disponibles restent affichées."
        >
          <template #actions>
            <UButton
              label="Réessayer"
              color="error"
              variant="soft"
              size="xs"
              :loading="isLoading"
              @click="refreshNotifications"
            />
          </template>
        </UAlert>

        <p v-if="lastUpdated" class="px-1 text-xs text-muted">
          Mis à jour {{ formatRelativeDate(lastUpdated) }}
        </p>

        <div class="-mx-1 px-1">
          <div class="flex flex-wrap gap-1 rounded-lg bg-elevated/60 p-1">
            <UButton
              v-for="filter in filters"
              :key="filter.value"
              color="neutral"
              :variant="activeFilter === filter.value ? 'solid' : 'ghost'"
              size="xs"
              @click="setActiveFilter(filter.value)"
            >
              <span>{{ filter.label }}</span>
              <UBadge
                color="neutral"
                variant="subtle"
                size="sm"
              >
                {{ filterCounts[filter.value] }}
              </UBadge>
            </UButton>
          </div>
        </div>

        <div
          v-if="filteredNotifications.length === 0"
          class="flex min-h-48 flex-col items-center justify-center rounded-xl border border-dashed border-default text-center"
        >
          <UIcon name="i-lucide-list-filter" class="size-6 text-muted" />
          <p class="mt-3 text-sm font-medium text-highlighted">
            Aucune notification dans ce filtre.
          </p>
        </div>

        <article
          v-for="notification in filteredNotifications"
          :key="notification.id"
          class="relative cursor-pointer rounded-xl border p-4 transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
          :class="notification.read
            ? 'border-default bg-elevated/20 text-muted'
            : severityClasses[notification.severity]"
          tabindex="0"
          role="button"
          @click="markAsRead(notification.id)"
          @keydown.enter="markAsRead(notification.id)"
          @keydown.space.prevent="markAsRead(notification.id)"
        >
          <span
            v-if="!notification.read"
            class="absolute right-3 top-3 size-2 rounded-full bg-current"
            aria-label="Non lue"
          />

          <div class="flex items-start gap-3 pr-3">
            <div class="flex size-10 shrink-0 items-center justify-center rounded-lg bg-white/65 ring-1 ring-current/15 dark:bg-black/10">
              <UIcon
                :name="severityIcons[notification.severity]"
                class="size-5"
              />
            </div>

            <div class="min-w-0 flex-1">
              <div class="flex flex-col gap-1 pr-2 sm:flex-row sm:items-start sm:justify-between">
                <h3
                  class="text-sm"
                  :class="notification.read
                    ? 'font-medium text-toned'
                    : 'font-semibold text-highlighted'"
                >
                  {{ notification.title }}
                </h3>
                <time
                  :datetime="notification.created_at"
                  class="shrink-0 text-xs opacity-70"
                >
                  {{ formatRelativeDate(notification.created_at) }}
                </time>
              </div>

              <p class="mt-1 text-sm leading-5 text-toned">
                {{ notification.message }}
              </p>

              <RouterLink
                v-if="notification.action_to && notification.action_label"
                :to="notification.action_to"
                class="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-current hover:underline"
                @click.stop="markAsRead(notification.id)"
              >
                {{ notification.action_label }}
                <UIcon name="i-lucide-arrow-right" class="size-3.5" />
              </RouterLink>
            </div>
          </div>
        </article>
      </div>
    </template>
  </USlideover>
</template>

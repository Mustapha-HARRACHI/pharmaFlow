<script setup lang="ts">
import { computed } from 'vue'
import { useFetch } from '@vueuse/core'
import { useDashboard } from '../composables/useDashboard'
import type { Notification } from '../types'

const { isNotificationsSlideoverOpen } = useDashboard()

const { data: notifications } = useFetch(
  'https://dashboard-template.nuxt.dev/api/notifications',
  { initialData: [] }
).json<Notification[]>()

const safeNotifications = computed(() => notifications.value ?? [])

function formatRelativeDate(dateValue: string): string {
  const date = new Date(dateValue)

  if (Number.isNaN(date.getTime())) {
    return ''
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
</script>

<template>
  <USlideover
    v-model:open="isNotificationsSlideoverOpen"
    title="Notifications"
  >
    <template #body>
      <div
        v-if="!safeNotifications.length"
        class="text-sm text-muted px-3 py-2"
      >
        Aucune notification pour le moment.
      </div>

      <div
        v-for="notification in safeNotifications"
        v-else
        :key="notification.id"
        class="px-3 py-2.5 rounded-md hover:bg-elevated/50 flex items-center gap-3 relative -mx-3 first:-mt-3 last:-mb-3"
      >
        <UChip
          color="error"
          :show="!!notification.unread"
          inset
        >
          <UAvatar
            v-bind="notification.sender.avatar"
            :alt="notification.sender.name"
            size="md"
          />
        </UChip>

        <div class="text-sm flex-1">
          <p class="flex items-center justify-between">
            <span class="text-highlighted font-medium">{{ notification.sender.name }}</span>

            <time
              :datetime="notification.date"
              class="text-muted text-xs"
              v-text="formatRelativeDate(notification.date)"
            />
          </p>

          <p class="text-dimmed">
            {{ notification.body }}
          </p>
        </div>
      </div>
    </template>
  </USlideover>
</template>

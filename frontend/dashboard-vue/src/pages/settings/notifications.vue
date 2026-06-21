<script setup lang="ts">
import {
  DEFAULT_NOTIFICATION_SETTINGS,
  NOTIFICATION_SETTINGS_STORAGE_KEY,
  type NotificationSettings,
  useNotificationSettings
} from '../../composables/useNotificationSettings'

const { settings, updatePreference, resetToDefaults } = useNotificationSettings()

const categoryPreferences: Array<{
  key: keyof Pick<
    NotificationSettings,
    | 'shortageEnabled'
    | 'expiryEnabled'
    | 'forecastEnabled'
    | 'dataQualityEnabled'
    | 'systemEnabled'
  >
  label: string
  description: string
  icon: string
}> = [
  {
    key: 'shortageEnabled',
    label: 'Ruptures',
    description: 'Afficher les alertes liées au risque de rupture de stock.',
    icon: 'i-lucide-triangle-alert'
  },
  {
    key: 'expiryEnabled',
    label: 'Péremptions',
    description: 'Afficher les alertes liées aux lots expirés ou proches de la péremption.',
    icon: 'i-lucide-calendar-clock'
  },
  {
    key: 'forecastEnabled',
    label: 'Prévisions',
    description: 'Afficher les notifications sur la disponibilité des prévisions.',
    icon: 'i-lucide-chart-no-axes-combined'
  },
  {
    key: 'dataQualityEnabled',
    label: 'Qualité des données',
    description: 'Afficher les alertes sur les dates, rattachements ou données manquantes.',
    icon: 'i-lucide-database-zap'
  },
  {
    key: 'systemEnabled',
    label: 'Système',
    description: 'Afficher les messages de couverture et d’état général du système.',
    icon: 'i-lucide-server-cog'
  }
]

const displayPreferences: Array<{
  key: keyof Pick<
    NotificationSettings,
    'showCriticalOnly' | 'showMissingDataAlerts'
  >
  label: string
  description: string
  icon: string
}> = [
  {
    key: 'showCriticalOnly',
    label: 'Afficher uniquement les alertes critiques',
    description: 'Masquer les notifications informatives ou d’avertissement.',
    icon: 'i-lucide-circle-alert'
  },
  {
    key: 'showMissingDataAlerts',
    label: 'Afficher les alertes de données manquantes',
    description: 'Inclure les notifications de qualité des données et d’historique incomplet.',
    icon: 'i-lucide-file-question'
  }
]

function updateBooleanPreference(
  key: keyof NotificationSettings,
  value: boolean
): void {
  updatePreference(key, value)
}

function updateMaxVisibleNotifications(value: number | string): void {
  updatePreference('maxVisibleNotifications', Number(value))
}
</script>

<template>
  <div class="flex flex-col gap-6">
    <UPageCard
      title="Notifications"
      description="Préférences personnelles d’affichage des alertes pharmaFlow."
      variant="naked"
    />

    <UAlert
      color="info"
      variant="subtle"
      icon="i-lucide-info"
      title="Préférences locales"
      description="Ces préférences sont enregistrées localement dans ce navigateur. Elles ne modifient pas les calculs de risque ni les données du backend."
    >
      <template #actions>
        <UBadge color="neutral" variant="outline">
          {{ NOTIFICATION_SETTINGS_STORAGE_KEY }}
        </UBadge>
      </template>
    </UAlert>

    <UPageCard
      title="Catégories d’alertes"
      description="Choisissez les familles de notifications visibles dans le volet."
      variant="subtle"
    >
      <div class="divide-y divide-default">
        <div
          v-for="preference in categoryPreferences"
          :key="preference.key"
          class="flex flex-col gap-3 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between"
        >
          <div class="flex min-w-0 gap-3">
            <div class="flex size-10 shrink-0 items-center justify-center rounded-lg bg-elevated text-muted ring-1 ring-default">
              <UIcon :name="preference.icon" class="size-5" />
            </div>
            <div class="min-w-0">
              <p class="text-sm font-medium text-highlighted">
                {{ preference.label }}
              </p>
              <p class="mt-1 text-sm leading-5 text-muted">
                {{ preference.description }}
              </p>
            </div>
          </div>

          <USwitch
            :model-value="settings[preference.key]"
            :aria-label="preference.label"
            @update:model-value="updateBooleanPreference(preference.key, Boolean($event))"
          />
        </div>
      </div>
    </UPageCard>

    <UPageCard
      title="Affichage"
      description="Ajustez le volume et le niveau de détail des notifications visibles."
      variant="subtle"
    >
      <div class="divide-y divide-default">
        <div
          v-for="preference in displayPreferences"
          :key="preference.key"
          class="flex flex-col gap-3 py-4 first:pt-0 sm:flex-row sm:items-center sm:justify-between"
        >
          <div class="flex min-w-0 gap-3">
            <div class="flex size-10 shrink-0 items-center justify-center rounded-lg bg-elevated text-muted ring-1 ring-default">
              <UIcon :name="preference.icon" class="size-5" />
            </div>
            <div class="min-w-0">
              <p class="text-sm font-medium text-highlighted">
                {{ preference.label }}
              </p>
              <p class="mt-1 text-sm leading-5 text-muted">
                {{ preference.description }}
              </p>
            </div>
          </div>

          <USwitch
            :model-value="settings[preference.key]"
            :aria-label="preference.label"
            @update:model-value="updateBooleanPreference(preference.key, Boolean($event))"
          />
        </div>

        <div class="flex flex-col gap-3 py-4 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
          <div class="flex min-w-0 gap-3">
            <div class="flex size-10 shrink-0 items-center justify-center rounded-lg bg-elevated text-muted ring-1 ring-default">
              <UIcon name="i-lucide-list-filter" class="size-5" />
            </div>
            <div class="min-w-0">
              <p class="text-sm font-medium text-highlighted">
                Nombre maximal de notifications visibles
              </p>
              <p class="mt-1 text-sm leading-5 text-muted">
                Valeur acceptée entre 5 et 50 notifications.
              </p>
            </div>
          </div>

          <UInput
            :model-value="settings.maxVisibleNotifications"
            type="number"
            min="5"
            max="50"
            step="1"
            class="w-32"
            aria-label="Nombre maximal de notifications visibles"
            @update:model-value="updateMaxVisibleNotifications"
          />
        </div>
      </div>
    </UPageCard>

    <UPageCard
      title="Actions"
      description="Les changements sont enregistrés automatiquement dans ce navigateur."
      variant="subtle"
    >
      <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p class="text-sm font-medium text-highlighted">
            Préférences enregistrées automatiquement
          </p>
          <p class="mt-1 text-sm text-muted">
            Valeur par défaut : {{ DEFAULT_NOTIFICATION_SETTINGS.maxVisibleNotifications }} notifications visibles.
          </p>
        </div>

        <UButton
          label="Réinitialiser les préférences"
          icon="i-lucide-rotate-ccw"
          color="neutral"
          variant="soft"
          class="w-fit"
          @click="resetToDefaults"
        />
      </div>
    </UPageCard>
  </div>
</template>

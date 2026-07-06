<script setup lang="ts">
import { computed, ref } from 'vue'

interface LocalConfiguration {
  expiryCriticalPercentage: number
  nearExpiryHorizonDays: number
  defaultForecastHorizonWeeks: number
  dashboardPriorityLimit: number
  notificationPriorityLimit: number
}

const LOCAL_CONFIGURATION_STORAGE_KEY = 'pharmaflow:local-configuration:v1'

const DEFAULT_LOCAL_CONFIGURATION: LocalConfiguration = {
  expiryCriticalPercentage: 70,
  nearExpiryHorizonDays: 30,
  defaultForecastHorizonWeeks: 12,
  dashboardPriorityLimit: 5,
  notificationPriorityLimit: 15
}

function clampInteger(value: unknown, min: number, max: number, fallback: number): number {
  const parsed = Number(value)
  if (!Number.isFinite(parsed)) return fallback
  return Math.min(max, Math.max(min, Math.round(parsed)))
}

function sanitizeConfiguration(value: unknown): LocalConfiguration {
  if (!value || typeof value !== 'object') return { ...DEFAULT_LOCAL_CONFIGURATION }
  const candidate = value as Partial<LocalConfiguration>

  return {
    expiryCriticalPercentage: clampInteger(candidate.expiryCriticalPercentage, 1, 100, DEFAULT_LOCAL_CONFIGURATION.expiryCriticalPercentage),
    nearExpiryHorizonDays: clampInteger(candidate.nearExpiryHorizonDays, 1, 365, DEFAULT_LOCAL_CONFIGURATION.nearExpiryHorizonDays),
    defaultForecastHorizonWeeks: clampInteger(candidate.defaultForecastHorizonWeeks, 1, 52, DEFAULT_LOCAL_CONFIGURATION.defaultForecastHorizonWeeks),
    dashboardPriorityLimit: clampInteger(candidate.dashboardPriorityLimit, 1, 50, DEFAULT_LOCAL_CONFIGURATION.dashboardPriorityLimit),
    notificationPriorityLimit: clampInteger(candidate.notificationPriorityLimit, 1, 50, DEFAULT_LOCAL_CONFIGURATION.notificationPriorityLimit)
  }
}

function loadLocalConfiguration(): LocalConfiguration {
  if (typeof window === 'undefined') return { ...DEFAULT_LOCAL_CONFIGURATION }

  try {
    const storedValue = window.localStorage.getItem(LOCAL_CONFIGURATION_STORAGE_KEY)
    if (!storedValue) return { ...DEFAULT_LOCAL_CONFIGURATION }
    return sanitizeConfiguration(JSON.parse(storedValue))
  } catch {
    return { ...DEFAULT_LOCAL_CONFIGURATION }
  }
}

function storeLocalConfiguration(value: LocalConfiguration): void {
  if (typeof window === 'undefined') return

  window.localStorage.setItem(
    LOCAL_CONFIGURATION_STORAGE_KEY,
    JSON.stringify(value)
  )
}

const configuration = ref<LocalConfiguration>(loadLocalConfiguration())
const successMessage = ref('')

const configurationRows = computed(() => [
  {
    key: 'expiryCriticalPercentage',
    label: 'Niveau critique péremption (%)',
    help: 'Valeur locale autorisée de 1 à 100 %.',
    min: 1,
    max: 100
  },
  {
    key: 'nearExpiryHorizonDays',
    label: 'Horizon péremption proche (jours)',
    help: 'Valeur locale autorisée de 1 à 365 jours.',
    min: 1,
    max: 365
  },
  {
    key: 'defaultForecastHorizonWeeks',
    label: 'Horizon de prévision par défaut (semaines)',
    help: 'Valeur locale autorisée de 1 à 52 semaines.',
    min: 1,
    max: 52
  },
  {
    key: 'dashboardPriorityLimit',
    label: 'Nombre d’articles prioritaires tableau de bord',
    help: 'Valeur locale autorisée de 1 à 50 articles.',
    min: 1,
    max: 50
  },
  {
    key: 'notificationPriorityLimit',
    label: 'Nombre maximal de notifications prioritaires',
    help: 'Valeur locale autorisée de 1 à 50 notifications.',
    min: 1,
    max: 50
  }
] as const)

function updateLocalConfiguration(
  key: keyof LocalConfiguration,
  value: number | string,
  min: number,
  max: number
): void {
  const next = {
    ...configuration.value,
    [key]: clampInteger(value, min, max, DEFAULT_LOCAL_CONFIGURATION[key])
  }
  configuration.value = next
  storeLocalConfiguration(next)
  successMessage.value = 'Configuration locale enregistrée.'
}

function resetLocalConfiguration(): void {
  configuration.value = { ...DEFAULT_LOCAL_CONFIGURATION }
  storeLocalConfiguration(configuration.value)
  successMessage.value = 'Configurations réinitialisées avec succès.'
}
</script>

<template>
  <div class="flex flex-col gap-6">
    <UPageCard
      title="Configuration"
      description="Réglages enregistrés pour cet utilisateur et ce navigateur."
      variant="naked"
      class="select-none"
    >
      <template #footer>
        <UButton
          label="Réinitialiser les configurations"
          icon="i-lucide-rotate-ccw"
          color="neutral"
          variant="soft"
          class="w-fit select-none"
          @click="resetLocalConfiguration"
        />
      </template>
    </UPageCard>

    <UPageCard
      title="Réglages utilisateur"
      description="Ces réglages ne modifient pas les paramètres globaux du backend."
      variant="subtle"
      class="select-none"
    >
      <div class="grid gap-5 md:grid-cols-2">
        <UFormField
          v-for="row in configurationRows"
          :key="row.key"
          :label="row.label"
          :help="row.help"
          class="select-none"
        >
          <UInput
            :model-value="configuration[row.key]"
            type="number"
            :min="row.min"
            :max="row.max"
            class="w-full select-text"
            @update:model-value="updateLocalConfiguration(row.key, $event, row.min, row.max)"
          />
        </UFormField>
      </div>
    </UPageCard>

    <UAlert
      v-if="successMessage"
      color="success"
      variant="subtle"
      icon="i-lucide-circle-check"
      title="Configuration locale"
      :description="successMessage"
      class="select-none"
    />
  </div>
</template>

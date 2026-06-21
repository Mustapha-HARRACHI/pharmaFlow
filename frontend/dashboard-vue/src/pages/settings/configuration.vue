<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { useAuth } from '../../composables/useAuth'
import { ApiError } from '../../services/apiClient'
import {
  getAppConfiguration,
  updateAppConfiguration
} from '../../services/settingsApi'
import type {
  AppConfiguration,
  UpdateAppConfigurationRequest
} from '../../types'

const auth = useAuth()
const configuration = ref<AppConfiguration | null>(null)
const isLoading = ref(false)
const isSaving = ref(false)
const loadError = ref('')
const saveError = ref('')
const successMessage = ref('')

const form = reactive<UpdateAppConfigurationRequest>({
  forecastable_family_code: 900,
  forecastable_family_label: 'Médicaments',
  expiry_critical_percentage: 70,
  near_expiry_horizon_days: 30,
  default_forecast_horizon_weeks: 12,
  dashboard_priority_limit: 5,
  notification_priority_limit: 15
})

const isAdmin = computed(() => auth.user.value?.role === 'admin')
const roleLabel = computed(() =>
  auth.getRoleLabel(auth.user.value) || 'Utilisateur authentifié'
)

const updatedAtLabel = computed(() => {
  const value = configuration.value?.updated_at
  if (!value) return 'Aucune date disponible'

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Date indisponible'

  return new Intl.DateTimeFormat('fr-FR', {
    dateStyle: 'long',
    timeStyle: 'short'
  }).format(date)
})

const updatedByLabel = computed(() =>
  configuration.value?.updated_by?.username || 'Migration ou initialisation système'
)

const readOnlyRows = computed(() => {
  const value = configuration.value
  if (!value) return []

  return [
    ['Famille prévisionnable — code', String(value.forecastable_family_code)],
    ['Famille prévisionnable — libellé', value.forecastable_family_label],
    ['Niveau critique péremption', `${value.expiry_critical_percentage} %`],
    ['Horizon péremption proche', `${value.near_expiry_horizon_days} jours`],
    [
      'Horizon de prévision par défaut',
      `${value.default_forecast_horizon_weeks} semaines`
    ],
    [
      'Articles prioritaires tableau de bord',
      String(value.dashboard_priority_limit)
    ],
    [
      'Notifications prioritaires maximales',
      String(value.notification_priority_limit)
    ]
  ]
})

function populateForm(value: AppConfiguration): void {
  form.forecastable_family_code = value.forecastable_family_code
  form.forecastable_family_label = value.forecastable_family_label
  form.expiry_critical_percentage = value.expiry_critical_percentage
  form.near_expiry_horizon_days = value.near_expiry_horizon_days
  form.default_forecast_horizon_weeks = value.default_forecast_horizon_weeks
  form.dashboard_priority_limit = value.dashboard_priority_limit
  form.notification_priority_limit = value.notification_priority_limit
}

function normalizeError(error: unknown, fallback: string): string {
  if (error instanceof ApiError && error.message) return error.message
  if (error instanceof Error && error.message) return error.message
  return fallback
}

async function loadConfiguration(): Promise<void> {
  isLoading.value = true
  loadError.value = ''
  saveError.value = ''
  successMessage.value = ''

  try {
    const value = await getAppConfiguration()
    configuration.value = value
    populateForm(value)
  } catch (error) {
    configuration.value = null
    loadError.value = normalizeError(
      error,
      'Impossible de charger la configuration.'
    )
  } finally {
    isLoading.value = false
  }
}

async function saveConfiguration(): Promise<void> {
  if (!isAdmin.value) return

  isSaving.value = true
  saveError.value = ''
  successMessage.value = ''

  try {
    const updated = await updateAppConfiguration({ ...form })
    configuration.value = updated
    populateForm(updated)
    successMessage.value = 'Configuration enregistrée avec succès.'
  } catch (error) {
    saveError.value = normalizeError(
      error,
      'Impossible d’enregistrer la configuration.'
    )
  } finally {
    isSaving.value = false
  }
}

onMounted(() => {
  void loadConfiguration()
})
</script>

<template>
  <div class="flex flex-col gap-6">
    <UPageCard
      title="Configuration"
      description="Paramètres globaux enregistrés dans le backend pharmaFlow."
      variant="naked"
    />

    <UAlert
      color="info"
      variant="subtle"
      icon="i-lucide-info"
      title="Application progressive"
      description="Ces paramètres sont enregistrés dans le backend. Leur application complète aux calculs métier sera branchée progressivement avec des tests dédiés."
    />

    <UAlert
      :color="isAdmin ? 'primary' : 'neutral'"
      variant="subtle"
      :icon="isAdmin ? 'i-lucide-shield-check' : 'i-lucide-eye'"
      :title="isAdmin ? 'Modification administrateur' : 'Consultation en lecture seule'"
      :description="isAdmin
        ? 'Votre rôle permet de modifier les valeurs globales ci-dessous.'
        : 'Votre rôle permet de consulter la configuration sans la modifier.'"
    >
      <template #actions>
        <UBadge color="neutral" variant="subtle">
          {{ roleLabel }}
        </UBadge>
      </template>
    </UAlert>

    <UPageCard v-if="isLoading" variant="subtle">
      <div class="space-y-4">
        <USkeleton class="h-6 w-52" />
        <USkeleton class="h-10 w-full" />
        <USkeleton class="h-10 w-full" />
        <USkeleton class="h-10 w-full" />
      </div>
    </UPageCard>

    <UAlert
      v-else-if="loadError"
      color="error"
      variant="subtle"
      icon="i-lucide-circle-alert"
      title="Chargement impossible"
      :description="loadError"
    >
      <template #actions>
        <UButton
          type="button"
          label="Réessayer"
          color="error"
          variant="soft"
          icon="i-lucide-refresh-cw"
          @click="loadConfiguration"
        />
      </template>
    </UAlert>

    <template v-else-if="configuration">
      <UPageCard
        title="Valeurs globales"
        :description="isAdmin
          ? 'Modifiez uniquement les paramètres nécessaires puis enregistrez.'
          : 'Valeurs actives enregistrées dans le backend.'"
        variant="subtle"
      >
        <form
          v-if="isAdmin"
          class="grid gap-5 md:grid-cols-2"
          @submit.prevent="saveConfiguration"
        >
          <UFormField
            label="Famille prévisionnable — code"
            help="Entier positif correspondant au code de famille."
            required
          >
            <UInput
              v-model.number="form.forecastable_family_code"
              type="number"
              min="1"
              :disabled="isSaving"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Famille prévisionnable — libellé"
            help="Libellé métier non vide, limité à 120 caractères."
            required
          >
            <UInput
              v-model="form.forecastable_family_label"
              maxlength="120"
              :disabled="isSaving"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Niveau critique péremption (%)"
            help="Valeur autorisée de 1 à 100 %."
            required
          >
            <UInput
              v-model.number="form.expiry_critical_percentage"
              type="number"
              min="1"
              max="100"
              :disabled="isSaving"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Horizon péremption proche (jours)"
            help="Valeur autorisée de 1 à 365 jours."
            required
          >
            <UInput
              v-model.number="form.near_expiry_horizon_days"
              type="number"
              min="1"
              max="365"
              :disabled="isSaving"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Horizon de prévision par défaut (semaines)"
            help="Valeur autorisée de 1 à 52 semaines."
            required
          >
            <UInput
              v-model.number="form.default_forecast_horizon_weeks"
              type="number"
              min="1"
              max="52"
              :disabled="isSaving"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Nombre d’articles prioritaires tableau de bord"
            help="Valeur autorisée de 1 à 50 articles."
            required
          >
            <UInput
              v-model.number="form.dashboard_priority_limit"
              type="number"
              min="1"
              max="50"
              :disabled="isSaving"
              class="w-full"
            />
          </UFormField>

          <UFormField
            label="Nombre maximal de notifications prioritaires"
            help="Valeur autorisée de 1 à 50 notifications."
            required
          >
            <UInput
              v-model.number="form.notification_priority_limit"
              type="number"
              min="1"
              max="50"
              :disabled="isSaving"
              class="w-full"
            />
          </UFormField>

          <div class="flex items-end md:justify-end">
            <UButton
              type="submit"
              label="Enregistrer la configuration"
              icon="i-lucide-save"
              :loading="isSaving"
              :disabled="isSaving"
            />
          </div>
        </form>

        <dl v-else class="divide-y divide-default">
          <div
            v-for="[label, value] in readOnlyRows"
            :key="label"
            class="grid gap-1 py-4 first:pt-0 last:pb-0 sm:grid-cols-[minmax(0,1fr)_minmax(180px,0.6fr)] sm:gap-6"
          >
            <dt class="text-sm font-medium text-muted">
              {{ label }}
            </dt>
            <dd class="text-sm text-highlighted sm:text-right">
              {{ value }}
            </dd>
          </div>
        </dl>
      </UPageCard>

      <UAlert
        v-if="successMessage"
        color="success"
        variant="subtle"
        icon="i-lucide-circle-check"
        title="Configuration enregistrée"
        :description="successMessage"
      />

      <UAlert
        v-if="saveError"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-alert"
        title="Enregistrement impossible"
        :description="saveError"
      />

      <UPageCard title="Traçabilité" variant="subtle">
        <dl class="grid gap-4 sm:grid-cols-2">
          <div>
            <dt class="text-sm font-medium text-muted">
              Dernière mise à jour
            </dt>
            <dd class="mt-1 text-sm text-highlighted">
              {{ updatedAtLabel }}
            </dd>
          </div>
          <div>
            <dt class="text-sm font-medium text-muted">
              Mise à jour par
            </dt>
            <dd class="mt-1 text-sm text-highlighted">
              {{ updatedByLabel }}
            </dd>
          </div>
        </dl>
      </UPageCard>
    </template>
  </div>
</template>

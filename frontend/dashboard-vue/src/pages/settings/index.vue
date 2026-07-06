<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { useAuth } from '../../composables/useAuth'
import { ApiError } from '../../services/apiClient'

const auth = useAuth()
const user = computed(() => auth.user.value)
const avatar = computed(() => auth.getUserAvatar(user.value))
const roleLabel = computed(() =>
  auth.getRoleLabel(user.value) || 'Rôle non renseigné'
)
const displayName = computed(() =>
  auth.getUserDisplayName(user.value) || 'Utilisateur'
)

const displayNameInput = ref('')
const isSavingProfile = ref(false)
const isUploadingAvatar = ref(false)
const isDeletingAvatar = ref(false)
const profileMessage = ref('')
const profileError = ref('')
const avatarMessage = ref('')
const avatarError = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

const hasCustomAvatar = computed(() => Boolean(user.value?.avatar_url))
const isBusy = computed(() =>
  isSavingProfile.value || isUploadingAvatar.value || isDeletingAvatar.value
)

const accessLabel = computed(() => {
  const labels: Record<string, string> = {
    admin: 'Accès administrateur',
    complete: 'Accès métier complet',
    partial: 'Accès partiel',
    readonly: 'Accès lecture seule'
  }
  const accessLevel = user.value?.access_level
  return accessLevel ? labels[accessLevel] ?? accessLevel : 'Accès non renseigné'
})

const lastLoginLabel = computed(() => {
  const value = user.value?.derniere_connexion
  if (!value) return 'Jamais connecté'

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Date indisponible'

  return new Intl.DateTimeFormat('fr-FR', {
    dateStyle: 'long',
    timeStyle: 'short'
  }).format(date)
})

watch(
  user,
  (currentUser) => {
    displayNameInput.value = currentUser?.display_name || ''
  },
  { immediate: true }
)

function normalizeError(error: unknown, fallback: string): string {
  if (error instanceof ApiError && error.message) return error.message
  if (error instanceof Error && error.message) return error.message
  return fallback
}

async function saveProfile(): Promise<void> {
  profileMessage.value = ''
  profileError.value = ''
  isSavingProfile.value = true

  try {
    const normalizedDisplayName = displayNameInput.value.trim()
    await auth.updateProfile({
      display_name: normalizedDisplayName || null
    })
    profileMessage.value = 'Profil mis à jour avec succès.'
  } catch (error) {
    profileError.value = normalizeError(
      error,
      'Impossible de mettre à jour le profil.'
    )
  } finally {
    isSavingProfile.value = false
  }
}

function openAvatarPicker(): void {
  fileInput.value?.click()
}

async function handleAvatarSelected(event: Event): Promise<void> {
  avatarMessage.value = ''
  avatarError.value = ''

  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  const validationError = validateAvatar(file)
  if (validationError) {
    avatarError.value = validationError
    input.value = ''
    return
  }

  isUploadingAvatar.value = true
  try {
    await auth.uploadAvatar(file)
    avatarMessage.value = 'Avatar mis à jour avec succès.'
  } catch (error) {
    avatarError.value = normalizeError(
      error,
      'Impossible de mettre à jour l’avatar.'
    )
  } finally {
    input.value = ''
    isUploadingAvatar.value = false
  }
}

async function removeAvatar(): Promise<void> {
  avatarMessage.value = ''
  avatarError.value = ''
  isDeletingAvatar.value = true

  try {
    await auth.deleteAvatar()
    avatarMessage.value = 'Avatar supprimé avec succès.'
  } catch (error) {
    avatarError.value = normalizeError(
      error,
      'Impossible de supprimer l’avatar.'
    )
  } finally {
    isDeletingAvatar.value = false
  }
}

function validateAvatar(file: File): string {
  const allowedTypes = new Set(['image/png', 'image/jpeg', 'image/webp'])
  const allowedExtensions = /\.(png|jpe?g|webp)$/i

  if (!allowedTypes.has(file.type) || !allowedExtensions.test(file.name)) {
    return 'Format invalide. Utilisez un fichier PNG, JPG ou WEBP.'
  }
  if (file.size > 2 * 1024 * 1024) {
    return 'L’avatar ne doit pas dépasser 2 Mo.'
  }
  return ''
}
</script>

<template>
  <div class="flex flex-col gap-6">
    <UPageCard
      title="Profil"
      description="Informations du compte actuellement connecté à pharmaFlow."
      variant="naked"
      class="select-none"
    />

    <UPageCard variant="subtle">
      <div class="flex flex-col gap-5 sm:flex-row sm:items-start">
        <div class="flex shrink-0 flex-col items-start gap-3">
          <UAvatar v-bind="avatar" size="3xl" />

          <input
            ref="fileInput"
            type="file"
            accept="image/png,image/jpeg,image/webp"
            class="sr-only"
            @change="handleAvatarSelected"
          >

          <div class="flex flex-wrap gap-2 select-none">
            <UButton
              type="button"
              label="Changer l’avatar"
              icon="i-lucide-image-up"
              color="neutral"
              variant="soft"
              :loading="isUploadingAvatar"
              :disabled="isBusy"
              @click="openAvatarPicker"
            />
            <UButton
              v-if="hasCustomAvatar"
              type="button"
              label="Supprimer l’avatar"
              icon="i-lucide-trash-2"
              color="error"
              variant="soft"
              :loading="isDeletingAvatar"
              :disabled="isBusy"
              @click="removeAvatar"
            />
          </div>

          <p class="max-w-sm select-none text-xs text-muted">
            Format accepté : PNG, JPG ou WEBP — taille maximale 2 Mo
          </p>
        </div>

        <div class="min-w-0 flex-1">
          <h2 class="truncate text-xl font-semibold text-highlighted">
            {{ displayName }}
          </h2>
          <p class="truncate text-sm text-muted">
            {{ user?.email || 'Adresse e-mail non renseignée' }}
          </p>

          <div class="mt-3 flex flex-wrap gap-2 select-none">
            <UBadge color="primary" variant="subtle">
              {{ roleLabel }}
            </UBadge>
            <UBadge color="neutral" variant="subtle">
              {{ accessLabel }}
            </UBadge>
          </div>

          <div class="mt-6 max-w-xl space-y-3">
            <label
              for="display-name"
              class="select-none text-sm font-medium text-highlighted"
            >
              Nom affiché
            </label>
            <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
              <UInput
                id="display-name"
                v-model="displayNameInput"
                placeholder="Nom affiché"
                icon="i-lucide-id-card"
                class="min-w-0 flex-1"
                :disabled="isSavingProfile"
              />
              <UButton
                type="button"
                label="Enregistrer les modifications"
                icon="i-lucide-save"
                class="w-fit shrink-0"
                :loading="isSavingProfile"
                :disabled="isBusy"
                @click="saveProfile"
              />
            </div>
          </div>
        </div>
      </div>

      <UAlert
        v-if="profileMessage"
        color="success"
        variant="subtle"
        icon="i-lucide-circle-check"
        title="Profil enregistré"
        :description="profileMessage"
        class="select-none"
      />

      <UAlert
        v-if="profileError"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-alert"
        title="Mise à jour impossible"
        :description="profileError"
      />

      <UAlert
        v-if="avatarMessage"
        color="success"
        variant="subtle"
        icon="i-lucide-circle-check"
        title="Avatar enregistré"
        :description="avatarMessage"
        class="select-none"
      />

      <UAlert
        v-if="avatarError"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-alert"
        title="Avatar refusé"
        :description="avatarError"
      />

      <USeparator />

      <dl class="grid gap-5 sm:grid-cols-2">
        <div>
          <dt class="select-none text-sm font-medium text-muted">
            Nom d’utilisateur
          </dt>
          <dd class="mt-1 text-sm text-highlighted">
            {{ user?.username || 'Non renseigné' }}
          </dd>
        </div>

        <div>
          <dt class="select-none text-sm font-medium text-muted">
            Adresse e-mail
          </dt>
          <dd class="mt-1 break-all text-sm text-highlighted">
            {{ user?.email || 'Non renseignée' }}
          </dd>
        </div>

        <div>
          <dt class="select-none text-sm font-medium text-muted">
            Rôle
          </dt>
          <dd class="mt-1 text-sm text-highlighted">
            {{ roleLabel }}
          </dd>
        </div>

        <div>
          <dt class="select-none text-sm font-medium text-muted">
            Niveau d’accès
          </dt>
          <dd class="mt-1 text-sm text-highlighted">
            {{ accessLabel }}
          </dd>
        </div>

        <div class="sm:col-span-2">
          <dt class="select-none text-sm font-medium text-muted">
            Dernière connexion
          </dt>
          <dd class="mt-1 text-sm text-highlighted">
            {{ lastLoginLabel }}
          </dd>
        </div>
      </dl>
    </UPageCard>
  </div>
</template>

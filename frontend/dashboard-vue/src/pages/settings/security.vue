<script setup lang="ts">
import { computed, reactive, ref } from 'vue'

import { changePassword } from '../../services/authApi'
import { ApiError } from '../../services/apiClient'

const form = reactive({
  current_password: '',
  new_password: '',
  confirm_password: ''
})

const visibility = reactive({
  current: false,
  new: false,
  confirm: false
})

const isSubmitting = ref(false)
const errorMessage = ref('')
const successMessage = ref('')

const canSubmit = computed(() =>
  Boolean(form.current_password && form.new_password && form.confirm_password)
)

const currentPasswordToggleLabel = computed(() =>
  visibility.current
    ? 'Masquer le mot de passe actuel'
    : 'Afficher le mot de passe actuel'
)
const newPasswordToggleLabel = computed(() =>
  visibility.new
    ? 'Masquer le nouveau mot de passe'
    : 'Afficher le nouveau mot de passe'
)
const confirmPasswordToggleLabel = computed(() =>
  visibility.confirm ? 'Masquer la confirmation' : 'Afficher la confirmation'
)

function validateForm(): string {
  if (!form.current_password || !form.new_password || !form.confirm_password) {
    return 'Renseignez tous les champs du formulaire.'
  }
  if (form.new_password.length < 8) {
    return 'Le nouveau mot de passe doit contenir au moins 8 caractères.'
  }
  if (form.new_password !== form.confirm_password) {
    return 'La confirmation du mot de passe ne correspond pas.'
  }
  if (form.new_password === form.current_password) {
    return 'Le nouveau mot de passe doit être différent du mot de passe actuel.'
  }
  return ''
}

function getPasswordError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.message.includes('Mot de passe actuel incorrect')) {
      return 'Mot de passe actuel incorrect.'
    }
    return error.message || 'Impossible de mettre à jour le mot de passe.'
  }

  if (error instanceof Error && error.message) {
    return error.message
  }

  return [
    'Impossible de mettre à jour le mot de passe.',
    'Vérifiez votre connexion et réessayez.'
  ].join(' ')
}

function clearForm(): void {
  form.current_password = ''
  form.new_password = ''
  form.confirm_password = ''
  visibility.current = false
  visibility.new = false
  visibility.confirm = false
}

async function submitPasswordChange(): Promise<void> {
  errorMessage.value = ''
  successMessage.value = ''

  const validationError = validateForm()
  if (validationError) {
    errorMessage.value = validationError
    return
  }

  isSubmitting.value = true
  try {
    const response = await changePassword({ ...form })
    clearForm()
    successMessage.value = response.message
      || 'Mot de passe mis à jour avec succès.'
  } catch (error) {
    errorMessage.value = getPasswordError(error)
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <div class="flex flex-col gap-6">
    <UPageCard
      title="Sécurité"
      description="Gérez les paramètres de sécurité du compte actuellement connecté à pharmaFlow."
      variant="naked"
      class="select-none"
    />

    <UPageCard
      title="Modifier le mot de passe"
      description="Choisissez un nouveau mot de passe pour sécuriser votre session pharmaFlow."
      variant="subtle"
      class="select-none"
    >
      <form class="max-w-2xl space-y-5" @submit.prevent="submitPasswordChange">
        <UAlert
          v-if="successMessage"
          color="success"
          variant="subtle"
          icon="i-lucide-circle-check"
          title="Mot de passe mis à jour"
          :description="successMessage"
        />

        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          title="Mise à jour impossible"
          :description="errorMessage"
        />

        <div class="grid gap-5">
          <div class="space-y-2">
            <label
              for="current-password"
              class="text-sm font-medium text-highlighted"
            >
              Mot de passe actuel
            </label>
            <UInput
              id="current-password"
              v-model="form.current_password"
              :type="visibility.current ? 'text' : 'password'"
              autocomplete="current-password"
              icon="i-lucide-lock-keyhole"
              class="w-full"
              :disabled="isSubmitting"
              :ui="{ base: 'pe-12' }"
            >
              <template #trailing>
                <UButton
                  type="button"
                  color="neutral"
                  variant="link"
                  size="sm"
                  :icon="visibility.current ? 'i-lucide-eye-off' : 'i-lucide-eye'"
                  :aria-label="currentPasswordToggleLabel"
                  :disabled="isSubmitting"
                  @click="visibility.current = !visibility.current"
                />
              </template>
            </UInput>
          </div>

          <div class="space-y-2">
            <label
              for="new-password"
              class="text-sm font-medium text-highlighted"
            >
              Nouveau mot de passe
            </label>
            <UInput
              id="new-password"
              v-model="form.new_password"
              :type="visibility.new ? 'text' : 'password'"
              autocomplete="new-password"
              icon="i-lucide-key-round"
              class="w-full"
              :disabled="isSubmitting"
              :ui="{ base: 'pe-12' }"
            >
              <template #trailing>
                <UButton
                  type="button"
                  color="neutral"
                  variant="link"
                  size="sm"
                  :icon="visibility.new ? 'i-lucide-eye-off' : 'i-lucide-eye'"
                  :aria-label="newPasswordToggleLabel"
                  :disabled="isSubmitting"
                  @click="visibility.new = !visibility.new"
                />
              </template>
            </UInput>
          </div>

          <div class="space-y-2">
            <label
              for="confirm-password"
              class="text-sm font-medium text-highlighted"
            >
              Confirmer le nouveau mot de passe
            </label>
            <UInput
              id="confirm-password"
              v-model="form.confirm_password"
              :type="visibility.confirm ? 'text' : 'password'"
              autocomplete="new-password"
              icon="i-lucide-shield-check"
              class="w-full"
              :disabled="isSubmitting"
              :ui="{ base: 'pe-12' }"
            >
              <template #trailing>
                <UButton
                  type="button"
                  color="neutral"
                  variant="link"
                  size="sm"
                  :icon="visibility.confirm ? 'i-lucide-eye-off' : 'i-lucide-eye'"
                  :aria-label="confirmPasswordToggleLabel"
                  :disabled="isSubmitting"
                  @click="visibility.confirm = !visibility.confirm"
                />
              </template>
            </UInput>
          </div>
        </div>

        <div class="flex flex-col gap-3 sm:flex-row sm:items-center">
          <UButton
            type="submit"
            label="Mettre à jour le mot de passe"
            icon="i-lucide-save"
            class="w-fit"
            :loading="isSubmitting"
            :disabled="isSubmitting || !canSubmit"
          />
        </div>
      </form>
    </UPageCard>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'

import { ApiError } from '../../services/apiClient'
import { createUser, updateUser } from '../../services/usersApi'
import type {
  CreateUserRequest,
  ManagedUserRole,
  SystemUser,
  UpdateUserRequest
} from '../../types'
import {
  ROLE_PHARMACIEN,
  ROLE_PREPARATEUR,
  ROLE_RESPONSABLE_LOGISTIQUE,
  normalizeRole
} from '../../utils/permissions'

const props = defineProps<{
  user?: SystemUser | null
}>()

const emit = defineEmits<{
  saved: [user: SystemUser, mode: 'create' | 'edit']
}>()

const open = defineModel<boolean>('open', { default: false })
const toast = useToast()
const isSaving = ref(false)
const errorMessage = ref('')

const state = reactive({
  username: '',
  email: '',
  role: ROLE_PREPARATEUR as ManagedUserRole,
  password: '',
  passwordConfirmation: ''
})

const isEdit = computed(() => Boolean(props.user))
const title = computed(() =>
  isEdit.value ? 'Modifier l’utilisateur' : 'Ajouter un utilisateur'
)
const description = computed(() =>
  isEdit.value
    ? 'Mettre à jour le rôle, l’adresse e-mail ou le mot de passe.'
    : 'Créer un nouveau compte ayant accès à pharmaFlow.'
)

const roleItems = [
  { label: 'Pharmacien hospitalier', value: ROLE_PHARMACIEN },
  { label: 'Préparateur', value: ROLE_PREPARATEUR },
  { label: 'Responsable logistique', value: ROLE_RESPONSABLE_LOGISTIQUE }
]

function resetState(): void {
  state.username = props.user?.username ?? ''
  state.email = props.user?.email ?? ''
  const normalizedRole = normalizeRole(props.user?.role)
  state.role = (
    normalizedRole === ROLE_PHARMACIEN
    || normalizedRole === ROLE_PREPARATEUR
    || normalizedRole === ROLE_RESPONSABLE_LOGISTIQUE
  ) ? normalizedRole : ROLE_PREPARATEUR
  state.password = ''
  state.passwordConfirmation = ''
  errorMessage.value = ''
}

function validate(): string | null {
  if (!isEdit.value && state.username.trim().length < 2) {
    return 'Le nom d’utilisateur doit contenir au moins 2 caractères.'
  }
  if (!state.email.trim()) {
    return 'L’adresse e-mail est obligatoire.'
  }
  if (!state.email.includes('@')) {
    return 'L’adresse e-mail n’est pas valide.'
  }
  if (!isEdit.value && !state.password) {
    return 'Le mot de passe est obligatoire.'
  }
  if (state.password && state.password.length < 8) {
    return 'Le mot de passe doit contenir au moins 8 caractères.'
  }
  if (state.password !== state.passwordConfirmation) {
    return 'La confirmation du mot de passe ne correspond pas.'
  }
  return null
}

function errorDescription(error: unknown): string {
  if (error instanceof ApiError && error.status === 403) {
    return error.message || 'Action non autorisée pour ce rôle.'
  }
  if (error instanceof ApiError && error.status === 422) {
    return 'Les informations saisies ne sont pas valides. Vérifiez chaque champ.'
  }
  if (error instanceof Error) return error.message
  return 'Impossible d’enregistrer cet utilisateur.'
}

async function submit(): Promise<void> {
  const validationError = validate()
  if (validationError) {
    errorMessage.value = validationError
    return
  }

  isSaving.value = true
  errorMessage.value = ''
  try {
    let savedUser: SystemUser
    if (props.user) {
      const payload: UpdateUserRequest = {
        email: state.email.trim(),
        role: state.role
      }
      if (state.password) payload.password = state.password
      savedUser = await updateUser(props.user.id_user, payload)
      emit('saved', savedUser, 'edit')
      toast.add({
        title: 'Utilisateur mis à jour',
        description: savedUser.username,
        color: 'success'
      })
    } else {
      const payload: CreateUserRequest = {
        username: state.username.trim(),
        email: state.email.trim(),
        role: state.role,
        password: state.password
      }
      savedUser = await createUser(payload)
      emit('saved', savedUser, 'create')
      toast.add({
        title: 'Utilisateur créé',
        description: savedUser.username,
        color: 'success'
      })
    }
    open.value = false
  } catch (error) {
    errorMessage.value = errorDescription(error)
  } finally {
    isSaving.value = false
  }
}

watch(
  () => [open.value, props.user] as const,
  ([isOpen]) => {
    if (isOpen) resetState()
  },
  { immediate: true }
)
</script>

<template>
  <UModal
    v-model:open="open"
    :title="title"
    :description="description"
  >
    <template #body>
      <form class="space-y-4" @submit.prevent="submit">
        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          title="Impossible d’enregistrer"
          :description="errorMessage"
        />

        <UFormField label="Nom d’utilisateur" required>
          <UInput
            v-model="state.username"
            :disabled="isEdit"
            autocomplete="username"
            class="w-full"
          />
          <template v-if="isEdit" #hint>
            Le nom d’utilisateur ne peut pas être modifié.
          </template>
        </UFormField>

        <UFormField label="Adresse e-mail" required>
          <UInput
            v-model="state.email"
            type="email"
            autocomplete="email"
            class="w-full"
          />
        </UFormField>

        <UFormField label="Rôle" required>
          <USelect
            v-model="state.role"
            :items="roleItems"
            class="select-readable w-full"
          />
        </UFormField>

        <UFormField
          :label="isEdit ? 'Nouveau mot de passe' : 'Mot de passe'"
          :hint="isEdit ? 'Laisser vide pour conserver le mot de passe actuel.' : undefined"
          :required="!isEdit"
        >
          <UInput
            v-model="state.password"
            type="password"
            autocomplete="new-password"
            class="w-full"
          />
        </UFormField>

        <UFormField
          :label="isEdit ? 'Confirmer le nouveau mot de passe' : 'Confirmation du mot de passe'"
          :required="!isEdit || Boolean(state.password)"
        >
          <UInput
            v-model="state.passwordConfirmation"
            type="password"
            autocomplete="new-password"
            class="w-full"
          />
        </UFormField>

        <div class="flex justify-end gap-2 pt-2">
          <UButton
            label="Annuler"
            color="neutral"
            variant="subtle"
            type="button"
            :disabled="isSaving"
            @click="open = false"
          />
          <UButton
            :label="isEdit ? 'Enregistrer' : 'Créer l’utilisateur'"
            color="primary"
            type="submit"
            :loading="isSaving"
          />
        </div>
      </form>
    </template>
  </UModal>
</template>

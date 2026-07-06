<script setup lang="ts">
import { ref, watch } from 'vue'

import { ApiError } from '../../services/apiClient'
import { deleteUser } from '../../services/usersApi'
import type { SystemUser } from '../../types'

const props = defineProps<{
  user: SystemUser | null
}>()

const emit = defineEmits<{
  deleted: [idUser: number]
}>()

const open = defineModel<boolean>('open', { default: false })
const toast = useToast()
const isDeactivating = ref(false)
const errorMessage = ref('')

async function confirmDeactivate(): Promise<void> {
  if (!props.user) return

  isDeactivating.value = true
  errorMessage.value = ''
  try {
    await deleteUser(props.user.id_user)
    emit('deleted', props.user.id_user)
    toast.add({
      title: 'Utilisateur désactivé',
      description: props.user.username,
      color: 'success'
    })
    open.value = false
  } catch (error) {
    if (error instanceof ApiError && error.status === 403) {
      errorMessage.value = error.message || 'Action non autorisée pour ce rôle.'
    } else {
      errorMessage.value = error instanceof Error
        ? error.message
        : 'Impossible de désactiver cet utilisateur.'
    }
  } finally {
    isDeactivating.value = false
  }
}

watch(open, (isOpen) => {
  if (isOpen) errorMessage.value = ''
})
</script>

<template>
  <UModal
    v-model:open="open"
    title="Désactiver l’utilisateur"
    description="Le compte restera conservé mais ne pourra plus accéder à pharmaFlow."
  >
    <template #body>
      <div class="space-y-5">
        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          title="Désactivation refusée"
          :description="errorMessage"
        />

        <div v-if="user" class="rounded-lg border border-default bg-muted/20 p-4">
          <p class="font-medium text-highlighted">
            {{ user.username }}
          </p>
          <p class="mt-1 text-sm text-muted">
            {{ user.email }}
          </p>
        </div>

        <p class="text-sm text-muted">
          Confirmez uniquement si ce compte ne doit plus accéder à l’application.
        </p>

        <div class="flex justify-end gap-2">
          <UButton
            label="Annuler"
            color="neutral"
            variant="subtle"
            :disabled="isDeactivating"
            @click="open = false"
          />
          <UButton
            label="Désactiver"
            color="error"
            icon="i-lucide-user-x"
            :loading="isDeactivating"
            @click="confirmDeactivate"
          />
        </div>
      </div>
    </template>
  </UModal>
</template>

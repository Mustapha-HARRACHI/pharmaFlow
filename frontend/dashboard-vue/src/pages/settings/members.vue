<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { useAuth } from '../../composables/useAuth'
import { ApiError } from '../../services/apiClient'
import { listUsers } from '../../services/usersApi'
import type { SystemUser } from '../../types'

const auth = useAuth()
const users = ref<SystemUser[]>([])
const isLoading = ref(false)
const loadError = ref('')
const accessDenied = ref(false)
const formOpen = ref(false)
const deleteOpen = ref(false)
const selectedUser = ref<SystemUser | null>(null)
let initialLoadStarted = false

const isAdmin = computed(() => auth.user.value?.role === 'admin')
const currentRoleLabel = computed(() =>
  auth.getRoleLabel(auth.user.value) || 'Rôle non renseigné'
)
const currentAccessLabel = computed(() => {
  const labels: Record<string, string> = {
    admin: 'Accès administrateur',
    complete: 'Accès métier complet',
    partial: 'Accès partiel'
  }
  const access = auth.user.value?.access_level
  return access ? labels[access] ?? access : 'Accès non renseigné'
})

function accessLabel(user: SystemUser): string {
  const labels: Record<string, string> = {
    admin: 'Accès administrateur',
    complete: 'Accès métier complet',
    partial: 'Accès partiel'
  }
  return labels[user.access_level] ?? user.access_level
}

function formatLastLogin(value: string | null): string {
  if (!value) return 'Jamais connecté'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Date indisponible'
  return new Intl.DateTimeFormat('fr-FR', {
    dateStyle: 'medium',
    timeStyle: 'short'
  }).format(date)
}

async function loadUsers(): Promise<void> {
  if (!isAdmin.value) return

  isLoading.value = true
  loadError.value = ''
  accessDenied.value = false
  try {
    users.value = await listUsers()
  } catch (error) {
    if (error instanceof ApiError && error.status === 403) {
      accessDenied.value = true
      loadError.value = 'Cette section est réservée aux administrateurs système.'
    } else {
      loadError.value = error instanceof Error
        ? error.message
        : 'Impossible de charger les utilisateurs.'
    }
  } finally {
    isLoading.value = false
  }
}

function openCreateModal(): void {
  selectedUser.value = null
  formOpen.value = true
}

function openEditModal(user: SystemUser): void {
  selectedUser.value = user
  formOpen.value = true
}

function openDeleteModal(user: SystemUser): void {
  selectedUser.value = user
  deleteOpen.value = true
}

function handleSaved(savedUser: SystemUser, mode: 'create' | 'edit'): void {
  if (mode === 'create') {
    users.value = [...users.value, savedUser]
  } else {
    users.value = users.value.map(user =>
      user.id_user === savedUser.id_user ? savedUser : user
    )
  }
  users.value.sort((left, right) => {
    const order: Record<string, number> = {
      admin: 1,
      chef_service: 2,
      assistant: 3
    }
    return (order[left.role] ?? 4) - (order[right.role] ?? 4)
      || left.username.localeCompare(right.username, 'fr')
  })
}

function handleDeleted(idUser: number): void {
  users.value = users.value.filter(user => user.id_user !== idUser)
}

watch(
  isAdmin,
  (admin) => {
    if (admin && !initialLoadStarted) {
      initialLoadStarted = true
      void loadUsers()
    }
  },
  { immediate: true }
)
</script>

<template>
  <div class="flex flex-col gap-6">
    <UPageCard
      title="Utilisateurs"
      description="Gérez les comptes autorisés à accéder à pharmaFlow."
      variant="naked"
      orientation="horizontal"
    >
      <UButton
        v-if="isAdmin"
        label="Ajouter un utilisateur"
        icon="i-lucide-user-plus"
        class="w-fit lg:ms-auto"
        @click="openCreateModal"
      />
    </UPageCard>

    <UAlert
      v-if="!isAdmin || accessDenied"
      color="warning"
      variant="subtle"
      icon="i-lucide-shield-alert"
      title="Accès réservé"
      description="Cette section est réservée aux administrateurs système."
    >
      <template #actions>
        <div class="flex flex-wrap gap-2">
          <UBadge color="neutral" variant="subtle">
            {{ currentRoleLabel }}
          </UBadge>
          <UBadge color="neutral" variant="outline">
            {{ currentAccessLabel }}
          </UBadge>
        </div>
      </template>
    </UAlert>

    <template v-else>
      <UCard v-if="isLoading">
        <div class="space-y-4">
          <USkeleton class="h-10 w-full" />
          <USkeleton v-for="index in 3" :key="index" class="h-20 w-full" />
        </div>
      </UCard>

      <UAlert
        v-else-if="loadError"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-alert"
        title="Impossible de charger les utilisateurs"
        :description="loadError"
      >
        <template #actions>
          <UButton
            label="Réessayer"
            color="error"
            variant="soft"
            icon="i-lucide-refresh-cw"
            @click="loadUsers"
          />
        </template>
      </UAlert>

      <UCard v-else-if="users.length === 0">
        <div class="flex flex-col items-center gap-3 py-8 text-center">
          <UIcon name="i-lucide-users" class="size-10 text-dimmed" />
          <div>
            <p class="font-medium text-highlighted">
              Aucun utilisateur
            </p>
            <p class="mt-1 text-sm text-muted">
              Ajoutez le premier compte utilisateur de l’application.
            </p>
          </div>
          <UButton
            label="Ajouter un utilisateur"
            icon="i-lucide-user-plus"
            @click="openCreateModal"
          />
        </div>
      </UCard>

      <UCard v-else :ui="{ body: 'p-0 sm:p-0' }">
        <div class="hidden grid-cols-[minmax(220px,2fr)_minmax(150px,1fr)_minmax(170px,1fr)_minmax(170px,1fr)_120px] gap-4 border-b border-default px-5 py-3 text-xs font-semibold uppercase tracking-wide text-muted lg:grid">
          <span>Utilisateur</span>
          <span>Rôle</span>
          <span>Accès</span>
          <span>Dernière connexion</span>
          <span class="text-end">Actions</span>
        </div>

        <ul class="divide-y divide-default">
          <li
            v-for="systemUser in users"
            :key="systemUser.id_user"
            class="grid gap-4 px-5 py-4 lg:grid-cols-[minmax(220px,2fr)_minmax(150px,1fr)_minmax(170px,1fr)_minmax(170px,1fr)_120px] lg:items-center"
          >
            <div class="flex min-w-0 items-center gap-3">
              <UAvatar
                v-bind="auth.getUserAvatar(systemUser)"
                size="md"
              />
              <div class="min-w-0">
                <p class="truncate font-medium text-highlighted">
                  {{ systemUser.username }}
                </p>
                <p class="truncate text-sm text-muted">
                  {{ systemUser.email }}
                </p>
              </div>
            </div>

            <div>
              <span class="mb-1 block text-xs text-muted lg:hidden">Rôle</span>
              <UBadge color="primary" variant="subtle">
                {{ systemUser.role_label }}
              </UBadge>
            </div>

            <div>
              <span class="mb-1 block text-xs text-muted lg:hidden">Accès</span>
              <span class="text-sm text-highlighted">
                {{ accessLabel(systemUser) }}
              </span>
            </div>

            <div>
              <span class="mb-1 block text-xs text-muted lg:hidden">Dernière connexion</span>
              <span class="text-sm text-highlighted">
                {{ formatLastLogin(systemUser.derniere_connexion) }}
              </span>
            </div>

            <div class="flex justify-end gap-1">
              <UButton
                icon="i-lucide-pencil"
                label="Modifier"
                color="neutral"
                variant="ghost"
                size="sm"
                @click="openEditModal(systemUser)"
              />
              <UButton
                icon="i-lucide-trash-2"
                color="error"
                variant="ghost"
                size="sm"
                aria-label="Supprimer l’utilisateur"
                :disabled="systemUser.id_user === auth.user.value?.id_user"
                :title="systemUser.id_user === auth.user.value?.id_user ? 'Vous ne pouvez pas supprimer votre propre compte.' : 'Supprimer'"
                @click="openDeleteModal(systemUser)"
              />
            </div>
          </li>
        </ul>
      </UCard>
    </template>

    <UserFormModal
      v-model:open="formOpen"
      :user="selectedUser"
      @saved="handleSaved"
    />
    <UserDeleteModal
      v-model:open="deleteOpen"
      :user="selectedUser"
      @deleted="handleDeleted"
    />
  </div>
</template>

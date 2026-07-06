<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { useAuth } from '../../composables/useAuth'
import { ApiError } from '../../services/apiClient'
import { listUsers } from '../../services/usersApi'
import type { SystemUser } from '../../types'
import {
  canAccessAdminUsers,
  canDeactivateUserTarget,
  canManageUserTarget,
  displayRoleLabel,
  normalizeRole
} from '../../utils/permissions'

const auth = useAuth()
const users = ref<SystemUser[]>([])
const isLoading = ref(false)
const loadError = ref('')
const accessDenied = ref(false)
const formOpen = ref(false)
const deleteOpen = ref(false)
const selectedUser = ref<SystemUser | null>(null)
let initialLoadStarted = false

const canAccessUsers = computed(() => canAccessAdminUsers(auth.user.value))
const currentRoleLabel = computed(() =>
  auth.getRoleLabel(auth.user.value) || 'Rôle non renseigné'
)
const currentAccessLabel = computed(() => {
  const labels: Record<string, string> = {
    admin: 'Accès administrateur',
    complete: 'Accès métier complet',
    partial: 'Accès partiel',
    readonly: 'Accès lecture seule'
  }
  const access = auth.user.value?.access_level
  return access ? labels[access] ?? access : 'Accès non renseigné'
})

function accessLabel(user: SystemUser): string {
  const labels: Record<string, string> = {
    admin: 'Accès administrateur',
    complete: 'Accès métier complet',
    partial: 'Accès partiel',
    readonly: 'Accès lecture seule'
  }
  return labels[user.access_level] ?? user.access_level
}

function statusLabel(user: SystemUser): string {
  return user.is_active ? 'Actif' : 'Inactif'
}

function canEditUser(user: SystemUser): boolean {
  return canManageUserTarget(auth.user.value, user)
}

function canDeactivateUser(user: SystemUser): boolean {
  return canDeactivateUserTarget(auth.user.value, user)
}

function disabledActionTitle(user: SystemUser): string {
  if (!user.is_active) return 'Ce compte est déjà désactivé.'
  if (user.username === 'admin_principal') return 'L’Administrateur SI principal est protégé.'
  if (user.id_user === auth.user.value?.id_user) return 'Vous ne pouvez pas désactiver votre propre compte.'
  return 'Action non autorisée pour ce rôle.'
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
  if (!canAccessUsers.value) return

  isLoading.value = true
  loadError.value = ''
  accessDenied.value = false
  try {
    users.value = await listUsers()
  } catch (error) {
    if (error instanceof ApiError && error.status === 403) {
      accessDenied.value = true
      loadError.value = 'Cette section est réservée aux rôles autorisés.'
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
      admin_si: 1,
      pharmacien_hospitalier: 2,
      preparateur: 3,
      responsable_logistique: 4
    }
    return (order[normalizeRole(left.role)] ?? 5) - (order[normalizeRole(right.role)] ?? 5)
      || left.username.localeCompare(right.username, 'fr')
  })
}

function handleDeleted(idUser: number): void {
  users.value = users.value.map(user =>
    user.id_user === idUser ? { ...user, is_active: false } : user
  )
}

watch(
  canAccessUsers,
  (canAccess) => {
    if (canAccess && !initialLoadStarted) {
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
      class="select-none"
    >
      <UButton
        v-if="canAccessUsers"
        label="Ajouter un utilisateur"
        icon="i-lucide-user-plus"
        class="w-fit lg:ms-auto"
        @click="openCreateModal"
      />
    </UPageCard>

    <UAlert
      v-if="!canAccessUsers || accessDenied"
      color="warning"
      variant="subtle"
      icon="i-lucide-shield-alert"
      title="Accès réservé"
      description="Cette section est réservée aux rôles autorisés à gérer les utilisateurs."
      class="select-none"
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
        <div class="hidden select-none grid-cols-[minmax(220px,2fr)_minmax(150px,1fr)_minmax(140px,0.8fr)_minmax(150px,1fr)_minmax(170px,1fr)_120px] gap-4 border-b border-default px-5 py-3 text-xs font-semibold uppercase tracking-wide text-muted lg:grid">
          <span>Utilisateur</span>
          <span>Rôle</span>
          <span>Statut</span>
          <span>Accès</span>
          <span>Dernière connexion</span>
          <span class="text-end">Actions</span>
        </div>

        <ul class="divide-y divide-default">
          <li
            v-for="systemUser in users"
            :key="systemUser.id_user"
            class="grid gap-4 px-5 py-4 lg:grid-cols-[minmax(220px,2fr)_minmax(150px,1fr)_minmax(140px,0.8fr)_minmax(150px,1fr)_minmax(170px,1fr)_120px] lg:items-center"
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
                {{ displayRoleLabel(systemUser) }}
              </UBadge>
            </div>

            <div>
              <span class="mb-1 block text-xs text-muted lg:hidden">Statut</span>
              <UBadge :color="systemUser.is_active ? 'success' : 'neutral'" variant="subtle">
                {{ statusLabel(systemUser) }}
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
                :disabled="!canEditUser(systemUser)"
                :title="canEditUser(systemUser) ? 'Modifier' : disabledActionTitle(systemUser)"
                @click="openEditModal(systemUser)"
              />
              <UButton
                icon="i-lucide-user-x"
                color="error"
                variant="ghost"
                size="sm"
                aria-label="Désactiver l’utilisateur"
                :disabled="!canDeactivateUser(systemUser)"
                :title="canDeactivateUser(systemUser) ? 'Désactiver' : disabledActionTitle(systemUser)"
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

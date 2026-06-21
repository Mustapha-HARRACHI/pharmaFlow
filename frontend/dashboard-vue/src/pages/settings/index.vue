<script setup lang="ts">
import { computed } from 'vue'

import { useAuth } from '../../composables/useAuth'

const auth = useAuth()
const user = computed(() => auth.user.value)
const avatar = computed(() => auth.getUserAvatar(user.value))
const roleLabel = computed(() => auth.getRoleLabel(user.value) || 'Rôle non renseigné')

const accessLabel = computed(() => {
  const labels: Record<string, string> = {
    admin: 'Accès administrateur',
    complete: 'Accès métier complet',
    partial: 'Accès partiel'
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
</script>

<template>
  <div class="flex flex-col gap-6">
    <UPageCard
      title="Profil"
      description="Informations du compte actuellement connecté à pharmaFlow."
      variant="naked"
    />

    <UAlert
      color="info"
      variant="subtle"
      icon="i-lucide-info"
      title="Profil en lecture seule"
      description="Les informations du profil proviennent du compte système. La modification du profil sera ajoutée ultérieurement."
    />

    <UPageCard variant="subtle">
      <div class="flex flex-col gap-5 sm:flex-row sm:items-center">
        <UAvatar v-bind="avatar" size="3xl" />

        <div class="min-w-0">
          <h2 class="truncate text-xl font-semibold text-highlighted">
            {{ user?.username || 'Utilisateur' }}
          </h2>
          <p class="truncate text-sm text-muted">
            {{ user?.email || 'Adresse e-mail non renseignée' }}
          </p>

          <div class="mt-3 flex flex-wrap gap-2">
            <UBadge color="primary" variant="subtle">
              {{ roleLabel }}
            </UBadge>
            <UBadge color="neutral" variant="subtle">
              {{ accessLabel }}
            </UBadge>
          </div>
        </div>
      </div>

      <USeparator />

      <dl class="grid gap-5 sm:grid-cols-2">
        <div>
          <dt class="text-sm font-medium text-muted">
            Nom d’utilisateur
          </dt>
          <dd class="mt-1 text-sm text-highlighted">
            {{ user?.username || 'Non renseigné' }}
          </dd>
        </div>

        <div>
          <dt class="text-sm font-medium text-muted">
            Adresse e-mail
          </dt>
          <dd class="mt-1 break-all text-sm text-highlighted">
            {{ user?.email || 'Non renseignée' }}
          </dd>
        </div>

        <div>
          <dt class="text-sm font-medium text-muted">
            Rôle
          </dt>
          <dd class="mt-1 text-sm text-highlighted">
            {{ roleLabel }}
          </dd>
        </div>

        <div>
          <dt class="text-sm font-medium text-muted">
            Niveau d’accès
          </dt>
          <dd class="mt-1 text-sm text-highlighted">
            {{ accessLabel }}
          </dd>
        </div>

        <div class="sm:col-span-2">
          <dt class="text-sm font-medium text-muted">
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

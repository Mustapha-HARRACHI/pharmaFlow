<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { useAuth } from '../../composables/useAuth'
import { ApiError } from '../../services/apiClient'
import { listAuditLogs } from '../../services/auditLogsApi'
import type { AuditLogItem } from '../../types'
import { canAccessTraceability } from '../../utils/permissions'

const PAGE_SIZE = 50

const auth = useAuth()
const logs = ref<AuditLogItem[]>([])
const total = ref(0)
const offset = ref(0)
const isLoading = ref(false)
const errorMessage = ref('')

const canAccess = computed(() => canAccessTraceability(auth.user.value))
const hasPrevious = computed(() => offset.value > 0)
const hasNext = computed(() => offset.value + PAGE_SIZE < total.value)
const rangeLabel = computed(() => {
  if (total.value === 0) return '0 entrée'
  const start = offset.value + 1
  const end = Math.min(offset.value + logs.value.length, total.value)
  return `${start}-${end} sur ${total.value}`
})

function formatDateTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Date indisponible'
  return new Intl.DateTimeFormat('fr-FR', {
    dateStyle: 'medium',
    timeStyle: 'medium'
  }).format(date)
}

function userLabel(log: AuditLogItem): string {
  if (log.user) return `${log.user.username} (${log.user.email})`
  return log.actor_label || 'Utilisateur supprimé/inconnu'
}

async function loadLogs(nextOffset = offset.value): Promise<void> {
  if (!canAccess.value) return

  isLoading.value = true
  errorMessage.value = ''
  try {
    const response = await listAuditLogs({
      limit: PAGE_SIZE,
      offset: nextOffset
    })
    logs.value = response.items
    total.value = response.total
    offset.value = response.offset
  } catch (error) {
    if (error instanceof ApiError && error.status === 403) {
      errorMessage.value = 'Action non autorisée pour ce rôle.'
    } else {
      errorMessage.value = error instanceof Error
        ? error.message
        : 'Impossible de charger la traçabilité.'
    }
  } finally {
    isLoading.value = false
  }
}

function previousPage(): void {
  if (!hasPrevious.value) return
  void loadLogs(Math.max(0, offset.value - PAGE_SIZE))
}

function nextPage(): void {
  if (!hasNext.value) return
  void loadLogs(offset.value + PAGE_SIZE)
}

onMounted(() => {
  void loadLogs()
})
</script>

<template>
  <div class="flex flex-col gap-6">
    <UPageCard
      title="Traçabilité"
      description="Consultez les actions enregistrées dans le journal d’audit."
      variant="naked"
      orientation="horizontal"
      class="select-none"
    >
      <UButton
        v-if="canAccess"
        label="Actualiser"
        icon="i-lucide-refresh-cw"
        color="neutral"
        variant="outline"
        :loading="isLoading"
        class="w-fit lg:ms-auto"
        @click="loadLogs()"
      />
    </UPageCard>

    <UAlert
      v-if="!canAccess"
      color="warning"
      variant="subtle"
      icon="i-lucide-shield-alert"
      title="Accès refusé"
      description="La traçabilité est réservée à l’Administrateur SI."
      class="select-none"
    />

    <template v-else>
      <UAlert
        v-if="errorMessage"
        color="error"
        variant="subtle"
        icon="i-lucide-circle-alert"
        title="Chargement impossible"
        :description="errorMessage"
        class="select-none"
      />

      <UCard v-if="isLoading">
        <div class="space-y-4">
          <USkeleton class="h-10 w-full" />
          <USkeleton v-for="index in 5" :key="index" class="h-14 w-full" />
        </div>
      </UCard>

      <UCard v-else-if="logs.length === 0 && !errorMessage">
        <div class="flex flex-col items-center gap-3 py-8 text-center">
          <UIcon name="i-lucide-clipboard-list" class="size-10 text-dimmed" />
          <div>
            <p class="font-medium text-highlighted">Aucun log d’audit</p>
            <p class="mt-1 text-sm text-muted">Aucune action n’a encore été enregistrée.</p>
          </div>
        </div>
      </UCard>

      <UCard v-else :ui="{ body: 'p-0 sm:p-0' }">
        <div class="overflow-x-auto">
          <table class="min-w-full table-fixed border-separate border-spacing-0 text-sm">
            <thead class="select-none bg-elevated/40">
              <tr class="text-left text-toned">
                <th class="w-28 border-b border-default px-4 py-3 font-semibold">Audit</th>
                <th class="w-52 border-b border-default px-4 py-3 font-semibold">Date / heure</th>
                <th class="w-72 border-b border-default px-4 py-3 font-semibold">Utilisateur</th>
                <th class="border-b border-default px-4 py-3 font-semibold">Action</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="log in logs"
                :key="log.id_audit"
                class="transition-colors hover:bg-elevated/30"
              >
                <td class="border-b border-default px-4 py-3 font-medium text-highlighted">
                  #{{ log.id_audit }}
                </td>
                <td class="border-b border-default px-4 py-3 text-toned">
                  {{ formatDateTime(log.date_action) }}
                </td>
                <td class="border-b border-default px-4 py-3 text-toned">
                  {{ userLabel(log) }}
                </td>
                <td class="border-b border-default px-4 py-3">
                  <code class="whitespace-pre-wrap break-words rounded bg-muted px-1.5 py-0.5 text-xs text-highlighted">
                    {{ log.action }}
                  </code>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="flex flex-wrap items-center justify-between gap-3 border-t border-default px-4 py-3">
          <p class="text-sm text-muted">{{ rangeLabel }}</p>
          <div class="flex gap-2">
            <UButton
              label="Précédent"
              icon="i-lucide-chevron-left"
              color="neutral"
              variant="outline"
              :disabled="!hasPrevious || isLoading"
              @click="previousPage"
            />
            <UButton
              label="Suivant"
              trailing-icon="i-lucide-chevron-right"
              color="neutral"
              variant="outline"
              :disabled="!hasNext || isLoading"
              @click="nextPage"
            />
          </div>
        </div>
      </UCard>
    </template>
  </div>
</template>

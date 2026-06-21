<script setup lang="ts">
import { computed } from 'vue'

import { useAuth } from '../../composables/useAuth'

const auth = useAuth()

const role = computed(() => auth.user.value?.role ?? '')
const isAdmin = computed(() => role.value === 'admin')
const isAssistant = computed(() => role.value === 'assistant')
const roleLabel = computed(() =>
  auth.getRoleLabel(auth.user.value) || 'Utilisateur authentifié'
)

const accessDescription = computed(() => {
  if (isAdmin.value) {
    return 'Vous consultez la configuration métier en lecture seule. Les réglages globaux seront activés après l’ajout d’une API backend dédiée.'
  }
  if (isAssistant.value) {
    return 'Votre profil dispose d’une consultation limitée. Aucun paramètre métier global n’est modifiable depuis cette page.'
  }

  return 'Votre profil peut consulter ces informations en lecture seule. Les modifications globales seront gérées dans une prochaine version backend.'
})

const configurationSections = [
  {
    title: 'Prévision',
    icon: 'i-lucide-chart-no-axes-combined',
    rows: [
      ['Famille prévisionnable actuelle', '900 — Médicaments'],
      ['Horizon de prévision', 'Selon le modèle et la vue'],
      ['Règles de calcul', 'Gérées actuellement par la logique backend et les modèles de prévision']
    ]
  },
  {
    title: 'Risques de rupture',
    icon: 'i-lucide-triangle-alert',
    rows: [
      ['Source du risque', 'Stock disponible et prévisions en cache'],
      ['Seuils métier', 'Non exposés à la modification dans cette version'],
      ['Interprétation', 'Les priorités affichées proviennent du tableau de bord et des calculs backend existants']
    ]
  },
  {
    title: 'Péremption',
    icon: 'i-lucide-calendar-clock',
    rows: [
      ['Niveau critique affiché dans les notifications', '70 %'],
      ['Horizon de péremption proche affiché', '30 jours'],
      ['Portée', 'Valeurs d’affichage et de notification, non centralisées comme paramètres de calcul backend']
    ]
  },
  {
    title: 'Tableau de bord',
    icon: 'i-lucide-layout-dashboard',
    rows: [
      ['Articles prioritaires', 'Dérivés de la synthèse du tableau de bord'],
      ['Résumé des notifications', 'Construit à partir des risques, prévisions et indicateurs de qualité des données'],
      ['Limites de priorité', 'Non modifiables depuis l’interface à ce stade']
    ]
  },
  {
    title: 'Sécurité',
    icon: 'i-lucide-shield-check',
    rows: [
      ['Routes métier', 'Protégées pour les utilisateurs authentifiés'],
      ['Gestion des utilisateurs', 'Réservée aux administrateurs'],
      ['Paramètres sensibles', 'Aucun secret, mot de passe ou jeton n’est stocké dans cette page']
    ]
  }
]
</script>

<template>
  <div class="flex flex-col gap-6">
    <UPageCard
      title="Configuration"
      description="Vue informative des paramètres métier actuellement utilisés par pharmaFlow."
      variant="naked"
    />

    <UAlert
      color="info"
      variant="subtle"
      icon="i-lucide-info"
      title="Configuration en lecture seule"
      description="Les paramètres métier globaux seront centralisés dans une prochaine version backend. Les valeurs affichées ici sont informatives et ne modifient pas les calculs."
    >
      <template #actions>
        <UBadge color="neutral" variant="subtle">
          {{ roleLabel }}
        </UBadge>
      </template>
    </UAlert>

    <UAlert
      :color="isAdmin ? 'primary' : 'neutral'"
      variant="subtle"
      :icon="isAdmin ? 'i-lucide-shield-check' : 'i-lucide-eye'"
      title="Droits de consultation"
      :description="accessDescription"
    />

    <div class="grid gap-4 lg:grid-cols-2">
      <UPageCard
        v-for="section in configurationSections"
        :key="section.title"
        :title="section.title"
        :icon="section.icon"
        variant="subtle"
      >
        <dl class="space-y-4">
          <div
            v-for="[label, value] in section.rows"
            :key="label"
            class="grid gap-1 sm:grid-cols-[180px_minmax(0,1fr)] sm:gap-4"
          >
            <dt class="text-sm font-medium text-muted">
              {{ label }}
            </dt>
            <dd class="text-sm leading-6 text-highlighted">
              {{ value }}
            </dd>
          </div>
        </dl>
      </UPageCard>
    </div>
  </div>
</template>

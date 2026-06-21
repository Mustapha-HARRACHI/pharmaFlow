<script setup lang="ts">
import { computed } from 'vue'
import type { DropdownMenuItem } from '@nuxt/ui'
import { useColorMode } from '@vueuse/core'
import { useRouter } from 'vue-router'

import { useAuth } from '../composables/useAuth'

defineProps<{
  collapsed?: boolean
}>()

type ColorOption = {
  value: string
  label: string
  hex: string
}

type ThemeDropdownItem = DropdownMenuItem & {
  colorHex?: string
}

const colorMode = useColorMode()
const appConfig = useAppConfig()
const router = useRouter()
const auth = useAuth()

const colors: ColorOption[] = [
  { value: 'red', label: 'Rouge', hex: '#ef4444' },
  { value: 'orange', label: 'Orange', hex: '#f97316' },
  { value: 'amber', label: 'Ambre', hex: '#f59e0b' },
  { value: 'yellow', label: 'Jaune', hex: '#eab308' },
  { value: 'lime', label: 'Citron vert', hex: '#84cc16' },
  { value: 'green', label: 'Vert', hex: '#22c55e' },
  { value: 'emerald', label: '\u00C9meraude', hex: '#10b981' },
  { value: 'teal', label: 'Bleu-vert', hex: '#14b8a6' },
  { value: 'cyan', label: 'Cyan', hex: '#06b6d4' },
  { value: 'sky', label: 'Bleu ciel', hex: '#0ea5e9' },
  { value: 'blue', label: 'Bleu', hex: '#3b82f6' },
  { value: 'indigo', label: 'Indigo', hex: '#6366f1' },
  { value: 'violet', label: 'Violet', hex: '#8b5cf6' },
  { value: 'purple', label: 'Pourpre', hex: '#a855f7' },
  { value: 'fuchsia', label: 'Fuchsia', hex: '#d946ef' },
  { value: 'pink', label: 'Rose', hex: '#ec4899' },
  { value: 'rose', label: 'Rose vif', hex: '#f43f5e' }
]

const neutrals: ColorOption[] = [
  { value: 'slate', label: 'Ardoise', hex: '#64748b' },
  { value: 'gray', label: 'Gris', hex: '#6b7280' },
  { value: 'zinc', label: 'Zinc', hex: '#71717a' },
  { value: 'neutral', label: 'Neutre', hex: '#737373' },
  { value: 'stone', label: 'Pierre', hex: '#78716c' }
]

const authenticatedUser = computed(() => auth.user.value)
const avatar = computed(() => auth.getUserAvatar(authenticatedUser.value))
const username = computed(() => authenticatedUser.value?.username || 'Utilisateur')
const email = computed(() => authenticatedUser.value?.email || '')
const roleLabel = computed(() => auth.getRoleLabel(authenticatedUser.value))

async function handleLogout(): Promise<void> {
  await auth.logout()
  await router.replace('/login')
}

// Couleur par défaut de l'application.
// Si l'ancien thème est encore "sky", on le remplace par "emerald".
if (appConfig.ui.colors.primary === 'sky') {
  appConfig.ui.colors.primary = 'emerald'
}

const currentPrimaryColor = computed(() => {
  return colors.find(color => color.value === appConfig.ui.colors.primary)
})

const currentNeutralColor = computed(() => {
  return neutrals.find(color => color.value === appConfig.ui.colors.neutral)
})

const items = computed<DropdownMenuItem[][]>(() => ([[{
  type: 'label',
  label: username.value,
  avatar: avatar.value
}, {
  type: 'label',
  label: email.value || roleLabel.value,
  icon: 'i-lucide-mail'
}, {
  type: 'label',
  label: roleLabel.value,
  icon: 'i-lucide-shield-check'
}], [{
  label: 'Profil',
  icon: 'i-lucide-user-round',
  to: '/settings'
}, {
  label: 'Param\u00E8tres',
  icon: 'i-lucide-settings',
  to: '/settings'
}, {
  label: 'Th\u00E8me',
  icon: 'i-lucide-palette',
  children: [{
    label: 'Couleur principale',
    slot: 'color',
    colorHex: currentPrimaryColor.value?.hex,
    content: {
      align: 'center',
      collisionPadding: 16
    },
    children: colors.map(color => ({
      label: color.label,
      slot: 'color',
      colorHex: color.hex,
      checked: appConfig.ui.colors.primary === color.value,
      type: 'checkbox',
      onSelect: (e) => {
        e.preventDefault()
        appConfig.ui.colors.primary = color.value
      }
    }))
  }, {
    label: 'Couleur neutre',
    slot: 'color',
    colorHex: currentNeutralColor.value?.hex,
    content: {
      align: 'end',
      collisionPadding: 16
    },
    children: neutrals.map(color => ({
      label: color.label,
      slot: 'color',
      colorHex: color.hex,
      type: 'checkbox',
      checked: appConfig.ui.colors.neutral === color.value,
      onSelect: (e) => {
        e.preventDefault()
        appConfig.ui.colors.neutral = color.value
      }
    }))
  }]
}, {
  label: 'Apparence',
  icon: 'i-lucide-sun-moon',
  children: [{
    label: 'Clair',
    icon: 'i-lucide-sun',
    type: 'checkbox',
    checked: colorMode.value === 'light',
    onSelect(e: Event) {
      e.preventDefault()
      colorMode.value = 'light'
    }
  }, {
    label: 'Sombre',
    icon: 'i-lucide-moon',
    type: 'checkbox',
    checked: colorMode.value === 'dark',
    onUpdateChecked(checked: boolean) {
      if (checked) {
        colorMode.value = 'dark'
      }
    },
    onSelect(e: Event) {
      e.preventDefault()
    }
  }]
}], [{
  label: 'Guide d\u2019utilisation',
  icon: 'i-lucide-book-open',
  to: 'https://ui.nuxt.com/docs/getting-started/installation/vue',
  target: '_blank'
}, {
  label: 'D\u00E9p\u00F4t GitHub',
  icon: 'simple-icons:github',
  to: 'https://github.com/nuxt-ui-templates/dashboard-vue',
  target: '_blank'
}], [{
  label: 'D\u00E9connexion',
  icon: 'i-lucide-log-out',
  color: 'error',
  onSelect: () => {
    void handleLogout()
  }
}]]))
</script>

<template>
  <UDropdownMenu
    :items="items"
    :content="{ align: 'center', collisionPadding: 12 }"
    :ui="{ content: collapsed ? 'w-48' : 'w-(--reka-dropdown-menu-trigger-width)' }"
  >
    <button
      type="button"
      class="flex w-full items-center gap-3 rounded-lg p-2 text-left transition-colors hover:bg-elevated data-[state=open]:bg-elevated"
      :class="collapsed ? 'justify-center' : ''"
      :aria-label="`Menu de ${username}`"
    >
      <UAvatar v-bind="avatar" size="md" />

      <span v-if="!collapsed" class="min-w-0 flex-1">
        <span class="block truncate text-sm font-semibold text-highlighted">
          {{ username }}
        </span>
        <span class="block truncate text-xs text-muted">
          {{ roleLabel }}
        </span>
      </span>

      <UIcon
        v-if="!collapsed"
        name="i-lucide-chevrons-up-down"
        class="size-4 shrink-0 text-dimmed"
      />
    </button>

    <template #color-leading="{ item }">
      <div class="inline-flex items-center justify-center shrink-0 size-5">
        <span
          class="size-2.5 rounded-full ring ring-default"
          :style="{
            backgroundColor: (item as ThemeDropdownItem).colorHex || 'var(--ui-primary)'
          }"
        />
      </div>
    </template>
  </UDropdownMenu>
</template>

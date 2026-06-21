import { computed, ref } from 'vue'
import type { AvatarProps } from '@nuxt/ui'

import chefPharmacieAvatar from '../assets/images/profile-avatar.png'
import type { AuthUser } from '../types'
import {
  getMe as getMeRequest,
  login as loginRequest,
  logout as logoutRequest
} from '../services/authApi'
import {
  ApiError,
  AUTH_TOKEN_STORAGE_KEY,
  getStoredAuthToken,
  setUnauthorizedHandler
} from '../services/apiClient'

export const AUTH_UNAUTHORIZED_EVENT = 'pharmaflow:auth:unauthorized'

const user = ref<AuthUser | null>(null)
const token = ref<string | null>(getStoredAuthToken())
const isLoading = ref(false)
const error = ref('')

let initializationPromise: Promise<void> | null = null
let isInitialized = false

function clearStoredToken(): void {
  if (typeof window === 'undefined') return

  window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY)
  window.sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY)
}

function persistToken(value: string, keepSessionActive: boolean): void {
  if (typeof window === 'undefined') return

  clearStoredToken()
  const storage = keepSessionActive
    ? window.localStorage
    : window.sessionStorage
  storage.setItem(AUTH_TOKEN_STORAGE_KEY, value)
}

function clearAuth(): void {
  clearStoredToken()
  token.value = null
  user.value = null
}

function notifyUnauthorized(): void {
  clearAuth()
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(AUTH_UNAUTHORIZED_EVENT))
  }
}

setUnauthorizedHandler(notifyUnauthorized)

function normalizeAuthError(cause: unknown): string {
  if (cause instanceof ApiError && cause.status === 401) {
    return 'Identifiants incorrects'
  }
  if (cause instanceof Error) return cause.message
  return 'Une erreur est survenue. Veuillez réessayer.'
}

async function login(
  identifier: string,
  password: string,
  keepSessionActive: boolean
): Promise<void> {
  isLoading.value = true
  error.value = ''

  try {
    const response = await loginRequest({ identifier, password })
    persistToken(response.access_token, keepSessionActive)
    token.value = response.access_token
    user.value = response.user
    isInitialized = true
  } catch (cause) {
    clearAuth()
    error.value = normalizeAuthError(cause)
    throw cause
  } finally {
    isLoading.value = false
  }
}

async function loadCurrentUser(): Promise<void> {
  const storedToken = getStoredAuthToken()
  token.value = storedToken

  if (!storedToken) {
    user.value = null
    return
  }

  isLoading.value = true
  error.value = ''
  try {
    user.value = await getMeRequest()
  } catch (cause) {
    clearAuth()
    error.value = cause instanceof ApiError && cause.status === 401
      ? ''
      : normalizeAuthError(cause)
  } finally {
    isLoading.value = false
  }
}

async function initializeAuth(): Promise<void> {
  if (isInitialized) return
  if (initializationPromise) return initializationPromise

  initializationPromise = loadCurrentUser().finally(() => {
    isInitialized = true
    initializationPromise = null
  })
  return initializationPromise
}

async function logout(): Promise<void> {
  isLoading.value = true
  error.value = ''
  try {
    if (token.value) {
      await logoutRequest()
    }
  } catch {
    // Logout remains successful locally even if the stateless endpoint is unavailable.
  } finally {
    clearAuth()
    isLoading.value = false
  }
}

function getRoleLabel(target: AuthUser | null = user.value): string {
  return target?.role_label || target?.role || ''
}

function getAccessLabel(target: AuthUser | null = user.value): string {
  const labels: Record<string, string> = {
    admin: 'Accès administrateur',
    complete: 'Accès complet',
    partial: 'Accès partiel'
  }
  return target ? labels[target.access_level] ?? target.access_level : ''
}

function getUserInitials(target: AuthUser | null = user.value): string {
  if (!target?.username) return 'PF'

  const parts = target.username
    .split(/[_\s.-]+/)
    .filter(Boolean)
    .slice(0, 2)

  return parts.map(part => part.charAt(0).toUpperCase()).join('') || 'PF'
}

function getUserAvatar(target: AuthUser | null = user.value): AvatarProps {
  if (target?.username === 'chef_pharmacie') {
    return {
      src: chefPharmacieAvatar,
      alt: target.username
    }
  }

  return {
    text: getUserInitials(target),
    alt: target?.username || 'Utilisateur pharmaFlow'
  }
}

export function useAuth() {
  return {
    user,
    token,
    isAuthenticated: computed(() => Boolean(token.value && user.value)),
    isLoading,
    error,
    login,
    loadCurrentUser,
    initializeAuth,
    logout,
    clearAuth,
    getRoleLabel,
    getAccessLabel,
    getUserInitials,
    getUserAvatar
  }
}

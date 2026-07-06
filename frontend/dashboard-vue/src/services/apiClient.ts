export const AUTH_TOKEN_STORAGE_KEY = 'pharmaflow:auth:token:v1'

type UnauthorizedHandler = () => void
export type AuthTokenStorageMode = 'local' | 'session'

let unauthorizedHandler: UnauthorizedHandler | null = null

export class ApiError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function setUnauthorizedHandler(handler: UnauthorizedHandler): void {
  unauthorizedHandler = handler
}

export function getStoredAuthToken(): string | null {
  if (typeof window === 'undefined') return null

  const sessionToken = window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY)
  const localToken = window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY)

  if (sessionToken && localToken) {
    window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY)
    return sessionToken
  }

  return sessionToken ?? localToken
}

export function getStoredAuthTokenMode(): AuthTokenStorageMode | null {
  if (typeof window === 'undefined') return null

  const token = getStoredAuthToken()
  if (!token) return null

  return window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY) === token
    ? 'session'
    : 'local'
}

export function resolveApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim()
  if (configured) return configured.replace(/\/+$/, '')

  if (typeof window === 'undefined') return 'http://localhost:8000'

  const protocol = window.location.protocol || 'http:'
  const host = window.location.hostname || 'localhost'
  return `${protocol}//${host}:8000`
}

const API_BASE_URL = resolveApiBaseUrl()

function buildUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const payload = await response.clone().json() as {
      detail?: string
      errors?: string[]
    }
    if (payload.detail) return payload.detail
    if (payload.errors?.length) return payload.errors.join(' ')
  } catch {
    // Fall through to the response text or HTTP status message.
  }

  const fallbackText = await response.text()
  if (fallbackText) return fallbackText
  return `La requête a échoué avec le statut ${response.status}.`
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const headers = new Headers(init.headers)
  const token = getStoredAuthToken()

  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  let response: Response
  try {
    response = await fetch(buildUrl(path), {
      ...init,
      headers
    })
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Impossible de joindre l'API à l'adresse ${API_BASE_URL}. Vérifiez que le backend est démarré et que CORS est configuré.`
      )
    }
    throw error
  }

  if (!response.ok) {
    const message = await parseErrorMessage(response)
    if (response.status === 401 && token) {
      unauthorizedHandler?.()
    }
    throw new ApiError(message, response.status)
  }

  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

import type { ImportClass, ImportExecutionResponse } from '../types'

function resolveApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim()
  if (configured) return configured.replace(/\/+$/, '')

  // Fallback for LAN/dev: keep current host, use backend port 8000.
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
    const payload = await response.json() as { detail?: string; errors?: string[] }
    if (payload?.detail) return payload.detail
    if (payload?.errors?.length) return payload.errors.join(' ')
  } catch {
    // ignore parsing failure and fallback to text/status
  }

  const fallbackText = await response.text()
  if (fallbackText) return fallbackText
  return `Request failed with status ${response.status}`
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(buildUrl(path), init)
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(`Unable to reach API at ${API_BASE_URL}. Verify backend is running and CORS is configured.`)
    }
    throw error
  }
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response))
  }
  return response.json() as Promise<T>
}

export async function importArticlesFile(file: File): Promise<ImportExecutionResponse> {
  return importFile('articles', file)
}

export async function importConsommationsFile(file: File): Promise<ImportExecutionResponse> {
  return importFile('consommations', file)
}

export async function importFile(importClass: ImportClass, file: File): Promise<ImportExecutionResponse> {
  const formData = new FormData()
  formData.append('file', file)

  const endpoint = importClass === 'articles'
    ? '/api/v1/imports/articles'
    : '/api/v1/imports/consommations'

  return requestJson<ImportExecutionResponse>(endpoint, {
    method: 'POST',
    body: formData
  })
}

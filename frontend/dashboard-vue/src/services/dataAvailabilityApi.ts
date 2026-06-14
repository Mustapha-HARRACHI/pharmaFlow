import type { DataAvailabilityResponse } from '../types'

function resolveApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim()
  if (configured) return configured.replace(/\/+$/, '')

  const protocol = window.location.protocol || 'http:'
  const host = window.location.hostname || 'localhost'
  return `${protocol}//${host}:8000`
}

const API_BASE_URL = resolveApiBaseUrl()

function buildUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
}

async function requestJson<T>(path: string): Promise<T> {
  let response: Response
  try {
    response = await fetch(buildUrl(path))
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(`Impossible de joindre l'API à l'adresse ${API_BASE_URL}.`)
    }
    throw error
  }
  if (!response.ok) {
    throw new Error(`La requête a échoué avec le statut ${response.status}.`)
  }
  return response.json() as Promise<T>
}

export async function getDataAvailability(): Promise<DataAvailabilityResponse> {
  return requestJson<DataAvailabilityResponse>('/api/v1/data-availability')
}

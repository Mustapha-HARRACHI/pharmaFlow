import type { RiskEvaluateParams, RiskEvaluateResponse } from '../types'

export type {
  RiskArticleItem,
  RiskCalculationStatus,
  RiskCommercialLine,
  RiskCoverageStatus,
  RiskEvaluateParams,
  RiskEvaluateResponse,
  RiskExpirySummary,
  RiskForecastInfo,
  RiskForecastStatus,
  RiskLevel,
  RiskSortBy,
  RiskSortDirection,
  RiskShortageInfo,
  RiskTraditionalInfo
} from '../types'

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
  return `La requête a échoué avec le statut ${response.status}.`
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(buildUrl(path), init)
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(`Impossible de joindre l'API à l'adresse ${API_BASE_URL}. Vérifiez que le backend est démarré et que CORS est configuré.`)
    }
    throw error
  }
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response))
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export async function evaluateRisks(
  params: RiskEvaluateParams = {}
): Promise<RiskEvaluateResponse> {
  const queryParams = new URLSearchParams()
  if (params.page != null) queryParams.set('page', String(params.page))
  if (params.page_size != null) queryParams.set('page_size', String(params.page_size))
  if (params.search?.trim()) queryParams.set('search', params.search.trim())
  if (params.sort_by) queryParams.set('sort_by', params.sort_by)
  if (params.sort_dir) queryParams.set('sort_dir', params.sort_dir)

  const query = queryParams.toString()
  return requestJson<RiskEvaluateResponse>(
    `/api/v1/risks/evaluate${query ? `?${query}` : ''}`,
    { method: 'POST' }
  )
}

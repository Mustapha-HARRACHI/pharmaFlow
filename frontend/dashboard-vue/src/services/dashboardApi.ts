import type { DashboardOverviewResponse } from '../types'

export type {
  DashboardCharts,
  DashboardConsumption,
  DashboardExpiryHorizons,
  DashboardExpiryPriorityItem,
  DashboardExpiryRiskCounts,
  DashboardForecasting,
  DashboardInventory,
  DashboardMonthlyConsumptionPoint,
  DashboardOverviewResponse,
  DashboardPriorityItems,
  DashboardRiskCoverage,
  DashboardRiskLevel,
  DashboardRiskLevelCounts,
  DashboardRisks,
  DashboardShortagePriorityItem,
  DashboardStatus,
  DashboardStockByDepotItem,
  DashboardTopStockValueItem
} from '../types'

function resolveApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim()
  if (configured) return configured.replace(/\/+$/, '')

  const protocol = window.location.protocol || 'http:'
  const host = window.location.hostname || 'localhost'
  return `${protocol}//${host}:8000`
}

const API_BASE_URL = resolveApiBaseUrl()
let pendingDashboardOverviewRequest: Promise<DashboardOverviewResponse> | null = null

function buildUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const payload = await response.json() as { detail?: string, errors?: string[] }
    if (payload?.detail) return payload.detail
    if (payload?.errors?.length) return payload.errors.join(' ')
  } catch {
    // Ignore parsing failure and fall back to text/status.
  }

  const fallbackText = await response.text()
  if (fallbackText) return fallbackText
  return `La requête a échoué avec le statut ${response.status}.`
}

async function requestJson<T>(path: string): Promise<T> {
  let response: Response
  try {
    response = await fetch(buildUrl(path))
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(`Impossible de joindre l'API à l'adresse ${API_BASE_URL}. Vérifiez que le backend est démarré et que CORS est configuré.`)
    }
    throw error
  }

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response))
  }

  return response.json() as Promise<T>
}

export async function getDashboardOverview(): Promise<DashboardOverviewResponse> {
  if (pendingDashboardOverviewRequest) {
    return pendingDashboardOverviewRequest
  }

  pendingDashboardOverviewRequest = requestJson<DashboardOverviewResponse>(
    '/api/v1/dashboard/overview'
  )

  try {
    return await pendingDashboardOverviewRequest
  } finally {
    pendingDashboardOverviewRequest = null
  }
}

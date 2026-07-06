import type {
  DashboardDetailKind,
  DashboardDetailResponse,
  DashboardOverviewResponse
} from '../types'
import { apiRequest, getStoredAuthToken, resolveApiBaseUrl } from './apiClient'

export type {
  DashboardCharts,
  DashboardConsumption,
  DashboardCoveredSummary,
  DashboardDetailKind,
  DashboardDetailResponse,
  DashboardDetailLists,
  DashboardDetailRow,
  DashboardDistributionPoint,
  DashboardExpiryHorizonDetailItem,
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
  DashboardTopConsumptionValueItem,
  DashboardTopStockValueItem
} from '../types'

let pendingDashboardOverviewRequest: Promise<DashboardOverviewResponse> | null = null

export async function getDashboardOverview(): Promise<DashboardOverviewResponse> {
  if (pendingDashboardOverviewRequest) {
    return pendingDashboardOverviewRequest
  }

  pendingDashboardOverviewRequest = apiRequest<DashboardOverviewResponse>(
    '/api/v1/dashboard/overview'
  )

  try {
    return await pendingDashboardOverviewRequest
  } finally {
    pendingDashboardOverviewRequest = null
  }
}

export async function getDashboardDetail(kind: DashboardDetailKind): Promise<DashboardDetailResponse> {
  return apiRequest<DashboardDetailResponse>(
    `/api/v1/dashboard/details/${kind}`
  )
}

export async function downloadDatabaseXlsxExport(): Promise<{ blob: Blob, filename: string }> {
  const headers = new Headers()
  const token = getStoredAuthToken()
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  const response = await fetch(`${resolveApiBaseUrl()}/api/v1/exports/database-xlsx`, {
    headers
  })

  if (!response.ok) {
    let message = `La requête a échoué avec le statut ${response.status}.`
    try {
      const payload = await response.clone().json() as { detail?: string }
      if (payload.detail) message = payload.detail
    } catch {
      const text = await response.text()
      if (text) message = text
    }
    throw new Error(message)
  }

  const disposition = response.headers.get('content-disposition') || ''
  const filename = disposition.match(/filename="?([^"]+)"?/)?.[1] || 'pharmaflow_export.xlsx'
  return {
    blob: await response.blob(),
    filename
  }
}

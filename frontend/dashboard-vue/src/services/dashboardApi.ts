import type {
  DashboardCoverageGenerationResponse,
  DashboardDetailKind,
  DashboardDetailResponse,
  DashboardOverviewResponse
} from '../types'
import { apiRequest } from './apiClient'

export type {
  DashboardCharts,
  DashboardConsumption,
  DashboardCoverageGenerationResponse,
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

export async function generateNextDashboardCoverage(): Promise<DashboardCoverageGenerationResponse> {
  return apiRequest<DashboardCoverageGenerationResponse>(
    '/api/v1/dashboard/coverage/generate-next',
    { method: 'POST' }
  )
}

export async function getDashboardDetail(kind: DashboardDetailKind): Promise<DashboardDetailResponse> {
  return apiRequest<DashboardDetailResponse>(
    `/api/v1/dashboard/details/${kind}`
  )
}

import type { DashboardOverviewResponse } from '../types'
import { apiRequest } from './apiClient'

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

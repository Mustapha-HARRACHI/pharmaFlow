import type {
  RiskCoverageStatusResponse,
  RiskEvaluateParams,
  RiskEvaluateResponse
} from '../types'
import { apiRequest } from './apiClient'

export type {
  RiskArticleItem,
  RiskCacheStatus,
  RiskCalculationStatus,
  RiskCommercialLine,
  RiskCoverageStatusResponse,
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
  return apiRequest<RiskEvaluateResponse>(
    `/api/v1/risks/evaluate${query ? `?${query}` : ''}`,
    { method: 'POST' }
  )
}

export async function getRiskCoverageStatus(options: { retry?: boolean } = {}): Promise<RiskCoverageStatusResponse> {
  const queryParams = new URLSearchParams()
  if (options.retry) queryParams.set('retry', 'true')
  const query = queryParams.toString()
  return apiRequest<RiskCoverageStatusResponse>(
    `/api/v1/risks/coverage-status${query ? `?${query}` : ''}`
  )
}

import type { AuditLogListResponse } from '../types'
import { apiRequest } from './apiClient'

export interface ListAuditLogsParams {
  limit?: number
  offset?: number
}

export function listAuditLogs(params: ListAuditLogsParams = {}): Promise<AuditLogListResponse> {
  const query = new URLSearchParams()
  if (params.limit != null) query.set('limit', String(params.limit))
  if (params.offset != null) query.set('offset', String(params.offset))

  return apiRequest<AuditLogListResponse>(`/api/v1/audit-logs${query.size ? `?${query}` : ''}`)
}

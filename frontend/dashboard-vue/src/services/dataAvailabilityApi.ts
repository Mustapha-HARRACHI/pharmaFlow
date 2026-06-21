import type { DataAvailabilityResponse } from '../types'
import { apiRequest } from './apiClient'

export async function getDataAvailability(): Promise<DataAvailabilityResponse> {
  return apiRequest<DataAvailabilityResponse>('/api/v1/data-availability')
}

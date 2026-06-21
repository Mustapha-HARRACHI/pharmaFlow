import type {
  AppConfiguration,
  UpdateAppConfigurationRequest
} from '../types'
import { apiRequest } from './apiClient'

export function getAppConfiguration(): Promise<AppConfiguration> {
  return apiRequest<AppConfiguration>('/api/v1/settings/configuration')
}

export function updateAppConfiguration(
  payload: UpdateAppConfigurationRequest
): Promise<AppConfiguration> {
  return apiRequest<AppConfiguration>('/api/v1/settings/configuration', {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(payload)
  })
}

import type {
  AuthLoginRequest,
  AuthLoginResponse,
  AuthUser
} from '../types'
import { apiRequest } from './apiClient'

export function login(payload: AuthLoginRequest): Promise<AuthLoginResponse> {
  return apiRequest<AuthLoginResponse>('/api/v1/auth/login', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(payload)
  })
}

export function getMe(): Promise<AuthUser> {
  return apiRequest<AuthUser>('/api/v1/auth/me')
}

export function logout(): Promise<void> {
  return apiRequest<void>('/api/v1/auth/logout', {
    method: 'POST'
  })
}

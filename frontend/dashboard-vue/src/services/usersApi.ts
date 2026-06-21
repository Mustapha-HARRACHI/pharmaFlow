import type {
  CreateUserRequest,
  SystemUser,
  UpdateUserRequest
} from '../types'
import { apiRequest } from './apiClient'

export function listUsers(): Promise<SystemUser[]> {
  return apiRequest<SystemUser[]>('/api/v1/users')
}

export function createUser(payload: CreateUserRequest): Promise<SystemUser> {
  return apiRequest<SystemUser>('/api/v1/users', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(payload)
  })
}

export function updateUser(
  idUser: number,
  payload: UpdateUserRequest
): Promise<SystemUser> {
  return apiRequest<SystemUser>(`/api/v1/users/${idUser}`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json'
    },
    body: JSON.stringify(payload)
  })
}

export function deleteUser(idUser: number): Promise<void> {
  return apiRequest<void>(`/api/v1/users/${idUser}`, {
    method: 'DELETE'
  })
}

import type { ImportClass, ImportExecutionResponse } from '../types'
import { apiRequest } from './apiClient'

export async function importArticlesFile(file: File): Promise<ImportExecutionResponse> {
  return importFile('articles', file)
}

export async function importConsommationsFile(file: File): Promise<ImportExecutionResponse> {
  return importFile('consommations', file)
}

export async function importFile(importClass: ImportClass, file: File): Promise<ImportExecutionResponse> {
  const formData = new FormData()
  formData.append('file', file)

  const endpoint = importClass === 'articles'
    ? '/api/v1/imports/articles'
    : '/api/v1/imports/consommations'

  return apiRequest<ImportExecutionResponse>(endpoint, {
    method: 'POST',
    body: formData
  })
}

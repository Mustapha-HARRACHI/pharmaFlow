export type ImportStatus = 'success' | 'partial_success' | 'failed'

export interface MissingValuesSummary {
  column: string
  missing_count: number
}

export interface ImportErrorSample {
  row_index: number
  reason: string
  raw_values?: Record<string, string | null> | null
}

export interface FileAnalysisSummary {
  total_rows: number
  total_columns: number
  detected_columns: string[]
  missing_values_total: number
  missing_values_by_column: MissingValuesSummary[]
  duplicated_rows_count: number
  invalid_fecha_count: number
  invalid_qte_count: number
  normalized_rows_count: number
  skipped_rows_count: number
  errors_sample: ImportErrorSample[]
}

export interface ImportSummary extends FileAnalysisSummary {
  import_batch_id: number
  status: ImportStatus
  file_name: string
  raw_rows_inserted: number
  normalized_rows_inserted: number
  skipped_rows: number
}

export interface ImportBatch {
  id: number
  file_name: string
  imported_at: string
  rows_count: number
  imported_by_user_id: number | null
}

export interface RawDataRead {
  id: number
  import_batch_id: number
  code_dci: string | null
  dci: string | null
  numero: string | null
  fecha: string | null
  idarticulo: string | null
  familia: string | null
  grupo: string | null
  subgrupo: string | null
  article: string | null
  qte: string | null
  service: string | null
  created_at: string
}

export interface RawDataPage {
  import_batch_id: number
  total: number
  page: number
  page_size: number
  items: RawDataRead[]
}

export interface RawDataSummary {
  total_rows: number
  total_import_batches: number
  min_fecha: string | null
  max_fecha: string | null
  missing_values_by_column: Record<string, number>
}

export interface DailyConsumptionsSummary {
  total_rows: number
  total_items: number
  total_services: number
  total_quantity: string
  min_consumption_date: string | null
  max_consumption_date: string | null
}

export interface ExportSummary {
  raw: RawDataSummary
  cleaned: DailyConsumptionsSummary
}

export interface DownloadResult {
  blob: Blob
  filename: string
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')

function buildUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const payload = await response.json() as { detail?: string }
    if (payload?.detail) return payload.detail
  } catch {
    // ignore parsing failure and fallback to text/status
  }

  const fallbackText = await response.text()
  if (fallbackText) return fallbackText
  return `Request failed with status ${response.status}`
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(buildUrl(path), init)
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response))
  }
  return response.json() as Promise<T>
}

async function requestBlob(path: string): Promise<DownloadResult> {
  const response = await fetch(buildUrl(path))
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response))
  }

  const contentDisposition = response.headers.get('content-disposition') || ''
  const fileNameMatch = contentDisposition.match(/filename="?([^"]+)"?/)
  const filename = fileNameMatch?.[1] || 'export.csv'

  return {
    blob: await response.blob(),
    filename
  }
}

export async function uploadConsumptionsFile(file: File): Promise<ImportSummary> {
  const formData = new FormData()
  formData.append('file', file)

  return requestJson<ImportSummary>('/api/v1/imports/consumptions', {
    method: 'POST',
    body: formData
  })
}

export async function listImportBatches(page = 1, pageSize = 50): Promise<ImportBatch[]> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize)
  })
  return requestJson<ImportBatch[]>(`/api/v1/imports?${params.toString()}`)
}

export async function getImportBatchAnalysis(importBatchId: number): Promise<ImportSummary> {
  return requestJson<ImportSummary>(`/api/v1/imports/${importBatchId}/analysis`)
}

export async function getImportBatchRawData(
  importBatchId: number,
  page = 1,
  pageSize = 5
): Promise<RawDataPage> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize)
  })
  return requestJson<RawDataPage>(`/api/v1/imports/${importBatchId}/raw-data?${params.toString()}`)
}

export async function getRawDataSummary(): Promise<RawDataSummary> {
  return requestJson<RawDataSummary>('/api/v1/exports/raw-data/summary')
}

export async function getDailyConsumptionsSummary(): Promise<DailyConsumptionsSummary> {
  return requestJson<DailyConsumptionsSummary>('/api/v1/exports/daily-consumptions/summary')
}

export async function downloadRawDataAll(): Promise<DownloadResult> {
  return requestBlob('/api/v1/exports/raw-data')
}

export async function downloadRawDataByBatch(importBatchId: number): Promise<DownloadResult> {
  return requestBlob(`/api/v1/exports/raw-data/${importBatchId}`)
}

export async function downloadCleanedDataAll(): Promise<DownloadResult> {
  return requestBlob('/api/v1/exports/daily-consumptions')
}

export async function downloadCleanedDataByBatch(importBatchId: number): Promise<DownloadResult> {
  return requestBlob(`/api/v1/exports/daily-consumptions/${importBatchId}`)
}

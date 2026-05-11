export type ImportStatus = 'success' | 'partial_success' | 'failed'

export interface MissingValuesSummary {
  column: string
  missing_count: number
}

export interface RejectedRowsSummary {
  missing_idarticulo_and_article_count: number
  missing_idarticulo_count: number
  missing_article_count: number
  sample_missing_idarticulo_rows: Array<Record<string, string | number | null>>
  sample_missing_article_rows: Array<Record<string, string | number | null>>
  // Legacy aliases returned by older payloads.
  empty_idarticulo?: number
  empty_article?: number
}

// Article Database analysis payload returned by:
// - POST /api/v1/imports/files
// - GET /api/v1/imports/{import_batch_id}/analysis
export interface ArticleImportSummary {
  import_batch_id: number
  status: ImportStatus
  file_name: string
  file_size: number
  rows_count: number
  columns_count: number
  detected_columns: string[]
  missing_values_total: number
  missing_values_by_column: MissingValuesSummary[]
  duplicated_idarticulo_count: number
  conflicting_idarticulo_count: number
  total_empty_values: number
  rejected_columns: string[]
  rejected_rows: RejectedRowsSummary
  head_preview: Array<Record<string, string | null>>
  raw_head?: Array<Record<string, string | null>>
  raw_rows_inserted: number
  article_items_inserted: number
  article_items_updated: number
  skipped_article_rows: number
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
  depot: string | null
  code_dci: string | null
  dci: string | null
  numero: string | null
  fecha: string | null
  idarticulo: string | null
  familia: string | null
  grupo: string | null
  subgrupo: string | null
  article: string | null
  lot: string | null
  date_permp: string | null
  date_1er_entree: string | null
  point_cmd: string | null
  stockminimo: string | null
  stockmaximo: string | null
  stock: string | null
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

export interface DatabaseTableSummary {
  table_name: string
  columns_count: number
  rows_count: number
  columns: string[]
}

export interface DownloadResult {
  blob: Blob
  filename: string
}

function resolveApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim()
  if (configured) return configured.replace(/\/+$/, '')

  // Fallback for LAN/dev: keep current host, use backend port 8000.
  const protocol = window.location.protocol || 'http:'
  const host = window.location.hostname || 'localhost'
  return `${protocol}//${host}:8000`
}

const API_BASE_URL = resolveApiBaseUrl()

function buildUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const payload = await response.json() as { detail?: string; errors?: string[] }
    if (payload?.detail) return payload.detail
    if (payload?.errors?.length) return payload.errors.join(' ')
  } catch {
    // ignore parsing failure and fallback to text/status
  }

  const fallbackText = await response.text()
  if (fallbackText) return fallbackText
  return `Request failed with status ${response.status}`
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(buildUrl(path), init)
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(`Unable to reach API at ${API_BASE_URL}. Verify backend is running and CORS is configured.`)
    }
    throw error
  }
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response))
  }
  return response.json() as Promise<T>
}

async function requestBlob(path: string): Promise<DownloadResult> {
  let response: Response
  try {
    response = await fetch(buildUrl(path))
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(`Unable to reach API at ${API_BASE_URL}. Verify backend is running and CORS is configured.`)
    }
    throw error
  }
  if (!response.ok) {
    throw new Error(await parseErrorMessage(response))
  }

  const contentDisposition = response.headers.get('content-disposition') || ''
  const fileNameMatch = contentDisposition.match(/filename="?([^"]+)"?/)
  const filename = fileNameMatch?.[1] || 'export.zip'

  return {
    blob: await response.blob(),
    filename
  }
}

export async function uploadImportFile(file: File): Promise<ArticleImportSummary> {
  const formData = new FormData()
  formData.append('file', file)

  return requestJson<ArticleImportSummary>('/api/v1/imports/files', {
    method: 'POST',
    body: formData
  })
}

export async function listImportBatches(limit = 5, offset = 0): Promise<ImportBatch[]> {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset)
  })
  return requestJson<ImportBatch[]>(`/api/v1/imports?${params.toString()}`)
}

export async function getImportBatchAnalysis(importBatchId: number): Promise<ArticleImportSummary> {
  return requestJson<ArticleImportSummary>(`/api/v1/imports/${importBatchId}/analysis`)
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

export async function getDatabaseSummary(): Promise<DatabaseTableSummary[]> {
  return requestJson<DatabaseTableSummary[]>('/api/v1/exports/database-summary')
}

export async function downloadDatabaseZip(): Promise<DownloadResult> {
  return requestBlob('/api/v1/exports/database.zip')
}

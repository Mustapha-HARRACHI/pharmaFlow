export interface Article {
  id: number
  his_article_id: string
  name: string
  family_code: number | null
  lot: string | null
  date_permp: string | null
  date_1er_entree: string | null
  stock: string | number | null
  pareto_classification: string | null
  atc: string | null
  cold_chain: boolean | null
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface ArticlesPage {
  items: Article[]
  total: number
  page: number
  page_size: number
}

export interface FamilyOption {
  value: number
  count: number
}

export interface ArticleConsumptionChartPoint {
  bucket_date: string
  quantity: string
}

export interface ArticleConsumptionRow {
  idarticulo: string
  consumption_date: string
  article_name: string | null
  total_quantity: string
}

export interface ArticleConsumptionDashboard {
  article_id: number
  his_article_id: string
  article_name: string
  period: 'daily' | 'weekly' | 'monthly'
  start_date: string
  end_date: string
  consumption_count: number
  total_quantity: string
  unique_services_count: number
  active_days_count: number
  chart: ArticleConsumptionChartPoint[]
  rows: ArticleConsumptionRow[]
  available_start_date: string | null
  available_end_date: string | null
}

export interface ArticlePayload {
  his_article_id: string
  name: string
  family_code: number | null
  lot: string | null
  date_permp: string | null
  date_1er_entree: string | null
  stock: string | null
  pareto_classification: string | null
  atc: string | null
  cold_chain: boolean | null
  is_active?: boolean | null
}

function resolveApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim()
  if (configured) return configured.replace(/\/+$/, '')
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
    // ignore parsing failure
  }
  const fallback = await response.text()
  if (fallback) return fallback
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
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export async function listArticles(params: {
  page: number
  page_size: number
  search?: string
  family_code?: number
  include_inactive?: boolean
  sort_by?: string
  sort_dir?: 'asc' | 'desc'
}): Promise<ArticlesPage> {
  const q = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.page_size)
  })
  if (params.search) q.set('search', params.search)
  if (typeof params.family_code === 'number') q.set('family_code', String(params.family_code))
  if (params.include_inactive) q.set('include_inactive', 'true')
  if (params.sort_by) q.set('sort_by', params.sort_by)
  if (params.sort_dir) q.set('sort_dir', params.sort_dir)
  return requestJson<ArticlesPage>(`/api/v1/articles?${q.toString()}`)
}

export async function listArticleFamilies(includeInactive = false): Promise<FamilyOption[]> {
  const q = includeInactive ? '?include_inactive=true' : ''
  return requestJson<FamilyOption[]>(`/api/v1/articles/families${q}`)
}

export async function getArticle(articleId: number): Promise<Article> {
  return requestJson<Article>(`/api/v1/articles/${articleId}`)
}

export async function createArticle(payload: ArticlePayload): Promise<Article> {
  return requestJson<Article>('/api/v1/articles', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
}

export async function updateArticle(articleId: number, payload: ArticlePayload): Promise<Article> {
  return requestJson<Article>(`/api/v1/articles/${articleId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
}

export async function deactivateArticle(articleId: number): Promise<void> {
  await requestJson<void>(`/api/v1/articles/${articleId}`, { method: 'DELETE' })
}

export async function getArticleConsumptionDashboard(params: {
  article_id: number
  start_date?: string
  end_date?: string
  period: 'daily' | 'weekly' | 'monthly'
}): Promise<ArticleConsumptionDashboard> {
  const q = new URLSearchParams({ period: params.period })
  if (params.start_date) q.set('start_date', params.start_date)
  if (params.end_date) q.set('end_date', params.end_date)
  return requestJson<ArticleConsumptionDashboard>(
    `/api/v1/articles/${params.article_id}/consumption-dashboard?${q.toString()}`
  )
}

import type {
  ArticleFamilyOption,
  ArticleListItem,
  ArticleListParams,
  ArticleListResponse,
  ArticlePatchPayload
} from '../types'

export type {
  ArticleFamilyOption,
  ArticleActiveFilter,
  ArticleListItem,
  ArticleListParams,
  ArticleListResponse,
  ArticleListStats,
  ArticleSortBy,
  ArticleSortOrder,
  ArticlePatchPayload
} from '../types'

// Temporary compatibility type for pre-redesign pages that will be replaced in the Articles UI step.
export type Article = ArticleListItem & Record<string, any>
export type ArticlesPage = ArticleListResponse
export type FamilyOption = ArticleFamilyOption & { value?: number }
export type ArticlePayload = Record<string, unknown>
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
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export async function listArticles(
  params: ArticleListParams & Record<string, unknown> = {}
): Promise<ArticleListResponse> {
  const q = new URLSearchParams()
  if (params.search) q.set('search', params.search)
  if (params.famille_code != null) q.set('famille_code', String(params.famille_code))
  if (params.page != null) q.set('page', String(params.page))
  if (params.page_size != null) q.set('page_size', String(params.page_size))
  if (params.sort_by != null) q.set('sort_by', params.sort_by)
  if (params.sort_order) q.set('sort_order', params.sort_order)
  if (params.active_filter) q.set('active_filter', params.active_filter)

  const query = q.toString()
  return requestJson<ArticleListResponse>(`/api/v1/articles${query ? `?${query}` : ''}`)
}

export async function patchArticle(
  idArticle: number,
  payload: ArticlePatchPayload
): Promise<ArticleListItem> {
  return requestJson<ArticleListItem>(`/api/v1/articles/${idArticle}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
}

export async function toggleArticleColdChain(article: ArticleListItem): Promise<ArticleListItem> {
  return patchArticle(article.id_article, { chaine_froid: !article.chaine_froid })
}

export async function deactivateArticle(idArticle: number): Promise<ArticleListItem> {
  return patchArticle(idArticle, { active: false })
}

export async function listArticleFamilies(_includeInactive = false): Promise<FamilyOption[]> {
  const response = await listArticles({ page: 1, page_size: 1 })
  return response.families.map((family) => ({
    ...family,
    value: family.famille_code
  }))
}

/**
 * @deprecated Single-article retrieval is not available in the redesigned backend API yet.
 */
export async function getArticle(articleId: number): Promise<Article> {
  const response = await listArticles({ page: 1, page_size: 1 })
  const article = response.items.find((item) => item.id_article === articleId)
  if (!article) throw new Error('Article introuvable.')
  return article as Article
}

/**
 * @deprecated Article creation is outside the redesigned Articles list API.
 */
export async function createArticle(_payload?: ArticlePayload): Promise<Article> {
  throw new Error('Article creation is not available in the redesigned Articles API.')
}

/**
 * @deprecated Full article updates are outside the redesigned Articles list API. Use patchArticle for flags.
 */
export async function updateArticle(_articleId?: number, _payload?: ArticlePayload): Promise<Article> {
  throw new Error('Article update is not available in the redesigned Articles API. Use patchArticle for flags.')
}

/**
 * @deprecated Consumption dashboard API is outside the redesigned Articles list API.
 */
export async function getArticleConsumptionDashboard(_params?: {
  article_id: number
  start_date?: string
  end_date?: string
  period: 'daily' | 'weekly' | 'monthly'
}): Promise<ArticleConsumptionDashboard> {
  throw new Error('Article consumption dashboard is not available in the redesigned Articles API.')
}

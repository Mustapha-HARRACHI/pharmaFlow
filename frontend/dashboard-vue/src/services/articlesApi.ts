import type {
  ArticleCommercialLine,
  ArticleCreatePayload,
  ArticleDetail,
  ArticleFamilyOption,
  ArticleForecastParams,
  ArticleForecastResponse,
  ArticleListItem,
  ArticleListParams,
  ArticleListResponse,
  ArticleOptionsResponse,
  ArticlePatchPayload,
  ArticleUpdatePayload,
  ArticleViewResponse,
  CommercialCreatePayload,
  CommercialUpdatePayload
} from '../types'

export type {
  ArticleCommercialLine,
  ArticleCreatePayload,
  ArticleDepotOption,
  ArticleDetail,
  ArticleFamilyOption,
  ArticleFamilyBasicOption,
  ArticleForecastHistoryWeeklyPoint,
  ArticleForecastHorizonMode,
  ArticleForecastParams,
  ArticleForecastParameters,
  ArticleForecastResponse,
  ArticleForecastWeeklyPoint,
  ArticleActiveFilter,
  ArticleListItem,
  ArticleListParams,
  ArticleListResponse,
  ArticleListStats,
  ArticleOptionsResponse,
  ArticleSortBy,
  ArticleSortOrder,
  ArticlePatchPayload,
  ArticleUpdatePayload,
  ArticleViewCommercialLine,
  ArticleViewConsumptions,
  ArticleViewConsumptionChartPoint,
  ArticleViewConsumptionRow,
  ArticleViewDemandClass,
  ArticleViewDemandProfile,
  ArticleViewInfo,
  ArticleViewResponse,
  ArticleViewStockSummary,
  CommercialCreatePayload,
  CommercialUpdatePayload
} from '../types'

// Temporary compatibility type for pre-redesign pages that will be replaced in the Articles UI step.
export type Article = ArticleDetail & {
  id: number
  his_article_id?: string
  name: string
  family_code: number | null
  lot: string | null
  date_permp: string | null
  date_1er_entree?: string | null
  stock: number | string | null
  pareto_classification?: string | null
  atc?: string | null
  cold_chain: boolean
  is_active: boolean
}
export type ArticlesPage = ArticleListResponse
export type FamilyOption = ArticleFamilyOption & { value?: number }
export type ArticlePayload = ArticleCreatePayload | ArticleUpdatePayload | Record<string, unknown>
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
  return `La requête a échoué avec le statut ${response.status}.`
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(buildUrl(path), init)
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(`Impossible de joindre l'API à l'adresse ${API_BASE_URL}. Vérifiez que le backend est démarré et que CORS est configuré.`)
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

export async function getArticleOptions(): Promise<ArticleOptionsResponse> {
  return requestJson<ArticleOptionsResponse>('/api/v1/articles/options')
}

export async function createArticle(payload: ArticleCreatePayload): Promise<ArticleDetail>
export async function createArticle(payload: ArticlePayload): Promise<ArticleDetail>
export async function createArticle(payload: ArticlePayload): Promise<ArticleDetail> {
  return requestJson<ArticleDetail>('/api/v1/articles', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
}

export async function getArticleDetail(idArticle: number): Promise<ArticleDetail> {
  return requestJson<ArticleDetail>(`/api/v1/articles/${idArticle}`)
}

export async function getArticleView(idArticle: number): Promise<ArticleViewResponse> {
  return requestJson<ArticleViewResponse>(`/api/v1/articles/${idArticle}/view`)
}

export async function forecastArticle(
  idArticle: number,
  params: ArticleForecastParams = {}
): Promise<ArticleForecastResponse> {
  const queryParams = new URLSearchParams()
  if (params.horizon_mode) queryParams.set('horizon_mode', params.horizon_mode)
  const query = queryParams.toString()

  return requestJson<ArticleForecastResponse>(
    `/api/v1/articles/${idArticle}/forecast${query ? `?${query}` : ''}`,
    {
      method: 'POST'
    }
  )
}

export async function updateArticleDetail(
  idArticle: number,
  payload: ArticleUpdatePayload
): Promise<ArticleDetail | ArticleListItem> {
  return requestJson<ArticleDetail | ArticleListItem>(`/api/v1/articles/${idArticle}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
}

export async function listArticleCommercials(idArticle: number): Promise<ArticleCommercialLine[]> {
  return requestJson<ArticleCommercialLine[]>(`/api/v1/articles/${idArticle}/commercials`)
}

export async function createArticleCommercial(
  idArticle: number,
  payload: CommercialCreatePayload
): Promise<ArticleCommercialLine> {
  return requestJson<ArticleCommercialLine>(`/api/v1/articles/${idArticle}/commercials`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
}

export async function updateArticleCommercial(
  idArticle: number,
  idarticulo: number,
  payload: CommercialUpdatePayload
): Promise<ArticleCommercialLine> {
  return requestJson<ArticleCommercialLine>(`/api/v1/articles/${idArticle}/commercials/${idarticulo}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })
}

export async function listArticleFamilies(_includeInactive = false): Promise<FamilyOption[]> {
  const response = await listArticles({ page: 1, page_size: 1 })
  return response.families.map((family) => ({
    ...family,
    value: family.famille_code
  }))
}

export async function getArticle(articleId: number): Promise<Article> {
  return toLegacyArticle(await getArticleDetail(articleId))
}

export async function updateArticle(articleId: number, payload: ArticleUpdatePayload): Promise<Article>
export async function updateArticle(articleId: number, payload: ArticlePayload): Promise<Article>
export async function updateArticle(articleId: number, payload: ArticlePayload): Promise<Article> {
  const updated = await updateArticleDetail(articleId, payload as ArticleUpdatePayload)
  if ('commercials' in updated) return toLegacyArticle(updated)
  return toLegacyArticle({
    ...updated,
    commercials: []
  })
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
  throw new Error("Le tableau de consommation de l'article n'est pas disponible dans l'API Articles actuelle.")
}

function toLegacyArticle(article: ArticleDetail | ArticleListItem): Article {
  const detail = article as ArticleDetail
  return {
    ...detail,
    id: detail.id_article,
    commercials: detail.commercials ?? [],
    name: detail.nomenclature,
    family_code: detail.famille_code,
    lot: detail.commercials?.[0]?.lot ?? null,
    date_permp: detail.commercials?.[0]?.date_peremption ?? null,
    stock: detail.commercials?.[0]?.stock ?? null,
    atc: 'atc' in article ? article.atc : null,
    cold_chain: detail.chaine_froid,
    is_active: detail.active
  }
}

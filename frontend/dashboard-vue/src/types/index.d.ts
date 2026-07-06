import type { AvatarProps } from '@nuxt/ui'

export type UserRole =
  | 'admin_si'
  | 'pharmacien_hospitalier'
  | 'preparateur'
  | 'responsable_logistique'
  | 'admin'
  | 'chef_service'
  | 'assistant'
  | string
export type UserAccessLevel = 'admin' | 'complete' | 'partial' | 'readonly' | string

export interface AuthUser {
  id_user: number
  username: string
  display_name: string | null
  email: string
  role: UserRole
  role_label: string
  access_level: UserAccessLevel
  is_active: boolean
  derniere_connexion: string | null
  avatar_url: string | null
}

export interface AuthLoginRequest {
  identifier: string
  password: string
}

export interface AuthLoginResponse {
  access_token: string
  token_type: 'bearer'
  user: AuthUser
}

export interface ChangePasswordRequest {
  current_password: string
  new_password: string
  confirm_password: string
}

export interface ChangePasswordResponse {
  message: string
}

export type ManagedUserRole =
  | 'admin_si'
  | 'pharmacien_hospitalier'
  | 'preparateur'
  | 'responsable_logistique'
  | 'admin'
  | 'chef_service'
  | 'assistant'

export interface SystemUser {
  id_user: number
  username: string
  display_name: string | null
  email: string
  role: UserRole
  role_label: string
  access_level: UserAccessLevel
  is_active: boolean
  derniere_connexion: string | null
  avatar_url: string | null
}

export interface CreateUserRequest {
  username: string
  email: string
  role: ManagedUserRole
  password: string
}

export interface UpdateUserRequest {
  email?: string
  role?: ManagedUserRole
  password?: string
}

export interface AuditLogUser {
  id_user: number
  username: string
  email: string
}

export interface AuditLogItem {
  id_audit: number
  id_user: number | null
  user: AuditLogUser | null
  actor_label: string
  action: string
  date_action: string
}

export interface AuditLogListResponse {
  items: AuditLogItem[]
  total: number
  limit: number
  offset: number
}

export interface AppConfiguration {
  forecastable_family_code: number
  forecastable_family_label: string
  expiry_critical_percentage: number
  near_expiry_horizon_days: number
  default_forecast_horizon_weeks: number
  dashboard_priority_limit: number
  notification_priority_limit: number
  updated_at: string | null
  updated_by?: {
    id_user: number
    username: string
  } | null
}

export type UpdateAppConfigurationRequest = Partial<Pick<
  AppConfiguration,
  | 'forecastable_family_code'
  | 'forecastable_family_label'
  | 'expiry_critical_percentage'
  | 'near_expiry_horizon_days'
  | 'default_forecast_horizon_weeks'
  | 'dashboard_priority_limit'
  | 'notification_priority_limit'
>>

export type UserStatus = 'subscribed' | 'unsubscribed' | 'bounced'
export type SaleStatus = 'paid' | 'failed' | 'refunded'

export interface User {
  id: number
  name: string
  email: string
  avatar?: AvatarProps
  status: UserStatus
  location: string
}

export interface Mail {
  id: number
  unread?: boolean
  from: User
  subject: string
  body: string
  date: string
}

export interface Stat {
  title: string
  icon: string
  value: number | string
  variation: number
  formatter?: (value: number) => string
}

export interface Sale {
  id: string
  date: string
  status: SaleStatus
  email: string
  amount: number
}

export type NotificationType =
  | 'shortage'
  | 'expiry'
  | 'forecast'
  | 'import'
  | 'data'
  | 'system'

export type NotificationSeverity =
  | 'critical'
  | 'warning'
  | 'info'
  | 'success'

export type NotificationFilter =
  | 'all'
  | 'critical'
  | 'shortage'
  | 'expiry'
  | 'forecast'

export interface NotificationItem {
  id: string
  type: NotificationType
  severity: NotificationSeverity
  title: string
  message: string
  created_at: string
  read: boolean
  article_id?: number | null
  action_label?: string | null
  action_to?: string | null
  metadata?: Record<string, unknown>
}

export type Period = 'daily' | 'weekly' | 'monthly'

export interface Range {
  start: Date
  end: Date
}

export interface DataAvailabilityResponse {
  articles_count: number
  consommations_count: number
  has_articles: boolean
  has_consommations: boolean
}

export interface ArticleListItem {
  id_article: number
  dci: string
  nomenclature: string
  famille_code: number
  famille_label: string
  image_path: string | null
  atc: string | null
  niveau_2: string | null
  classe: string | null
  abc_class: string | null
  stock_value: number | string
  prix_moy: number | string | null
  prix_max: number | string | null
  chaine_froid: boolean
  active: boolean
}

export interface ArticleListStats {
  total: number
  active_count: number
  inactive_count: number
  cold_chain_count: number
  non_cold_chain_count: number
}

export interface ArticleFamilyOption {
  famille_code: number
  label: string
  count: number
}

export interface ArticleCommercialLine {
  idarticulo: number
  articulo: string
  stock: number
  prix: number | string
  lot: string | null
  date_peremption: string | null
  code_depot: number
  depot_label: string | null
}

export interface ArticleDetail {
  id_article: number
  dci: string
  nomenclature: string
  famille_code: number
  famille_label: string
  description: string | null
  image_path: string | null
  chaine_froid: boolean
  active: boolean
  commercials: ArticleCommercialLine[]
  name?: string
}

export type ArticleViewDemandClass = 'smooth' | 'erratic' | 'intermittent' | 'lumpy'

export interface ArticleViewInfo {
  id_article: number
  dci: string
  nomenclature: string
  famille_code: number
  famille_label: string
  description: string | null
  image_path: string | null
  chaine_froid: boolean
  active: boolean
  atc: string | null
  niveau_2: string | null
  classe: string | null
}

export interface ArticleViewStockSummary {
  total_stock: number
  stock_value: number | string
  prix_moy: number | string | null
  prix_max: number | string | null
  commercial_lines_count: number
}

export interface ArticleViewCommercialLine extends ArticleCommercialLine {
  valeur_stock: number | string
}

export interface ArticleViewConsumptionChartPoint {
  date: string
  quantity: number | string
}

export interface ArticleViewConsumptionRow {
  date_consommation: string
  quantity: number | string
}

export interface ArticleViewConsumptions {
  total_quantity: number | string
  first_date: string | null
  last_date: string | null
  chart: ArticleViewConsumptionChartPoint[]
  rows: ArticleViewConsumptionRow[]
}

export interface ArticleViewDemandProfile {
  demand_class: ArticleViewDemandClass
  adi: number | string
  cv2: number | string
  total_weeks: number
  positive_weeks: number
}

export interface ArticleViewResponse {
  article: ArticleViewInfo
  stock_summary: ArticleViewStockSummary
  commercial_lines: ArticleViewCommercialLine[]
  consumptions: ArticleViewConsumptions
  abc_class: string | null
  demand_profile: ArticleViewDemandProfile | null
  can_forecast: boolean
}

export interface ArticleForecastParameters {
  lead_time_weeks: number
  safety_factor: number | string
  sigma_delay: number | string
}

export interface ArticleForecastHistoryWeeklyPoint {
  week_start: string
  week_end: string
  qte: number | string
}

export interface ArticleForecastWeeklyPoint {
  week_start: string
  week_end: string
  qte_prevue: number | string
}

export type ArticleForecastHorizonMode = 'next_year' | 'expiry_date'

export interface ArticleForecastResponse {
  article_id: number
  model_name: string
  ensemble_strategy: string
  horizon_mode: ArticleForecastHorizonMode
  horizon_weeks: number
  reference_date: string
  latest_expiry_date: string | null
  target_date: string | null
  forecast_until_week_end: string
  from_cache: boolean
  classe: string
  adi: number | string
  cv2: number | string
  positive_weeks: number
  history_until_week_end: string
  source_consumption_count: number
  source_consumption_total_qte: number | string
  stock_securite: number | string
  point_cmd: number | string
  parameters: ArticleForecastParameters
  history_weekly: ArticleForecastHistoryWeeklyPoint[]
  forecast_weekly: ArticleForecastWeeklyPoint[]
}

export interface ArticleForecastParams {
  horizon_mode?: ArticleForecastHorizonMode
}

export type RiskLevel = 'high' | 'medium' | 'low'
export type RiskSortBy =
  | 'stock_securite'
  | 'point_cmd'
  | 'stock_total'
  | 'prevision_qte'
  | 'manque_qte'
  | 'nearest_expiry_date'
  | 'shortage_level'
  | 'expiry_percent'
export type RiskSortDirection = 'asc' | 'desc'
export type RiskForecastStatus = 'cached' | 'generated'
export type RiskCoverageStatus = 'stockout' | 'beyond_horizon'
export type RiskCalculationStatus =
  | 'forecast'
  | 'historical_fallback'
  | 'beyond_forecast_horizon'
  | 'missing_expiry'

export interface RiskForecastInfo {
  status: RiskForecastStatus
  model_name: string
  history_until_week_end: string
  forecast_end: string | null
  classe: string
  stock_securite: number | string
  point_cmd: number | string
}

export interface RiskShortageInfo {
  level: RiskLevel
  coverage_days: number | string | null
  stockout_date: string | null
  coverage_status: RiskCoverageStatus
  warning: boolean
}

export interface RiskTraditionalInfo {
  stock_min_trad: number | string
  stock_max_trad: number | string
  point_cmd_trad: number | string
}

export interface RiskExpirySummary {
  worst_score: number | string | null
  worst_percent: number | string | null
  warning: boolean
  calculation_status: RiskCalculationStatus
}

export interface RiskCommercialLine {
  idarticulo: number
  articulo: string
  lot: string | null
  depot_label: string | null
  stock_initial: number | string
  expiry_date: string | null
  remaining_at_expiry: number | string | null
  prevision_qte: number | string | null
  demand_until_expiry_qte: number | string | null
  interval_forecast_qte: number | string | null
  incoming_deficit_qte: number | string | null
  effective_stock_qte: number | string | null
  balance_qte: number | string | null
  manque_qte: number | string | null
  rupture_level: RiskLevel | null
  shortage_level: 'Élevé' | 'Moyen' | 'Faible' | 'Inconnu' | null
  shortage_rank: number
  expiry_risk_score: number | string | null
  expiry_risk_percent: number | string | null
  calculation_status: RiskCalculationStatus
}

export interface RiskArticleItem {
  article_id: number
  nomenclature: string
  famille_code: number
  stock_total: number | string
  prevision_qte: number | string | null
  manque_qte: number | string | null
  commercial_lines_count: number
  nearest_expiry_date: string | null
  risk_expiration_percentage: number | string | null
  shortage_level: 'Élevé' | 'Moyen' | 'Faible' | 'Inconnu'
  shortage_rank: number
  safety_stock: number | string
  reorder_point: number | string
  stock_min_trad: number | string | null
  stock_max_trad: number | string | null
  point_cmd_trad: number | string | null
  reference_date: string
  coverage_version: string
  computed_at: string
  commercial_lines: RiskCommercialLine[]
}

export interface RiskEvaluateResponse {
  reference_date: string | null
  page: number
  page_size: number
  total: number
  pages: number
  items: RiskArticleItem[]
  cache_hits: number
  forecasts_generated: number
  skipped: number
  errors_count: number
  coverage_status: RiskAnalysisCoverageStatus
  coverage_percent: number
  forecastable_articles: number
  cached_articles: number
  risk_cached_articles: number
  risk_cache_ready: boolean
  risk_cache_count: number
  risk_cache_status: RiskCacheStatus
  risk_cache_error: string | null
  results_ready: boolean
  message: string | null
}

export interface RiskEvaluateParams {
  page?: number
  page_size?: number
  search?: string
  sort_by?: RiskSortBy
  sort_dir?: RiskSortDirection
}

export type RiskAnalysisCoverageStatus = 'none' | 'partial' | 'complete'
export type RiskCacheStatus = 'ready' | 'building' | 'empty' | 'stale' | 'error'

export interface RiskCoverageStatusResponse {
  coverage_status: RiskAnalysisCoverageStatus
  coverage_percent: number
  forecastable_articles: number
  cached_articles: number
  risk_cached_articles: number
  risk_cache_ready: boolean
  risk_cache_count: number
  risk_cache_status: RiskCacheStatus
  risk_cache_error: string | null
  results_ready: boolean
  running: boolean
  has_articles: boolean
  has_consumptions: boolean
  message: string
}

export type DashboardRiskCoverage = 'none' | 'partial' | 'complete'
export type DashboardRiskLevel = RiskLevel
export type DashboardDetailKind =
  | 'shortage_high'
  | 'shortage_medium'
  | 'shortage_low'
  | 'expiry_high'
  | 'expiry_medium'
  | 'expiry_low'
  | 'expiry_unknown'
  | 'expired_or_due'
  | 'less_30_days'
  | 'between_30_90_days'
  | 'more_90_days'
  | 'missing_expiry'

export interface DashboardStatus {
  risk_coverage: DashboardRiskCoverage
  forecast_generation_triggered: boolean
}

export interface DashboardInventory {
  total_articles: number
  family_900_articles: number
  commercial_lines: number
  unlinked_commercial_lines: number
  stock_total: number | string
  stock_value_total: number | string
}

export interface DashboardConsumption {
  total_quantity: number | string
  last_12_months_quantity: number | string
  historical_value: number | string
}

export interface DashboardCoveredSummary {
  total_articles: number
  commercial_lines: number
  stock_quantity: number | string
  stock_value: number | string
  consumption_quantity: number | string
  consumption_value: number | string
}

export interface DashboardForecasting {
  forecastable_articles: number
  cached_articles: number
  insufficient_history_articles: number
  no_history_articles: number
  forecast_cache_rows: number
  latest_forecast_at: string | null
}

export interface DashboardRiskLevelCounts {
  high: number
  medium: number
  low: number
}

export interface DashboardExpiryRiskCounts extends DashboardRiskLevelCounts {
  unknown: number
}

export interface DashboardRisks {
  evaluated_articles: number
  unevaluated_articles: number
  shortage: DashboardRiskLevelCounts
  expiry: DashboardExpiryRiskCounts
  total_missing_qty: number | string
}

export interface DashboardExpiryHorizons {
  expired_or_due: number
  less_30_days: number
  between_30_90_days: number
  more_90_days: number
  missing_expiry: number
}

export interface DashboardMonthlyConsumptionPoint {
  month: string
  quantity: number | string
  value: number | string
}

export interface DashboardDistributionPoint {
  key: string
  label: string
  article_count: number
  commercial_lines: number
  stock_quantity: number | string
  stock_value: number | string
  consumption_quantity: number | string
  consumption_value: number | string
}

export interface DashboardTopStockValueItem {
  article_id: number
  nomenclature: string
  stock_quantity: number | string
  stock_value: number | string
}

export interface DashboardTopConsumptionValueItem {
  article_id: number
  nomenclature: string
  consumption_quantity: number | string
  consumption_value: number | string
}

export interface DashboardStockByDepotItem {
  depot: string
  stock_quantity: number | string
  stock_value: number | string
}

export interface DashboardCharts {
  monthly_consumption: DashboardMonthlyConsumptionPoint[]
  families_distribution: DashboardDistributionPoint[]
  depots_distribution: DashboardDistributionPoint[]
  top_stock_value: DashboardTopStockValueItem[]
  top_consumption_value: DashboardTopConsumptionValueItem[]
  stock_by_depot: DashboardStockByDepotItem[]
}

export interface DashboardShortagePriorityItem {
  article_id: number
  nomenclature: string
  stock_total: number | string
  prevision_qte: number | string | null
  manque_qte: number | string | null
  shortage_level: DashboardRiskLevel
  nearest_expiry_date: string | null
}

export interface DashboardExpiryPriorityItem {
  article_id: number
  nomenclature: string
  commercial_article: string
  lot: string | null
  expiry_date: string | null
  stock_quantity: number | string
  expiry_percent: number | string
  estimated_value_exposed: number | string | null
}

export interface DashboardPriorityItems {
  shortage: DashboardShortagePriorityItem[]
  expiry: DashboardExpiryPriorityItem[]
}

export interface DashboardExpiryHorizonDetailItem {
  article_id: number | null
  nomenclature: string
  commercial_article: string
  stock_quantity: number | string
  expiry_date: string | null
  category: string
  estimated_value_exposed: number | string | null
}

export interface DashboardDetailLists {
  shortage_high: DashboardShortagePriorityItem[]
  expiry_high: DashboardExpiryPriorityItem[]
  expired_or_due: DashboardExpiryHorizonDetailItem[]
  less_30_days: DashboardExpiryHorizonDetailItem[]
}

export interface DashboardDetailRow {
  article_id: number | null
  nomenclature: string
  commercial_article: string | null
  famille_code: number | null
  depot: string | null
  stock_quantity: number | string | null
  prevision_qte: number | string | null
  manque_qte: number | string | null
  expiry_date: string | null
  level: string | null
  category: string | null
  estimated_value_exposed: number | string | null
}

export interface DashboardDetailResponse {
  kind: DashboardDetailKind
  total: number
  items: DashboardDetailRow[]
}

export interface DashboardOverviewResponse {
  reference_date: string | null
  generated_at: string
  status: DashboardStatus
  inventory: DashboardInventory
  covered: DashboardCoveredSummary
  consumption: DashboardConsumption
  forecasting: DashboardForecasting
  risks: DashboardRisks
  expiry_horizons: DashboardExpiryHorizons
  charts: DashboardCharts
  priority_items: DashboardPriorityItems
  detail_lists: DashboardDetailLists
}

export interface DashboardCoverageGenerationResponse {
  generated: boolean
  completed: boolean
  cached_articles: number
  forecastable_articles: number
  coverage_percent: number
  generated_article_id: number | null
  generated_article_name: string | null
  message: string
}

export interface ArticleFamilyBasicOption {
  famille_code: number
  label: string
}

export interface ArticleDepotOption {
  code_depot: number
  depot: string
}

export interface ArticleOptionsResponse {
  families: ArticleFamilyBasicOption[]
  depots: ArticleDepotOption[]
}

export interface ArticleListResponse {
  items: ArticleListItem[]
  total: number
  page: number
  page_size: number
  pages: number
  stats: ArticleListStats
  families: ArticleFamilyOption[]
}

export type ArticleSortBy = 'abc' | 'famille_code' | 'prix_moy' | 'prix_max'
export type ArticleSortOrder = 'asc' | 'desc'
export type ArticleActiveFilter = 'all' | 'active' | 'inactive'
export type ArticleColdChainFilter = 'all' | 'cold' | 'non_cold'

export interface ArticleListParams {
  search?: string
  atc?: string
  classe?: string
  famille_code?: number | null
  chaine_froid?: boolean | null
  page?: number
  page_size?: number
  sort_by?: ArticleSortBy | null
  sort_order?: ArticleSortOrder
  active_filter?: ArticleActiveFilter
}

export interface ArticlePatchPayload {
  dci?: string | null
  nomenclature?: string
  famille_code?: number
  description?: string | null
  chaine_froid?: boolean
  active?: boolean
}

export interface CommercialCreatePayload {
  idarticulo: number
  articulo: string
  stock: number
  prix: number
  code_depot: number
  lot?: string | null
  date_peremption?: string | null
}

export interface ArticleCreatePayload {
  article: {
    dci?: string | null
    nomenclature: string
    famille_code: number
    description?: string | null
    chaine_froid: boolean
  }
  commercials: CommercialCreatePayload[]
}

export interface ArticleUpdatePayload {
  dci?: string | null
  nomenclature?: string
  famille_code?: number
  description?: string | null
  chaine_froid?: boolean
  active?: boolean
}

export interface CommercialUpdatePayload {
  articulo?: string
  stock?: number
  prix?: number
  code_depot?: number
  lot?: string | null
  date_peremption?: string | null
}

export type ImportClass = 'articles' | 'consommations'

export type ImportStatus =
  | 'pending'
  | 'validating'
  | 'cleaned'
  | 'processed'
  | 'inserted'
  | 'success'
  | 'failed'

export interface ImportColumnInspection {
  name: string
  required: boolean
  present: boolean
  null_count: number
  empty_count: number
  invalid_count: number
}

export interface ImportErrorItem {
  row_number: number | null
  column: string | null
  message: string
}

export interface ImportAnalysisSummary {
  file_name: string
  file_size_bytes: number
  import_class: ImportClass
  status: ImportStatus
  rows_total: number
  columns_total: number
  rows_accepted: number
  rows_rejected: number
  rows_inserted_or_updated: number
  rows_skipped: number
  rows_ignored: number
  referenced_articles_count: number
  recognized_articles_count: number
  unrecognized_articles_count: number
  duplicates_count: number
  empty_cells_count: number
  required_columns: string[]
  missing_columns: string[]
  columns: ImportColumnInspection[]
  errors: ImportErrorItem[]
  message: string | null
}

export interface ImportExecutionResponse {
  success: boolean
  summary: ImportAnalysisSummary
  audit_action: string | null
}

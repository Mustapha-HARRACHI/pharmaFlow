import type { AvatarProps } from '@nuxt/ui'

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

export interface Member {
  name: string
  username: string
  role: 'member' | 'owner'
  avatar: AvatarProps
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

export interface Notification {
  id: number
  unread?: boolean
  sender: User
  body: string
  date: string
}

export type Period = 'daily' | 'weekly' | 'monthly'

export interface Range {
  start: Date
  end: Date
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

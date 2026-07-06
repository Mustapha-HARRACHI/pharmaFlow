import type { AuthUser, UserRole } from '../types'

export const ROLE_ADMIN_SI = 'admin_si'
export const ROLE_PHARMACIEN = 'pharmacien_hospitalier'
export const ROLE_PREPARATEUR = 'preparateur'
export const ROLE_RESPONSABLE_LOGISTIQUE = 'responsable_logistique'

const ADMIN_SI_ALIASES = new Set([
  ROLE_ADMIN_SI,
  'admin',
  'administrateur_si',
  'Administrateur SI',
  'Administrateur système'
])

const PHARMACIEN_ALIASES = new Set([
  ROLE_PHARMACIEN,
  'chef_service',
  'pharmacien',
  'Pharmacien hospitalier'
])

const PREPARATEUR_ALIASES = new Set([
  ROLE_PREPARATEUR,
  'assistant',
  'Préparateur',
  'Preparateur'
])

const RESPONSABLE_LOGISTIQUE_ALIASES = new Set([
  ROLE_RESPONSABLE_LOGISTIQUE,
  'Responsable logistique'
])

export function normalizeRole(role?: UserRole | null): string {
  if (!role) return ''
  if (ADMIN_SI_ALIASES.has(role)) return ROLE_ADMIN_SI
  if (PHARMACIEN_ALIASES.has(role)) return ROLE_PHARMACIEN
  if (PREPARATEUR_ALIASES.has(role)) return ROLE_PREPARATEUR
  if (RESPONSABLE_LOGISTIQUE_ALIASES.has(role)) return ROLE_RESPONSABLE_LOGISTIQUE
  return role
}

export function displayRoleLabel(userOrRole?: AuthUser | UserRole | null): string {
  const role = typeof userOrRole === 'string' ? userOrRole : userOrRole?.role
  const normalized = normalizeRole(role)
  const labels: Record<string, string> = {
    [ROLE_ADMIN_SI]: 'Administrateur SI',
    [ROLE_PHARMACIEN]: 'Pharmacien hospitalier',
    [ROLE_PREPARATEUR]: 'Préparateur',
    [ROLE_RESPONSABLE_LOGISTIQUE]: 'Responsable logistique'
  }
  return labels[normalized] || (typeof userOrRole === 'string' ? userOrRole : userOrRole?.role_label || role || '')
}

export function isAdminSi(user?: Pick<AuthUser, 'role'> | null): boolean {
  return normalizeRole(user?.role) === ROLE_ADMIN_SI
}

export function isPharmacien(user?: Pick<AuthUser, 'role'> | null): boolean {
  return normalizeRole(user?.role) === ROLE_PHARMACIEN
}

export function isPreparateur(user?: Pick<AuthUser, 'role'> | null): boolean {
  return normalizeRole(user?.role) === ROLE_PREPARATEUR
}

export function isResponsableLogistique(user?: Pick<AuthUser, 'role'> | null): boolean {
  return normalizeRole(user?.role) === ROLE_RESPONSABLE_LOGISTIQUE
}

export function isPrimaryAdminSi(user?: Pick<AuthUser, 'role' | 'username'> | null): boolean {
  return isAdminSi(user) && user?.username === 'admin_principal'
}

export function canManageUsers(user?: Pick<AuthUser, 'role'> | null): boolean {
  return isAdminSi(user)
}

export function canManageNonAdminUsers(user?: Pick<AuthUser, 'role'> | null): boolean {
  return isAdminSi(user) || isPharmacien(user)
}

export function canManageArticles(user?: Pick<AuthUser, 'role'> | null): boolean {
  return isAdminSi(user) || isPharmacien(user) || isPreparateur(user)
}

export function canReadArticles(user?: Pick<AuthUser, 'role'> | null): boolean {
  return isAdminSi(user) || isPharmacien(user) || isPreparateur(user) || isResponsableLogistique(user)
}

export function canAccessAdminUsers(user?: Pick<AuthUser, 'role'> | null): boolean {
  return canManageNonAdminUsers(user)
}

export function canAccessTraceability(user?: Pick<AuthUser, 'role'> | null): boolean {
  return isAdminSi(user)
}

export function canAccessGlobalExport(user?: Pick<AuthUser, 'role'> | null): boolean {
  return isAdminSi(user) || isPharmacien(user)
}

export function canManageUserTarget(
  actor?: Pick<AuthUser, 'role'> | null,
  target?: Pick<AuthUser, 'role' | 'username'> | null
): boolean {
  if (!actor || !target || isPrimaryAdminSi(target)) return false
  if (isAdminSi(actor)) return !isAdminSi(target)
  return isPharmacien(actor) && !isAdminSi(target)
}

export function canDeactivateUserTarget(
  actor?: Pick<AuthUser, 'id_user' | 'role'> | null,
  target?: Pick<AuthUser, 'id_user' | 'role' | 'username' | 'is_active'> | null
): boolean {
  if (!actor || !target || target.is_active === false) return false
  if (actor.id_user === target.id_user) return false
  return canManageUserTarget(actor, target)
}

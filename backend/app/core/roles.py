from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from app.schemas.auth import AccessLevel


class RoleBearer(Protocol):
    role: str
    username: str


ADMIN_SI = "admin_si"
PHARMACIEN_HOSPITALIER = "pharmacien_hospitalier"
PREPARATEUR = "preparateur"
RESPONSABLE_LOGISTIQUE = "responsable_logistique"

LEGACY_ADMIN = "admin"
LEGACY_CHEF_SERVICE = "chef_service"
LEGACY_ASSISTANT = "assistant"
LEGACY_ADMIN_SYSTEME_LABEL = "Administrateur système"

ROLE_ADMIN_SI_ALIASES = frozenset({
    ADMIN_SI,
    LEGACY_ADMIN,
    "administrateur_si",
    "Administrateur SI",
    LEGACY_ADMIN_SYSTEME_LABEL,
})
ROLE_PHARMACIEN_ALIASES = frozenset({
    PHARMACIEN_HOSPITALIER,
    LEGACY_CHEF_SERVICE,
    "pharmacien",
    "Pharmacien hospitalier",
})
ROLE_PREPARATEUR_ALIASES = frozenset({
    PREPARATEUR,
    LEGACY_ASSISTANT,
    "Préparateur",
    "Preparateur",
})
ROLE_RESPONSABLE_LOGISTIQUE_ALIASES = frozenset({
    RESPONSABLE_LOGISTIQUE,
    "Responsable logistique",
})

MANAGED_ROLE_VALUES = (
    ADMIN_SI,
    PHARMACIEN_HOSPITALIER,
    PREPARATEUR,
    RESPONSABLE_LOGISTIQUE,
    LEGACY_ADMIN,
    LEGACY_CHEF_SERVICE,
    LEGACY_ASSISTANT,
)

ROLE_DISPLAY_LABELS: dict[str, str] = {
    ADMIN_SI: "Administrateur SI",
    LEGACY_ADMIN: "Administrateur SI",
    "administrateur_si": "Administrateur SI",
    "Administrateur SI": "Administrateur SI",
    LEGACY_ADMIN_SYSTEME_LABEL: "Administrateur SI",
    PHARMACIEN_HOSPITALIER: "Pharmacien hospitalier",
    LEGACY_CHEF_SERVICE: "Pharmacien hospitalier",
    "pharmacien": "Pharmacien hospitalier",
    "Pharmacien hospitalier": "Pharmacien hospitalier",
    PREPARATEUR: "Préparateur",
    LEGACY_ASSISTANT: "Préparateur",
    "Préparateur": "Préparateur",
    "Preparateur": "Préparateur",
    RESPONSABLE_LOGISTIQUE: "Responsable logistique",
    "Responsable logistique": "Responsable logistique",
}

ROLE_ACCESS_LEVELS: dict[str, AccessLevel] = {
    ADMIN_SI: "admin",
    LEGACY_ADMIN: "admin",
    "administrateur_si": "admin",
    "Administrateur SI": "admin",
    LEGACY_ADMIN_SYSTEME_LABEL: "admin",
    PHARMACIEN_HOSPITALIER: "complete",
    LEGACY_CHEF_SERVICE: "complete",
    "pharmacien": "complete",
    "Pharmacien hospitalier": "complete",
    PREPARATEUR: "partial",
    LEGACY_ASSISTANT: "partial",
    "Préparateur": "partial",
    "Preparateur": "partial",
    RESPONSABLE_LOGISTIQUE: "readonly",
    "Responsable logistique": "readonly",
}


def normalize_role(role: str | None) -> str:
    if role in ROLE_ADMIN_SI_ALIASES:
        return ADMIN_SI
    if role in ROLE_PHARMACIEN_ALIASES:
        return PHARMACIEN_HOSPITALIER
    if role in ROLE_PREPARATEUR_ALIASES:
        return PREPARATEUR
    if role in ROLE_RESPONSABLE_LOGISTIQUE_ALIASES:
        return RESPONSABLE_LOGISTIQUE
    return (role or "").strip()


def get_role_label(role: str | None) -> str:
    normalized = normalize_role(role)
    return ROLE_DISPLAY_LABELS.get(role or "", ROLE_DISPLAY_LABELS.get(normalized, role or ""))


def get_access_level(role: str | None) -> AccessLevel:
    normalized = normalize_role(role)
    return ROLE_ACCESS_LEVELS.get(role or "", ROLE_ACCESS_LEVELS.get(normalized, "partial"))


def is_admin_si(user: RoleBearer | None) -> bool:
    return normalize_role(user.role if user else None) == ADMIN_SI


def is_pharmacien(user: RoleBearer | None) -> bool:
    return normalize_role(user.role if user else None) == PHARMACIEN_HOSPITALIER


def is_preparateur(user: RoleBearer | None) -> bool:
    return normalize_role(user.role if user else None) == PREPARATEUR


def is_responsable_logistique(user: RoleBearer | None) -> bool:
    return normalize_role(user.role if user else None) == RESPONSABLE_LOGISTIQUE


def is_primary_admin_si(user: RoleBearer | None) -> bool:
    return is_admin_si(user) and user is not None and user.username == "admin_principal"


def can_manage_users(user: RoleBearer | None) -> bool:
    return is_admin_si(user)


def can_manage_non_admin_users(user: RoleBearer | None) -> bool:
    return is_admin_si(user) or is_pharmacien(user)


def can_manage_articles(user: RoleBearer | None) -> bool:
    return is_admin_si(user) or is_pharmacien(user) or is_preparateur(user)


def can_read_articles(user: RoleBearer | None) -> bool:
    return (
        is_admin_si(user)
        or is_pharmacien(user)
        or is_preparateur(user)
        or is_responsable_logistique(user)
    )


def can_access_admin_users(user: RoleBearer | None) -> bool:
    return can_manage_non_admin_users(user)


def can_access_traceability(user: RoleBearer | None) -> bool:
    return is_admin_si(user)


def can_access_global_export(user: RoleBearer | None) -> bool:
    return is_admin_si(user) or is_pharmacien(user)


Permission = Callable[[RoleBearer | None], bool]

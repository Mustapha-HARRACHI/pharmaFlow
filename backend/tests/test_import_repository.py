from datetime import date

import pytest

from app.repositories.import_repository import (
    create_audit_log,
    get_article_by_identity,
    get_or_create_article,
    upsert_commercial,
    upsert_consommation,
)


class DummySession:
    def get(self, *_args: object, **_kwargs: object) -> None:
        return None


def test_import_repository_exports_required_helpers() -> None:
    assert callable(get_article_by_identity)
    assert callable(get_or_create_article)
    assert callable(upsert_commercial)
    assert callable(upsert_consommation)
    assert callable(create_audit_log)


def test_upsert_consommation_rejects_empty_article() -> None:
    with pytest.raises(ValueError, match="article must not be empty"):
        upsert_consommation(
            DummySession(),  # type: ignore[arg-type]
            famille_code=900,
            article="   ",
            date_consommation=date(2026, 1, 1),
            qte=10,
        )


def test_upsert_consommation_rejects_missing_date() -> None:
    with pytest.raises(ValueError, match="date_consommation must not be None"):
        upsert_consommation(
            DummySession(),  # type: ignore[arg-type]
            famille_code=900,
            article="PARACETAMOL CP 500MG",
            date_consommation=None,  # type: ignore[arg-type]
            qte=10,
        )

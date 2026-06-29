from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.repositories.risk_repository import RiskCommercialLine
from app.schemas.forecasts import (
    ArticleForecastResponse,
    ForecastHistoryPoint,
    ForecastParameters,
    ForecastWeeklyPoint,
)
from app.services import forecast_service, risk_service


REFERENCE_DATE = date(2026, 4, 29)


def _article(article_id: int, name: str) -> SimpleNamespace:
    return SimpleNamespace(
        id_article=article_id,
        nomenclature=name,
        dci=f"{name} DCI",
        famille_code=900,
    )


def _forecast(
    article_id: int,
    *,
    from_cache: bool,
    horizon_mode: str = "expiry_date",
) -> ArticleForecastResponse:
    return ArticleForecastResponse(
        article_id=article_id,
        model_name="pytest_risk_forecast",
        ensemble_strategy="pytest",
        horizon_mode=horizon_mode,
        horizon_weeks=4,
        reference_date=REFERENCE_DATE,
        latest_expiry_date=(
            REFERENCE_DATE + timedelta(days=20)
            if horizon_mode == "expiry_date"
            else None
        ),
        target_date=(
            REFERENCE_DATE + timedelta(days=20)
            if horizon_mode == "expiry_date"
            else None
        ),
        forecast_until_week_end=REFERENCE_DATE + timedelta(days=21),
        from_cache=from_cache,
        classe="smooth",
        adi=1,
        cv2=0,
        positive_weeks=5,
        history_until_week_end=REFERENCE_DATE,
        source_consumption_count=5,
        source_consumption_total_qte=Decimal("50.000"),
        stock_securite=Decimal("5.000"),
        point_cmd=Decimal("15.000"),
        parameters=ForecastParameters(
            lead_time_weeks=26,
            safety_factor=Decimal("1.65"),
            sigma_delay=Decimal("0"),
        ),
        history_weekly=[
            ForecastHistoryPoint(
                week_start=REFERENCE_DATE - timedelta(days=6),
                week_end=REFERENCE_DATE,
                qte=Decimal("10.000"),
            )
        ],
        forecast_weekly=[
            ForecastWeeklyPoint(
                week_start=REFERENCE_DATE - timedelta(days=13),
                week_end=REFERENCE_DATE - timedelta(days=7),
                qte_prevue=Decimal("700.000"),
            ),
            ForecastWeeklyPoint(
                week_start=REFERENCE_DATE + timedelta(days=1),
                week_end=REFERENCE_DATE + timedelta(days=7),
                qte_prevue=Decimal("7.000"),
            ),
            ForecastWeeklyPoint(
                week_start=REFERENCE_DATE + timedelta(days=8),
                week_end=REFERENCE_DATE + timedelta(days=14),
                qte_prevue=Decimal("7.000"),
            ),
            ForecastWeeklyPoint(
                week_start=REFERENCE_DATE + timedelta(days=15),
                week_end=REFERENCE_DATE + timedelta(days=21),
                qte_prevue=Decimal("7.000"),
            ),
        ],
    )


def _commercial(
    article_id: int,
    line_id: int,
    *,
    stock: int,
    expiry_days: int | None,
) -> RiskCommercialLine:
    return RiskCommercialLine(
        id_article=article_id,
        idarticulo=line_id,
        articulo=f"COMMERCIAL {line_id}",
        stock=stock,
        lot=f"LOT-{line_id}",
        date_peremption=(
            REFERENCE_DATE + timedelta(days=expiry_days)
            if expiry_days is not None
            else None
        ),
        depot_label="CENTRAL",
    )


def _consumptions() -> list[SimpleNamespace]:
    return [
        SimpleNamespace(
            date_consommation=REFERENCE_DATE - timedelta(days=30),
            qte=Decimal("30.000"),
        ),
        SimpleNamespace(
            date_consommation=REFERENCE_DATE - timedelta(days=120),
            qte=Decimal("40.000"),
        ),
        SimpleNamespace(
            date_consommation=REFERENCE_DATE - timedelta(days=400),
            qte=Decimal("50.000"),
        ),
    ]


def _mock_page_data(
    monkeypatch: pytest.MonkeyPatch,
    articles: list[SimpleNamespace],
    *,
    stocks_by_article: dict[int, tuple[int, int]] | None = None,
) -> None:
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_data_reference_date",
        lambda _db: REFERENCE_DATE,
    )
    monkeypatch.setattr(
        risk_service.risk_repository,
        "count_family_900_article_candidates",
        lambda _db, **_kwargs: len(articles),
    )
    monkeypatch.setattr(
        risk_service.risk_repository,
        "list_family_900_article_candidates",
        lambda _db, page, page_size, **_kwargs: articles[
            (page - 1) * page_size:page * page_size
        ],
    )
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_commercial_lines_for_articles",
        lambda _db, article_ids: {
            article_id: [
                _commercial(
                    article_id,
                    article_id * 10,
                    stock=(stocks_by_article or {}).get(
                        article_id,
                        (20, 30),
                    )[0],
                    expiry_days=10,
                ),
                _commercial(
                    article_id,
                    article_id * 10 + 1,
                    stock=(stocks_by_article or {}).get(
                        article_id,
                        (20, 30),
                    )[1],
                    expiry_days=20,
                ),
            ]
            for article_id in article_ids
        },
    )
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_consumptions_for_articles",
        lambda _db, page_articles, **_kwargs: {
            article.id_article: _consumptions()
            for article in page_articles
        },
    )


def test_evaluate_risks_builds_page_items_and_cache_counters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "ALPHA"), _article(2, "BETA")]
    _mock_page_data(monkeypatch, articles)
    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: _forecast(
            article_id,
            from_cache=article_id == 1,
        ),
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    assert response.reference_date == REFERENCE_DATE
    assert response.page == 1
    assert response.page_size == 10
    assert response.total == 2
    assert response.pages == 1
    assert response.cache_hits == 1
    assert response.forecasts_generated == 1
    assert response.skipped == 0
    assert len(response.items) == 2

    first = response.items[0]
    assert first.stock_total == Decimal("50.000")
    assert first.prevision_qte == sum(
        (
            line.prevision_qte
            for line in first.commercial_lines
            if line.prevision_qte is not None
        ),
        Decimal("0"),
    )
    assert first.commercial_lines_count == 2
    assert first.forecast.status == "cached"
    assert first.forecast.forecast_end == REFERENCE_DATE + timedelta(days=21)
    assert first.shortage.level in {"high", "medium", "low"}
    assert first.traditional.stock_min_trad == Decimal("102.857")
    assert first.traditional.stock_max_trad == Decimal("128.571")
    assert first.traditional.point_cmd_trad == Decimal("34.286")
    assert first.nearest_expiry_date == REFERENCE_DATE + timedelta(days=10)
    assert len(first.commercial_lines) == 2
    assert all(
        line.prevision_qte is not None
        for line in first.commercial_lines
    )


def test_risks_request_expiry_date_forecast_for_dated_commercial_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "ALPHA")]
    _mock_page_data(monkeypatch, articles)
    requested_modes: list[str] = []

    def forecast_article(
        _db: object,
        article_id: int,
        *,
        horizon_mode: str,
    ) -> ArticleForecastResponse:
        requested_modes.append(horizon_mode)
        return _forecast(
            article_id,
            from_cache=True,
            horizon_mode=horizon_mode,
        )

    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        forecast_article,
    )

    risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    assert requested_modes == ["expiry_date"]


def test_risks_use_next_year_safely_when_no_expiry_date_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "ALPHA")]
    _mock_page_data(monkeypatch, articles)
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_commercial_lines_for_articles",
        lambda _db, article_ids: {
            article_id: [
                _commercial(
                    article_id,
                    article_id * 10,
                    stock=20,
                    expiry_days=None,
                )
            ]
            for article_id in article_ids
        },
    )
    requested_modes: list[str] = []

    def forecast_article(
        _db: object,
        article_id: int,
        *,
        horizon_mode: str,
    ) -> ArticleForecastResponse:
        requested_modes.append(horizon_mode)
        return _forecast(
            article_id,
            from_cache=True,
            horizon_mode=horizon_mode,
        )

    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        forecast_article,
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    assert requested_modes == ["next_year"]
    assert response.items[0].commercial_lines[0].rupture_level is None
    assert (
        response.items[0].commercial_lines[0].demand_until_expiry_qte
        is None
    )


def test_one_line_child_uses_uncapped_forecast_and_parent_rupture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "ALPHA")]
    _mock_page_data(monkeypatch, articles)
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_commercial_lines_for_articles",
        lambda _db, article_ids: {
            article_id: [
                _commercial(
                    article_id,
                    article_id * 10,
                    stock=2,
                    expiry_days=4,
                )
            ]
            for article_id in article_ids
        },
    )
    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: _forecast(
            article_id,
            from_cache=True,
        ),
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    child = response.items[0].commercial_lines[0]
    assert child.prevision_qte == Decimal("4.000")
    assert child.demand_until_expiry_qte == Decimal("4.000")
    assert child.manque_qte == Decimal("2.000")
    assert child.expiry_risk_percent == Decimal("0.000")
    assert response.items[0].manque_qte == Decimal("2.000")
    assert child.rupture_level == "high"


def test_one_line_amiodarone_like_forecast_is_not_capped_by_stock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "AMIODARONE INJ 150MG")]
    _mock_page_data(monkeypatch, articles)
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_commercial_lines_for_articles",
        lambda _db, article_ids: {
            article_id: [
                _commercial(
                    article_id,
                    article_id * 10,
                    stock=226,
                    expiry_days=21,
                )
            ]
            for article_id in article_ids
        },
    )
    forecast = _forecast(1, from_cache=True)
    forecast.forecast_weekly[1].qte_prevue = Decimal("733.000")
    forecast.forecast_weekly[2].qte_prevue = Decimal("733.000")
    forecast.forecast_weekly[3].qte_prevue = Decimal("733.000")
    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        lambda _db, _article_id, **_kwargs: forecast,
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    item = response.items[0]
    child = item.commercial_lines[0]
    assert child.prevision_qte == Decimal("2199.000")
    assert item.prevision_qte == Decimal("2199.000")
    assert child.manque_qte == Decimal("1973.000")
    assert item.manque_qte == Decimal("1973.000")
    assert child.expiry_risk_percent == Decimal("0.000")


@pytest.mark.parametrize(
    ("stock", "expected_level"),
    [
        (5, "high"),
        (10, "medium"),
        (20, "low"),
    ],
)
def test_one_line_rupture_uses_article_stock_thresholds(
    monkeypatch: pytest.MonkeyPatch,
    stock: int,
    expected_level: str,
) -> None:
    articles = [_article(1, "ALPHA")]
    _mock_page_data(monkeypatch, articles)
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_commercial_lines_for_articles",
        lambda _db, article_ids: {
            article_id: [
                _commercial(
                    article_id,
                    article_id * 10,
                    stock=stock,
                    expiry_days=10,
                )
            ]
            for article_id in article_ids
        },
    )
    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: _forecast(
            article_id,
            from_cache=True,
        ),
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    item = response.items[0]
    assert item.shortage.level == expected_level
    assert item.commercial_lines[0].rupture_level == expected_level


def test_multi_line_response_uses_interval_demand_and_carried_deficit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "ALPHA")]
    _mock_page_data(monkeypatch, articles)
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_commercial_lines_for_articles",
        lambda _db, article_ids: {
            article_id: [
                _commercial(
                    article_id,
                    article_id * 10 + 1,
                    stock=1,
                    expiry_days=7,
                ),
                _commercial(
                    article_id,
                    article_id * 10,
                    stock=2,
                    expiry_days=4,
                ),
            ]
            for article_id in article_ids
        },
    )
    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: _forecast(
            article_id,
            from_cache=True,
        ),
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    item = response.items[0]
    first, second = item.commercial_lines
    assert [line.idarticulo for line in item.commercial_lines] == [10, 11]
    assert first.prevision_qte == Decimal("4.000")
    assert first.interval_forecast_qte == Decimal("4.000")
    assert first.incoming_deficit_qte == Decimal("0.000")
    assert first.balance_qte == Decimal("-2.000")
    assert second.prevision_qte == Decimal("3.000")
    assert second.incoming_deficit_qte == Decimal("2.000")
    assert second.effective_stock_qte == Decimal("-1.000")
    assert second.balance_qte == Decimal("-4.000")
    assert first.manque_qte == Decimal("2.000")
    assert first.expiry_risk_percent == Decimal("0.000")
    assert second.manque_qte == Decimal("4.000")
    assert second.expiry_risk_percent == Decimal("0.000")
    assert item.prevision_qte == Decimal("7.000")
    assert item.manque_qte == Decimal("4.000")
    assert item.shortage.level == "high"
    assert item.expiry.worst_percent == Decimal("0.000")


def test_one_line_parent_prevision_equals_child_prevision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "ALPHA")]
    _mock_page_data(monkeypatch, articles)
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_commercial_lines_for_articles",
        lambda _db, article_ids: {
            article_id: [
                _commercial(
                    article_id,
                    article_id * 10,
                    stock=20,
                    expiry_days=10,
                )
            ]
            for article_id in article_ids
        },
    )
    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: _forecast(
            article_id,
            from_cache=True,
        ),
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    item = response.items[0]
    assert len(item.commercial_lines) == 1
    assert item.prevision_qte == item.commercial_lines[0].prevision_qte


def test_parent_prevision_is_null_when_no_child_is_calculable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "ALPHA")]
    _mock_page_data(monkeypatch, articles)
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_commercial_lines_for_articles",
        lambda _db, article_ids: {
            article_id: [
                _commercial(
                    article_id,
                    article_id * 10,
                    stock=20,
                    expiry_days=None,
                )
            ]
            for article_id in article_ids
        },
    )
    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: _forecast(
            article_id,
            from_cache=True,
        ),
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    item = response.items[0]
    assert item.prevision_qte is None
    assert item.commercial_lines[0].prevision_qte is None


def test_parent_prevision_sums_only_calculable_children(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "ALPHA")]
    _mock_page_data(monkeypatch, articles)
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_commercial_lines_for_articles",
        lambda _db, article_ids: {
            article_id: [
                _commercial(
                    article_id,
                    article_id * 10,
                    stock=20,
                    expiry_days=10,
                ),
                _commercial(
                    article_id,
                    article_id * 10 + 1,
                    stock=30,
                    expiry_days=None,
                ),
            ]
            for article_id in article_ids
        },
    )
    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: _forecast(
            article_id,
            from_cache=True,
        ),
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    item = response.items[0]
    calculable = [
        line.prevision_qte
        for line in item.commercial_lines
        if line.prevision_qte is not None
    ]
    assert len(calculable) == 1
    assert item.prevision_qte == calculable[0]


def test_calculated_sorting_is_global_before_pagination(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [
        _article(1, "ALPHA"),
        _article(2, "BETA"),
        _article(3, "GAMMA"),
    ]
    _mock_page_data(
        monkeypatch,
        articles,
        stocks_by_article={
            1: (5, 5),
            2: (50, 50),
            3: (20, 20),
        },
    )
    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: _forecast(
            article_id,
            from_cache=True,
        ),
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=1,
        sort_by="stock_total",
        sort_dir="desc",
    )

    assert response.total == 3
    assert [item.article_id for item in response.items] == [2]


def _sortable_item(
    article_id: int,
    *,
    shortage_level: str = "low",
    manque_qte: Decimal | None = Decimal("1"),
    nearest_expiry_date: date | None = REFERENCE_DATE,
    expiry_percent: Decimal | None = Decimal("10"),
) -> SimpleNamespace:
    return SimpleNamespace(
        article_id=article_id,
        forecast=SimpleNamespace(
            stock_securite=Decimal("1"),
            point_cmd=Decimal("1"),
        ),
        stock_total=Decimal("1"),
        prevision_qte=Decimal("1"),
        manque_qte=manque_qte,
        nearest_expiry_date=nearest_expiry_date,
        shortage=SimpleNamespace(level=shortage_level),
        expiry=SimpleNamespace(worst_percent=expiry_percent),
    )


def test_shortage_sort_uses_business_severity_and_article_id_fallback() -> None:
    items = [
        _sortable_item(4, shortage_level="high"),
        _sortable_item(3, shortage_level="low"),
        _sortable_item(2, shortage_level="medium"),
        _sortable_item(1, shortage_level="low"),
    ]

    sorted_items = risk_service._sort_risk_items(  # noqa: SLF001
        items,  # type: ignore[arg-type]
        sort_by="shortage_level",
        sort_dir="asc",
    )

    assert [item.article_id for item in sorted_items] == [1, 3, 2, 4]


@pytest.mark.parametrize(
    ("sort_dir", "expected_ids"),
    [
        ("asc", [2, 3, 1]),
        ("desc", [1, 3, 2]),
    ],
)
def test_manque_sort_uses_missing_quantity(sort_dir: str, expected_ids: list[int]) -> None:
    items = [
        _sortable_item(1, manque_qte=Decimal("12")),
        _sortable_item(2, manque_qte=Decimal("0")),
        _sortable_item(3, manque_qte=Decimal("5")),
    ]

    sorted_items = risk_service._sort_risk_items(  # noqa: SLF001
        items,  # type: ignore[arg-type]
        sort_by="manque_qte",
        sort_dir=sort_dir,  # type: ignore[arg-type]
    )

    assert [item.article_id for item in sorted_items] == expected_ids


@pytest.mark.parametrize("sort_by", ["nearest_expiry_date", "expiry_percent"])
@pytest.mark.parametrize("sort_dir", ["asc", "desc"])
def test_nullable_sorts_keep_nulls_last(
    sort_by: str,
    sort_dir: str,
) -> None:
    items = [
        _sortable_item(
            1,
            nearest_expiry_date=None,
            expiry_percent=None,
        ),
        _sortable_item(
            2,
            nearest_expiry_date=REFERENCE_DATE + timedelta(days=2),
            expiry_percent=Decimal("20"),
        ),
        _sortable_item(
            3,
            nearest_expiry_date=REFERENCE_DATE + timedelta(days=1),
            expiry_percent=Decimal("10"),
        ),
    ]

    sorted_items = risk_service._sort_risk_items(  # noqa: SLF001
        items,  # type: ignore[arg-type]
        sort_by=sort_by,  # type: ignore[arg-type]
        sort_dir=sort_dir,  # type: ignore[arg-type]
    )

    assert sorted_items[-1].article_id == 1


def test_evaluate_risks_clips_forecast_points_before_reference_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "ALPHA")]
    _mock_page_data(monkeypatch, articles)
    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        lambda _db, article_id, **_kwargs: _forecast(
            article_id,
            from_cache=True,
        ),
    )
    captured: dict[str, object] = {}
    original = risk_service.calculate_shortage_risk

    def capture_shortage(**kwargs):
        captured["forecast_weekly"] = kwargs["forecast_weekly"]
        return original(**kwargs)

    monkeypatch.setattr(
        risk_service,
        "calculate_shortage_risk",
        capture_shortage,
    )

    risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    forecast_points = captured["forecast_weekly"]
    assert len(forecast_points) == 3
    assert forecast_points[0].week_end > REFERENCE_DATE


def test_one_article_failure_is_skipped_without_breaking_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    articles = [_article(1, "ALPHA"), _article(2, "BETA")]
    _mock_page_data(monkeypatch, articles)

    def forecast_article(_db, article_id: int, **_kwargs):
        if article_id == 1:
            raise forecast_service.ForecastEligibilityError("not forecastable")
        return _forecast(article_id, from_cache=True)

    monkeypatch.setattr(
        risk_service.forecast_service,
        "forecast_article",
        forecast_article,
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=10,
    )

    assert [item.article_id for item in response.items] == [2]
    assert response.skipped == 1
    assert response.errors_count == 1
    assert response.cache_hits == 1


def test_page_size_is_capped_and_invalid_page_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        risk_service.risk_repository,
        "get_data_reference_date",
        lambda _db: None,
    )

    response = risk_service.evaluate_risks(
        object(),  # type: ignore[arg-type]
        page=1,
        page_size=99,
    )

    assert response.page_size == 20
    with pytest.raises(risk_service.RiskPaginationError):
        risk_service.evaluate_risks(
            object(),  # type: ignore[arg-type]
            page=0,
            page_size=10,
        )

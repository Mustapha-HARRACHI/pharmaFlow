from __future__ import annotations

from datetime import date
from decimal import Decimal
from math import ceil
from pathlib import Path
import re
import unicodedata
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.article import Article
from app.models.atc_code import AtcCode
from app.repositories import article_repository
from app.schemas.articles import (
    ArticleActiveFilter,
    ArticleConsumptionChartPoint,
    ArticleConsumptionRow,
    ArticleCreateRequest,
    ArticleDemandProfile,
    ArticleDepotOption,
    ArticleDetailResponse,
    ArticleFamilyOption,
    ArticleListItem,
    ArticleListResponse,
    ArticleListStats,
    ArticleOptionFamily,
    ArticleOptionsResponse,
    ArticlePatch,
    ArticleSortBy,
    ArticleSortOrder,
    ArticleViewCommercialLine,
    ArticleViewConsumptions,
    ArticleViewInfo,
    ArticleViewResponse,
    ArticleViewStockSummary,
    CommercialCreate,
    CommercialLineResponse,
    CommercialPatch,
)
from app.services import article_classification_service
from app.services.demand_analysis_service import analyze_demand
from app.utils.dci_matching import compare_dci, fuzzy_score, normalize_dci, normalize_dci_soft


NO_DCI_DISPLAY_CLASS = "Dispositif médical"
EMPTY_DISPLAY = "—"
NO_DCI_VALUE = "Pas de Dci"
ARTICLE_IMAGE_MAX_BYTES = 5 * 1024 * 1024
ARTICLE_IMAGE_PUBLIC_PREFIX = "/static/article-images"
ARTICLE_IMAGE_UPLOAD_DIR = (
    Path(__file__).resolve().parents[2] / "static" / "article-images"
)
ARTICLE_IMAGE_ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
ARTICLE_IMAGE_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpg"),
)
AtcMatchReference = tuple[AtcCode, str]


class ArticleValidationError(ValueError):
    pass


class ArticleImageUploadError(ValueError):
    pass


def normalize_article_dci(value: str | None) -> str:
    if value is None or not value.strip():
        return NO_DCI_VALUE
    collapsed = re.sub(r"\s+", " ", value.strip())
    if collapsed.lower() == NO_DCI_VALUE.lower():
        return NO_DCI_VALUE
    return collapsed.lower()


def normalize_article_nomenclature(value: str | None) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", value.strip()).upper()


def normalize_article_description(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


def upload_article_image(
    db: Session,
    *,
    id_article: int,
    file_bytes: bytes,
    original_filename: str | None,
) -> ArticleDetailResponse | None:
    article = article_repository.get_article_by_id(db, id_article)
    if article is None:
        return None

    extension = _detect_article_image_extension(file_bytes, original_filename)
    file_name = f"article_{id_article}_{uuid4().hex}.{extension}"
    ARTICLE_IMAGE_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    image_path = ARTICLE_IMAGE_UPLOAD_DIR / file_name

    old_image_path = article.image_path
    try:
        image_path.write_bytes(file_bytes)
        article_repository.update_article_fields(
            db,
            id_article=id_article,
            image_path=f"{ARTICLE_IMAGE_PUBLIC_PREFIX}/{file_name}",
            set_image_path=True,
        )
        db.commit()
        _delete_local_article_image(old_image_path)
        return build_article_detail_response(db, id_article)
    except Exception:
        db.rollback()
        try:
            image_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def delete_article_image(db: Session, id_article: int) -> ArticleDetailResponse | None:
    article = article_repository.get_article_by_id(db, id_article)
    if article is None:
        return None

    old_image_path = article.image_path
    try:
        article_repository.update_article_fields(
            db,
            id_article=id_article,
            image_path=None,
            set_image_path=True,
        )
        db.commit()
        _delete_local_article_image(old_image_path)
        return build_article_detail_response(db, id_article)
    except Exception:
        db.rollback()
        raise


def normalize_commercial_articulo(value: str | None) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", value.strip())


def validate_family_code(famille_code: int) -> None:
    if famille_code not in article_repository.FAMILY_LABELS:
        raise ArticleValidationError("Famille invalide.")


def validate_expiry_date(date_peremption: date | None) -> None:
    if date_peremption is not None and date_peremption < date.today():
        raise ArticleValidationError("Date de péremption déjà dépassée.")


def _decimal_positive(value: Decimal | float | int | None, message: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except Exception as exc:
        raise ArticleValidationError(message) from exc
    if amount <= 0:
        raise ArticleValidationError(message)
    return amount


def _validate_stock(stock: int | None) -> int:
    if not isinstance(stock, int) or stock <= 0:
        raise ArticleValidationError("Stock invalide.")
    return stock


def derive_atc_and_class(
    article_dci: str,
    atc_codes: list[AtcCode],
    therapy_map: dict[str, str],
) -> dict[str, str | None]:
    if normalize_dci(article_dci) == "PAS DE DCI":
        return {
            "atc": EMPTY_DISPLAY,
            "niveau_2": None,
            "classe": NO_DCI_DISPLAY_CLASS,
        }

    best_match: tuple[float, int, AtcCode] | None = None
    for atc_code in atc_codes:
        result = compare_dci(article_dci, atc_code.dci)
        if not result.is_match:
            continue

        priority = 1 if result.match_type in {
            "MATCH_RULE_1_SOFT_EXACT",
            "MATCH_RULE_2_ATC_INCLUDED_IN_ARTICLE",
        } else 0
        candidate = (result.score, priority, atc_code)
        if best_match is None or candidate[:2] > best_match[:2]:
            best_match = candidate

    if best_match is None:
        return {
            "atc": EMPTY_DISPLAY,
            "niveau_2": None,
            "classe": EMPTY_DISPLAY,
        }

    matched_atc = best_match[2]
    return {
        "atc": matched_atc.atc,
        "niveau_2": matched_atc.niveau_2,
        "classe": therapy_map.get(matched_atc.niveau_2, EMPTY_DISPLAY),
    }


def calculate_abc_classes(
    consumption_values_by_article_id: dict[int, Decimal | float | int],
    active_article_ids: list[int],
) -> dict[int, str]:
    consumption_values = {
        article_id: Decimal(str(consumption_values_by_article_id.get(article_id, 0) or 0))
        for article_id in active_article_ids
    }
    total_global = sum(consumption_values.values(), Decimal("0"))
    if total_global <= 0:
        return {article_id: EMPTY_DISPLAY for article_id in active_article_ids}

    abc_classes: dict[int, str] = {}
    cumulative = Decimal("0")
    for article_id in sorted(active_article_ids, key=lambda item_id: consumption_values[item_id], reverse=True):
        if consumption_values[article_id] <= 0:
            abc_classes[article_id] = "C"
            continue

        cumulative += consumption_values[article_id]
        cumulative_percentage = (cumulative / total_global) * Decimal("100")
        if cumulative_percentage <= Decimal("80"):
            abc_classes[article_id] = "A"
        elif cumulative_percentage <= Decimal("95"):
            abc_classes[article_id] = "B"
        else:
            abc_classes[article_id] = "C"

    return abc_classes


def abc_sort_rank(value: str | None, sort_order: ArticleSortOrder) -> int:
    if sort_order == "desc":
        ranks = {"C": 1, "B": 2, "A": 3}
    else:
        ranks = {"A": 1, "B": 2, "C": 3}
    return ranks.get(value or EMPTY_DISPLAY, 99)


def price_sort_key(value: Decimal | float | int | str | None, sort_order: ArticleSortOrder) -> tuple[int, Decimal]:
    if value is None or value == "":
        return (1, Decimal("0"))
    try:
        amount = Decimal(str(value))
    except Exception:
        return (1, Decimal("0"))
    if sort_order == "desc":
        amount = -amount
    return (0, amount)


def build_article_list_response(
    db: Session,
    *,
    search: str | None = None,
    atc: str | None = None,
    classe: str | None = None,
    famille_code: int | None = None,
    chaine_froid: bool | None = None,
    page: int = 1,
    page_size: int = 20,
    sort_by: ArticleSortBy | None = None,
    sort_order: ArticleSortOrder = "asc",
    active_filter: ArticleActiveFilter = "all",
) -> ArticleListResponse:
    _ensure_missing_classifications(db)
    safe_page = max(1, page)
    safe_page_size = max(1, page_size)
    total = article_repository.count_articles(
        db,
        search=search,
        famille_code=famille_code,
        chaine_froid=chaine_froid,
        active_filter=active_filter,
    )
    matching_articles = article_repository.list_articles_base(
        db,
        search=search,
        famille_code=famille_code,
        chaine_froid=chaine_froid,
        active_filter=active_filter,
        page=1,
        page_size=max(1, total),
    )
    matching_articles = _filter_articles_by_atc_and_class(
        matching_articles,
        atc_filter=atc,
        classe_filter=classe,
    )
    total = len(matching_articles)

    aggregate_article_ids = [article.id_article for article in matching_articles]
    aggregates = article_repository.get_article_commercial_aggregates(db, aggregate_article_ids)

    stats = article_repository.get_article_stats(db)
    families = article_repository.get_family_counts(db)
    sorted_articles = _sort_articles(
        matching_articles,
        aggregates=aggregates,
        sort_by=sort_by,
        sort_order=sort_order,
        active_filter=active_filter,
    )
    start = (safe_page - 1) * safe_page_size
    paginated_articles = sorted_articles[start:start + safe_page_size]
    atc_level_by_code = _atc_level_by_code(db)
    paginated_items = [
        _build_article_list_item(
            article,
            aggregate=aggregates.get(article.id_article, {}),
            atc_level_by_code=atc_level_by_code,
        )
        for article in paginated_articles
    ]

    return ArticleListResponse(
        items=paginated_items,
        total=total,
        page=safe_page,
        page_size=safe_page_size,
        pages=ceil(total / safe_page_size),
        stats=ArticleListStats(**stats),
        families=[ArticleFamilyOption(**family) for family in families],
    )


def build_article_options_response(db: Session) -> ArticleOptionsResponse:
    return ArticleOptionsResponse(
        families=[
            ArticleOptionFamily(famille_code=code, label=label)
            for code, label in article_repository.FAMILY_LABELS.items()
        ],
        depots=[
            ArticleDepotOption(code_depot=depot.code_depot, depot=depot.depot)
            for depot in article_repository.list_depots(db)
        ],
    )


def create_article_with_commercials(
    db: Session,
    request: ArticleCreateRequest,
) -> ArticleDetailResponse:
    try:
        nomenclature = normalize_article_nomenclature(request.article.nomenclature)
        if not nomenclature:
            raise ArticleValidationError("Nomenclature obligatoire.")
        validate_family_code(request.article.famille_code)
        if not request.commercials:
            raise ArticleValidationError("Au moins une ligne commerciale est obligatoire.")

        _validate_create_commercial_payloads(db, request.commercials)

        article = article_repository.create_article(
            db,
            dci=normalize_article_dci(request.article.dci),
            nomenclature=nomenclature,
            famille_code=request.article.famille_code,
            description=normalize_article_description(request.article.description),
            chaine_froid=request.article.chaine_froid,
        )
        for commercial in request.commercials:
            _create_commercial_row(db, article.id_article, commercial)

        article_classification_service.enrich_article(db, article)
        db.commit()
        db.refresh(article)
        return build_article_detail_response(db, article.id_article)
    except Exception:
        db.rollback()
        raise


def get_article_detail(db: Session, id_article: int) -> ArticleDetailResponse | None:
    if article_repository.get_article_by_id(db, id_article) is None:
        return None
    return build_article_detail_response(db, id_article)


def get_article_view(db: Session, id_article: int) -> ArticleViewResponse | None:
    article = article_repository.get_article_by_id(db, id_article)
    if article is None:
        return None
    _ensure_article_classification(db, article)

    stock_summary = article_repository.get_article_stock_summaries(db, [id_article]).get(id_article, {})
    commercials = article_repository.list_commercials_for_article(db, id_article)
    consumptions = article_repository.list_consumptions_for_article_identity(
        db,
        famille_code=article.famille_code,
        nomenclature=article.nomenclature,
    )
    consumption_response = _build_view_consumptions(consumptions)
    demand_analysis = analyze_demand(article.famille_code, consumptions)
    demand_profile = (
        ArticleDemandProfile(
            demand_class=demand_analysis.demand_class,
            adi=demand_analysis.adi,
            cv2=demand_analysis.cv2,
            total_weeks=len(demand_analysis.weekly_series),
            positive_weeks=demand_analysis.positive_weeks,
        )
        if demand_analysis.demand_class is not None
        and demand_analysis.adi is not None
        and demand_analysis.cv2 is not None
        else None
    )

    return ArticleViewResponse(
        article=ArticleViewInfo(
            id_article=article.id_article,
            dci=article.dci,
            nomenclature=article.nomenclature,
            famille_code=article.famille_code,
            famille_label=article_repository.get_family_label(article.famille_code),
            description=article.description,
            image_path=article.image_path,
            chaine_froid=article.chaine_froid,
            active=article.active,
            atc=article_classification_service.display_atc_code(article),
            niveau_2=_cached_niveau_2(db, article.atc_code),
            classe=article_classification_service.display_therapy_class(article),
        ),
        stock_summary=ArticleViewStockSummary(
            total_stock=int(stock_summary.get("total_stock", 0) or 0),
            stock_value=stock_summary.get("stock_value", 0) or 0,
            prix_moy=stock_summary.get("prix_moy"),
            prix_max=stock_summary.get("prix_max"),
            commercial_lines_count=int(stock_summary.get("commercial_lines_count", 0) or 0),
        ),
        commercial_lines=[
            _build_view_commercial_line_response(commercial)
            for commercial in commercials
        ],
        consumptions=consumption_response,
        abc_class=article_classification_service.display_abc_class(article),
        demand_profile=demand_profile,
        can_forecast=demand_analysis.can_forecast,
    )


def build_article_detail_response(db: Session, id_article: int) -> ArticleDetailResponse:
    article = article_repository.get_article_by_id(db, id_article)
    if article is None:
        raise ArticleValidationError("Article introuvable.")
    _ensure_article_classification(db, article)
    return ArticleDetailResponse(
        id_article=article.id_article,
        dci=article.dci,
        nomenclature=article.nomenclature,
        famille_code=article.famille_code,
        famille_label=article_repository.get_family_label(article.famille_code),
        description=article.description,
        image_path=article.image_path,
        chaine_froid=article.chaine_froid,
        active=article.active,
        commercials=[
            _build_commercial_line_response(commercial)
            for commercial in article_repository.list_commercials_for_article(db, id_article)
        ],
    )


def list_commercials_for_article(
    db: Session,
    id_article: int,
) -> list[CommercialLineResponse] | None:
    if article_repository.get_article_by_id(db, id_article) is None:
        return None
    return [
        _build_commercial_line_response(commercial)
        for commercial in article_repository.list_commercials_for_article(db, id_article)
    ]


def create_commercial_for_article(
    db: Session,
    *,
    id_article: int,
    commercial: CommercialCreate,
) -> CommercialLineResponse | None:
    if article_repository.get_article_by_id(db, id_article) is None:
        return None
    try:
        _validate_create_commercial_payloads(db, [commercial])
        row = _create_commercial_row(db, id_article, commercial)
        db.commit()
        db.refresh(row)
        return _build_commercial_line_response(row)
    except Exception:
        db.rollback()
        raise


def update_commercial_for_article(
    db: Session,
    *,
    id_article: int,
    idarticulo: int,
    patch: CommercialPatch,
) -> CommercialLineResponse | None:
    if article_repository.get_article_by_id(db, id_article) is None:
        raise ArticleValidationError("Article introuvable.")

    commercial = article_repository.get_commercial_for_article(
        db,
        id_article=id_article,
        idarticulo=idarticulo,
    )
    if commercial is None:
        return None

    data = patch.model_dump(exclude_unset=True)
    articulo = None
    if "articulo" in data:
        articulo = normalize_commercial_articulo(patch.articulo)
        if not articulo:
            raise ArticleValidationError("Article commercial obligatoire.")

    stock = None
    if "stock" in data:
        stock = _validate_stock(patch.stock)

    prix = None
    if "prix" in data:
        prix = _decimal_positive(patch.prix, "Prix invalide.")

    code_depot = None
    if "code_depot" in data:
        code_depot = patch.code_depot
        if code_depot is None or article_repository.get_depot_by_code(db, code_depot) is None:
            raise ArticleValidationError("Dépôt introuvable.")

    if "date_peremption" in data:
        validate_expiry_date(patch.date_peremption)

    try:
        row = article_repository.update_commercial(
            db,
            commercial,
            articulo=articulo,
            stock=stock,
            prix=prix,
            code_depot=code_depot,
            lot=patch.lot,
            date_peremption=patch.date_peremption,
            set_lot="lot" in data,
            set_date_peremption="date_peremption" in data,
        )
        db.commit()
        db.refresh(row)
        return _build_commercial_line_response(row)
    except Exception:
        db.rollback()
        raise


def _validate_create_commercial_payloads(db: Session, commercials: list[CommercialCreate]) -> None:
    if not commercials:
        raise ArticleValidationError("Au moins une ligne commerciale est obligatoire.")

    seen_ids: set[int] = set()
    for commercial in commercials:
        if commercial.idarticulo in seen_ids:
            raise ArticleValidationError("Id article commercial dupliqué dans la requête.")
        seen_ids.add(commercial.idarticulo)
        if article_repository.get_commercial_by_id(db, commercial.idarticulo) is not None:
            raise ArticleValidationError("Id article commercial déjà utilisé.")
        _validate_commercial_common(db, commercial)


def _validate_commercial_common(db: Session, commercial: CommercialCreate) -> None:
    if not normalize_commercial_articulo(commercial.articulo):
        raise ArticleValidationError("Article commercial obligatoire.")
    _validate_stock(commercial.stock)
    _decimal_positive(commercial.prix, "Prix invalide.")
    if article_repository.get_depot_by_code(db, commercial.code_depot) is None:
        raise ArticleValidationError("Dépôt introuvable.")
    validate_expiry_date(commercial.date_peremption)


def _create_commercial_row(
    db: Session,
    id_article: int,
    commercial: CommercialCreate,
):
    return article_repository.create_commercial(
        db,
        idarticulo=commercial.idarticulo,
        articulo=normalize_commercial_articulo(commercial.articulo),
        stock=_validate_stock(commercial.stock),
        prix=_decimal_positive(commercial.prix, "Prix invalide."),
        code_depot=commercial.code_depot,
        id_article=id_article,
        lot=commercial.lot,
        date_peremption=commercial.date_peremption,
    )


def _build_commercial_line_response(commercial: Any) -> CommercialLineResponse:
    return CommercialLineResponse(
        idarticulo=commercial.idarticulo,
        articulo=commercial.articulo,
        stock=commercial.stock,
        prix=commercial.prix,
        lot=commercial.lot,
        date_peremption=commercial.date_peremption,
        code_depot=commercial.code_depot,
        depot_label=commercial.depot.depot if commercial.depot is not None else None,
    )


def _build_view_commercial_line_response(commercial: Any) -> ArticleViewCommercialLine:
    valeur_stock = Decimal(str(commercial.stock or 0)) * Decimal(str(commercial.prix or 0))
    return ArticleViewCommercialLine(
        idarticulo=commercial.idarticulo,
        articulo=commercial.articulo,
        stock=commercial.stock,
        prix=commercial.prix,
        lot=commercial.lot,
        date_peremption=commercial.date_peremption,
        code_depot=commercial.code_depot,
        depot_label=commercial.depot.depot if commercial.depot is not None else None,
        valeur_stock=valeur_stock,
    )


def _build_view_consumptions(consumptions: list[Any]) -> ArticleViewConsumptions:
    quantities_by_date: dict[date, Decimal] = {}
    for row in consumptions:
        quantity = Decimal(str(row.qte or 0))
        quantities_by_date[row.date_consommation] = quantities_by_date.get(
            row.date_consommation,
            Decimal("0"),
        ) + quantity

    rows = [
        ArticleConsumptionRow(date_consommation=consumption_date, quantity=quantity)
        for consumption_date, quantity in sorted(quantities_by_date.items())
    ]
    chart = [
        ArticleConsumptionChartPoint(date=row.date_consommation, quantity=row.quantity)
        for row in rows
    ]
    dates = list(quantities_by_date)
    total_quantity = sum(quantities_by_date.values(), Decimal("0"))

    return ArticleViewConsumptions(
        total_quantity=total_quantity,
        first_date=min(dates) if dates else None,
        last_date=max(dates) if dates else None,
        chart=chart,
        rows=rows,
    )


def _calculate_article_abc_class(db: Session, article: Article) -> str:
    if not article.active:
        return EMPTY_DISPLAY

    total = article_repository.count_articles(db)
    all_articles = article_repository.list_articles_base(db, page=1, page_size=max(1, total))
    all_article_ids = [row.id_article for row in all_articles]
    aggregates = article_repository.get_article_commercial_aggregates(db, all_article_ids)
    consumed_quantities = article_repository.get_article_consumption_totals(db, all_article_ids)
    consumption_values = _calculate_consumption_values(consumed_quantities, aggregates)
    abc_classes = calculate_abc_classes(
        consumption_values,
        [row.id_article for row in all_articles if row.active],
    )
    return abc_classes.get(article.id_article, EMPTY_DISPLAY)


def _ensure_missing_classifications(db: Session) -> None:
    try:
        updated_count = article_classification_service.enrich_unclassified_articles(db)
        if updated_count > 0:
            db.commit()
    except Exception:
        db.rollback()
        raise


def _ensure_article_classification(db: Session, article: Article) -> None:
    if article.classification_updated_at is not None:
        return
    try:
        article_classification_service.enrich_article(db, article)
        db.commit()
        db.refresh(article)
    except Exception:
        db.rollback()
        raise


def _cached_niveau_2(db: Session, atc_code: str | None) -> str | None:
    if not atc_code:
        return None
    return _atc_level_by_code(db).get(atc_code)


def _atc_level_by_code(db: Session) -> dict[str, str]:
    return {
        row.atc: row.niveau_2
        for row in article_repository.list_atc_codes(db)
    }


def _normalize_filter_text(value: str | None) -> str:
    if value is None:
        return ""
    normalized = unicodedata.normalize("NFKD", value.strip())
    without_accents = "".join(
        char for char in normalized if not unicodedata.combining(char)
    )
    return without_accents.casefold()


def _text_filter_matches(value: str | None, filter_text: str | None) -> bool:
    if filter_text is None or not filter_text.strip():
        return True
    return _normalize_filter_text(filter_text) in _normalize_filter_text(value)


def _filter_articles_by_atc_and_class(
    articles: list[Article],
    *,
    atc_filter: str | None,
    classe_filter: str | None,
) -> list[Article]:
    if not (atc_filter and atc_filter.strip()) and not (classe_filter and classe_filter.strip()):
        return articles

    filtered_articles: list[Article] = []
    for article in articles:
        if not _text_filter_matches(
            article_classification_service.display_atc_code(article),
            atc_filter,
        ):
            continue
        if not _text_filter_matches(
            article_classification_service.display_therapy_class(article),
            classe_filter,
        ):
            continue
        filtered_articles.append(article)

    return filtered_articles


def _sort_articles(
    articles: list[Article],
    *,
    aggregates: dict[int, dict[str, object]],
    sort_by: ArticleSortBy | None,
    sort_order: ArticleSortOrder,
    active_filter: ArticleActiveFilter,
) -> list[Article]:
    if sort_by is None:
        return articles

    def active_group(article: Article) -> int:
        if active_filter != "all":
            return 0
        return 0 if article.active else 1

    if sort_by == "abc":
        return sorted(
            articles,
            key=lambda article: (
                active_group(article),
                abc_sort_rank(
                    article_classification_service.display_abc_class(article),
                    sort_order,
                ),
                article.nomenclature,
            ),
        )

    if sort_by == "famille_code":
        return sorted(
            articles,
            key=lambda article: (
                active_group(article),
                article.famille_code if sort_order == "asc" else -article.famille_code,
                article.nomenclature,
            ),
        )

    return sorted(
        articles,
        key=lambda article: (
            active_group(article),
            price_sort_key(aggregates.get(article.id_article, {}).get(sort_by), sort_order),
            article.nomenclature,
        ),
    )


def patch_article_flags(
    db: Session,
    *,
    id_article: int,
    patch: ArticlePatch,
) -> ArticleListItem | None:
    data = patch.model_dump(exclude_unset=True)
    dci = normalize_article_dci(patch.dci) if "dci" in data else None
    nomenclature = None
    if "nomenclature" in data:
        nomenclature = normalize_article_nomenclature(patch.nomenclature)
        if not nomenclature:
            raise ArticleValidationError("Nomenclature obligatoire.")
    if "famille_code" in data:
        if patch.famille_code is None:
            raise ArticleValidationError("Famille invalide.")
        validate_family_code(patch.famille_code)
    description = (
        normalize_article_description(patch.description)
        if "description" in data
        else None
    )
    article = article_repository.update_article_fields(
        db,
        id_article=id_article,
        dci=dci,
        nomenclature=nomenclature,
        famille_code=patch.famille_code if "famille_code" in data else None,
        description=description,
        set_description="description" in data,
        chaine_froid=patch.chaine_froid if "chaine_froid" in data else None,
        active=patch.active if "active" in data else None,
    )
    if article is None:
        return None

    try:
        db.commit()
        db.refresh(article)
        article_classification_service.enrich_article(db, article)
        db.commit()
        db.refresh(article)
    except Exception:
        db.rollback()
        raise

    return _build_article_list_item(
        article,
        aggregate=article_repository.get_article_commercial_aggregates(
            db,
            [article.id_article],
        ).get(article.id_article, {}),
        atc_level_by_code=_atc_level_by_code(db),
    )


def _build_article_list_item(
    article: Article,
    *,
    aggregate: dict[str, Any],
    atc_level_by_code: dict[str, str],
) -> ArticleListItem:
    return ArticleListItem(
        id_article=article.id_article,
        dci=article.dci,
        nomenclature=article.nomenclature,
        famille_code=article.famille_code,
        famille_label=article_repository.get_family_label(article.famille_code),
        image_path=article.image_path,
        atc=article_classification_service.display_atc_code(article),
        niveau_2=atc_level_by_code.get(article.atc_code or ""),
        classe=article_classification_service.display_therapy_class(article),
        abc_class=article_classification_service.display_abc_class(article),
        stock_value=aggregate.get("stock_value", 0) or 0,
        prix_moy=aggregate.get("prix_moy"),
        prix_max=aggregate.get("prix_max"),
        chaine_froid=article.chaine_froid,
        active=article.active,
    )


def _calculate_consumption_values(
    consumed_quantities: dict[int, Decimal | float | int],
    aggregates: dict[int, dict[str, object]],
) -> dict[int, Decimal]:
    consumption_values: dict[int, Decimal] = {}
    article_ids = set(consumed_quantities) | set(aggregates)
    for article_id in article_ids:
        total_qte = Decimal(str(consumed_quantities.get(article_id, 0) or 0))
        prix_moy = Decimal(str(aggregates.get(article_id, {}).get("prix_moy") or 0))
        consumption_values[article_id] = total_qte * prix_moy

    return consumption_values


def _derive_atc_and_class_cached(
    article_dci: str,
    atc_codes: list[AtcCode],
    therapy_map: dict[str, str],
    atc_cache: dict[str, dict[str, str | None]] | None,
    *,
    atc_match_references: list[AtcMatchReference] | None = None,
) -> dict[str, str | None]:
    if atc_cache is None:
        if atc_match_references is not None:
            return _derive_atc_and_class_from_references(
                article_dci,
                atc_match_references,
                therapy_map,
            )
        return derive_atc_and_class(article_dci, atc_codes, therapy_map)

    cache_key = normalize_dci(article_dci)
    if cache_key not in atc_cache:
        atc_cache[cache_key] = (
            _derive_atc_and_class_from_references(
                article_dci,
                atc_match_references,
                therapy_map,
            )
            if atc_match_references is not None
            else derive_atc_and_class(article_dci, atc_codes, therapy_map)
        )
    return atc_cache[cache_key]


def _build_atc_match_references(atc_codes: list[AtcCode]) -> list[AtcMatchReference]:
    return [
        (atc_code, normalize_dci_soft(atc_code.dci))
        for atc_code in atc_codes
    ]


def _derive_atc_and_class_from_references(
    article_dci: str,
    atc_match_references: list[AtcMatchReference],
    therapy_map: dict[str, str],
) -> dict[str, str | None]:
    article_soft = normalize_dci_soft(article_dci)
    if article_soft == "PAS DE DCI":
        return {
            "atc": EMPTY_DISPLAY,
            "niveau_2": None,
            "classe": NO_DCI_DISPLAY_CLASS,
        }

    best_match: tuple[float, int, AtcCode] | None = None
    for atc_code, atc_soft in atc_match_references:
        if not article_soft or not atc_soft:
            continue

        priority = 0
        if article_soft == atc_soft:
            score = 1.0
            priority = 1
        elif len(atc_soft) >= 5 and atc_soft in article_soft:
            score = 1.0
            priority = 1
        else:
            score = fuzzy_score(article_soft, atc_soft)
            if score <= 0.75:
                continue

        candidate = (score, priority, atc_code)
        if best_match is None or candidate[:2] > best_match[:2]:
            best_match = candidate

    if best_match is None:
        return {
            "atc": EMPTY_DISPLAY,
            "niveau_2": None,
            "classe": EMPTY_DISPLAY,
        }

    matched_atc = best_match[2]
    return {
        "atc": matched_atc.atc,
        "niveau_2": matched_atc.niveau_2,
        "classe": therapy_map.get(matched_atc.niveau_2, EMPTY_DISPLAY),
    }


def _detect_article_image_extension(file_bytes: bytes, original_filename: str | None) -> str:
    if not file_bytes:
        raise ArticleImageUploadError("Le fichier image est requis.")
    if len(file_bytes) > ARTICLE_IMAGE_MAX_BYTES:
        raise ArticleImageUploadError("L’image article ne doit pas dépasser 5 Mo.")

    declared_extension = (Path(original_filename or "").suffix.lstrip(".").lower())
    if declared_extension not in ARTICLE_IMAGE_ALLOWED_EXTENSIONS:
        raise ArticleImageUploadError("Format image invalide. Utilisez PNG, JPG, JPEG ou WEBP.")

    if (
        declared_extension == "webp"
        and len(file_bytes) >= 12
        and file_bytes.startswith(b"RIFF")
        and file_bytes[8:12] == b"WEBP"
    ):
        return "webp"

    for signature, extension in ARTICLE_IMAGE_SIGNATURES:
        if file_bytes.startswith(signature):
            if declared_extension in {"jpg", "jpeg"} and extension == "jpg":
                return "jpg"
            if declared_extension == extension:
                return extension

    raise ArticleImageUploadError("Format image invalide. Utilisez PNG, JPG, JPEG ou WEBP.")


def _delete_local_article_image(public_path: str | None) -> None:
    if not public_path or not public_path.startswith(f"{ARTICLE_IMAGE_PUBLIC_PREFIX}/"):
        return

    file_name = public_path.removeprefix(f"{ARTICLE_IMAGE_PUBLIC_PREFIX}/")
    if "/" in file_name or "\\" in file_name:
        return

    image_path = (ARTICLE_IMAGE_UPLOAD_DIR / file_name).resolve()
    upload_dir = ARTICLE_IMAGE_UPLOAD_DIR.resolve()
    if upload_dir not in image_path.parents:
        return

    try:
        image_path.unlink(missing_ok=True)
    except OSError:
        return

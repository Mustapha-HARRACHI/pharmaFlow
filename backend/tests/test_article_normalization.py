from app.utils.article_normalization import (
    build_article_nomenclature,
    clean_commercial_articulo,
)


def test_medication_with_dci_in_parentheses_builds_nomenclature() -> None:
    article = "DOLIPRANE CP 500MG (PARACETAMOL)"

    assert build_article_nomenclature(article) == "PARACETAMOL CP 500MG"


def test_different_commercial_names_map_to_same_nomenclature() -> None:
    first_article = "DOLIPRANE CP 500MG (PARACETAMOL)"
    second_article = "PARALGAN CP 500MG (PARACETAMOL)"

    assert build_article_nomenclature(first_article) == "PARACETAMOL CP 500MG"
    assert build_article_nomenclature(second_article) == "PARACETAMOL CP 500MG"


def test_device_without_dci_parentheses_keeps_original_name() -> None:
    article = "ROULEAU  STERILISATION 200MMX200M"

    assert build_article_nomenclature(article) == "ROULEAU STERILISATION 200MMX200M"
    assert clean_commercial_articulo(article) == "ROULEAU STERILISATION 200MMX200M"


def test_article_without_parentheses_remains_unchanged() -> None:
    article = "DOLIPRANE CP 500MG"

    assert build_article_nomenclature(article) == "DOLIPRANE CP 500MG"
    assert clean_commercial_articulo(article) == "DOLIPRANE CP 500MG"


def test_decimal_dosage_with_comma_becomes_dot() -> None:
    article = "MEDICAMENT CP 2,5MG (MOLECULE)"

    assert build_article_nomenclature(article) == "MOLECULE CP 2.5MG"


def test_dosage_with_spaces_removes_spaces() -> None:
    article = "MEDICAMENT CP 500 MG (MOLECULE)"

    assert build_article_nomenclature(article) == "MOLECULE CP 500MG"


def test_slash_dosage_with_spaces_removes_spaces() -> None:
    article = "MEDICAMENT SOL PR INH 10 MG / ML (MOLECULE)"

    assert build_article_nomenclature(article) == "MOLECULE SOL PR INH 10MG/ML"


def test_iu_dosage_is_extracted() -> None:
    article = "MEDICAMENT AMP 100 IU (MOLECULE)"

    assert build_article_nomenclature(article) == "MOLECULE AMP 100IU"


def test_microg_dosage_is_extracted() -> None:
    article = "MEDICAMENT CP 100 MICROG (MOLECULE)"

    assert build_article_nomenclature(article) == "MOLECULE CP 100MICROG"


def test_mmol_dosage_is_extracted() -> None:
    article = "MEDICAMENT AMP 5 MMOL (MOLECULE)"

    assert build_article_nomenclature(article) == "MOLECULE AMP 5MMOL"


def test_commercial_article_keeps_parentheses() -> None:
    article = "PARALGAN CP 500MG (PARACETAMOL)"

    assert clean_commercial_articulo(article) == "PARALGAN CP 500MG (PARACETAMOL)"

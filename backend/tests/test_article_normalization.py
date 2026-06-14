import pytest

from app.utils.article_normalization import (
    build_article_nomenclature,
    build_new_article_name,
    clean_commercial_articulo,
)


@pytest.mark.parametrize(
    ("article", "expected"),
    [
        ("DOLIPRANE CP 500MG (PARACETAMOL)", "PARACETAMOL CP 500MG"),
        ("MOPRAL 20MG GELULE (OMEPRAZOLE)", "OMEPRAZOLE GELULE 20MG"),
        ("CIPROXINE 100MG INJ (CIPROFLOXACINE)", "CIPROFLOXACINE INJ 100MG"),
        ("BRUFEN 400MG CP ENR (IBUPROFENE)", "IBUPROFENE CP ENR 400MG"),
    ],
)
def test_medication_with_final_dci_parentheses_builds_nomenclature(
    article: str,
    expected: str,
) -> None:
    assert build_article_nomenclature(article) == expected


def test_different_commercial_names_map_to_same_nomenclature() -> None:
    first_article = "DOLIPRANE CP 500MG (PARACETAMOL)"
    second_article = "PARALGAN CP 500MG (PARACETAMOL)"

    assert build_article_nomenclature(first_article) == "PARACETAMOL CP 500MG"
    assert build_article_nomenclature(second_article) == "PARACETAMOL CP 500MG"


@pytest.mark.parametrize(
    "article",
    [
        'GUIDE 0.014" 300CM NITREX OU SIMILAIRE',
        "DAPI COUNTERSTAIN (0.1UG/ML) 1ML",
        "AIGUILLE CYTOPONCTION 27G(0.4MM) LONGUEUR 30MM",
        "HYPERGAMMA CONTROL SERUM (5*1ML)",
        "DREAM TAQ GREEN PCR MASTER MIX (2X)",
        "ARC PRE TRIGGER (4X1L)",
        "ROTEM SIGMA ROTROL P (5*4 TESTS)",
        "PLAQUE 1/3 DE TUBE (6 TROUS)",
        "PACEMAKER DOUBLE CHAMBRE A 2 SONDES A VIS ET DE... (ABBOTT)",
        "ENVISION FLEX +RABBIT(LINKER)",
        "EC HPLC COLUMN (ANALYTICAL)",
        "SYN RESORB_1/0_CR 3/8 25-30MM_75CM (ACIDE POLYGLYCOLIQUE)",
    ],
)
def test_device_reagent_and_brand_examples_remain_unchanged(article: str) -> None:
    assert build_article_nomenclature(article) == article


@pytest.mark.parametrize(
    "article",
    [
        "MEDICAMENT CP 500MG (1*2ML)",
        "MEDICAMENT CP 500MG (2X)",
        "MEDICAMENT CP 500MG (4X1L)",
        "MEDICAMENT CP 500MG (5*4 TESTS)",
        "MEDICAMENT CP 500MG (6 TROUS)",
        "MEDICAMENT CP 500MG (0.1UG/ML)",
    ],
)
def test_final_parentheses_with_digits_are_rejected(article: str) -> None:
    assert build_article_nomenclature(article) == article


@pytest.mark.parametrize(
    "article",
    [
        "DAPI COUNTERSTAIN (0.1UG/ML) 1ML",
        "AIGUILLE CYTOPONCTION 27G(0.4MM) LONGUEUR 30MM",
        "MEDICAMENT (MOLECULE) CP 500MG",
    ],
)
def test_non_final_parentheses_are_ignored(article: str) -> None:
    assert build_article_nomenclature(article) == article


@pytest.mark.parametrize(
    "article",
    [
        "PACEMAKER DOUBLE CHAMBRE A 2 SONDES A VIS ET DE... (ABBOTT)",
        "ENVISION FLEX +RABBIT(LINKER)",
        "EC HPLC COLUMN (ANALYTICAL)",
        "SYN RESORB_1/0_CR 3/8 25-30MM_75CM (ACIDE POLYGLYCOLIQUE)",
    ],
)
def test_final_textual_parentheses_without_form_or_dosage_are_not_transformed(
    article: str,
) -> None:
    assert build_article_nomenclature(article) == article


@pytest.mark.parametrize(
    ("article", "expected"),
    [
        (
            "AUGMENTIN CP 1G (AMOXICILLINE + ACIDE CLAVULANIQUE)",
            "AMOXICILLINE + ACIDE CLAVULANIQUE CP 1G",
        ),
        (
            "BACTRIM SUSP BUV 200MG/40MG (SULFAMETHOXAZOLE/TRIMETHOPRIME)",
            "SULFAMETHOXAZOLE/TRIMETHOPRIME SUSP BUV 200MG/40MG",
        ),
    ],
)
def test_composed_dci_is_accepted_when_form_or_dosage_exists(
    article: str,
    expected: str,
) -> None:
    assert build_article_nomenclature(article) == expected


@pytest.mark.parametrize(
    ("article", "expected"),
    [
        ("MEDICAMENT CP 2,5MG (MOLECULE)", "MOLECULE CP 2.5MG"),
        ("MEDICAMENT CP 500 MG (MOLECULE)", "MOLECULE CP 500MG"),
        ("MEDICAMENT SOL PR INH 10 MG / ML (MOLECULE)", "MOLECULE SOL PR INH 10MG/ML"),
    ],
)
def test_dosage_formatting(article: str, expected: str) -> None:
    assert build_article_nomenclature(article) == expected


@pytest.mark.parametrize(
    ("article", "expected"),
    [
        ("MEDICAMENT AMP 100 IU (MOLECULE)", "MOLECULE AMP 100IU"),
        ("MEDICAMENT CP 100 MICROG (MOLECULE)", "MOLECULE CP 100MICROG"),
        ("MEDICAMENT AMP 5 MMOL (MOLECULE)", "MOLECULE AMP 5MMOL"),
    ],
)
def test_additional_dosage_units_are_extracted(article: str, expected: str) -> None:
    assert build_article_nomenclature(article) == expected


def test_device_without_dci_parentheses_keeps_original_name() -> None:
    article = "ROULEAU  STERILISATION 200MMX200M"

    assert build_article_nomenclature(article) == "ROULEAU STERILISATION 200MMX200M"
    assert clean_commercial_articulo(article) == "ROULEAU STERILISATION 200MMX200M"


def test_article_without_parentheses_remains_unchanged() -> None:
    article = "DOLIPRANE CP 500MG"

    assert build_article_nomenclature(article) == "DOLIPRANE CP 500MG"
    assert clean_commercial_articulo(article) == "DOLIPRANE CP 500MG"


def test_commercial_article_keeps_parentheses_and_identity() -> None:
    article = "PARALGAN CP 500MG (PARACETAMOL)"

    assert clean_commercial_articulo(article) == "PARALGAN CP 500MG (PARACETAMOL)"


@pytest.mark.parametrize(
    ("article", "familia", "expected"),
    [
        (
            "STERDEX 0.267MG/1.335MG PDE (DEXAMETHASONE/OXYTETRACYCLINE)",
            900,
            "DEXAMETHASONE/OXYTETRACYCLINE PDE 0.267MG/1.335MG",
        ),
        (
            "FOSAVANCE 70MG/5600UI CP (ACIDE ALENDRONIQUE /COLECALCIFEROL)",
            900,
            "ACIDE ALENDRONIQUE /COLECALCIFEROL CP 70MG/5600UI",
        ),
        (
            "HALDOL 30MG/15ML GTTES BUV (HALOPERIDOL)",
            900,
            "HALOPERIDOL GOUTTES BUV 30MG/15ML",
        ),
        (
            "FLAMMAZINE 500MG TUBE DE 50G CRÈME (SULFADIAZINE ARGENTIQUE)",
            900,
            "SULFADIAZINE ARGENTIQUE CREME 500MG",
        ),
        (
            "MOPRAL 20MG GELULE (OMEPRAZOLE)",
            900,
            "OMEPRAZOLE GELULE 20MG",
        ),
        (
            "NYLON_2/0_CT 3/8 24MM_75CM (POLYAMIDE)",
            901,
            "NYLON_2/0_CT 3/8 24MM_75CM (POLYAMIDE)",
        ),
        (
            "HYPERGAMMA CONTROL SERUM (5*1ML)",
            900,
            "HYPERGAMMA CONTROL SERUM (5*1ML)",
        ),
        (
            "ZOVIRAX 250MG",
            900,
            "ZOVIRAX 250MG",
        ),
    ],
)
def test_build_new_article_name_examples(article: str, familia: object, expected: str) -> None:
    assert build_new_article_name(article, familia) == expected


@pytest.mark.parametrize("familia", [None, "", "invalid", 901, "901"])
def test_build_new_article_name_keeps_non_medication_families(familia: object) -> None:
    article = "MOPRAL 20MG GELULE (OMEPRAZOLE)"

    assert build_new_article_name(article, familia) == article


def test_build_new_article_name_handles_empty_values() -> None:
    assert build_new_article_name(None, 900) == ""
    assert build_new_article_name("", 900) == ""

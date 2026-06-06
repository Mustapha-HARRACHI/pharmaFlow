from app.utils.dci_matching import (
    compare_dci,
    normalize_dci,
    normalize_dci_soft,
    remove_accents,
)


def test_remove_accents_and_case_match_uses_rule_1() -> None:
    result = compare_dci("paracetamol", "paracétamol")

    assert result.is_match is True
    assert result.match_type == "MATCH_RULE_1_SOFT_EXACT"
    assert result.score == 1.0
    assert result.article_normalized == "PARACETAMOL"
    assert result.atc_normalized == "PARACETAMOL"


def test_final_e_match_uses_rule_1() -> None:
    result = compare_dci("ATORVASTATINE", "ATORVASTATIN")

    assert result.is_match is True
    assert result.match_type == "MATCH_RULE_1_SOFT_EXACT"
    assert result.article_normalized == "ATORVASTATIN"
    assert result.atc_normalized == "ATORVASTATIN"


def test_accent_and_final_e_match_uses_rule_1() -> None:
    result = compare_dci("FUROSEMIDE", "FUROSÉMIDE")

    assert result.is_match is True
    assert result.match_type == "MATCH_RULE_1_SOFT_EXACT"
    assert result.article_normalized == "FUROSEMID"
    assert result.atc_normalized == "FUROSEMID"


def test_atc_included_in_article_uses_rule_2() -> None:
    result = compare_dci("CEFTAZIDIME PENTAHYDRATEE", "CEFTAZIDIME")

    assert result.is_match is True
    assert result.match_type == "MATCH_RULE_2_ATC_INCLUDED_IN_ARTICLE"
    assert result.score == 1.0
    assert result.article_normalized == "CEFTAZIDIM PENTAHYDRATE"
    assert result.atc_normalized == "CEFTAZIDIM"


def test_fuzzy_match_uses_rule_3_or_high_score_match() -> None:
    result = compare_dci("AMOXICILLINE", "AMOXICILLIN")

    assert result.is_match is True
    assert result.score > 0.75
    assert result.match_type in {
        "MATCH_RULE_1_SOFT_EXACT",
        "MATCH_RULE_3_FUZZY",
    }


def test_non_match_returns_no_match() -> None:
    result = compare_dci("PARACETAMOL", "INSULINE")

    assert result.is_match is False
    assert result.match_type == "NO_MATCH"


def test_pas_de_dci_returns_no_match() -> None:
    result = compare_dci("Pas de Dci", "PARACETAMOL")

    assert result.is_match is False
    assert result.match_type == "NO_MATCH"
    assert result.article_normalized == "PAS DE DCI"


def test_empty_inputs_do_not_crash_and_return_no_match() -> None:
    first = compare_dci(None, "PARACETAMOL")
    second = compare_dci("", "PARACETAMOL")
    third = compare_dci("PARACETAMOL", None)

    assert first.is_match is False
    assert second.is_match is False
    assert third.is_match is False
    assert first.match_type == "NO_MATCH"
    assert second.match_type == "NO_MATCH"
    assert third.match_type == "NO_MATCH"


def test_normalization_helpers_handle_accents_spaces_hyphens_and_nulls() -> None:
    assert remove_accents("ÉRYTHROPOÏÉTINE") == "ERYTHROPOIETINE"
    assert remove_accents(None) == ""
    assert normalize_dci("  érythro-poïétine  ") == "ERYTHRO POIETINE"
    assert normalize_dci(None) == ""
    assert normalize_dci_soft("AZITHROMYCINE") == "AZITHROMYCIN"

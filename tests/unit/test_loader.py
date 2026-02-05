from app.scripts.load_icd10cm import (
    determine_billable,
    extract_category,
    parse_icd10cm_line,
)


def test_parse_line_standard_format():
    line = "A000    Cholera due to Vibrio cholerae 01, biovar cholerae"
    result = parse_icd10cm_line(line)

    assert result == ("A00.0", "Cholera due to Vibrio cholerae 01, biovar cholerae")


def test_parse_line_category_code():
    line = "A00     Cholera"
    result = parse_icd10cm_line(line)

    assert result == ("A00", "Cholera")


def test_parse_line_with_dot():
    line = "A00.0   Cholera due to Vibrio cholerae 01, biovar cholerae"
    result = parse_icd10cm_line(line)

    assert result == ("A00.0", "Cholera due to Vibrio cholerae 01, biovar cholerae")


def test_parse_line_empty():
    assert parse_icd10cm_line("") is None


def test_parse_line_comment():
    assert parse_icd10cm_line("# header") is None


def test_parse_line_invalid():
    assert parse_icd10cm_line("not a code") is None


def test_determine_billable_with_dot():
    assert determine_billable("A00.0") is True


def test_determine_billable_category():
    assert determine_billable("A00") is False


def test_extract_category():
    assert extract_category("I21.09") == "I21"
    assert extract_category("A00") == "A00"

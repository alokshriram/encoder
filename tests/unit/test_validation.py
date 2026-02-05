import pytest

from app.domains.codes.models import CodeSet, CodeSystem, MedicalCode


async def _seed_codes(session):
    """Seed codes with validation-relevant fields."""
    system = CodeSystem(code="ICD10CM", name="ICD-10-CM")
    session.add(system)
    await session.flush()

    code_set = CodeSet(
        code_system_id=system.id, version="FY2025", is_active=True
    )
    session.add(code_set)
    await session.flush()

    codes = [
        # Female-only breast cancer code
        MedicalCode(
            code_set_id=code_set.id,
            code="C50.911",
            description="Malignant neoplasm of unspecified site of right female breast",
            is_billable=True,
            category="C50",
            sex_restriction="F",
        ),
        # Pediatric code (age 0-17)
        MedicalCode(
            code_set_id=code_set.id,
            code="P07.10",
            description="Other low birth weight newborn, unspecified weight",
            is_billable=True,
            category="P07",
            age_min=0,
            age_max=0,
        ),
        # Normal code with no restrictions
        MedicalCode(
            code_set_id=code_set.id,
            code="I21.09",
            description="STEMI involving other coronary artery of anterior wall",
            is_billable=True,
            category="I21",
        ),
        # Category code (not billable)
        MedicalCode(
            code_set_id=code_set.id,
            code="I21",
            description="Acute myocardial infarction",
            is_billable=False,
            category="I21",
        ),
        # Male-only prostate code
        MedicalCode(
            code_set_id=code_set.id,
            code="C61",
            description="Malignant neoplasm of prostate",
            is_billable=True,
            category="C61",
            sex_restriction="M",
        ),
    ]
    session.add_all(codes)
    await session.commit()


@pytest.mark.asyncio
async def test_validate_valid_code(client, session):
    await _seed_codes(session)

    response = await client.post(
        "/api/v1/validate/code",
        json={
            "code": "I21.09",
            "context": {"patient_age": 55, "patient_sex": "M"},
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True
    assert data["issues"] == []


@pytest.mark.asyncio
async def test_validate_code_not_found(client, session):
    await _seed_codes(session)

    response = await client.post(
        "/api/v1/validate/code",
        json={"code": "Z99.99"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    assert data["issues"][0]["code"] == "CODE_NOT_FOUND"


@pytest.mark.asyncio
async def test_validate_not_billable(client, session):
    await _seed_codes(session)

    response = await client.post(
        "/api/v1/validate/code",
        json={"code": "I21"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    codes = [i["code"] for i in data["issues"]]
    assert "NOT_BILLABLE" in codes


@pytest.mark.asyncio
async def test_validate_sex_mismatch(client, session):
    await _seed_codes(session)

    response = await client.post(
        "/api/v1/validate/code",
        json={
            "code": "C50.911",
            "context": {"patient_age": 68, "patient_sex": "M"},
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    codes = [i["code"] for i in data["issues"]]
    assert "SEX_MISMATCH" in codes


@pytest.mark.asyncio
async def test_validate_sex_match(client, session):
    await _seed_codes(session)

    response = await client.post(
        "/api/v1/validate/code",
        json={
            "code": "C50.911",
            "context": {"patient_age": 55, "patient_sex": "F"},
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True


@pytest.mark.asyncio
async def test_validate_age_above_max(client, session):
    await _seed_codes(session)

    response = await client.post(
        "/api/v1/validate/code",
        json={
            "code": "P07.10",
            "context": {"patient_age": 5},
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    codes = [i["code"] for i in data["issues"]]
    assert "AGE_ABOVE_MAX" in codes


@pytest.mark.asyncio
async def test_validate_age_in_range(client, session):
    await _seed_codes(session)

    response = await client.post(
        "/api/v1/validate/code",
        json={
            "code": "P07.10",
            "context": {"patient_age": 0},
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True


@pytest.mark.asyncio
async def test_validate_no_context(client, session):
    """Without demographic context, only structural checks apply."""
    await _seed_codes(session)

    response = await client.post(
        "/api/v1/validate/code",
        json={"code": "C50.911"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True


@pytest.mark.asyncio
async def test_validate_male_code_with_male_patient(client, session):
    await _seed_codes(session)

    response = await client.post(
        "/api/v1/validate/code",
        json={
            "code": "C61",
            "context": {"patient_sex": "M"},
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True


@pytest.mark.asyncio
async def test_validate_male_code_with_female_patient(client, session):
    await _seed_codes(session)

    response = await client.post(
        "/api/v1/validate/code",
        json={
            "code": "C61",
            "context": {"patient_sex": "F"},
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    codes = [i["code"] for i in data["issues"]]
    assert "SEX_MISMATCH" in codes

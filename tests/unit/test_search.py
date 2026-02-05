import pytest

from app.domains.codes.models import CodeSet, CodeSynonym, CodeSystem, MedicalCode


async def _seed_codes(session):
    """Seed test data with several ICD-10-CM codes."""
    system = CodeSystem(code="ICD10CM", name="ICD-10-CM")
    session.add(system)
    await session.flush()

    code_set = CodeSet(
        code_system_id=system.id, version="FY2025", is_active=True
    )
    session.add(code_set)
    await session.flush()

    codes = [
        MedicalCode(
            code_set_id=code_set.id,
            code="I21.09",
            description="ST elevation (STEMI) myocardial infarction involving other coronary artery of anterior wall",
            is_billable=True,
            category="I21",
        ),
        MedicalCode(
            code_set_id=code_set.id,
            code="I21.11",
            description="ST elevation (STEMI) myocardial infarction involving right coronary artery",
            is_billable=True,
            category="I21",
        ),
        MedicalCode(
            code_set_id=code_set.id,
            code="I21",
            description="Acute myocardial infarction",
            is_billable=False,
            category="I21",
        ),
        MedicalCode(
            code_set_id=code_set.id,
            code="J18.9",
            description="Pneumonia, unspecified organism",
            is_billable=True,
            category="J18",
        ),
        MedicalCode(
            code_set_id=code_set.id,
            code="S72.001A",
            description="Fracture of unspecified part of neck of right femur, initial encounter",
            is_billable=True,
            category="S72",
        ),
    ]
    session.add_all(codes)
    await session.flush()

    # Add a synonym for "heart attack" -> I21
    synonym = CodeSynonym(
        medical_code_id=codes[0].id,
        term="heart attack",
        synonym_type="lay_term",
    )
    session.add(synonym)
    await session.commit()

    return system, code_set, codes


@pytest.mark.asyncio
async def test_search_by_description(client, session):
    await _seed_codes(session)

    response = await client.get(
        "/api/v1/codes/search", params={"q": "myocardial infarction"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 2
    codes = [r["code"] for r in data["results"]]
    assert "I21.09" in codes
    assert "I21.11" in codes


@pytest.mark.asyncio
async def test_search_by_code_prefix(client, session):
    await _seed_codes(session)

    response = await client.get(
        "/api/v1/codes/search", params={"q": "I21", "system": "ICD10CM"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 2
    # Exact code match should be boosted
    assert data["results"][0]["code"] == "I21"


@pytest.mark.asyncio
async def test_search_by_synonym(client, session):
    await _seed_codes(session)

    response = await client.get(
        "/api/v1/codes/search", params={"q": "heart attack"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 1
    codes = [r["code"] for r in data["results"]]
    assert "I21.09" in codes


@pytest.mark.asyncio
async def test_search_billable_only(client, session):
    await _seed_codes(session)

    response = await client.get(
        "/api/v1/codes/search",
        params={"q": "I21", "billable_only": True},
    )

    assert response.status_code == 200
    data = response.json()
    for result in data["results"]:
        assert result["is_billable"] is True


@pytest.mark.asyncio
async def test_search_with_category_filter(client, session):
    await _seed_codes(session)

    response = await client.get(
        "/api/v1/codes/search",
        params={"q": "I21", "category": "I21"},
    )

    assert response.status_code == 200
    data = response.json()
    for result in data["results"]:
        assert result["category"] == "I21"


@pytest.mark.asyncio
async def test_search_pagination(client, session):
    await _seed_codes(session)

    response = await client.get(
        "/api/v1/codes/search",
        params={"q": "I21", "limit": 1, "offset": 0},
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data["results"]) == 1
    assert data["limit"] == 1
    assert data["offset"] == 0


@pytest.mark.asyncio
async def test_search_no_results(client, session):
    await _seed_codes(session)

    response = await client.get(
        "/api/v1/codes/search", params={"q": "xyznonexistent"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["results"] == []


@pytest.mark.asyncio
async def test_autocomplete_by_text(client, session):
    await _seed_codes(session)

    response = await client.get(
        "/api/v1/codes/autocomplete", params={"q": "pneum"}
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data["suggestions"]) >= 1
    assert data["suggestions"][0]["code"] == "J18.9"


@pytest.mark.asyncio
async def test_autocomplete_by_code(client, session):
    await _seed_codes(session)

    response = await client.get(
        "/api/v1/codes/autocomplete", params={"q": "I21"}
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data["suggestions"]) >= 2

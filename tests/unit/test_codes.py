import uuid

import pytest

from app.domains.codes.models import CodeSet, CodeSystem, MedicalCode


async def _seed_code(session, code="I21.09", description="ST elevation MI"):
    system = CodeSystem(
        code="ICD10CM",
        name="ICD-10-CM",
        description="Test",
    )
    session.add(system)
    await session.flush()

    code_set = CodeSet(
        code_system_id=system.id,
        version="FY2025",
        is_active=True,
    )
    session.add(code_set)
    await session.flush()

    medical_code = MedicalCode(
        code_set_id=code_set.id,
        code=code,
        description=description,
        is_billable=True,
        category=code[:3],
    )
    session.add(medical_code)
    await session.commit()

    return system, code_set, medical_code


@pytest.mark.asyncio
async def test_get_code_returns_existing_code(client, session):
    await _seed_code(session)

    response = await client.get("/api/v1/codes/ICD10CM/I21.09")

    assert response.status_code == 200
    data = response.json()
    assert data["code"] == "I21.09"
    assert data["description"] == "ST elevation MI"
    assert data["is_billable"] is True
    assert data["code_system"] == "ICD10CM"
    assert data["version"] == "FY2025"


@pytest.mark.asyncio
async def test_get_code_returns_404_for_missing_code(client, session):
    await _seed_code(session)

    response = await client.get("/api/v1/codes/ICD10CM/Z99.99")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_code_returns_404_for_missing_system(client):
    response = await client.get("/api/v1/codes/FAKE/A00")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_get_versions_returns_code_sets(client, session):
    await _seed_code(session)

    response = await client.get("/api/v1/versions/ICD10CM")

    assert response.status_code == 200
    data = response.json()
    assert data["code_system"] == "ICD10CM"
    assert len(data["versions"]) == 1
    assert data["versions"][0]["version"] == "FY2025"


@pytest.mark.asyncio
async def test_get_versions_returns_404_for_missing_system(client):
    response = await client.get("/api/v1/versions/FAKE")

    assert response.status_code == 404

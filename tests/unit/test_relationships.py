import pytest

from app.domains.codes.models import (
    CodeHierarchy,
    CodeRelationship,
    CodeSet,
    CodeSystem,
    MedicalCode,
)


async def _seed_data(session):
    """Seed codes with relationships and hierarchy."""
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
            description="STEMI involving other coronary artery of anterior wall",
            is_billable=True,
            category="I21",
        ),
        MedicalCode(
            code_set_id=code_set.id,
            code="I25.2",
            description="Old myocardial infarction",
            is_billable=True,
            category="I25",
        ),
    ]
    session.add_all(codes)
    await session.flush()

    # Add relationships
    relationships = [
        CodeRelationship(
            code_set_id=code_set.id,
            source_code="I21.09",
            target_code="I25.2",
            relationship_type="excludes1",
            description="Old myocardial infarction",
        ),
        CodeRelationship(
            code_set_id=code_set.id,
            source_code="I21.09",
            target_code="I22",
            relationship_type="code_also",
            description="Subsequent STEMI",
        ),
    ]
    session.add_all(relationships)

    # Add hierarchy
    hierarchy = [
        CodeHierarchy(
            code_set_id=code_set.id,
            code="IX",
            title="Diseases of the circulatory system (I00-I99)",
            level="chapter",
            parent_code=None,
            order_index=9,
        ),
        CodeHierarchy(
            code_set_id=code_set.id,
            code="I20-I25",
            title="Ischemic heart diseases",
            level="section",
            parent_code="IX",
            order_index=0,
        ),
        CodeHierarchy(
            code_set_id=code_set.id,
            code="I21",
            title="Acute myocardial infarction",
            level="category",
            parent_code="I20-I25",
            order_index=1,
        ),
    ]
    session.add_all(hierarchy)
    await session.commit()

    return code_set


@pytest.mark.asyncio
async def test_get_related_codes(client, session):
    await _seed_data(session)

    response = await client.get("/api/v1/codes/ICD10CM/I21.09/related")

    assert response.status_code == 200
    data = response.json()
    assert data["code"] == "I21.09"
    assert data["code_system"] == "ICD10CM"
    assert len(data["relationships"]) == 2

    types = {r["relationship_type"] for r in data["relationships"]}
    assert "excludes1" in types
    assert "code_also" in types


@pytest.mark.asyncio
async def test_get_related_codes_filtered_by_type(client, session):
    await _seed_data(session)

    response = await client.get(
        "/api/v1/codes/ICD10CM/I21.09/related",
        params={"relationship_type": "excludes1"},
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data["relationships"]) == 1
    assert data["relationships"][0]["relationship_type"] == "excludes1"
    assert data["relationships"][0]["target_code"] == "I25.2"


@pytest.mark.asyncio
async def test_get_related_codes_no_relationships(client, session):
    await _seed_data(session)

    response = await client.get("/api/v1/codes/ICD10CM/I25.2/related")

    assert response.status_code == 200
    data = response.json()
    assert len(data["relationships"]) == 0


@pytest.mark.asyncio
async def test_get_hierarchy_chapters(client, session):
    await _seed_data(session)

    response = await client.get("/api/v1/codes/ICD10CM/hierarchy")

    assert response.status_code == 200
    data = response.json()
    assert data["code_system"] == "ICD10CM"
    assert data["parent"] is None
    assert len(data["items"]) == 1
    assert data["items"][0]["level"] == "chapter"
    assert data["items"][0]["code"] == "IX"


@pytest.mark.asyncio
async def test_get_hierarchy_drill_down(client, session):
    await _seed_data(session)

    response = await client.get(
        "/api/v1/codes/ICD10CM/hierarchy", params={"parent": "IX"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["parent"] == "IX"
    assert len(data["items"]) == 1
    assert data["items"][0]["code"] == "I20-I25"
    assert data["items"][0]["level"] == "section"


@pytest.mark.asyncio
async def test_get_hierarchy_missing_system(client):
    response = await client.get("/api/v1/codes/FAKE/hierarchy")

    assert response.status_code == 404

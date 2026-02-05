from fastapi import APIRouter, Query

from app.core.dependencies import DbSession
from app.domains.codes.repository import CodeRepository
from app.domains.codes.schemas import (
    AutocompleteResponse,
    CodeVersionsResponse,
    HierarchyResponse,
    MedicalCodeResponse,
    RelatedCodesResponse,
    SearchResponse,
)
from app.domains.codes.search import SearchEngine
from app.domains.codes.service import CodeService

router = APIRouter(prefix="/api/v1", tags=["codes"])


def _get_service(session: DbSession) -> CodeService:
    return CodeService(CodeRepository(session))


@router.get("/codes/search", response_model=SearchResponse)
async def search_codes(
    session: DbSession,
    q: str = Query(..., min_length=1, description="Search query"),
    system: str = Query("ICD10CM", description="Code system"),
    version: str | None = Query(None, description="Code set version"),
    billable_only: bool = Query(False, description="Only return billable codes"),
    category: str | None = Query(None, description="Filter by category"),
    limit: int = Query(20, ge=1, le=100, description="Results per page"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
):
    engine = SearchEngine(session)
    results, total = await engine.search(
        q,
        system,
        version=version,
        billable_only=billable_only,
        category=category,
        limit=limit,
        offset=offset,
    )
    return SearchResponse(
        query=q,
        system=system,
        results=results,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/codes/autocomplete", response_model=AutocompleteResponse)
async def autocomplete_codes(
    session: DbSession,
    q: str = Query(..., min_length=1, description="Partial query"),
    system: str = Query("ICD10CM", description="Code system"),
    version: str | None = Query(None, description="Code set version"),
    limit: int = Query(10, ge=1, le=50, description="Max suggestions"),
):
    engine = SearchEngine(session)
    suggestions = await engine.autocomplete(
        q, system, version=version, limit=limit
    )
    return AutocompleteResponse(query=q, suggestions=suggestions)


@router.get(
    "/codes/{system}/{code}/related", response_model=RelatedCodesResponse
)
async def get_related_codes(
    system: str,
    code: str,
    session: DbSession,
    relationship_type: str | None = Query(None, description="Filter by type"),
    version: str | None = Query(None, description="Code set version"),
):
    service = _get_service(session)
    return await service.get_related_codes(
        system, code, relationship_type=relationship_type, version=version
    )


@router.get("/codes/{system}/hierarchy", response_model=HierarchyResponse)
async def get_hierarchy(
    system: str,
    session: DbSession,
    parent: str | None = Query(None, description="Parent code for drill-down"),
    version: str | None = Query(None, description="Code set version"),
):
    service = _get_service(session)
    return await service.get_hierarchy(system, parent=parent, version=version)


@router.get("/codes/{system}/{code}", response_model=MedicalCodeResponse)
async def get_code(
    system: str,
    code: str,
    session: DbSession,
    version: str | None = Query(None, description="Code set version"),
):
    service = _get_service(session)
    return await service.get_code(system, code, version)


@router.get("/versions/{system}", response_model=CodeVersionsResponse)
async def get_versions(system: str, session: DbSession):
    service = _get_service(session)
    return await service.get_versions(system)

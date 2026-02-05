from fastapi import HTTPException

from app.core.cache import CODE_DETAIL_TTL, cache
from app.domains.codes.repository import CodeRepository
from app.domains.codes.schemas import (
    CodeSetResponse,
    CodeVersionsResponse,
    HierarchyItem,
    HierarchyResponse,
    MedicalCodeResponse,
    RelatedCodesResponse,
    RelationshipItem,
)


class CodeService:
    def __init__(self, repository: CodeRepository) -> None:
        self.repository = repository

    async def get_code(
        self,
        system_code: str,
        code: str,
        version: str | None = None,
    ) -> MedicalCodeResponse:
        # Check cache
        cache_key = cache.code_key(system_code, code, version)
        cached = await cache.get(cache_key)
        if cached:
            return MedicalCodeResponse(**cached)

        medical_code, code_set = await self.repository.get_medical_code_by_system(
            system_code, code, version
        )
        if not code_set:
            raise HTTPException(
                status_code=404,
                detail=f"Code system '{system_code}' or version not found",
            )
        if not medical_code:
            raise HTTPException(
                status_code=404,
                detail=f"Code '{code}' not found in {system_code}",
            )
        result = MedicalCodeResponse(
            id=medical_code.id,
            code=medical_code.code,
            description=medical_code.description,
            short_description=medical_code.short_description,
            is_billable=medical_code.is_billable,
            category=medical_code.category,
            clinical_flags=medical_code.clinical_flags,
            code_system=system_code,
            version=code_set.version,
        )

        await cache.set(cache_key, result.model_dump(), ttl=CODE_DETAIL_TTL)
        return result

    async def get_versions(self, system_code: str) -> CodeVersionsResponse:
        system = await self.repository.get_code_system_by_code(system_code)
        if not system:
            raise HTTPException(
                status_code=404,
                detail=f"Code system '{system_code}' not found",
            )
        code_sets = await self.repository.get_code_sets_for_system(system_code)
        return CodeVersionsResponse(
            code_system=system_code,
            versions=[CodeSetResponse.model_validate(cs) for cs in code_sets],
        )

    async def get_related_codes(
        self,
        system_code: str,
        code: str,
        relationship_type: str | None = None,
        version: str | None = None,
    ) -> RelatedCodesResponse:
        code_set = await self.repository.get_active_code_set(
            system_code, version
        )
        if not code_set:
            raise HTTPException(
                status_code=404,
                detail=f"Code system '{system_code}' or version not found",
            )

        relationships = await self.repository.get_relationships(
            code_set.id, code, relationship_type
        )
        return RelatedCodesResponse(
            code=code,
            code_system=system_code,
            relationships=[
                RelationshipItem(
                    relationship_type=r.relationship_type,
                    target_code=r.target_code,
                    description=r.description,
                )
                for r in relationships
            ],
        )

    async def get_hierarchy(
        self,
        system_code: str,
        parent: str | None = None,
        version: str | None = None,
    ) -> HierarchyResponse:
        code_set = await self.repository.get_active_code_set(
            system_code, version
        )
        if not code_set:
            raise HTTPException(
                status_code=404,
                detail=f"Code system '{system_code}' or version not found",
            )

        items = await self.repository.get_hierarchy(code_set.id, parent)
        return HierarchyResponse(
            code_system=system_code,
            parent=parent,
            items=[
                HierarchyItem(
                    code=h.code,
                    title=h.title,
                    level=h.level,
                    parent_code=h.parent_code,
                )
                for h in items
            ],
        )

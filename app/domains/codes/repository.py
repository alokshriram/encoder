import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.domains.codes.models import (
    CodeHierarchy,
    CodeRelationship,
    CodeSet,
    CodeSystem,
    MedicalCode,
)


class CodeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_code_system_by_code(self, system_code: str) -> CodeSystem | None:
        stmt = select(CodeSystem).where(CodeSystem.code == system_code)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_active_code_set(
        self, system_code: str, version: str | None = None
    ) -> CodeSet | None:
        stmt = (
            select(CodeSet)
            .join(CodeSystem)
            .where(CodeSystem.code == system_code)
        )
        if version:
            stmt = stmt.where(CodeSet.version == version)
        else:
            stmt = stmt.where(CodeSet.is_active.is_(True))
        stmt = stmt.order_by(CodeSet.effective_date.desc()).limit(1)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_code_sets_for_system(self, system_code: str) -> list[CodeSet]:
        stmt = (
            select(CodeSet)
            .join(CodeSystem)
            .where(CodeSystem.code == system_code)
            .order_by(CodeSet.effective_date.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_medical_code(
        self, code_set_id: uuid.UUID, code: str
    ) -> MedicalCode | None:
        stmt = (
            select(MedicalCode)
            .where(
                MedicalCode.code_set_id == code_set_id,
                MedicalCode.code == code,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_medical_code_by_system(
        self,
        system_code: str,
        code: str,
        version: str | None = None,
    ) -> tuple[MedicalCode | None, CodeSet | None]:
        code_set = await self.get_active_code_set(system_code, version)
        if not code_set:
            return None, None
        medical_code = await self.get_medical_code(code_set.id, code)
        return medical_code, code_set

    async def get_relationships(
        self,
        code_set_id: uuid.UUID,
        code: str,
        relationship_type: str | None = None,
    ) -> list[CodeRelationship]:
        stmt = select(CodeRelationship).where(
            CodeRelationship.code_set_id == code_set_id,
            CodeRelationship.source_code == code,
        )
        if relationship_type:
            stmt = stmt.where(
                CodeRelationship.relationship_type == relationship_type
            )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_hierarchy(
        self,
        code_set_id: uuid.UUID,
        parent_code: str | None = None,
    ) -> list[CodeHierarchy]:
        stmt = select(CodeHierarchy).where(
            CodeHierarchy.code_set_id == code_set_id,
        )
        if parent_code:
            stmt = stmt.where(CodeHierarchy.parent_code == parent_code)
        else:
            stmt = stmt.where(CodeHierarchy.level == "chapter")
        stmt = stmt.order_by(CodeHierarchy.order_index)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

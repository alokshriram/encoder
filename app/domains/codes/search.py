"""Search engine for medical codes.

Uses LIKE-based search that works across SQLite and PostgreSQL.
On PostgreSQL in production, this can be enhanced with tsvector/GIN indexes
and pg_trgm for fuzzy matching via a migration.
"""

import re
import uuid

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import SEARCH_TTL, cache
from app.domains.codes.models import CodeSet, CodeSynonym, CodeSystem, MedicalCode

# Pattern to detect if a query looks like a code (e.g., "I21.09", "A00", "I21")
CODE_PATTERN = re.compile(r"^[A-Za-z]\d{2}\.?\d{0,4}$")


class SearchEngine:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def search(
        self,
        query: str,
        system_code: str,
        *,
        version: str | None = None,
        billable_only: bool = False,
        category: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """Search for medical codes. Returns (results, total_count)."""
        # Check cache
        cache_key = cache.search_key(
            system_code, query,
            version=version, billable_only=billable_only,
            category=category, limit=limit, offset=offset,
        )
        cached = await cache.get(cache_key)
        if cached:
            return cached["results"], cached["total"]

        code_set_id = await self._resolve_code_set(system_code, version)
        if not code_set_id:
            return [], 0

        is_code_query = bool(CODE_PATTERN.match(query.strip()))

        if is_code_query:
            stmt = self._build_code_query(query.strip().upper(), code_set_id)
        else:
            stmt = self._build_text_query(query.strip(), code_set_id)

        # Apply filters
        if billable_only:
            stmt = stmt.where(MedicalCode.is_billable.is_(True))
        if category:
            stmt = stmt.where(MedicalCode.category == category)

        # Get total count
        count_stmt = select(func.count()).select_from(stmt.subquery())
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar_one()

        # Apply pagination and ordering
        stmt = stmt.limit(limit).offset(offset)

        result = await self.session.execute(stmt)
        rows = result.all()

        results = [
            {
                "id": str(row.id),
                "code": row.code,
                "description": row.description,
                "is_billable": row.is_billable,
                "category": row.category,
                "score": row.score if hasattr(row, "score") else 1.0,
            }
            for row in rows
        ]

        # Cache results
        await cache.set(
            cache_key, {"results": results, "total": total}, ttl=SEARCH_TTL
        )

        return results, total

    async def autocomplete(
        self,
        query: str,
        system_code: str,
        *,
        version: str | None = None,
        limit: int = 10,
    ) -> list[dict]:
        """Return autocomplete suggestions for a partial query."""
        code_set_id = await self._resolve_code_set(system_code, version)
        if not code_set_id:
            return []

        query_lower = query.strip().lower()
        is_code_query = bool(CODE_PATTERN.match(query.strip()))

        if is_code_query:
            # Prefix match on code
            prefix = query.strip().upper()
            stmt = (
                select(
                    MedicalCode.code,
                    MedicalCode.description,
                    MedicalCode.is_billable,
                )
                .where(
                    MedicalCode.code_set_id == code_set_id,
                    MedicalCode.code.startswith(prefix),
                )
                .order_by(MedicalCode.code)
                .limit(limit)
            )
        else:
            # Prefix match on description words
            stmt = (
                select(
                    MedicalCode.code,
                    MedicalCode.description,
                    MedicalCode.is_billable,
                )
                .where(
                    MedicalCode.code_set_id == code_set_id,
                    func.lower(MedicalCode.description).contains(query_lower),
                )
                .order_by(MedicalCode.code)
                .limit(limit)
            )

        result = await self.session.execute(stmt)
        rows = result.all()

        return [
            {
                "code": row.code,
                "description": row.description,
                "is_billable": row.is_billable,
            }
            for row in rows
        ]

    async def _resolve_code_set(
        self, system_code: str, version: str | None
    ) -> uuid.UUID | None:
        stmt = (
            select(CodeSet.id)
            .join(CodeSystem)
            .where(CodeSystem.code == system_code)
        )
        if version:
            stmt = stmt.where(CodeSet.version == version)
        else:
            stmt = stmt.where(CodeSet.is_active.is_(True))
        stmt = stmt.order_by(CodeSet.effective_date.desc()).limit(1)

        result = await self.session.execute(stmt)
        row = result.scalar_one_or_none()
        return row

    def _build_code_query(self, code_upper: str, code_set_id: uuid.UUID) -> Select:
        """Build query for code-like searches. Boost exact matches."""
        score = case(
            (MedicalCode.code == code_upper, 10.0),
            else_=1.0,
        ).label("score")

        return (
            select(
                MedicalCode.id,
                MedicalCode.code,
                MedicalCode.description,
                MedicalCode.is_billable,
                MedicalCode.category,
                score,
            )
            .where(
                MedicalCode.code_set_id == code_set_id,
                MedicalCode.code.startswith(code_upper),
            )
            .order_by(score.desc(), MedicalCode.code)
        )

    def _build_text_query(self, query: str, code_set_id: uuid.UUID) -> Select:
        """Build query for natural language searches."""
        query_lower = query.lower()
        words = query_lower.split()

        # Score: boost exact phrase match over partial word matches
        score = case(
            (func.lower(MedicalCode.description).contains(query_lower), 5.0),
            else_=1.0,
        ).label("score")

        # Match if all words appear in description or synonyms
        conditions = []
        for word in words:
            conditions.append(
                func.lower(MedicalCode.description).contains(word)
            )

        # Also search synonyms
        synonym_match = MedicalCode.id.in_(
            select(CodeSynonym.medical_code_id).where(
                func.lower(CodeSynonym.term).contains(query_lower)
            )
        )

        return (
            select(
                MedicalCode.id,
                MedicalCode.code,
                MedicalCode.description,
                MedicalCode.is_billable,
                MedicalCode.category,
                score,
            )
            .where(
                MedicalCode.code_set_id == code_set_id,
                or_(
                    *conditions,
                    synonym_match,
                ),
            )
            .order_by(score.desc(), MedicalCode.code)
        )

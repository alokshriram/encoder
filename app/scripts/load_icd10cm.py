"""Load ICD-10-CM codes from CMS text file.

Usage:
    python -m app.scripts.load_icd10cm --file data/icd10cm_codes_2025.txt --version FY2025

The input file should be in CMS format: fixed-width with code in columns 1-7
and description starting at column 8, or tab/space-separated code and description.
"""

import argparse
import asyncio
import re
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory, engine, Base
from app.domains.codes.models import CodeSet, CodeSystem, MedicalCode


ICD10CM_SYSTEM_CODE = "ICD10CM"
ICD10CM_SYSTEM_NAME = "ICD-10-CM"
ICD10CM_DESCRIPTION = "International Classification of Diseases, 10th Revision, Clinical Modification"

# ICD-10-CM codes: A00-T88, V00-Y99, Z00-Z99 — letter + 2+ digits, optional dot
CODE_PATTERN = re.compile(r"^[A-Z]\d{2}\.?\d{0,4}$")


def parse_icd10cm_line(line: str) -> tuple[str, str] | None:
    """Parse a single line from the CMS ICD-10-CM codes file."""
    line = line.rstrip("\n\r")
    if not line or line.startswith("#"):
        return None

    # CMS format: code (7 chars, space-padded) then description
    # Example: "A000    Cholera due to Vibrio cholerae 01, biovar cholerae"
    parts = line.split(None, 1)
    if len(parts) < 2:
        return None

    code_raw, description = parts[0].strip(), parts[1].strip()
    if not CODE_PATTERN.match(code_raw):
        return None

    # Add dot if not present and code is longer than 3 chars
    if len(code_raw) > 3 and "." not in code_raw:
        code = code_raw[:3] + "." + code_raw[3:]
    else:
        code = code_raw

    return code, description


def determine_billable(code: str) -> bool:
    """A code is billable if it's at the most specific level (has decimal portion)."""
    return "." in code


def extract_category(code: str) -> str:
    """Extract the 3-character category from a code."""
    return code[:3]


async def load_codes(file_path: Path, version: str) -> None:
    """Load ICD-10-CM codes from file into database."""
    if not file_path.exists():
        print(f"Error: File not found: {file_path}")
        sys.exit(1)

    # Create tables if they don't exist
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session_factory() as session:
        # Ensure code system exists
        code_system = await _ensure_code_system(session)

        # Create or get code set
        code_set = await _ensure_code_set(session, code_system.id, version)

        # Parse and load codes
        codes = _parse_file(file_path)
        print(f"Parsed {len(codes)} codes from {file_path}")

        await _insert_codes(session, code_set.id, codes)
        await session.commit()

        print(f"Loaded {len(codes)} ICD-10-CM codes (version {version})")


async def _ensure_code_system(session: AsyncSession) -> CodeSystem:
    stmt = select(CodeSystem).where(CodeSystem.code == ICD10CM_SYSTEM_CODE)
    result = await session.execute(stmt)
    system = result.scalar_one_or_none()

    if not system:
        system = CodeSystem(
            code=ICD10CM_SYSTEM_CODE,
            name=ICD10CM_SYSTEM_NAME,
            description=ICD10CM_DESCRIPTION,
        )
        session.add(system)
        await session.flush()
        print(f"Created code system: {ICD10CM_SYSTEM_NAME}")

    return system


async def _ensure_code_set(
    session: AsyncSession, system_id, version: str
) -> CodeSet:
    stmt = select(CodeSet).where(
        CodeSet.code_system_id == system_id,
        CodeSet.version == version,
    )
    result = await session.execute(stmt)
    code_set = result.scalar_one_or_none()

    if code_set:
        print(f"Code set {version} already exists, replacing codes...")
        # Delete existing codes for this code set
        from sqlalchemy import delete

        await session.execute(
            delete(MedicalCode).where(MedicalCode.code_set_id == code_set.id)
        )
    else:
        code_set = CodeSet(
            code_system_id=system_id,
            version=version,
            is_active=True,
        )
        session.add(code_set)
        await session.flush()
        print(f"Created code set: {version}")

    return code_set


def _parse_file(file_path: Path) -> list[tuple[str, str]]:
    codes = []
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            result = parse_icd10cm_line(line)
            if result:
                codes.append(result)
    return codes


async def _insert_codes(
    session: AsyncSession,
    code_set_id,
    codes: list[tuple[str, str]],
) -> None:
    batch_size = 1000
    for i in range(0, len(codes), batch_size):
        batch = codes[i : i + batch_size]
        objects = [
            MedicalCode(
                code_set_id=code_set_id,
                code=code,
                description=description,
                is_billable=determine_billable(code),
                category=extract_category(code),
            )
            for code, description in batch
        ]
        session.add_all(objects)
        await session.flush()
        print(f"  Inserted {min(i + batch_size, len(codes))}/{len(codes)} codes")


def main() -> None:
    parser = argparse.ArgumentParser(description="Load ICD-10-CM codes")
    parser.add_argument(
        "--file",
        type=Path,
        required=True,
        help="Path to CMS ICD-10-CM codes text file",
    )
    parser.add_argument(
        "--version",
        type=str,
        required=True,
        help="Version identifier (e.g., FY2025)",
    )
    args = parser.parse_args()

    asyncio.run(load_codes(args.file, args.version))


if __name__ == "__main__":
    main()

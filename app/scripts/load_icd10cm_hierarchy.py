"""Load ICD-10-CM hierarchy from CMS tabular XML file.

Parses the tabular XML and populates:
- code_hierarchies table (chapters, sections, categories)
- code_relationships table (excludes1, excludes2, includes, code_first, use_additional)

Usage:
    python -m app.scripts.load_icd10cm_hierarchy --file data/icd10cm-tabular-2026.xml --version FY2026
"""

import argparse
import asyncio
import re
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from sqlalchemy import select

from app.core.database import async_session_factory
from app.domains.codes.models import CodeHierarchy, CodeRelationship, CodeSet, CodeSystem


@dataclass
class HierarchyEntry:
    code: str
    title: str
    level: str  # chapter, section, category, subcategory
    parent_code: str | None = None
    range_start: str | None = None
    range_end: str | None = None
    order_index: int = 0


@dataclass
class RelationshipEntry:
    source_code: str
    target_code: str
    relationship_type: str  # excludes1, excludes2, includes, code_first, use_additional, code_also
    description: str | None = None


@dataclass
class ParseResult:
    hierarchies: list[HierarchyEntry] = field(default_factory=list)
    relationships: list[RelationshipEntry] = field(default_factory=list)


def extract_range_from_desc(desc: str) -> tuple[str | None, str | None]:
    """Extract code range from description like 'Cholera (A00-A09)'."""
    match = re.search(r"\(([A-Z]\d{2})-([A-Z]\d{2})\)", desc)
    if match:
        return match.group(1), match.group(2)
    return None, None


def extract_chapter_range(desc: str) -> tuple[str | None, str | None]:
    """Extract range from chapter description like 'Certain infectious... (A00-B99)'."""
    match = re.search(r"\(([A-Z]\d{2})-([A-Z]\d{2})\)", desc)
    if match:
        return match.group(1), match.group(2)
    return None, None


def parse_notes(element: ET.Element, tag: str) -> list[str]:
    """Extract all notes from a given tag (excludes1, excludes2, includes, etc.)."""
    notes = []
    container = element.find(tag)
    if container is not None:
        for note in container.findall("note"):
            if note.text:
                notes.append(note.text.strip())
    return notes


def extract_code_from_note(note: str) -> str | None:
    """Try to extract a code reference from a note text."""
    # Match patterns like (A00.1), (Z16.-), (A00-A09)
    match = re.search(r"\(([A-Z]\d{2}(?:\.\d{1,2})?(?:-[A-Z]?\d*(?:\.\d+)?)?|-?)\)", note)
    if match:
        return match.group(1)
    # Match standalone code patterns at start
    match = re.match(r"^([A-Z]\d{2}(?:\.\d{1,2})?)", note)
    if match:
        return match.group(1)
    return None


def parse_diag(
    diag: ET.Element,
    parent_code: str | None,
    section_code: str | None,
    result: ParseResult,
    order_counter: list[int],
) -> None:
    """Recursively parse diag elements."""
    name_elem = diag.find("name")
    desc_elem = diag.find("desc")

    if name_elem is None or desc_elem is None:
        return

    code = name_elem.text.strip() if name_elem.text else ""
    title = desc_elem.text.strip() if desc_elem.text else ""

    if not code:
        return

    # Determine level based on code length
    code_no_dot = code.replace(".", "")
    if len(code_no_dot) == 3:
        level = "category"
    else:
        level = "subcategory"

    # The parent is either the section or the parent diag
    effective_parent = parent_code if parent_code else section_code

    entry = HierarchyEntry(
        code=code,
        title=title,
        level=level,
        parent_code=effective_parent,
        order_index=order_counter[0],
    )
    result.hierarchies.append(entry)
    order_counter[0] += 1

    # Extract relationships
    for rel_type, tag in [
        ("excludes1", "excludes1"),
        ("excludes2", "excludes2"),
        ("includes", "includes"),
        ("code_first", "codeFirst"),
        ("use_additional", "useAdditionalCode"),
        ("code_also", "codeAlso"),
    ]:
        notes = parse_notes(diag, tag)
        for note in notes:
            target = extract_code_from_note(note)
            result.relationships.append(
                RelationshipEntry(
                    source_code=code,
                    target_code=target or "",
                    relationship_type=rel_type,
                    description=note,
                )
            )

    # Parse nested diags
    for child_diag in diag.findall("diag"):
        parse_diag(child_diag, code, section_code, result, order_counter)


def parse_section(
    section: ET.Element,
    chapter_code: str,
    result: ParseResult,
    order_counter: list[int],
) -> None:
    """Parse a section element."""
    section_id = section.get("id", "")
    desc_elem = section.find("desc")
    title = desc_elem.text.strip() if desc_elem is not None and desc_elem.text else section_id

    # Extract range from section id (e.g., "A00-A09")
    range_match = re.match(r"([A-Z]\d{2})-([A-Z]\d{2})", section_id)
    range_start = range_match.group(1) if range_match else None
    range_end = range_match.group(2) if range_match else None

    entry = HierarchyEntry(
        code=section_id,
        title=title,
        level="section",
        parent_code=chapter_code,
        range_start=range_start,
        range_end=range_end,
        order_index=order_counter[0],
    )
    result.hierarchies.append(entry)
    order_counter[0] += 1

    # Extract section-level relationships
    for rel_type, tag in [
        ("excludes1", "excludes1"),
        ("excludes2", "excludes2"),
        ("includes", "includes"),
        ("code_first", "codeFirst"),
        ("use_additional", "useAdditionalCode"),
    ]:
        notes = parse_notes(section, tag)
        for note in notes:
            target = extract_code_from_note(note)
            result.relationships.append(
                RelationshipEntry(
                    source_code=section_id,
                    target_code=target or "",
                    relationship_type=rel_type,
                    description=note,
                )
            )

    # Parse diags within section
    for diag in section.findall("diag"):
        parse_diag(diag, None, section_id, result, order_counter)


def parse_chapter(
    chapter: ET.Element,
    result: ParseResult,
    order_counter: list[int],
) -> None:
    """Parse a chapter element."""
    name_elem = chapter.find("name")
    desc_elem = chapter.find("desc")

    chapter_num = name_elem.text.strip() if name_elem is not None and name_elem.text else ""
    title = desc_elem.text.strip() if desc_elem is not None and desc_elem.text else ""

    # Extract range from description
    range_start, range_end = extract_chapter_range(title)
    chapter_code = f"chapter-{chapter_num}"

    entry = HierarchyEntry(
        code=chapter_code,
        title=title,
        level="chapter",
        parent_code=None,
        range_start=range_start,
        range_end=range_end,
        order_index=order_counter[0],
    )
    result.hierarchies.append(entry)
    order_counter[0] += 1

    # Extract chapter-level relationships
    for rel_type, tag in [
        ("excludes1", "excludes1"),
        ("excludes2", "excludes2"),
        ("includes", "includes"),
        ("use_additional", "useAdditionalCode"),
    ]:
        notes = parse_notes(chapter, tag)
        for note in notes:
            target = extract_code_from_note(note)
            result.relationships.append(
                RelationshipEntry(
                    source_code=chapter_code,
                    target_code=target or "",
                    relationship_type=rel_type,
                    description=note,
                )
            )

    # Parse sections within chapter
    for section in chapter.findall("section"):
        parse_section(section, chapter_code, result, order_counter)


def parse_tabular_xml(file_path: str) -> ParseResult:
    """Parse the ICD-10-CM tabular XML file."""
    tree = ET.parse(file_path)
    root = tree.getroot()

    result = ParseResult()
    order_counter = [0]

    for chapter in root.findall("chapter"):
        parse_chapter(chapter, result, order_counter)

    return result


async def load_hierarchy(file_path: str, version: str) -> None:
    """Load hierarchy data into the database."""
    print(f"Parsing {file_path}...")
    result = parse_tabular_xml(file_path)
    print(f"Found {len(result.hierarchies)} hierarchy entries")
    print(f"Found {len(result.relationships)} relationships")

    async with async_session_factory() as session:
        # Get or create code system
        stmt = select(CodeSystem).where(CodeSystem.code == "ICD10CM")
        code_system = (await session.execute(stmt)).scalar_one_or_none()
        if not code_system:
            code_system = CodeSystem(
                code="ICD10CM",
                name="ICD-10-CM",
                description="International Classification of Diseases, 10th Revision, Clinical Modification",
            )
            session.add(code_system)
            await session.flush()

        # Get or create code set
        stmt = select(CodeSet).where(
            CodeSet.code_system_id == code_system.id,
            CodeSet.version == version,
        )
        code_set = (await session.execute(stmt)).scalar_one_or_none()
        if not code_set:
            code_set = CodeSet(
                code_system_id=code_system.id,
                version=version,
                is_active=True,
            )
            session.add(code_set)
            await session.flush()

        # Check for existing hierarchy data
        stmt = select(CodeHierarchy).where(CodeHierarchy.code_set_id == code_set.id).limit(1)
        existing = (await session.execute(stmt)).scalar_one_or_none()
        if existing:
            print(f"Hierarchy data already exists for {version}. Skipping.")
            return

        # Insert hierarchies
        print("Inserting hierarchy entries...")
        batch_size = 500
        for i in range(0, len(result.hierarchies), batch_size):
            batch = result.hierarchies[i : i + batch_size]
            for entry in batch:
                hierarchy = CodeHierarchy(
                    id=uuid.uuid4(),
                    code_set_id=code_set.id,
                    code=entry.code,
                    title=entry.title,
                    level=entry.level,
                    parent_code=entry.parent_code,
                    range_start=entry.range_start,
                    range_end=entry.range_end,
                    order_index=entry.order_index,
                )
                session.add(hierarchy)
            await session.flush()
            print(f"  Inserted {min(i + batch_size, len(result.hierarchies))}/{len(result.hierarchies)} hierarchies")

        # Insert relationships
        print("Inserting relationships...")
        for i in range(0, len(result.relationships), batch_size):
            batch = result.relationships[i : i + batch_size]
            for entry in batch:
                relationship = CodeRelationship(
                    id=uuid.uuid4(),
                    code_set_id=code_set.id,
                    source_code=entry.source_code,
                    target_code=entry.target_code,
                    relationship_type=entry.relationship_type,
                    description=entry.description,
                )
                session.add(relationship)
            await session.flush()
            print(f"  Inserted {min(i + batch_size, len(result.relationships))}/{len(result.relationships)} relationships")

        await session.commit()
        print("Done!")

        # Print summary
        stmt = select(CodeHierarchy).where(CodeHierarchy.code_set_id == code_set.id)
        all_hierarchies = (await session.execute(stmt)).scalars().all()

        chapters = sum(1 for h in all_hierarchies if h.level == "chapter")
        sections = sum(1 for h in all_hierarchies if h.level == "section")
        categories = sum(1 for h in all_hierarchies if h.level == "category")
        subcategories = sum(1 for h in all_hierarchies if h.level == "subcategory")

        print(f"\nSummary:")
        print(f"  Chapters: {chapters}")
        print(f"  Sections: {sections}")
        print(f"  Categories: {categories}")
        print(f"  Subcategories: {subcategories}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Load ICD-10-CM hierarchy from tabular XML")
    parser.add_argument("--file", required=True, help="Path to icd10cm-tabular-*.xml file")
    parser.add_argument("--version", required=True, help="Version string (e.g., FY2026)")
    args = parser.parse_args()

    asyncio.run(load_hierarchy(args.file, args.version))


if __name__ == "__main__":
    main()

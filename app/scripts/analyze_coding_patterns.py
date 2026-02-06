"""
Step 1: Analyze ICD-10-CM hierarchy to detect coding patterns.

This script analyzes categories and their children to identify:
1. Common distinguishing patterns (laterality, location, severity, etc.)
2. Which categories can use rule-based tree generation
3. Which categories need LLM assistance

Usage:
    python -m app.scripts.analyze_coding_patterns --category I21
    python -m app.scripts.analyze_coding_patterns --all --output analysis_report.json
"""

import argparse
import asyncio
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from typing import Literal

from sqlalchemy import select, func

from app.core.database import async_session_factory
from app.domains.codes.models import CodeHierarchy, CodeSet, CodeSystem


# ============================================================================
# Pattern Definitions
# ============================================================================

PATTERNS = {
    "laterality": {
        "regex": re.compile(r"\b(right|left|bilateral|unspecified side|unspecified laterality)\b", re.I),
        "question": "Which side is affected?",
        "priority": 10,  # Lower = ask earlier
    },
    "episode_7th_char": {
        "regex": re.compile(r"(initial encounter|subsequent encounter|sequela)$", re.I),
        "question": "What is the episode of care?",
        "priority": 90,  # Usually asked last
    },
    "location": {
        "regex": re.compile(r"\b(anterior|posterior|inferior|lateral|medial|proximal|distal)\b", re.I),
        "question": "What is the anatomical location?",
        "priority": 20,
    },
    "severity": {
        "regex": re.compile(r"\b(mild|moderate|severe|profound)\b", re.I),
        "question": "What is the severity?",
        "priority": 30,
    },
    "with_without": {
        "regex": re.compile(r"\b(with|without)\s+(complications?|infection|hemorrhage|obstruction|perforation|abscess|gangrene|necrosis|ulcer)", re.I),
        "question": "Is there {0}?",  # Will be filled with matched complication
        "priority": 25,
    },
    "specified_unspecified": {
        "regex": re.compile(r"\b(specified|unspecified|other specified|other)\b", re.I),
        "question": "Is the specific type documented?",
        "priority": 80,
    },
    "type_classification": {
        "regex": re.compile(r"\btype\s*([1-9]|[IVX]+|[A-Z])\b", re.I),
        "question": "What type?",
        "priority": 15,
    },
    "acute_chronic": {
        "regex": re.compile(r"\b(acute|chronic|subacute|recurrent)\b", re.I),
        "question": "Is this acute or chronic?",
        "priority": 5,
    },
    "organism": {
        "regex": re.compile(r"\b(bacterial|viral|fungal|parasitic|organism|streptococ|staphylococ|pneumococ)\b", re.I),
        "question": "What is the causative organism?",
        "priority": 10,
    },
}


@dataclass
class ChildAnalysis:
    code: str
    title: str
    distinguishing_text: str
    patterns_found: list[str] = field(default_factory=list)
    pattern_values: dict = field(default_factory=dict)
    has_children: bool = False
    is_terminal: bool = False


@dataclass
class CategoryAnalysis:
    code: str
    title: str
    parent_code: str | None
    children: list[ChildAnalysis] = field(default_factory=list)
    detected_patterns: list[str] = field(default_factory=list)
    pattern_coverage: float = 0.0  # % of children explained by patterns
    needs_llm: bool = False
    suggested_questions: list[dict] = field(default_factory=list)
    complexity: Literal["simple", "moderate", "complex"] = "simple"


def find_common_prefix(strings: list[str]) -> str:
    """Find the longest common prefix among strings."""
    if not strings:
        return ""
    shortest = min(strings, key=len)
    for i, char in enumerate(shortest):
        for s in strings:
            if s[i] != char:
                # Back up to last word boundary
                prefix = shortest[:i]
                last_space = prefix.rfind(" ")
                return prefix[:last_space + 1] if last_space > 0 else ""
    return shortest


def extract_distinguishing_text(parent_title: str, child_title: str) -> str:
    """Extract what makes a child different from its parent."""
    # Remove common prefix
    child_lower = child_title.lower()
    parent_lower = parent_title.lower()

    # Try to find parent description in child
    if parent_lower in child_lower:
        result = child_title.replace(parent_title, "", 1).strip()
        # Clean up leading/trailing punctuation
        result = re.sub(r"^[,\s]+|[,\s]+$", "", result)
        return result

    # Otherwise, find where they diverge
    words_parent = parent_title.split()
    words_child = child_title.split()

    # Skip common words at start
    i = 0
    while i < len(words_parent) and i < len(words_child):
        if words_parent[i].lower() != words_child[i].lower():
            break
        i += 1

    return " ".join(words_child[i:])


def detect_patterns(text: str) -> dict[str, str]:
    """Detect which patterns match in the text."""
    found = {}
    for pattern_name, pattern_def in PATTERNS.items():
        match = pattern_def["regex"].search(text)
        if match:
            found[pattern_name] = match.group(0)
    return found


def group_children_by_pattern(children: list[ChildAnalysis]) -> dict[str, list[ChildAnalysis]]:
    """Group children by their primary distinguishing pattern."""
    groups = defaultdict(list)

    for child in children:
        if child.patterns_found:
            # Use the highest priority (lowest number) pattern as primary
            primary = min(child.patterns_found, key=lambda p: PATTERNS.get(p, {}).get("priority", 50))
            groups[primary].append(child)
        else:
            groups["unclassified"].append(child)

    return dict(groups)


def generate_suggested_questions(category: CategoryAnalysis) -> list[dict]:
    """Generate suggested questions based on detected patterns."""
    questions = []
    pattern_groups = group_children_by_pattern(category.children)

    # Sort patterns by priority
    sorted_patterns = sorted(
        [p for p in pattern_groups.keys() if p != "unclassified"],
        key=lambda p: PATTERNS.get(p, {}).get("priority", 50)
    )

    for pattern_name in sorted_patterns:
        pattern_def = PATTERNS.get(pattern_name, {})
        children_in_group = pattern_groups[pattern_name]

        # Extract unique values for this pattern
        values = set()
        for child in children_in_group:
            if pattern_name in child.pattern_values:
                values.add(child.pattern_values[pattern_name])

        question_text = pattern_def.get("question", f"Select the {pattern_name}:")

        questions.append({
            "pattern": pattern_name,
            "question": question_text,
            "answers": sorted(values),
            "codes_covered": [c.code for c in children_in_group],
        })

    # Handle unclassified - these need LLM
    if "unclassified" in pattern_groups:
        questions.append({
            "pattern": "needs_llm",
            "question": "NEEDS CLINICAL QUESTION",
            "answers": [c.distinguishing_text for c in pattern_groups["unclassified"]],
            "codes_covered": [c.code for c in pattern_groups["unclassified"]],
        })

    return questions


async def analyze_category(category_code: str) -> CategoryAnalysis:
    """Analyze a single category and its children."""
    async with async_session_factory() as session:
        # Get the category
        stmt = select(CodeHierarchy).where(CodeHierarchy.code == category_code)
        category = (await session.execute(stmt)).scalar_one_or_none()

        if not category:
            raise ValueError(f"Category {category_code} not found")

        # Get immediate children
        stmt = select(CodeHierarchy).where(
            CodeHierarchy.parent_code == category_code
        ).order_by(CodeHierarchy.code)
        children = (await session.execute(stmt)).scalars().all()

        # Analyze each child
        child_analyses = []
        for child in children:
            # Check if this child has further children
            stmt = select(func.count()).select_from(CodeHierarchy).where(
                CodeHierarchy.parent_code == child.code
            )
            child_count = (await session.execute(stmt)).scalar()

            distinguishing = extract_distinguishing_text(category.title, child.title)
            patterns = detect_patterns(child.title)

            analysis = ChildAnalysis(
                code=child.code,
                title=child.title,
                distinguishing_text=distinguishing,
                patterns_found=list(patterns.keys()),
                pattern_values=patterns,
                has_children=child_count > 0,
                is_terminal=child_count == 0,
            )
            child_analyses.append(analysis)

        # Aggregate patterns across all children
        all_patterns = set()
        for child in child_analyses:
            all_patterns.update(child.patterns_found)

        # Calculate pattern coverage
        children_with_patterns = sum(1 for c in child_analyses if c.patterns_found)
        coverage = children_with_patterns / len(child_analyses) if child_analyses else 0

        # Determine complexity
        if coverage >= 0.8:
            complexity = "simple"
        elif coverage >= 0.5:
            complexity = "moderate"
        else:
            complexity = "complex"

        result = CategoryAnalysis(
            code=category.code,
            title=category.title,
            parent_code=category.parent_code,
            children=child_analyses,
            detected_patterns=sorted(all_patterns),
            pattern_coverage=round(coverage, 2),
            needs_llm=coverage < 0.8,
            complexity=complexity,
        )

        result.suggested_questions = generate_suggested_questions(result)

        return result


def print_analysis(analysis: CategoryAnalysis) -> None:
    """Pretty print the analysis."""
    print(f"\n{'='*70}")
    print(f"Category: {analysis.code} - {analysis.title}")
    print(f"{'='*70}")
    print(f"Parent: {analysis.parent_code}")
    print(f"Children: {len(analysis.children)}")
    print(f"Detected patterns: {', '.join(analysis.detected_patterns) or 'None'}")
    print(f"Pattern coverage: {analysis.pattern_coverage:.0%}")
    print(f"Complexity: {analysis.complexity}")
    print(f"Needs LLM: {analysis.needs_llm}")

    print(f"\n--- Children Analysis ---")
    for child in analysis.children:
        patterns_str = ", ".join(child.patterns_found) if child.patterns_found else "NONE"
        terminal_str = " [TERMINAL]" if child.is_terminal else " [HAS CHILDREN]"
        print(f"  {child.code}: {child.distinguishing_text}")
        print(f"           Patterns: {patterns_str}{terminal_str}")

    print(f"\n--- Suggested Questions ---")
    for i, q in enumerate(analysis.suggested_questions, 1):
        print(f"  Q{i} [{q['pattern']}]: {q['question']}")
        print(f"      Answers: {q['answers']}")
        print(f"      Covers: {q['codes_covered']}")


async def main():
    parser = argparse.ArgumentParser(description="Analyze ICD-10-CM coding patterns")
    parser.add_argument("--category", help="Analyze a specific category (e.g., I21)")
    parser.add_argument("--all", action="store_true", help="Analyze all categories")
    parser.add_argument("--output", help="Output JSON file for results")
    parser.add_argument("--limit", type=int, default=10, help="Limit number of categories when using --all")
    args = parser.parse_args()

    if args.category:
        analysis = await analyze_category(args.category)
        print_analysis(analysis)

        if args.output:
            with open(args.output, "w") as f:
                json.dump(asdict(analysis), f, indent=2)

    elif args.all:
        async with async_session_factory() as session:
            # Get all categories
            stmt = select(CodeHierarchy).where(
                CodeHierarchy.level == "category"
            ).order_by(CodeHierarchy.code).limit(args.limit)
            categories = (await session.execute(stmt)).scalars().all()

        results = []
        for cat in categories:
            try:
                analysis = await analyze_category(cat.code)
                results.append(asdict(analysis))
                print(f"Analyzed {cat.code}: {analysis.complexity}, coverage={analysis.pattern_coverage:.0%}")
            except Exception as e:
                print(f"Error analyzing {cat.code}: {e}")

        if args.output:
            with open(args.output, "w") as f:
                json.dump(results, f, indent=2)
            print(f"\nWrote {len(results)} analyses to {args.output}")

        # Summary
        simple = sum(1 for r in results if r["complexity"] == "simple")
        moderate = sum(1 for r in results if r["complexity"] == "moderate")
        complex_ = sum(1 for r in results if r["complexity"] == "complex")
        print(f"\nSummary: {simple} simple, {moderate} moderate, {complex_} complex")


if __name__ == "__main__":
    asyncio.run(main())

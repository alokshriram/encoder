"""
Generate YAML coding decision trees from ICD-10-CM hierarchy.

Combines rule-based pattern detection with LLM for clinical distinctions.

Usage:
    # Generate for a single category
    python -m app.scripts.generate_coding_trees --category I21

    # Generate for multiple categories
    python -m app.scripts.generate_coding_trees --categories I21,J18,E11

    # Generate for all categories (with LLM, requires ANTHROPIC_API_KEY)
    python -m app.scripts.generate_coding_trees --all --use-llm

    # Dry run - analyze without generating
    python -m app.scripts.generate_coding_trees --category I21 --dry-run
"""

import argparse
import asyncio
import os
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select, func

from app.core.database import async_session_factory
from app.domains.codes.models import CodeHierarchy, MedicalCode

# Try to import anthropic for LLM generation
try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False


# ============================================================================
# Configuration
# ============================================================================

OUTPUT_DIR = Path("data/coding-trees/ICD10CM")

PATTERNS = {
    "laterality": {
        "regex": re.compile(r"\b(right|left|bilateral|unspecified (side|laterality))\b", re.I),
        "question": "Which side is affected?",
        "priority": 10,
        "extract": lambda m: m.group(1).lower().replace(" ", "_"),
    },
    "episode": {
        "regex": re.compile(r"(initial encounter|subsequent encounter|sequela)$", re.I),
        "question": "What is the episode of care?",
        "priority": 90,
        "extract": lambda m: m.group(1).lower().replace(" ", "_"),
    },
    "severity": {
        "regex": re.compile(r"\b(mild|moderate|severe|profound)\b", re.I),
        "question": "What is the severity?",
        "priority": 30,
        "extract": lambda m: m.group(1).lower(),
    },
    "with_without": {
        "regex": re.compile(r"\b(with|without)\b", re.I),
        "question": "Are complications present?",
        "priority": 25,
        "extract": lambda m: m.group(1).lower(),
    },
    "acute_chronic": {
        "regex": re.compile(r"\b(acute|chronic|subacute)\b", re.I),
        "question": "Is this acute or chronic?",
        "priority": 5,
        "extract": lambda m: m.group(1).lower(),
    },
    "type_num": {
        "regex": re.compile(r"\btype\s*([12])\b", re.I),
        "question": "What type?",
        "priority": 15,
        "extract": lambda m: f"type_{m.group(1)}",
    },
}


@dataclass
class TreeNode:
    id: str
    node_type: str  # "question" or "terminal"
    question: str | None = None
    help_text: str | None = None
    answers: list[dict] = field(default_factory=list)
    code: str | None = None
    description: str | None = None


@dataclass
class HierarchyNode:
    code: str
    title: str
    level: str
    parent_code: str | None
    children: list["HierarchyNode"] = field(default_factory=list)
    is_billable: bool = False


# ============================================================================
# Database Queries
# ============================================================================

async def get_hierarchy_tree(entry_code: str) -> HierarchyNode | None:
    """Get the full hierarchy tree starting from entry_code."""
    async with async_session_factory() as session:
        # Get the entry node
        stmt = select(CodeHierarchy).where(CodeHierarchy.code == entry_code)
        entry = (await session.execute(stmt)).scalar_one_or_none()
        if not entry:
            return None

        # Check if it's billable
        stmt = select(MedicalCode).where(MedicalCode.code == entry_code)
        medical_code = (await session.execute(stmt)).scalar_one_or_none()

        root = HierarchyNode(
            code=entry.code,
            title=entry.title,
            level=entry.level,
            parent_code=entry.parent_code,
            is_billable=medical_code.is_billable if medical_code else False,
        )

        # Recursively get children
        await _load_children(session, root)
        return root


async def _load_children(session, node: HierarchyNode) -> None:
    """Recursively load children for a node."""
    stmt = select(CodeHierarchy).where(
        CodeHierarchy.parent_code == node.code
    ).order_by(CodeHierarchy.order_index)
    children = (await session.execute(stmt)).scalars().all()

    for child in children:
        # Check if billable
        stmt = select(MedicalCode).where(MedicalCode.code == child.code)
        medical_code = (await session.execute(stmt)).scalar_one_or_none()

        child_node = HierarchyNode(
            code=child.code,
            title=child.title,
            level=child.level,
            parent_code=child.parent_code,
            is_billable=medical_code.is_billable if medical_code else False,
        )
        node.children.append(child_node)
        await _load_children(session, child_node)


# ============================================================================
# Pattern Detection
# ============================================================================

def detect_pattern(text: str) -> tuple[str | None, str | None]:
    """Detect which pattern matches and extract the value."""
    for pattern_name, pattern_def in PATTERNS.items():
        match = pattern_def["regex"].search(text)
        if match:
            value = pattern_def["extract"](match)
            return pattern_name, value
    return None, None


def get_distinguishing_text(parent_title: str, child_title: str) -> str:
    """Extract what makes a child different from its parent."""
    parent_lower = parent_title.lower()
    child_lower = child_title.lower()

    # Remove common prefix
    if parent_lower in child_lower:
        result = child_title[len(parent_title):].strip()
        result = re.sub(r"^[,\-\s]+|[,\-\s]+$", "", result)
        if result:
            return result

    # Find divergence point
    words_p = parent_title.split()
    words_c = child_title.split()
    i = 0
    while i < len(words_p) and i < len(words_c) and words_p[i].lower() == words_c[i].lower():
        i += 1
    return " ".join(words_c[i:]) if i < len(words_c) else child_title


def group_children_by_pattern(parent: HierarchyNode) -> dict[str, list[tuple[HierarchyNode, str]]]:
    """Group children by their detected pattern."""
    groups: dict[str, list[tuple[HierarchyNode, str]]] = {}

    for child in parent.children:
        dist_text = get_distinguishing_text(parent.title, child.title)
        pattern, value = detect_pattern(child.title)

        if pattern:
            if pattern not in groups:
                groups[pattern] = []
            groups[pattern].append((child, value))
        else:
            if "unclassified" not in groups:
                groups["unclassified"] = []
            groups["unclassified"].append((child, dist_text))

    return groups


# ============================================================================
# LLM Integration
# ============================================================================

def build_llm_prompt(parent: HierarchyNode, children: list[tuple[HierarchyNode, str]]) -> str:
    """Build a minimal prompt for LLM to generate clinical questions."""
    children_text = "\n".join([
        f"- {child.code}: {dist_text}"
        for child, dist_text in children
    ])

    return f"""Generate a clinical decision question to distinguish these ICD-10-CM codes.

Category: {parent.code} - {parent.title}

Codes to distinguish:
{children_text}

Respond with ONLY valid YAML in this exact format:
question: <the clinical question>
help: <brief clinical guidance, optional>
answers:
  - text: <answer display text>
    code: <lowercase_code>
    target: <ICD code this leads to>
  - text: <next answer>
    code: <lowercase_code>
    target: <ICD code>
"""


async def generate_question_with_llm(
    parent: HierarchyNode,
    children: list[tuple[HierarchyNode, str]]
) -> dict:
    """Use Claude to generate a clinical question."""
    if not HAS_ANTHROPIC:
        # Fallback: create a generic question
        return {
            "question": f"Select the specific type of {parent.title.lower()}:",
            "help": "Review clinical documentation to select the most specific code.",
            "answers": [
                {"text": dist_text, "code": _to_code(dist_text), "target": child.code}
                for child, dist_text in children
            ],
            "generated_by": "fallback",
        }

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("  Warning: ANTHROPIC_API_KEY not set, using fallback")
        return await generate_question_with_llm.__wrapped__(parent, children)

    client = anthropic.Anthropic(api_key=api_key)
    prompt = build_llm_prompt(parent, children)

    try:
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}]
        )

        # Parse YAML response
        yaml_text = response.content[0].text
        # Clean up markdown code blocks if present
        yaml_text = re.sub(r"```ya?ml?\n?", "", yaml_text)
        yaml_text = re.sub(r"```\n?", "", yaml_text)

        result = yaml.safe_load(yaml_text)
        result["generated_by"] = "llm"
        return result

    except Exception as e:
        print(f"  LLM error: {e}, using fallback")
        return {
            "question": f"Select the specific type of {parent.title.lower()}:",
            "help": "Review documentation to select the most specific code.",
            "answers": [
                {"text": dist_text, "code": _to_code(dist_text), "target": child.code}
                for child, dist_text in children
            ],
            "generated_by": "fallback",
        }


def _to_code(text: str) -> str:
    """Convert text to a code-friendly string."""
    code = text.lower()
    code = re.sub(r"[^a-z0-9]+", "_", code)
    code = re.sub(r"_+", "_", code)
    code = code.strip("_")
    return code[:30]  # Limit length


# ============================================================================
# Tree Generation
# ============================================================================

async def generate_tree(
    root: HierarchyNode,
    use_llm: bool = False,
    depth: int = 0
) -> list[TreeNode]:
    """Generate tree nodes recursively."""
    nodes = []
    indent = "  " * depth

    if not root.children:
        # Terminal node
        nodes.append(TreeNode(
            id=f"t_{root.code.replace('.', '_')}",
            node_type="terminal",
            code=root.code,
            description=root.title,
        ))
        return nodes

    # Group children by pattern
    groups = group_children_by_pattern(root)

    # Sort by pattern priority
    sorted_patterns = sorted(
        [p for p in groups.keys() if p != "unclassified"],
        key=lambda p: PATTERNS.get(p, {}).get("priority", 50)
    )

    # Add unclassified at the end
    if "unclassified" in groups:
        sorted_patterns.append("unclassified")

    # Process each pattern group
    question_num = 1
    for pattern in sorted_patterns:
        children_in_group = groups[pattern]

        if pattern == "unclassified":
            # Need LLM or fallback
            if use_llm:
                print(f"{indent}  Generating LLM question for {len(children_in_group)} codes...")
                result = await generate_question_with_llm(root, children_in_group)
            else:
                result = {
                    "question": f"Select the specific type of {root.title.lower()}:",
                    "help": None,
                    "answers": [
                        {"text": dist_text, "code": _to_code(dist_text), "target": child.code}
                        for child, dist_text in children_in_group
                    ],
                    "generated_by": "fallback",
                }
        else:
            # Rule-based question
            pattern_def = PATTERNS[pattern]
            unique_values = list(set(val for _, val in children_in_group))

            result = {
                "question": pattern_def["question"],
                "help": None,
                "answers": [],
                "generated_by": "rule-based",
            }

            # Create answers for each unique value
            for val in sorted(unique_values):
                matching = [child for child, v in children_in_group if v == val]
                if len(matching) == 1:
                    target = matching[0].code
                else:
                    # Multiple children with same value - need sub-question
                    target = matching[0].code  # Will be expanded later

                result["answers"].append({
                    "text": val.replace("_", " ").title(),
                    "code": val,
                    "target": target,
                })

        # Create question node
        q_id = f"q{question_num}_{_to_code(root.code)}_{pattern}"
        answers = []

        for ans in result["answers"]:
            target_code = ans["target"]
            # Find the child node
            target_child = next(
                (child for child, _ in children_in_group if child.code == target_code),
                None
            )

            if target_child and target_child.children:
                # Has further children - will link to next question
                next_id = f"q1_{_to_code(target_child.code)}_start"
            else:
                # Terminal
                next_id = f"t_{target_code.replace('.', '_')}"

            answers.append({
                "text": ans["text"],
                "code": ans["code"],
                "next": next_id,
            })

        nodes.append(TreeNode(
            id=q_id,
            node_type="question",
            question=result["question"],
            help_text=result.get("help"),
            answers=answers,
        ))
        question_num += 1

        # Recursively process children that have their own children
        for child, _ in children_in_group:
            if child.children:
                print(f"{indent}  Processing sub-category {child.code}...")
                child_nodes = await generate_tree(child, use_llm, depth + 1)
                nodes.extend(child_nodes)
            else:
                # Add terminal node
                nodes.append(TreeNode(
                    id=f"t_{child.code.replace('.', '_')}",
                    node_type="terminal",
                    code=child.code,
                    description=child.title,
                ))

    return nodes


def nodes_to_yaml(entry: HierarchyNode, nodes: list[TreeNode], generator: str) -> dict:
    """Convert nodes to YAML structure."""
    yaml_nodes = []

    for node in nodes:
        if node.node_type == "question":
            yaml_node = {
                "id": node.id,
                "type": "question",
                "question": node.question,
            }
            if node.help_text:
                yaml_node["help"] = node.help_text
            yaml_node["answers"] = node.answers
        else:
            yaml_node = {
                "id": node.id,
                "type": "terminal",
                "code": node.code,
                "description": node.description,
            }
        yaml_nodes.append(yaml_node)

    # Find the root question
    root_id = next(
        (n.id for n in nodes if n.node_type == "question"),
        nodes[0].id if nodes else "unknown"
    )

    return {
        "tree": {
            "code_system": "ICD10CM",
            "entry_code": entry.code,
            "title": entry.title,
            "description": f"Guided coding for {entry.title.lower()}",
            "version": "1.0",
            "generated": str(date.today()),
            "reviewed": False,
            "generator": generator,
        },
        "root": root_id,
        "nodes": yaml_nodes,
    }


# ============================================================================
# Main
# ============================================================================

async def generate_for_category(
    category_code: str,
    use_llm: bool = False,
    dry_run: bool = False
) -> dict | None:
    """Generate a coding tree for a single category."""
    print(f"\nProcessing {category_code}...")

    # Get hierarchy
    root = await get_hierarchy_tree(category_code)
    if not root:
        print(f"  Category {category_code} not found")
        return None

    if not root.children:
        print(f"  Category {category_code} has no children, skipping")
        return None

    print(f"  Found {len(root.children)} direct children")

    # Count total descendants
    def count_descendants(node: HierarchyNode) -> int:
        return len(node.children) + sum(count_descendants(c) for c in node.children)

    total = count_descendants(root)
    print(f"  Total descendants: {total}")

    # Generate tree
    nodes = await generate_tree(root, use_llm)
    print(f"  Generated {len(nodes)} nodes")

    # Determine generator type
    generator = "llm" if use_llm else "rule-based"

    # Convert to YAML
    yaml_data = nodes_to_yaml(root, nodes, generator)

    if dry_run:
        print("\n--- DRY RUN OUTPUT ---")
        print(yaml.dump(yaml_data, sort_keys=False, default_flow_style=False))
        return yaml_data

    # Write file
    output_path = OUTPUT_DIR / f"{category_code}.yaml"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w") as f:
        yaml.dump(yaml_data, f, sort_keys=False, default_flow_style=False, allow_unicode=True)

    print(f"  Wrote {output_path}")
    return yaml_data


async def main():
    parser = argparse.ArgumentParser(description="Generate coding decision trees")
    parser.add_argument("--category", help="Generate for a single category (e.g., I21)")
    parser.add_argument("--categories", help="Comma-separated list of categories")
    parser.add_argument("--all", action="store_true", help="Generate for all categories")
    parser.add_argument("--use-llm", action="store_true", help="Use LLM for clinical questions")
    parser.add_argument("--dry-run", action="store_true", help="Print output without writing files")
    parser.add_argument("--limit", type=int, default=10, help="Limit categories when using --all")
    args = parser.parse_args()

    if args.use_llm and not HAS_ANTHROPIC:
        print("Warning: anthropic package not installed. Install with: pip install anthropic")
        print("Falling back to rule-based generation.")
        args.use_llm = False

    if args.category:
        await generate_for_category(args.category, args.use_llm, args.dry_run)

    elif args.categories:
        for cat in args.categories.split(","):
            await generate_for_category(cat.strip(), args.use_llm, args.dry_run)

    elif args.all:
        async with async_session_factory() as session:
            stmt = select(CodeHierarchy).where(
                CodeHierarchy.level == "category"
            ).order_by(CodeHierarchy.code).limit(args.limit)
            categories = (await session.execute(stmt)).scalars().all()

        print(f"Generating trees for {len(categories)} categories...")
        for cat in categories:
            await generate_for_category(cat.code, args.use_llm, args.dry_run)

    else:
        parser.print_help()


if __name__ == "__main__":
    asyncio.run(main())

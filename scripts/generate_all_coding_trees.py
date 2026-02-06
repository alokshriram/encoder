#!/usr/bin/env python3
"""
Generate YAML coding decision trees for ALL ICD-10-CM categories.

Standalone script - reads directly from icd10cm-order-2026.txt, no database needed.
Produces one YAML file per 3-character category in data/coding-trees/ICD10CM/.

Usage:
    python scripts/generate_all_coding_trees.py
    python scripts/generate_all_coding_trees.py --category E11
    python scripts/generate_all_coding_trees.py --dry-run
"""

import argparse
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml


# ============================================================================
# Configuration
# ============================================================================

ORDER_FILE = Path("data/icd10cm-order-2026.txt")
OUTPUT_DIR = Path("data/coding-trees/ICD10CM")

# Patterns for generating contextual question text
PATTERNS = {
    "laterality": {
        "regex": re.compile(
            r"\b(right|left|bilateral|unspecified (side|laterality))\b", re.I
        ),
        "question": "Which side is affected?",
    },
    "episode": {
        "regex": re.compile(
            r"(initial encounter|subsequent encounter|sequela)$", re.I
        ),
        "question": "What is the episode of care?",
    },
    "severity": {
        "regex": re.compile(r"\b(mild|moderate|severe|profound)\b", re.I),
        "question": "What is the severity?",
    },
    "with_without": {
        "regex": re.compile(
            r"\b(with|without)\s+(complications?|infection|hemorrhage|"
            r"obstruction|perforation|abscess|gangrene|necrosis|ulcer|"
            r"coma|macular edema|retinal detachment|loss of consciousness)\b",
            re.I,
        ),
        "question": "Are complications present?",
    },
    "acute_chronic": {
        "regex": re.compile(r"\b(acute|chronic|subacute|recurrent)\b", re.I),
        "question": "Is this acute or chronic?",
    },
    "type_num": {
        "regex": re.compile(r"\btype\s*([1-9]|[IVX]+|[A-Z])\b", re.I),
        "question": "What type?",
    },
    "location": {
        "regex": re.compile(
            r"\b(anterior|posterior|inferior|lateral|medial|proximal|distal)\b",
            re.I,
        ),
        "question": "What is the anatomical location?",
    },
    "specified_unspecified": {
        "regex": re.compile(r"\b(unspecified|other specified|other)\b", re.I),
        "question": "Is the specific type documented?",
    },
    "organism": {
        "regex": re.compile(
            r"\b(bacterial|viral|fungal|parasitic|streptococ|staphylococ|"
            r"pneumococ)\b",
            re.I,
        ),
        "question": "What is the causative organism?",
    },
}


# ============================================================================
# Data Structures
# ============================================================================


@dataclass
class OrderEntry:
    """A single row from icd10cm-order-2026.txt."""

    seq: int
    code: str  # No dot, e.g. "E1100"
    is_billable: bool
    short_desc: str
    long_desc: str


@dataclass
class HierarchyNode:
    """A node in the in-memory code hierarchy tree."""

    code: str
    description: str
    is_billable: bool
    children: list["HierarchyNode"] = field(default_factory=list)


# ============================================================================
# Phase 1: Parse Order File
# ============================================================================


def parse_order_file(path: Path) -> list[OrderEntry]:
    """Parse the CMS fixed-width order file.

    Format: seq(5) + ' ' + code(7) + ' ' + billable(1) + ' ' + short_desc(60) + long_desc(rest)
    """
    entries: list[OrderEntry] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if len(line) < 16:
                continue
            seq = int(line[0:5].strip())
            code = line[6:13].strip()
            is_billable = line[14] == "1"
            short_desc = line[16:76].strip()
            long_desc = line[77:].strip() if len(line) > 77 else short_desc
            entries.append(
                OrderEntry(
                    seq=seq,
                    code=code,
                    is_billable=is_billable,
                    short_desc=short_desc,
                    long_desc=long_desc or short_desc,
                )
            )
    return entries


# ============================================================================
# Phase 2: Build Hierarchy
# ============================================================================


def build_hierarchy(
    entries: list[OrderEntry],
) -> dict[str, HierarchyNode]:
    """Build a tree of HierarchyNodes grouped by 3-char category.

    Returns a dict mapping category code -> root HierarchyNode.
    """
    # Index all entries by code
    by_code: dict[str, OrderEntry] = {e.code: e for e in entries}

    # Build nodes for every entry
    nodes: dict[str, HierarchyNode] = {}
    for e in entries:
        nodes[e.code] = HierarchyNode(
            code=e.code,
            description=e.long_desc,
            is_billable=e.is_billable,
        )

    # Link children to parents by trimming last char until a parent is found
    for code in sorted(nodes.keys()):
        if len(code) <= 3:
            continue
        parent_code = code[:-1]
        while parent_code and parent_code not in nodes:
            parent_code = parent_code[:-1]
        if parent_code and parent_code in nodes:
            nodes[parent_code].children.append(nodes[code])

    # Collect 3-char category roots
    categories: dict[str, HierarchyNode] = {}
    for code, node in nodes.items():
        if len(code) == 3:
            categories[code] = node

    return categories


# ============================================================================
# Phase 3: Generate Tree Nodes
# ============================================================================


def _make_node_id(prefix: str, code: str) -> str:
    """Convention-driven node ID: {prefix}_{code[:3]}_{code[3:]}."""
    cat = code[:3]
    suffix = code[3:]
    if suffix:
        return f"{prefix}_{cat}_{suffix}"
    return f"{prefix}_{cat}"


def _to_slug(text: str) -> str:
    """Convert text to a slug suitable for answer codes."""
    slug = text.lower()
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    slug = re.sub(r"_+", "_", slug)
    slug = slug.strip("_")
    return slug[:30]


def get_distinguishing_text(parent_desc: str, child_desc: str) -> str:
    """Extract what makes a child different from its parent."""
    parent_lower = parent_desc.lower()
    child_lower = child_desc.lower()

    # Only strip prefix if child starts with parent text
    if child_lower.startswith(parent_lower):
        result = child_desc[len(parent_desc) :].strip()
        result = re.sub(r"^[,\-\s]+|[,\-\s]+$", "", result)
        if result:
            return result

    # Find divergence point word-by-word
    words_p = parent_desc.split()
    words_c = child_desc.split()
    i = 0
    while (
        i < len(words_p)
        and i < len(words_c)
        and words_p[i].lower() == words_c[i].lower()
    ):
        i += 1
    return " ".join(words_c[i:]) if i < len(words_c) else child_desc


def _detect_question_text(
    parent: HierarchyNode, children: list[HierarchyNode]
) -> str:
    """Try to detect a pattern-based question, or fall back to generic."""
    # Collect distinguishing texts
    dists = [
        get_distinguishing_text(parent.description, c.description)
        for c in children
    ]

    # Count pattern matches across children
    pattern_counts: dict[str, int] = {}
    for dist in dists:
        for pname, pdef in PATTERNS.items():
            if pdef["regex"].search(dist):
                pattern_counts[pname] = pattern_counts.get(pname, 0) + 1

    # Use the pattern that covers the most children
    if pattern_counts:
        best = max(pattern_counts, key=lambda k: pattern_counts[k])
        # Only use if it covers a majority
        if pattern_counts[best] >= len(children) // 2:
            return PATTERNS[best]["question"]

    return f"Select the specific type of {parent.description.lower()}:"


def generate_tree_nodes(node: HierarchyNode) -> list[dict]:
    """Recursively generate YAML node dicts for a hierarchy node.

    Returns list of node dicts (questions + terminals).
    """
    all_nodes: list[dict] = []
    _generate_recursive(node, all_nodes)
    return all_nodes


def _generate_recursive(node: HierarchyNode, all_nodes: list[dict]) -> str:
    """Recursively build nodes. Returns the node ID of the generated node."""

    # Leaf: billable with no children -> terminal
    if not node.children:
        node_id = _make_node_id("t", node.code)
        all_nodes.append(
            {
                "id": node_id,
                "type": "terminal",
                "code": _format_code(node.code),
                "description": node.description,
            }
        )
        return node_id

    # Collect meaningful children (skip pass-throughs)
    effective_children = _resolve_children(node)

    # Single effective child: pass through to it
    if len(effective_children) == 1:
        return _generate_recursive(effective_children[0], all_nodes)

    # Multiple children: create a question node
    node_id = _make_node_id("q", node.code)
    question_text = _detect_question_text(node, effective_children)

    answers: list[dict] = []
    used_codes: set[str] = set()

    for child in effective_children:
        # Generate child subtree first to get its ID
        child_id = _generate_recursive(child, all_nodes)

        # Build answer
        dist_text = get_distinguishing_text(node.description, child.description)
        answer_text = dist_text if dist_text else child.description
        answer_code = _to_slug(dist_text if dist_text else child.description)

        # Deduplicate answer codes
        if not answer_code:
            answer_code = f"code_{child.code.lower()}"
        base_code = answer_code
        counter = 2
        while answer_code in used_codes:
            answer_code = f"{base_code}_{counter}"
            counter += 1
        used_codes.add(answer_code)

        answers.append(
            {
                "text": answer_text,
                "code": answer_code,
                "next": child_id,
            }
        )

    question_node: dict = {
        "id": node_id,
        "type": "question",
        "question": question_text,
        "answers": answers,
    }
    all_nodes.append(question_node)
    return node_id


def _resolve_children(node: HierarchyNode) -> list[HierarchyNode]:
    """Resolve pass-through nodes (single non-billable child) to their
    effective children, so we don't create useless 1-option questions."""
    result: list[HierarchyNode] = []
    for child in node.children:
        resolved = child
        while (
            len(resolved.children) == 1
            and not resolved.is_billable
        ):
            resolved = resolved.children[0]
        result.append(resolved)
    return result


def _format_code(code: str) -> str:
    """Format raw code to dotted notation: E1100 -> E11.00."""
    if len(code) > 3:
        return f"{code[:3]}.{code[3:]}"
    return code


# ============================================================================
# Phase 4: Write YAML
# ============================================================================


def build_yaml_doc(
    category: HierarchyNode, nodes: list[dict], root_id: str
) -> dict:
    """Build the complete YAML document for a category."""
    return {
        "tree": {
            "code_system": "ICD10CM",
            "entry_code": category.code,
            "title": category.description,
            "description": f"Guided coding for {category.description.lower()}",
            "version": "1.0",
            "generated": str(date.today()),
            "reviewed": False,
            "generator": "rules",
        },
        "root": root_id,
        "nodes": nodes,
    }


def write_yaml(path: Path, doc: dict) -> None:
    """Write a YAML document to a file."""
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(
            doc,
            f,
            sort_keys=False,
            default_flow_style=False,
            allow_unicode=True,
            width=120,
        )


# ============================================================================
# Self-Validation
# ============================================================================


def validate_tree(doc: dict, category_code: str) -> list[str]:
    """Validate a generated tree document. Returns list of errors."""
    errors: list[str] = []
    nodes = doc.get("nodes", [])
    root = doc.get("root")

    node_ids = {n["id"] for n in nodes}

    # Root must exist
    if root not in node_ids:
        errors.append(f"Root '{root}' not found in nodes")

    # Check for duplicate IDs
    seen_ids: set[str] = set()
    for n in nodes:
        if n["id"] in seen_ids:
            errors.append(f"Duplicate node ID: {n['id']}")
        seen_ids.add(n["id"])

    # All 'next' references must resolve
    for n in nodes:
        if n["type"] == "question":
            for ans in n.get("answers", []):
                if ans["next"] not in node_ids:
                    errors.append(
                        f"Node {n['id']}: 'next' reference "
                        f"'{ans['next']}' not found"
                    )

    # Check ID convention
    for n in nodes:
        nid = n["id"]
        if n["type"] == "terminal" and not nid.startswith("t_"):
            errors.append(f"Terminal node ID '{nid}' doesn't start with 't_'")
        if n["type"] == "question" and not nid.startswith("q_"):
            errors.append(f"Question node ID '{nid}' doesn't start with 'q_'")

    # No orphan nodes (every non-root node must be referenced by some 'next')
    referenced: set[str] = {root}
    for n in nodes:
        if n["type"] == "question":
            for ans in n.get("answers", []):
                referenced.add(ans["next"])
    for n in nodes:
        if n["id"] not in referenced:
            errors.append(f"Orphan node: {n['id']}")

    return errors


# ============================================================================
# Main
# ============================================================================


def count_billable_descendants(node: HierarchyNode) -> int:
    """Count total billable leaf codes under a node."""
    if not node.children:
        return 1 if node.is_billable else 0
    return sum(count_billable_descendants(c) for c in node.children)


def process_category(
    category: HierarchyNode,
    output_dir: Path,
    dry_run: bool = False,
) -> dict | None:
    """Generate a YAML tree for a single category. Returns the YAML doc or None."""

    # Skip categories that are themselves billable with no children
    if category.is_billable and not category.children:
        return None

    # Skip categories with only 1 billable descendant
    billable_count = count_billable_descendants(category)
    if billable_count <= 1:
        return None

    # Generate nodes
    all_nodes: list[dict] = []
    root_id = _generate_recursive(category, all_nodes)

    # If generation collapsed to a single terminal, skip
    if len(all_nodes) <= 1:
        return None

    # Reorder: questions first (root at top), then terminals
    questions = [n for n in all_nodes if n["type"] == "question"]
    terminals = [n for n in all_nodes if n["type"] == "terminal"]

    # Put root question first
    root_node = next((n for n in questions if n["id"] == root_id), None)
    if root_node:
        questions.remove(root_node)
        ordered = [root_node] + questions + terminals
    else:
        ordered = questions + terminals

    doc = build_yaml_doc(category, ordered, root_id)

    # Validate
    errors = validate_tree(doc, category.code)
    if errors:
        print(f"  WARNING: {category.code} has {len(errors)} validation errors:")
        for e in errors[:5]:
            print(f"    - {e}")
        if len(errors) > 5:
            print(f"    ... and {len(errors) - 5} more")

    if not dry_run:
        output_path = output_dir / f"{category.code}.yaml"
        write_yaml(output_path, doc)

    return doc


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate YAML coding trees for all ICD-10-CM categories"
    )
    parser.add_argument(
        "--category",
        help="Generate for a single category (e.g., E11)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate without writing files",
    )
    parser.add_argument(
        "--order-file",
        default=str(ORDER_FILE),
        help=f"Path to order file (default: {ORDER_FILE})",
    )
    parser.add_argument(
        "--output-dir",
        default=str(OUTPUT_DIR),
        help=f"Output directory (default: {OUTPUT_DIR})",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    order_path = Path(args.order_file)
    if not order_path.exists():
        print(f"Error: Order file not found: {order_path}")
        sys.exit(1)

    # Phase 1: Parse
    print(f"Parsing {order_path}...")
    t0 = time.time()
    entries = parse_order_file(order_path)
    print(f"  Parsed {len(entries)} entries in {time.time() - t0:.2f}s")

    # Phase 2: Build hierarchy
    print("Building hierarchy...")
    t0 = time.time()
    categories = build_hierarchy(entries)
    print(
        f"  Built {len(categories)} categories in {time.time() - t0:.2f}s"
    )

    # Phase 3 & 4: Generate and write
    if not args.dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)

    if args.category:
        cat_codes = [args.category.upper()]
    else:
        cat_codes = sorted(categories.keys())

    generated = 0
    skipped = 0
    total_nodes = 0
    total_terminals = 0

    print(f"Generating trees for {len(cat_codes)} categories...")
    t0 = time.time()

    for code in cat_codes:
        if code not in categories:
            print(f"  {code}: not found, skipping")
            skipped += 1
            continue

        cat = categories[code]
        doc = process_category(cat, output_dir, dry_run=args.dry_run)

        if doc is None:
            skipped += 1
            continue

        nodes = doc["nodes"]
        n_terminals = sum(1 for n in nodes if n["type"] == "terminal")
        total_nodes += len(nodes)
        total_terminals += n_terminals
        generated += 1

    elapsed = time.time() - t0

    # Summary
    print(f"\n{'=' * 60}")
    print(f"Summary:")
    print(f"  Generated: {generated} trees")
    print(f"  Skipped:   {skipped} categories (trivial or single-code)")
    print(f"  Total nodes: {total_nodes}")
    print(f"  Total terminals: {total_terminals}")
    print(f"  Time: {elapsed:.2f}s")
    if not args.dry_run:
        print(f"  Output: {output_dir}/")
    else:
        print("  (dry run - no files written)")


if __name__ == "__main__":
    main()

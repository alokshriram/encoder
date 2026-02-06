"""
Ingest YAML coding decision trees into the database.

Reads YAML files from data/coding-trees/{code_system}/ and populates:
- coding_trees
- coding_tree_nodes
- coding_tree_edges

Usage:
    # Ingest all trees for ICD10CM
    python -m app.scripts.ingest_coding_trees --code-system ICD10CM

    # Ingest a specific tree
    python -m app.scripts.ingest_coding_trees --file data/coding-trees/ICD10CM/I21.yaml

    # Dry run - validate without inserting
    python -m app.scripts.ingest_coding_trees --code-system ICD10CM --dry-run

    # Force re-ingest (delete existing)
    python -m app.scripts.ingest_coding_trees --file data/coding-trees/ICD10CM/I21.yaml --force
"""

import argparse
import asyncio
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from sqlalchemy import delete, select

from app.core.database import async_session_factory
from app.domains.guided_coding.models import CodingSession, CodingTree, CodingTreeNode, CodingTreeEdge


DATA_DIR = Path("data/coding-trees")


@dataclass
class ValidationError:
    file: str
    error: str


@dataclass
class IngestResult:
    file: str
    success: bool
    tree_id: uuid.UUID | None = None
    nodes_created: int = 0
    edges_created: int = 0
    errors: list[str] = field(default_factory=list)


def validate_yaml(file_path: Path) -> list[ValidationError]:
    """Validate a YAML tree file."""
    errors = []

    try:
        with open(file_path) as f:
            data = yaml.safe_load(f)
    except yaml.YAMLError as e:
        return [ValidationError(str(file_path), f"YAML parse error: {e}")]

    # Required top-level keys
    if "tree" not in data:
        errors.append(ValidationError(str(file_path), "Missing 'tree' section"))
    else:
        tree = data["tree"]
        for field in ["code_system", "entry_code", "title"]:
            if field not in tree:
                errors.append(ValidationError(str(file_path), f"Missing tree.{field}"))

    if "root" not in data:
        errors.append(ValidationError(str(file_path), "Missing 'root' field"))

    if "nodes" not in data:
        errors.append(ValidationError(str(file_path), "Missing 'nodes' section"))
        return errors

    # Validate nodes
    node_ids = set()
    terminal_ids = set()
    question_ids = set()

    for i, node in enumerate(data.get("nodes", [])):
        if "id" not in node:
            errors.append(ValidationError(str(file_path), f"Node {i}: missing 'id'"))
            continue

        node_id = node["id"]
        if node_id in node_ids:
            errors.append(ValidationError(str(file_path), f"Duplicate node id: {node_id}"))
        node_ids.add(node_id)

        if "type" not in node:
            errors.append(ValidationError(str(file_path), f"Node {node_id}: missing 'type'"))
            continue

        if node["type"] == "question":
            question_ids.add(node_id)
            if "question" not in node:
                errors.append(ValidationError(str(file_path), f"Node {node_id}: missing 'question'"))
            if "answers" not in node or not node["answers"]:
                errors.append(ValidationError(str(file_path), f"Node {node_id}: missing or empty 'answers'"))
            else:
                for j, ans in enumerate(node["answers"]):
                    for field in ["text", "code", "next"]:
                        if field not in ans:
                            errors.append(ValidationError(str(file_path), f"Node {node_id} answer {j}: missing '{field}'"))

        elif node["type"] == "terminal":
            terminal_ids.add(node_id)
            if "code" not in node:
                errors.append(ValidationError(str(file_path), f"Node {node_id}: missing 'code'"))
            if "description" not in node:
                errors.append(ValidationError(str(file_path), f"Node {node_id}: missing 'description'"))
        else:
            errors.append(ValidationError(str(file_path), f"Node {node_id}: invalid type '{node['type']}'"))

    # Validate root exists
    root = data.get("root")
    if root and root not in node_ids:
        errors.append(ValidationError(str(file_path), f"Root '{root}' not found in nodes"))

    # Validate all 'next' references exist
    for node in data.get("nodes", []):
        if node.get("type") == "question":
            for ans in node.get("answers", []):
                next_id = ans.get("next")
                if next_id and next_id not in node_ids:
                    errors.append(ValidationError(str(file_path), f"Node {node['id']}: 'next' reference '{next_id}' not found"))

    return errors


async def ingest_yaml(
    file_path: Path,
    dry_run: bool = False,
    force: bool = False
) -> IngestResult:
    """Ingest a single YAML file into the database."""
    result = IngestResult(file=str(file_path), success=False)

    # Validate first
    errors = validate_yaml(file_path)
    if errors:
        result.errors = [e.error for e in errors]
        return result

    # Load data
    with open(file_path) as f:
        data = yaml.safe_load(f)

    tree_meta = data["tree"]
    root_id = data["root"]
    nodes_data = data["nodes"]

    async with async_session_factory() as session:
        # Check if tree already exists
        stmt = select(CodingTree).where(
            CodingTree.code_system == tree_meta["code_system"],
            CodingTree.entry_code == tree_meta["entry_code"],
        )
        existing = (await session.execute(stmt)).scalar_one_or_none()

        if existing:
            if not force:
                result.errors.append(f"Tree {tree_meta['entry_code']} already exists. Use --force to replace.")
                return result

            if not dry_run:
                # Delete existing tree and related nodes/edges/sessions
                print(f"  Deleting existing tree {existing.id}...")
                # First delete sessions that reference this tree
                await session.execute(
                    delete(CodingSession).where(CodingSession.tree_id == existing.id)
                )
                await session.execute(
                    delete(CodingTreeEdge).where(CodingTreeEdge.tree_id == existing.id)
                )
                await session.execute(
                    delete(CodingTreeNode).where(CodingTreeNode.tree_id == existing.id)
                )
                await session.execute(
                    delete(CodingTree).where(CodingTree.id == existing.id)
                )
                await session.flush()

        if dry_run:
            print(f"  [DRY RUN] Would create tree: {tree_meta['entry_code']}")
            result.success = True
            result.nodes_created = len(nodes_data)
            return result

        # Create tree
        tree_id = uuid.uuid4()

        # Create node ID mapping (yaml id -> uuid)
        id_map: dict[str, uuid.UUID] = {}
        for node in nodes_data:
            id_map[node["id"]] = uuid.uuid4()

        root_uuid = id_map[root_id]

        tree = CodingTree(
            id=tree_id,
            code_system=tree_meta["code_system"],
            entry_code=tree_meta["entry_code"],
            title=tree_meta["title"],
            description=tree_meta.get("description"),
            root_node_id=root_uuid,
        )
        session.add(tree)
        await session.flush()

        # Create nodes
        for i, node_data in enumerate(nodes_data):
            node_uuid = id_map[node_data["id"]]

            if node_data["type"] == "question":
                node = CodingTreeNode(
                    id=node_uuid,
                    tree_id=tree_id,
                    node_type="question",
                    question_text=node_data["question"],
                    help_text=node_data.get("help"),
                    order_index=i,
                )
            else:  # terminal
                node = CodingTreeNode(
                    id=node_uuid,
                    tree_id=tree_id,
                    node_type="terminal",
                    terminal_code=node_data["code"],
                    terminal_description=node_data["description"],
                    order_index=i,
                )

            session.add(node)
            result.nodes_created += 1

        await session.flush()

        # Create edges
        for node_data in nodes_data:
            if node_data["type"] != "question":
                continue

            from_uuid = id_map[node_data["id"]]

            for j, ans in enumerate(node_data.get("answers", [])):
                to_uuid = id_map.get(ans["next"])
                if not to_uuid:
                    result.errors.append(f"Edge target '{ans['next']}' not found")
                    continue

                edge = CodingTreeEdge(
                    tree_id=tree_id,
                    from_node_id=from_uuid,
                    to_node_id=to_uuid,
                    answer_text=ans["text"],
                    answer_code=ans["code"],
                    order_index=j,
                    conditions=ans.get("conditions"),
                )
                session.add(edge)
                result.edges_created += 1

        await session.commit()

        result.success = True
        result.tree_id = tree_id

    return result


async def ingest_all(
    code_system: str,
    dry_run: bool = False,
    force: bool = False
) -> list[IngestResult]:
    """Ingest all YAML files for a code system."""
    dir_path = DATA_DIR / code_system
    if not dir_path.exists():
        print(f"Directory not found: {dir_path}")
        return []

    results = []
    yaml_files = sorted(dir_path.glob("*.yaml"))

    print(f"Found {len(yaml_files)} YAML files in {dir_path}")

    for file_path in yaml_files:
        print(f"\nProcessing {file_path.name}...")
        result = await ingest_yaml(file_path, dry_run, force)
        results.append(result)

        if result.success:
            print(f"  Success: {result.nodes_created} nodes, {result.edges_created} edges")
        else:
            print(f"  Failed: {result.errors}")

    return results


async def main():
    parser = argparse.ArgumentParser(description="Ingest coding trees from YAML")
    parser.add_argument("--code-system", help="Code system to ingest (e.g., ICD10CM)")
    parser.add_argument("--file", help="Single YAML file to ingest")
    parser.add_argument("--dry-run", action="store_true", help="Validate without inserting")
    parser.add_argument("--force", action="store_true", help="Replace existing trees")
    parser.add_argument("--validate-only", action="store_true", help="Only validate, don't ingest")
    args = parser.parse_args()

    if args.validate_only:
        if args.file:
            errors = validate_yaml(Path(args.file))
        elif args.code_system:
            dir_path = DATA_DIR / args.code_system
            errors = []
            for f in dir_path.glob("*.yaml"):
                errors.extend(validate_yaml(f))
        else:
            parser.print_help()
            return

        if errors:
            print(f"Found {len(errors)} validation errors:")
            for e in errors:
                print(f"  {e.file}: {e.error}")
        else:
            print("All files valid!")
        return

    if args.file:
        result = await ingest_yaml(Path(args.file), args.dry_run, args.force)
        if result.success:
            print(f"\nSuccess! Tree ID: {result.tree_id}")
            print(f"  Nodes: {result.nodes_created}")
            print(f"  Edges: {result.edges_created}")
        else:
            print(f"\nFailed: {result.errors}")

    elif args.code_system:
        results = await ingest_all(args.code_system, args.dry_run, args.force)

        # Summary
        success = sum(1 for r in results if r.success)
        failed = sum(1 for r in results if not r.success)
        total_nodes = sum(r.nodes_created for r in results)
        total_edges = sum(r.edges_created for r in results)

        print(f"\n{'='*50}")
        print(f"Summary: {success} succeeded, {failed} failed")
        print(f"Total: {total_nodes} nodes, {total_edges} edges")

    else:
        parser.print_help()


if __name__ == "__main__":
    asyncio.run(main())

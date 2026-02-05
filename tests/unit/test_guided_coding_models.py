import pytest
from sqlalchemy import select

from app.domains.guided_coding.models import (
    CodingTree,
    CodingTreeEdge,
    CodingTreeNode,
    CodingSession,
)
from app.scripts.build_coding_trees import (
    build_mi_tree,
    build_pneumonia_tree,
    build_femur_tree,
)


@pytest.mark.asyncio
async def test_mi_tree_structure(session):
    tree, nodes, edges = build_mi_tree()
    session.add(tree)
    for n in nodes:
        session.add(n)
    await session.flush()
    for e in edges:
        session.add(e)
    await session.commit()

    # Verify tree
    result = await session.execute(
        select(CodingTree).where(CodingTree.entry_code == "I21")
    )
    saved_tree = result.scalar_one()
    assert saved_tree.title == "Acute Myocardial Infarction"
    assert saved_tree.root_node_id is not None

    # Verify nodes
    result = await session.execute(
        select(CodingTreeNode).where(CodingTreeNode.tree_id == tree.id)
    )
    saved_nodes = result.scalars().all()
    question_nodes = [n for n in saved_nodes if n.node_type == "question"]
    terminal_nodes = [n for n in saved_nodes if n.node_type == "terminal"]
    assert len(question_nodes) >= 2
    assert len(terminal_nodes) >= 3

    # Verify edges
    result = await session.execute(
        select(CodingTreeEdge).where(CodingTreeEdge.tree_id == tree.id)
    )
    saved_edges = result.scalars().all()
    assert len(saved_edges) >= 5


@pytest.mark.asyncio
async def test_pneumonia_tree_structure(session):
    tree, nodes, edges = build_pneumonia_tree()
    session.add(tree)
    for n in nodes:
        session.add(n)
    await session.flush()
    for e in edges:
        session.add(e)
    await session.commit()

    result = await session.execute(
        select(CodingTree).where(CodingTree.entry_code == "J18")
    )
    saved_tree = result.scalar_one()
    assert saved_tree.title == "Pneumonia"


@pytest.mark.asyncio
async def test_femur_tree_structure(session):
    tree, nodes, edges = build_femur_tree()
    session.add(tree)
    for n in nodes:
        session.add(n)
    await session.flush()
    for e in edges:
        session.add(e)
    await session.commit()

    result = await session.execute(
        select(CodingTree).where(CodingTree.entry_code == "S72")
    )
    saved_tree = result.scalar_one()
    assert saved_tree.title == "Femur Fracture"

    # Should have conditional edges for episode of care
    result = await session.execute(
        select(CodingTreeEdge).where(
            CodingTreeEdge.tree_id == tree.id,
            CodingTreeEdge.conditions.isnot(None),
        )
    )
    conditional_edges = result.scalars().all()
    assert len(conditional_edges) >= 2


@pytest.mark.asyncio
async def test_coding_session_creation(session):
    tree, nodes, edges = build_mi_tree()
    session.add(tree)
    for n in nodes:
        session.add(n)
    await session.flush()
    for e in edges:
        session.add(e)
    await session.flush()

    coding_session = CodingSession(
        tree_id=tree.id,
        current_node_id=tree.root_node_id,
        status="active",
        answers=[],
        step_count=0,
    )
    session.add(coding_session)
    await session.commit()

    result = await session.execute(
        select(CodingSession).where(CodingSession.id == coding_session.id)
    )
    saved = result.scalar_one()
    assert saved.status == "active"
    assert saved.step_count == 0

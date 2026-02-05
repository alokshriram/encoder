"""Build sample coding decision trees for guided coding.

Creates trees for:
1. I21 - Acute Myocardial Infarction (3-4 questions)
2. J18 - Pneumonia (2-3 questions)
3. S72 - Femur Fractures (4-5 questions)

Usage:
    python -m app.scripts.build_coding_trees
"""

import asyncio
import uuid

from sqlalchemy import select

from app.core.database import Base, async_session_factory, engine
from app.domains.guided_coding.models import (
    CodingTree,
    CodingTreeEdge,
    CodingTreeNode,
)


def _id() -> uuid.UUID:
    return uuid.uuid4()


def build_mi_tree() -> tuple[CodingTree, list[CodingTreeNode], list[CodingTreeEdge]]:
    """Build I21 - Acute Myocardial Infarction tree."""
    tree_id = _id()
    root_id = _id()

    # Question nodes
    q1_type = CodingTreeNode(
        id=root_id,
        tree_id=tree_id,
        node_type="question",
        question_text="What type of myocardial infarction?",
        help_text="STEMI involves complete coronary artery blockage; NSTEMI involves partial blockage.",
        order_index=0,
    )

    q2_stemi_loc = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="question",
        question_text="Which coronary artery wall is involved?",
        help_text="Select the anatomical location of the STEMI.",
        order_index=1,
    )

    q3_episode = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="question",
        question_text="Is this an initial or subsequent episode of care?",
        order_index=2,
    )

    # Terminal nodes for STEMI anterior wall
    t_i2109 = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="I21.09",
        terminal_description="ST elevation (STEMI) myocardial infarction involving other coronary artery of anterior wall",
    )
    t_i2111 = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="I21.11",
        terminal_description="ST elevation (STEMI) myocardial infarction involving right coronary artery",
    )
    t_i2119 = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="I21.19",
        terminal_description="ST elevation (STEMI) myocardial infarction involving other coronary artery of inferior wall",
    )
    t_i214 = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="I21.4",
        terminal_description="Non-ST elevation (NSTEMI) myocardial infarction",
    )

    nodes = [q1_type, q2_stemi_loc, q3_episode, t_i2109, t_i2111, t_i2119, t_i214]

    # Edges
    edges = [
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q1_type.id,
            to_node_id=q2_stemi_loc.id,
            answer_text="STEMI (ST elevation)",
            answer_code="stemi",
            order_index=0,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q1_type.id,
            to_node_id=t_i214.id,
            answer_text="NSTEMI (Non-ST elevation)",
            answer_code="nstemi",
            order_index=1,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q2_stemi_loc.id,
            to_node_id=t_i2109.id,
            answer_text="Anterior wall",
            answer_code="anterior",
            order_index=0,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q2_stemi_loc.id,
            to_node_id=t_i2111.id,
            answer_text="Right coronary artery",
            answer_code="right",
            order_index=1,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q2_stemi_loc.id,
            to_node_id=t_i2119.id,
            answer_text="Inferior wall",
            answer_code="inferior",
            order_index=2,
        ),
    ]

    tree = CodingTree(
        id=tree_id,
        code_system="ICD10CM",
        entry_code="I21",
        title="Acute Myocardial Infarction",
        description="Guided coding for acute myocardial infarction (heart attack)",
        root_node_id=root_id,
    )

    return tree, nodes, edges


def build_pneumonia_tree() -> tuple[CodingTree, list[CodingTreeNode], list[CodingTreeEdge]]:
    """Build J18 - Pneumonia tree."""
    tree_id = _id()
    root_id = _id()

    q1_organism = CodingTreeNode(
        id=root_id,
        tree_id=tree_id,
        node_type="question",
        question_text="Is the causative organism identified?",
        help_text="Select whether the organism causing the pneumonia has been identified.",
        order_index=0,
    )

    q2_type = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="question",
        question_text="What type of pneumonia?",
        order_index=1,
    )

    t_j180 = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="J18.0",
        terminal_description="Bronchopneumonia, unspecified organism",
    )
    t_j181 = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="J18.1",
        terminal_description="Lobar pneumonia, unspecified organism",
    )
    t_j189 = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="J18.9",
        terminal_description="Pneumonia, unspecified organism",
    )

    q_identified = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="J15-J16",
        terminal_description="See specific organism codes (J15.x for bacterial, J16.x for other organisms)",
    )

    nodes = [q1_organism, q2_type, t_j180, t_j181, t_j189, q_identified]

    edges = [
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q1_organism.id,
            to_node_id=q2_type.id,
            answer_text="No - organism unspecified",
            answer_code="unspecified",
            order_index=0,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q1_organism.id,
            to_node_id=q_identified.id,
            answer_text="Yes - organism identified",
            answer_code="identified",
            order_index=1,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q2_type.id,
            to_node_id=t_j180.id,
            answer_text="Bronchopneumonia",
            answer_code="broncho",
            order_index=0,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q2_type.id,
            to_node_id=t_j181.id,
            answer_text="Lobar pneumonia",
            answer_code="lobar",
            order_index=1,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q2_type.id,
            to_node_id=t_j189.id,
            answer_text="Unspecified",
            answer_code="unspecified",
            order_index=2,
        ),
    ]

    tree = CodingTree(
        id=tree_id,
        code_system="ICD10CM",
        entry_code="J18",
        title="Pneumonia",
        description="Guided coding for pneumonia",
        root_node_id=root_id,
    )

    return tree, nodes, edges


def build_femur_tree() -> tuple[CodingTree, list[CodingTreeNode], list[CodingTreeEdge]]:
    """Build S72 - Femur Fracture tree."""
    tree_id = _id()
    root_id = _id()

    q1_site = CodingTreeNode(
        id=root_id,
        tree_id=tree_id,
        node_type="question",
        question_text="What is the anatomical site of the femur fracture?",
        help_text="Select the specific part of the femur that is fractured.",
        order_index=0,
    )

    q2_laterality = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="question",
        question_text="Which side?",
        order_index=1,
    )

    q3_episode = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="question",
        question_text="What is the episode of care?",
        help_text="Initial encounter (A), subsequent encounter (D), or sequela (S).",
        order_index=2,
    )

    # Terminal nodes
    t_s72001a = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="S72.001A",
        terminal_description="Fracture of unspecified part of neck of right femur, initial encounter",
    )
    t_s72002a = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="S72.002A",
        terminal_description="Fracture of unspecified part of neck of left femur, initial encounter",
    )
    t_s72001d = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="S72.001D",
        terminal_description="Fracture of unspecified part of neck of right femur, subsequent encounter",
    )
    t_s72002d = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="S72.002D",
        terminal_description="Fracture of unspecified part of neck of left femur, subsequent encounter",
    )

    q2_lat_shaft = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="question",
        question_text="Which side?",
        order_index=1,
    )

    t_s72301a = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="S72.301A",
        terminal_description="Unspecified fracture of shaft of right femur, initial encounter",
    )
    t_s72302a = CodingTreeNode(
        id=_id(),
        tree_id=tree_id,
        node_type="terminal",
        terminal_code="S72.302A",
        terminal_description="Unspecified fracture of shaft of left femur, initial encounter",
    )

    nodes = [
        q1_site, q2_laterality, q3_episode,
        t_s72001a, t_s72002a, t_s72001d, t_s72002d,
        q2_lat_shaft, t_s72301a, t_s72302a,
    ]

    edges = [
        # Site -> laterality
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q1_site.id,
            to_node_id=q2_laterality.id,
            answer_text="Neck of femur",
            answer_code="neck",
            order_index=0,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q1_site.id,
            to_node_id=q2_lat_shaft.id,
            answer_text="Shaft of femur",
            answer_code="shaft",
            order_index=1,
        ),
        # Neck -> laterality -> episode
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q2_laterality.id,
            to_node_id=q3_episode.id,
            answer_text="Right",
            answer_code="right",
            order_index=0,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q2_laterality.id,
            to_node_id=q3_episode.id,
            answer_text="Left",
            answer_code="left",
            order_index=1,
        ),
        # Episode -> terminal (right neck)
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q3_episode.id,
            to_node_id=t_s72001a.id,
            answer_text="Initial encounter",
            answer_code="initial",
            order_index=0,
            conditions={"previous_answers": {"1": "right"}},
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q3_episode.id,
            to_node_id=t_s72001d.id,
            answer_text="Subsequent encounter",
            answer_code="subsequent",
            order_index=1,
            conditions={"previous_answers": {"1": "right"}},
        ),
        # Episode -> terminal (left neck)
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q3_episode.id,
            to_node_id=t_s72002a.id,
            answer_text="Initial encounter",
            answer_code="initial",
            order_index=0,
            conditions={"previous_answers": {"1": "left"}},
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q3_episode.id,
            to_node_id=t_s72002d.id,
            answer_text="Subsequent encounter",
            answer_code="subsequent",
            order_index=1,
            conditions={"previous_answers": {"1": "left"}},
        ),
        # Shaft -> laterality -> terminal
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q2_lat_shaft.id,
            to_node_id=t_s72301a.id,
            answer_text="Right",
            answer_code="right",
            order_index=0,
        ),
        CodingTreeEdge(
            tree_id=tree_id,
            from_node_id=q2_lat_shaft.id,
            to_node_id=t_s72302a.id,
            answer_text="Left",
            answer_code="left",
            order_index=1,
        ),
    ]

    tree = CodingTree(
        id=tree_id,
        code_system="ICD10CM",
        entry_code="S72",
        title="Femur Fracture",
        description="Guided coding for fractures of the femur",
        root_node_id=root_id,
    )

    return tree, nodes, edges


async def build_all_trees() -> None:
    """Build and persist all sample trees."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    builders = [build_mi_tree, build_pneumonia_tree, build_femur_tree]

    async with async_session_factory() as session:
        for builder in builders:
            tree, nodes, edges = builder()

            # Check if tree already exists
            existing = await session.execute(
                select(CodingTree).where(
                    CodingTree.code_system == tree.code_system,
                    CodingTree.entry_code == tree.entry_code,
                )
            )
            if existing.scalar_one_or_none():
                print(f"Tree {tree.entry_code} already exists, skipping")
                continue

            session.add(tree)
            for node in nodes:
                session.add(node)
            await session.flush()

            for edge in edges:
                session.add(edge)

            print(f"Built tree: {tree.title} ({tree.entry_code}) - {len(nodes)} nodes, {len(edges)} edges")

        await session.commit()
        print("All trees built successfully")


if __name__ == "__main__":
    asyncio.run(build_all_trees())

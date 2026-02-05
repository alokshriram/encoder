"""Guided coding engine - manages session-based tree traversal."""

import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.guided_coding.models import (
    CodingSession,
    CodingTree,
    CodingTreeEdge,
    CodingTreeNode,
)
from app.domains.guided_coding.schemas import (
    OptionResponse,
    QuestionResponse,
    SessionStateResponse,
    TerminalResult,
)


class GuidedCodingEngine:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def start_session(
        self, code_system: str, entry_point: str
    ) -> SessionStateResponse:
        """Start a new guided coding session."""
        tree = await self._get_tree(code_system, entry_point)

        root_node = await self._get_node(tree.root_node_id)
        if not root_node:
            raise HTTPException(
                status_code=500, detail="Tree has no root node"
            )

        coding_session = CodingSession(
            tree_id=tree.id,
            current_node_id=root_node.id,
            status="active",
            answers=[],
            step_count=0,
        )
        self.session.add(coding_session)
        await self.session.commit()
        await self.session.refresh(coding_session)

        return await self._build_state(coding_session, tree, root_node)

    async def get_session(self, session_id: uuid.UUID) -> SessionStateResponse:
        """Get current session state."""
        coding_session = await self._get_coding_session(session_id)
        tree = await self._get_tree_by_id(coding_session.tree_id)
        node = await self._get_node(coding_session.current_node_id)
        return await self._build_state(coding_session, tree, node)

    async def answer(
        self, session_id: uuid.UUID, answer_code: str
    ) -> SessionStateResponse:
        """Submit an answer and advance to the next node."""
        coding_session = await self._get_coding_session(session_id)
        if coding_session.status != "active":
            raise HTTPException(
                status_code=400, detail="Session is not active"
            )

        current_node = await self._get_node(coding_session.current_node_id)
        if current_node.node_type == "terminal":
            raise HTTPException(
                status_code=400, detail="Session already at terminal node"
            )

        # Find the matching edge
        edges = await self._get_edges(current_node.id)
        matching_edge = self._find_matching_edge(
            edges, answer_code, coding_session.answers
        )

        if not matching_edge:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid answer: '{answer_code}'",
            )

        # Record answer and advance
        answers = list(coding_session.answers or [])
        answers.append({
            "step": coding_session.step_count,
            "node_id": str(current_node.id),
            "question": current_node.question_text,
            "answer_code": answer_code,
            "answer_text": matching_edge.answer_text,
        })

        coding_session.answers = answers
        coding_session.current_node_id = matching_edge.to_node_id
        coding_session.step_count += 1

        next_node = await self._get_node(matching_edge.to_node_id)
        if next_node.node_type == "terminal":
            coding_session.status = "completed"

        await self.session.commit()
        await self.session.refresh(coding_session)

        tree = await self._get_tree_by_id(coding_session.tree_id)
        return await self._build_state(coding_session, tree, next_node)

    async def go_back(self, session_id: uuid.UUID) -> SessionStateResponse:
        """Go back to the previous question."""
        coding_session = await self._get_coding_session(session_id)
        answers = list(coding_session.answers or [])

        if not answers:
            raise HTTPException(
                status_code=400, detail="Cannot go back - at first question"
            )

        # Pop the last answer
        last_answer = answers.pop()
        previous_node_id = uuid.UUID(last_answer["node_id"])

        coding_session.answers = answers
        coding_session.current_node_id = previous_node_id
        coding_session.step_count -= 1
        coding_session.status = "active"

        await self.session.commit()
        await self.session.refresh(coding_session)

        tree = await self._get_tree_by_id(coding_session.tree_id)
        node = await self._get_node(previous_node_id)
        return await self._build_state(coding_session, tree, node)

    async def abandon_session(self, session_id: uuid.UUID) -> None:
        """Abandon a session."""
        coding_session = await self._get_coding_session(session_id)
        coding_session.status = "abandoned"
        await self.session.commit()

    async def _get_tree(
        self, code_system: str, entry_point: str
    ) -> CodingTree:
        stmt = select(CodingTree).where(
            CodingTree.code_system == code_system,
            CodingTree.entry_code == entry_point,
            CodingTree.is_active.is_(True),
        )
        result = await self.session.execute(stmt)
        tree = result.scalar_one_or_none()
        if not tree:
            raise HTTPException(
                status_code=404,
                detail=f"No guided coding tree for {code_system}/{entry_point}",
            )
        return tree

    async def _get_tree_by_id(self, tree_id: uuid.UUID) -> CodingTree:
        stmt = select(CodingTree).where(CodingTree.id == tree_id)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def _get_node(self, node_id: uuid.UUID) -> CodingTreeNode:
        stmt = select(CodingTreeNode).where(CodingTreeNode.id == node_id)
        result = await self.session.execute(stmt)
        node = result.scalar_one_or_none()
        if not node:
            raise HTTPException(status_code=500, detail="Node not found")
        return node

    async def _get_edges(self, from_node_id: uuid.UUID) -> list[CodingTreeEdge]:
        stmt = (
            select(CodingTreeEdge)
            .where(CodingTreeEdge.from_node_id == from_node_id)
            .order_by(CodingTreeEdge.order_index)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def _get_coding_session(
        self, session_id: uuid.UUID
    ) -> CodingSession:
        stmt = select(CodingSession).where(CodingSession.id == session_id)
        result = await self.session.execute(stmt)
        coding_session = result.scalar_one_or_none()
        if not coding_session:
            raise HTTPException(
                status_code=404, detail="Session not found"
            )
        return coding_session

    def _find_matching_edge(
        self,
        edges: list[CodingTreeEdge],
        answer_code: str,
        previous_answers: list | None,
    ) -> CodingTreeEdge | None:
        """Find the edge matching the answer, respecting conditions."""
        for edge in edges:
            if edge.answer_code != answer_code:
                continue

            if edge.conditions and previous_answers:
                if not self._check_conditions(edge.conditions, previous_answers):
                    continue

            return edge

        # If no conditional match, try without conditions
        for edge in edges:
            if edge.answer_code == answer_code and not edge.conditions:
                return edge

        return None

    def _check_conditions(
        self, conditions: dict, previous_answers: list
    ) -> bool:
        """Check if conditions are met based on previous answers."""
        prev_answers = conditions.get("previous_answers", {})
        for step_str, expected_code in prev_answers.items():
            step = int(step_str)
            if step < len(previous_answers):
                if previous_answers[step].get("answer_code") != expected_code:
                    return False
            else:
                return False
        return True

    async def _build_state(
        self,
        coding_session: CodingSession,
        tree: CodingTree,
        node: CodingTreeNode,
    ) -> SessionStateResponse:
        """Build the session state response."""
        question = None
        terminal_result = None

        if node.node_type == "question":
            edges = await self._get_edges(node.id)

            # Filter edges by conditions
            available_edges = self._filter_edges_by_conditions(
                edges, coding_session.answers
            )

            question = QuestionResponse(
                question_text=node.question_text,
                help_text=node.help_text,
                options=[
                    OptionResponse(
                        answer_text=e.answer_text,
                        answer_code=e.answer_code,
                    )
                    for e in available_edges
                ],
            )
        elif node.node_type == "terminal":
            terminal_result = TerminalResult(
                code=node.terminal_code,
                description=node.terminal_description,
            )

        history = [
            {
                "step": a["step"],
                "question": a["question"],
                "answer": a["answer_text"],
            }
            for a in (coding_session.answers or [])
        ]

        return SessionStateResponse(
            session_id=coding_session.id,
            tree_title=tree.title,
            status=coding_session.status,
            step=coding_session.step_count,
            completed=coding_session.status == "completed",
            question=question,
            terminal_result=terminal_result,
            history=history,
        )

    def _filter_edges_by_conditions(
        self, edges: list[CodingTreeEdge], previous_answers: list | None
    ) -> list[CodingTreeEdge]:
        """Filter edges to only show those whose conditions are met."""
        if not previous_answers:
            return [e for e in edges if not e.conditions]

        result = []
        unconditional = []
        has_conditional = False

        for edge in edges:
            if edge.conditions:
                has_conditional = True
                if self._check_conditions(edge.conditions, previous_answers):
                    result.append(edge)
            else:
                unconditional.append(edge)

        if has_conditional and result:
            return result
        if not has_conditional:
            return unconditional
        return unconditional

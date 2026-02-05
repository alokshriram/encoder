import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.types import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class CodingTree(Base):
    __tablename__ = "coding_trees"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    code_system: Mapped[str] = mapped_column(String(20), nullable=False)
    entry_code: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    root_node_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    nodes: Mapped[list["CodingTreeNode"]] = relationship(back_populates="tree")


class CodingTreeNode(Base):
    __tablename__ = "coding_tree_nodes"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    tree_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coding_trees.id"), nullable=False
    )
    node_type: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # "question" or "terminal"
    question_text: Mapped[str | None] = mapped_column(Text)
    help_text: Mapped[str | None] = mapped_column(Text)
    # For terminal nodes
    terminal_code: Mapped[str | None] = mapped_column(String(20))
    terminal_description: Mapped[str | None] = mapped_column(Text)
    order_index: Mapped[int] = mapped_column(Integer, default=0)

    tree: Mapped[CodingTree] = relationship(back_populates="nodes")
    outgoing_edges: Mapped[list["CodingTreeEdge"]] = relationship(
        back_populates="from_node",
        foreign_keys="CodingTreeEdge.from_node_id",
    )


class CodingTreeEdge(Base):
    __tablename__ = "coding_tree_edges"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    tree_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coding_trees.id"), nullable=False
    )
    from_node_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coding_tree_nodes.id"), nullable=False
    )
    to_node_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coding_tree_nodes.id"), nullable=False
    )
    answer_text: Mapped[str] = mapped_column(String(200), nullable=False)
    answer_code: Mapped[str | None] = mapped_column(String(50))
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    conditions: Mapped[dict | None] = mapped_column(JSON)

    from_node: Mapped[CodingTreeNode] = relationship(
        foreign_keys=[from_node_id], back_populates="outgoing_edges"
    )
    to_node: Mapped[CodingTreeNode] = relationship(
        foreign_keys=[to_node_id],
    )


class CodingSession(Base):
    __tablename__ = "coding_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    tree_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coding_trees.id"), nullable=False
    )
    current_node_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("coding_tree_nodes.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active"
    )  # "active", "completed", "abandoned"
    answers: Mapped[list | None] = mapped_column(JSON, default=list)
    step_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    tree: Mapped[CodingTree] = relationship()
    current_node: Mapped[CodingTreeNode] = relationship()

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.types import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class CodeSystem(Base):
    __tablename__ = "code_systems"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    code_sets: Mapped[list["CodeSet"]] = relationship(back_populates="code_system")


class CodeSet(Base):
    __tablename__ = "code_sets"
    __table_args__ = (
        UniqueConstraint("code_system_id", "version", name="uq_code_set_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    code_system_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("code_systems.id"), nullable=False
    )
    version: Mapped[str] = mapped_column(String(20), nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    code_system: Mapped[CodeSystem] = relationship(back_populates="code_sets")
    medical_codes: Mapped[list["MedicalCode"]] = relationship(
        back_populates="code_set"
    )


class MedicalCode(Base):
    __tablename__ = "medical_codes"
    __table_args__ = (
        UniqueConstraint("code_set_id", "code", name="uq_medical_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    code_set_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("code_sets.id"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    short_description: Mapped[str | None] = mapped_column(String(255))
    is_billable: Mapped[bool] = mapped_column(Boolean, default=False)
    category: Mapped[str | None] = mapped_column(String(20))
    clinical_flags: Mapped[dict | None] = mapped_column(JSON)
    age_min: Mapped[int | None] = mapped_column(Integer)
    age_max: Mapped[int | None] = mapped_column(Integer)
    sex_restriction: Mapped[str | None] = mapped_column(String(1))  # M, F, or None
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    code_set: Mapped[CodeSet] = relationship(back_populates="medical_codes")
    synonyms: Mapped[list["CodeSynonym"]] = relationship(back_populates="medical_code")


class CodeSynonym(Base):
    __tablename__ = "code_synonyms"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    medical_code_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("medical_codes.id"), nullable=False
    )
    term: Mapped[str] = mapped_column(Text, nullable=False)
    synonym_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="lay_term"
    )

    medical_code: Mapped[MedicalCode] = relationship(back_populates="synonyms")


class CodeRelationship(Base):
    __tablename__ = "code_relationships"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    code_set_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("code_sets.id"), nullable=False
    )
    source_code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    target_code: Mapped[str] = mapped_column(String(20), nullable=False)
    relationship_type: Mapped[str] = mapped_column(
        String(30), nullable=False
    )  # excludes1, excludes2, includes, code_also, code_first, parent, child
    description: Mapped[str | None] = mapped_column(Text)


class CodeHierarchy(Base):
    __tablename__ = "code_hierarchies"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    code_set_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("code_sets.id"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    level: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # chapter, section, category, subcategory
    parent_code: Mapped[str | None] = mapped_column(String(20))
    range_start: Mapped[str | None] = mapped_column(String(20))
    range_end: Mapped[str | None] = mapped_column(String(20))
    order_index: Mapped[int] = mapped_column(Integer, default=0)

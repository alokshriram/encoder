import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, Uuid, func
from sqlalchemy.types import JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ValidationRule(Base):
    __tablename__ = "validation_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    code_system: Mapped[str] = mapped_column(String(20), nullable=False)
    rule_type: Mapped[str] = mapped_column(
        String(30), nullable=False
    )  # age_range, sex_restriction, code_combination
    severity: Mapped[str] = mapped_column(
        String(10), nullable=False, default="error"
    )  # error, warning, info
    code_pattern: Mapped[str | None] = mapped_column(String(20))
    conditions: Mapped[dict | None] = mapped_column(JSON)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

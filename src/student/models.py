from datetime import datetime, timezone
from enum import Enum as PyEnum

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from src.db import Base


class GoalType(str, PyEnum):
    WEEKLY_PAPERS = "weekly_papers"
    TARGET_MARK = "target_mark"


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    goal_type: Mapped[GoalType] = mapped_column(SAEnum(GoalType), nullable=False)

    # WEEKLY_PAPERS goal: complete this many papers per calendar week.
    weekly_target: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # TARGET_MARK goal: hit this mark, averaged over the next target_paper_count
    # papers submitted after the goal is created.
    target_mark: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_percentage: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    target_paper_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


class PaperAttempt(Base):
    __tablename__ = "paper_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    variant: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    max_score: Mapped[float] = mapped_column(Float, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), index=True
    )

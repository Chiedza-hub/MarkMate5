from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.auth.models import User
from src.student.models import Goal, GoalType, PaperAttempt
from src.student.schemas import GoalCreate


def set_exam_date(db: Session, user: User, exam_date: date | None) -> User:
    user.exam_date = exam_date
    db.commit()
    db.refresh(user)
    return user


def exam_countdown(user: User) -> tuple[date | None, int | None]:
    if user.exam_date is None:
        return None, None
    days_remaining = (user.exam_date - date.today()).days
    return user.exam_date, max(days_remaining, 0)


def upsert_goal(db: Session, user: User, data: GoalCreate) -> Goal:
    existing = db.scalar(
        select(Goal).where(
            Goal.user_id == user.id,
            Goal.goal_type == data.goal_type,
            Goal.is_active.is_(True),
        )
    )
    if existing is not None:
        existing.is_active = False

    goal = Goal(
        user_id=user.id,
        goal_type=data.goal_type,
        weekly_target=data.weekly_target,
        target_mark=data.target_mark,
        is_percentage=data.is_percentage,
        target_paper_count=data.target_paper_count,
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


def list_active_goals(db: Session, user: User) -> list[Goal]:
    return list(
        db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.is_active.is_(True)))
    )


def log_attempt(
    db: Session, user: User, year: int, variant: int, score: float, max_score: float
) -> PaperAttempt:
    attempt = PaperAttempt(
        user_id=user.id, year=year, variant=variant, score=score, max_score=max_score
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt


def list_attempts(db: Session, user: User) -> list[PaperAttempt]:
    return list(
        db.scalars(
            select(PaperAttempt)
            .where(PaperAttempt.user_id == user.id)
            .order_by(PaperAttempt.completed_at.desc())
        )
    )


def _current_week_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    monday = now - timedelta(days=now.weekday())
    return monday.replace(hour=0, minute=0, second=0, microsecond=0)


def _weekly_goal_progress(db: Session, goal: Goal) -> dict:
    week_start = _current_week_start()
    count = (
        db.scalar(
            select(func.count())
            .select_from(PaperAttempt)
            .where(
                PaperAttempt.user_id == goal.user_id,
                PaperAttempt.completed_at >= week_start,
            )
        )
        or 0
    )
    return {"papers_this_week": count, "weekly_target": goal.weekly_target}


def _target_mark_goal_progress(db: Session, goal: Goal) -> dict:
    attempts = list(
        db.scalars(
            select(PaperAttempt)
            .where(
                PaperAttempt.user_id == goal.user_id,
                PaperAttempt.completed_at >= goal.created_at,
            )
            .order_by(PaperAttempt.completed_at.asc())
            .limit(goal.target_paper_count)
        )
    )
    marks = [
        (a.score / a.max_score * 100) if goal.is_percentage else a.score for a in attempts
    ]
    current_average = sum(marks) / len(marks) if marks else None
    return {
        "papers_logged": len(attempts),
        "target_paper_count": goal.target_paper_count,
        "current_average_mark": current_average,
        "target_mark": goal.target_mark,
    }


def goal_progress(db: Session, goal: Goal) -> dict:
    if goal.goal_type == GoalType.WEEKLY_PAPERS:
        return _weekly_goal_progress(db, goal)
    return _target_mark_goal_progress(db, goal)

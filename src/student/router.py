from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.auth.models import User
from src.auth.router import get_current_user
from src.db import get_db
from src.student import service
from src.student.models import Goal, PaperAttempt
from src.student.schemas import (
    ExamCountdownOut,
    ExamDateUpdate,
    GoalCreate,
    GoalOut,
    GoalProgressOut,
    PaperAttemptCreate,
    PaperAttemptOut,
)

router = APIRouter(prefix="/student", tags=["student"])


@router.put("/exam-date", response_model=ExamCountdownOut)
def set_exam_date(
    data: ExamDateUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExamCountdownOut:
    user = service.set_exam_date(db, current_user, data.exam_date)
    exam_date, days_remaining = service.exam_countdown(user)
    return ExamCountdownOut(exam_date=exam_date, days_remaining=days_remaining)


@router.get("/exam-date", response_model=ExamCountdownOut)
def get_exam_date(current_user: User = Depends(get_current_user)) -> ExamCountdownOut:
    exam_date, days_remaining = service.exam_countdown(current_user)
    return ExamCountdownOut(exam_date=exam_date, days_remaining=days_remaining)


@router.post("/goals", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
def create_goal(
    data: GoalCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Goal:
    return service.upsert_goal(db, current_user, data)


@router.get("/goals", response_model=list[GoalProgressOut])
def list_goals(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[GoalProgressOut]:
    goals = service.list_active_goals(db, current_user)
    return [
        GoalProgressOut(goal=GoalOut.model_validate(goal), **service.goal_progress(db, goal))
        for goal in goals
    ]


@router.post("/attempts", response_model=PaperAttemptOut, status_code=status.HTTP_201_CREATED)
def create_attempt(
    data: PaperAttemptCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaperAttempt:
    return service.log_attempt(
        db, current_user, data.year, data.variant, data.score, data.max_score
    )


@router.get("/attempts", response_model=list[PaperAttemptOut])
def get_attempts(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[PaperAttempt]:
    return service.list_attempts(db, current_user)

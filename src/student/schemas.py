from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, model_validator

from src.student.models import GoalType


class GoalCreate(BaseModel):
    goal_type: GoalType
    weekly_target: int | None = None
    target_mark: float | None = None
    is_percentage: bool = True
    target_paper_count: int | None = None

    @model_validator(mode="after")
    def check_fields_for_type(self):
        if self.goal_type == GoalType.WEEKLY_PAPERS:
            if not self.weekly_target or self.weekly_target < 1:
                raise ValueError("weekly_target must be a positive integer for a weekly_papers goal")
        else:
            if not self.target_mark or self.target_mark <= 0:
                raise ValueError("target_mark must be positive for a target_mark goal")
            if not self.target_paper_count or self.target_paper_count < 1:
                raise ValueError("target_paper_count must be a positive integer for a target_mark goal")
        return self


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    goal_type: GoalType
    weekly_target: int | None
    target_mark: float | None
    is_percentage: bool
    target_paper_count: int | None
    is_active: bool
    created_at: datetime


class GoalProgressOut(BaseModel):
    goal: GoalOut
    papers_this_week: int | None = None
    weekly_target: int | None = None
    papers_logged: int | None = None
    target_paper_count: int | None = None
    current_average_mark: float | None = None
    target_mark: float | None = None


class PaperAttemptCreate(BaseModel):
    year: int
    variant: int
    score: float
    max_score: float

    @model_validator(mode="after")
    def check_score(self):
        if self.max_score <= 0:
            raise ValueError("max_score must be positive")
        if self.score < 0 or self.score > self.max_score:
            raise ValueError("score must be between 0 and max_score")
        return self


class PaperAttemptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    year: int
    variant: int
    score: float
    max_score: float
    completed_at: datetime


class ExamDateUpdate(BaseModel):
    exam_date: date | None = None


class ExamCountdownOut(BaseModel):
    exam_date: date | None
    days_remaining: int | None

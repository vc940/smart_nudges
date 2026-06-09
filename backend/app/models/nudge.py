"""Pydantic models for smart nudge API contracts."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel


class NudgeCta(BaseModel):
    label: str
    path: str


class NudgePolicy(BaseModel):
    framing: Literal["recovery"]
    rewritten: bool


class NudgeExperiment(BaseModel):
    holdout: bool
    variant: Literal["control", "surprise_reward", "holdout"]
    cohort_start: str
    evaluation_window_end: str


class InAppNudge(BaseModel):
    id: str
    channel: Literal["in_app"]
    segment: Literal["engaged", "casual", "lapsing"]
    title: str
    message: str
    cta: NudgeCta
    generated_at: datetime
    policy: Optional[NudgePolicy] = None
    experiment: Optional[NudgeExperiment] = None


class OutboundNudge(BaseModel):
    id: str
    channel: Literal["outbound"]
    segment: Literal["engaged", "casual", "lapsing"]
    title: str
    message: str
    cta: NudgeCta
    generated_at: datetime
    policy: Optional[NudgePolicy] = None
    experiment: Optional[NudgeExperiment] = None


class InAppNudgeResponse(BaseModel):
    nudge: Optional[InAppNudge] = None


class OutboundNudgeResponse(BaseModel):
    nudge: Optional[OutboundNudge] = None


class Day7KpiRow(BaseModel):
    cohort_start: str
    evaluation_window_end: str
    variant: Literal["control", "surprise_reward", "holdout"]
    users: int
    day7_retained_users: int
    day7_retention_rate: float
    in_app_nudges: int
    outbound_nudges: int


class Day7KpiResponse(BaseModel):
    generated_at: datetime
    window_days: int
    rows: list[Day7KpiRow]

"""Pydantic models for smart nudge API contracts."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel


class NudgeCta(BaseModel):
    label: str
    path: str


class InAppNudge(BaseModel):
    id: str
    channel: Literal["in_app"]
    segment: Literal["engaged", "casual", "lapsing"]
    title: str
    message: str
    cta: NudgeCta
    generated_at: datetime


class InAppNudgeResponse(BaseModel):
    nudge: Optional[InAppNudge] = None

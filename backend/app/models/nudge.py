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


class InAppNudge(BaseModel):
    id: str
    channel: Literal["in_app"]
    segment: Literal["engaged", "casual", "lapsing"]
    title: str
    message: str
    cta: NudgeCta
    generated_at: datetime
    policy: Optional[NudgePolicy] = None


class OutboundNudge(BaseModel):
    id: str
    channel: Literal["outbound"]
    segment: Literal["engaged", "casual", "lapsing"]
    title: str
    message: str
    cta: NudgeCta
    generated_at: datetime
    policy: Optional[NudgePolicy] = None


class InAppNudgeResponse(BaseModel):
    nudge: Optional[InAppNudge] = None


class OutboundNudgeResponse(BaseModel):
    nudge: Optional[OutboundNudge] = None

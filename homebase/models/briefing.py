"""Data shapes for a HomeBase briefing.

This is the contract with the frontend: `Briefing.model_dump()` has the same
shape as `data/sample_briefing.json`. Change both together.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

TimelineStatus = Literal["decided", "funded", "upcoming", "planned"]
CityStatus = Literal["in_progress", "funded", "not_planned"]
OrgType = Literal["agency", "nonprofit", "council", "association"]
PlaceKind = Literal["home", "transit", "healthcare", "grocery", "school", "park",
                    "development", "hearing", "other"]


class Source(BaseModel):
    title: str
    url: str
    quote: Optional[str] = None


class Query(BaseModel):
    question: str
    address: Optional[str] = None
    situation: list[str] = Field(default_factory=list)


class Geo(BaseModel):
    lat: Optional[float] = None
    lon: Optional[float] = None
    city: str = "Atlanta"
    neighborhood: Optional[str] = None
    npu: Optional[str] = None
    council_district: Optional[str] = None
    matched_address: Optional[str] = None


class ShortVersion(BaseModel):
    text: str
    highlights: list[str] = Field(default_factory=list)
    source_count: int = 0


class TimelineEvent(BaseModel):
    date: Optional[str] = None  # ISO date (YYYY-MM-DD) when known
    status: TimelineStatus
    title: str
    summary: str
    source_url: Optional[str] = None
    source_title: Optional[str] = None


class Org(BaseModel):
    name: str
    type: OrgType
    contact: Optional[str] = None
    url: Optional[str] = None


class Gap(BaseModel):
    category: str
    label: str
    description: str
    relevant_because: Optional[str] = None
    city_status: CityStatus
    city_action: Optional[str] = None
    orgs: list[Org] = Field(default_factory=list)
    user_action: Optional[str] = None
    confidence: Literal["confirmed", "weak"] = "weak"
    sources: list[Source] = Field(default_factory=list)


class CouncilMember(BaseModel):
    name: Optional[str] = None
    district: Optional[str] = None
    contact: Optional[str] = None
    url: Optional[str] = None


class NPUInfo(BaseModel):
    name: Optional[str] = None
    meets: Optional[str] = None
    url: Optional[str] = None


class Meeting(BaseModel):
    title: str
    date: Optional[str] = None
    url: Optional[str] = None


class Voice(BaseModel):
    council_member: CouncilMember = Field(default_factory=CouncilMember)
    npu: NPUInfo = Field(default_factory=NPUInfo)
    meetings: list[Meeting] = Field(default_factory=list)
    associations: list[Org] = Field(default_factory=list)


class Place(BaseModel):
    name: str
    kind: PlaceKind = "other"
    lat: float
    lon: float


class Change(BaseModel):
    date: Optional[str] = None
    summary: str
    source_url: Optional[str] = None


class Watch(BaseModel):
    last_checked: Optional[str] = None
    changes: list[Change] = Field(default_factory=list)


class Briefing(BaseModel):
    query: Query
    geo: Geo
    short_version: ShortVersion
    timeline: list[TimelineEvent] = Field(default_factory=list)
    gaps: list[Gap] = Field(default_factory=list)
    voice: Voice = Field(default_factory=Voice)
    places: list[Place] = Field(default_factory=list)
    watch: Watch = Field(default_factory=Watch)
    sources: list[Source] = Field(default_factory=list)

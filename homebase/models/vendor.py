"""Data shapes for the vendor pivot: "Should I open my taco place here?"

`VendorReport.model_dump()` is the contract for a vendor UI.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from homebase.models.briefing import Geo, Source, Watch

Signal = Literal["good", "ok", "concern", "unknown"]
FactorKey = Literal["transit", "competition", "demand", "footfall", "parking", "risks"]
VendorPlaceKind = Literal["site", "competitor", "transit", "parking", "housing", "attraction", "risk", "other"]


class VendorQuery(BaseModel):
    question: str
    business_type: str                       # e.g. "taco restaurant", "food truck", "barbershop"
    concept: str                             # short search term, e.g. "tacos"
    place: str
    notes: list[str] = Field(default_factory=list)  # e.g. "late-night", "food truck", "small budget"


class Competitor(BaseModel):
    name: str
    address: Optional[str] = None
    rating: Optional[float] = None           # stars as printed in the source, if any
    review_count: Optional[int] = None
    praised: list[str] = Field(default_factory=list)      # what reviewers like
    complaints: list[str] = Field(default_factory=list)   # what reviewers dislike
    review_quotes: list[str] = Field(default_factory=list)  # short verbatim customer quotes (deep reviews)
    review_sources: list[str] = Field(default_factory=list)  # pages the quotes came from
    source_url: Optional[str] = None


class Factor(BaseModel):
    key: FactorKey
    label: str
    signal: Signal
    finding: str                             # one sentence
    details: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)


class Station(BaseModel):
    name: str
    distance_mi: float
    walk_min: int
    lat: float
    lon: float


class VendorPlace(BaseModel):
    name: str
    kind: VendorPlaceKind = "other"
    lat: float
    lon: float
    note: Optional[str] = None


class Verdict(BaseModel):
    rating: Literal["promising", "mixed", "risky"]
    headline: str                            # under 12 words
    summary: str                             # 2-3 sentences
    opportunities: list[str] = Field(default_factory=list)  # what's missing / what people want
    next_steps: list[str] = Field(default_factory=list)


class PriceCell(BaseModel):
    item: str                                # one of PriceComparison.items
    price: Optional[float] = None            # dollars, as printed
    note: Optional[str] = None               # e.g. "2 tacos", "lunch special"


class PriceRow(BaseModel):
    competitor: str
    prices: list[PriceCell] = Field(default_factory=list)
    source_url: Optional[str] = None
    source_type: Literal["restaurant site", "delivery app", "menu site", "review"] = "menu site"


class PriceComparison(BaseModel):
    items: list[str] = Field(default_factory=list)          # 3-4 common items, e.g. "Single taco"
    rows: list[PriceRow] = Field(default_factory=list)
    insight: str = ""                                        # one sentence: typical range + suggested price point


class VendorReport(BaseModel):
    query: VendorQuery
    geo: Geo
    verdict: Verdict
    factors: list[Factor] = Field(default_factory=list)
    competitors: list[Competitor] = Field(default_factory=list)
    nearest_station: Optional[Station] = None
    places: list[VendorPlace] = Field(default_factory=list)
    price_comparison: Optional[PriceComparison] = None
    recent_changes: Optional[Watch] = None   # Tavily monitor: concept-relevant openings/closings, past 30 days
    sources: list[Source] = Field(default_factory=list)
    generated_at: Optional[str] = None

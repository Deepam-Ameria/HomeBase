"""Claude calls: understand the question, and turn Tavily evidence into briefing sections.

Both calls force a tool call so the output is validated JSON, not prose.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Literal, Optional

import anthropic
from pydantic import BaseModel, Field

from homebase.config import CLAUDE_MODEL, cached
from homebase.models.briefing import Gap, Geo, Org, PlaceKind, ShortVersion, TimelineEvent


@lru_cache(maxsize=1)
def client() -> anthropic.Anthropic:
    return anthropic.Anthropic()


# ---------- 1. Understand the question ----------

class ParsedQuestion(BaseModel):
    place: str = Field(description="The address or Atlanta area name the user asks about, as written.")
    situation: list[str] = Field(default_factory=list,
                                 description="Short user circumstances, e.g. 'kids', 'no car', 'senior', 'buying a lot'.")
    concerns: list[str] = Field(default_factory=list,
                                description="Topics to check, from: property_tax, rent, eviction, home_repair, "
                                            "anti_displacement, development, zoning, groceries, healthcare, "
                                            "pharmacy, childcare, schools, transit.")


class PlaceToMap(BaseModel):
    name: str
    kind: PlaceKind
    address: str = Field(description="Street address in Atlanta, GA, as given in the sources.")


class LLMBriefing(BaseModel):
    short_version: ShortVersion
    timeline: list[TimelineEvent] = Field(default_factory=list)
    gaps: list[Gap] = Field(default_factory=list)
    associations: list[Org] = Field(default_factory=list)
    places_to_map: list[PlaceToMap] = Field(default_factory=list)


def _tool_call(name: str, description: str, model: type[BaseModel], system: str, user: str,
               max_tokens: int = 4000) -> dict:
    # Structured outputs: the SDK turns the pydantic model into a JSON schema and validates the reply.
    resp = client().messages.parse(
        model=CLAUDE_MODEL,
        max_tokens=max_tokens,
        system=f"{system}\n\nTask: {description}",
        output_format=model,
        messages=[{"role": "user", "content": user}],
    )
    if resp.parsed_output is None:
        raise RuntimeError(f"Claude returned no structured output for {name} (stop_reason={resp.stop_reason})")
    return resp.parsed_output.model_dump()


def parse_question(question: str) -> ParsedQuestion:
    data = cached("parse", {"q": question, "m": CLAUDE_MODEL, "lens": "stay-v1"}, lambda: _tool_call(
        "record_question", "Record the parsed question.", ParsedQuestion,
        system="You extract structured fields from a resident's question about a place in Atlanta, GA. "
               "Always pick 4-6 concerns that matter for their situation; always include anti_displacement and "
               "development, plus property_tax for owners or rent and eviction for renters.",
        user=question, max_tokens=2000))
    return ParsedQuestion.model_validate(data)


# ---------- 2. Write the briefing from evidence ----------

SYSTEM_BRIEFING = """You write a civic briefing for a long-time Atlanta resident who wants to STAY in their
neighborhood as it changes (Beltline, new apartments, redevelopment, rising property taxes and rents).
Answer: what is changing around them, what puts them at risk of being priced or pushed out, which city, county
and nonprofit programs protect them and whether they likely qualify, and how to have a say before decisions.
You are NOT a real-estate app: no home values to sell at, no property ratings, no investment framing.

Rules:
- Use ONLY the numbered search results provided. Every timeline item and gap must cite a source URL from them.
- If the evidence doesn't support something, leave it out. Never invent dates, names or numbers.
- Only include items about the given neighborhood or within about 1 mile; ignore results about other areas.
- Gap confidence is "confirmed" only if 2+ sources from different websites support it; otherwise "weak".
- city_status: "funded" (money/project approved with a date), "in_progress" (being built/opened),
  "not_planned" (no city action found).
- Timeline status: decided (vote/approval happened), funded, upcoming (hearing/meeting scheduled), planned.
  Dates as YYYY-MM-DD; use the first of the month if only month/year known.
- short_version: 2-3 plain sentences tailored to the user's situation; highlights = 2-4 short phrases
  copied from the text; source_count = number of distinct URLs you cited.
- places_to_map: up to 6 specific places with street addresses that appear in the results
  (clinics, groceries, MARTA stations, development sites, hearing locations).
- gaps are displacement risks or missing protections first (rising property tax, rent increases, eviction risk,
  home repairs a fixed-income owner can't afford, loss of affordable units, services closing), then other gaps.
  category is one of: property_tax, rent, eviction, home_repair, affordable_housing, development, services.
  orgs = the specific programs/agencies/nonprofits that help with that risk, named in the results.
- user_action: one concrete step (apply for a named program, file a homestead exemption, call a tenant
  hotline, attend the NPU vote, contact the council office).
- Keep it tight: at most 6 timeline items, 5 gaps, 4 associations; each summary/description under 40 words."""


def _format_results(results: list[dict], max_chars: int = 700) -> str:
    lines = []
    for i, r in enumerate(results, 1):
        content = (r.get("content") or "").replace("\n", " ")[:max_chars]
        date = r.get("published_date") or ""
        lines.append(f"[{i}] ({r.get('label', '')}) {r.get('title', '')}\nURL: {r.get('url')}\n{date}\n{content}")
    return "\n\n".join(lines)


def write_briefing(question: str, geo: Geo, parsed: ParsedQuestion, results: list[dict]) -> LLMBriefing:
    user = (f"Question: {question}\n"
            f"Location: {geo.matched_address or parsed.place} -> neighborhood {geo.neighborhood}, "
            f"NPU-{geo.npu}, council district {geo.council_district}\n"
            f"User situation: {', '.join(parsed.situation) or 'not stated'}\n"
            f"Concerns: {', '.join(parsed.concerns)}\n\n"
            f"Search results:\n{_format_results(results)}")
    payload = {"q": question, "geo": geo.model_dump(), "urls": [r.get("url") for r in results], "m": CLAUDE_MODEL, "lens": "stay-v1"}
    data = cached("briefing-llm", payload, lambda: _tool_call(
        "write_briefing", "Write the civic briefing sections.", LLMBriefing,
        system=SYSTEM_BRIEFING, user=user, max_tokens=16000))
    return LLMBriefing.model_validate(data)

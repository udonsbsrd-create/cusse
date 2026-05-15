from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Literal


class QueryOut(BaseModel):
    id: int
    text: str
    source: str
    url: str
    raw_score: int
    category: str
    competition_score: int
    competition: str
    opportunity_score: float
    naive_has_content: bool
    created_at: str


class StatsOut(BaseModel):
    total: int
    gaps: int
    high_opportunity_count: int
    total_volume: int
    sources: int


class ScrapeJobOut(BaseModel):
    job_id: str
    status: str
    inserted: int = 0
    errors: list[str] = []


class ScrapeOptions(BaseModel):
    intent_mode: Literal["tight", "balanced", "wide"] = "balanced"
    user_overrides: bool = False
    categories: list[str] = Field(default_factory=lambda: ["formation", "banking", "identity", "kyc", "infrastructure", "deployment", "mcp-discovery"])
    sources: list[str] = Field(default_factory=lambda: ["r/AIAgents", "r/LangChain", "r/entrepreneur", "r/startups", "Hacker News", "Stack Overflow"])
    source_floors: dict[str, int] = Field(default_factory=lambda: {
        "r/AIAgents": 5,
        "r/LangChain": 5,
        "r/entrepreneur": 10,
        "r/startups": 10,
        "Hacker News": 10,
        "Stack Overflow": 2,
    })
    post_types: list[str] = Field(default_factory=lambda: ["questions", "help", "discussion", "ask_hn"])
    recency_days: int = 180
    max_results: int = 80
    clear_existing: bool = False

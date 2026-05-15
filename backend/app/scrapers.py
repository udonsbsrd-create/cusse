from __future__ import annotations

from concurrent.futures import TimeoutError, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.parse import quote_plus
import re

import requests

from .classifier import classify_category, competition_score, naive_has_content, normalize_raw_score, opportunity
from .models import ScrapeOptions

CATEGORY_KEYWORDS = {
    "formation": [
        "ai agent company formation",
        "agent formation",
        "autonomous company formation",
        "llc formation api",
        "programmatic company formation",
        "ai agent incorporation",
        "company formation api",
    ],
    "banking": [
        "ai agent payments",
        "autonomous agent payments",
        "agent bank account",
        "ai agent bank account",
        "agent expense tracking",
        "agent bill pay",
        "virtual card api",
        "ai agent virtual card",
        "stripe issuing agent",
    ],
    "identity": [
        "ai agent identity",
        "agent oauth",
        "agent API access",
        "agent credentials",
        "ai agent authentication",
        "agent email identity",
        "service account agent",
    ],
    "kyc": [
        "KYC api agent",
        "ai agent KYC",
        "identity verification api agent",
        "programmatic identity verification",
        "kyc api startup",
        "compliance api agent",
    ],
    "infrastructure": [
        "agent infrastructure",
        "ai agent integrations",
        "external API integrations agent",
        "agent tool registry",
        "agent production guardrails",
        "monitor ai agent production",
    ],
    "deployment": [
        "deployed AI agent production",
        "agent deployment",
        "ai employees",
        "autonomous company operations",
        "agent observability",
    ],
    "mcp-discovery": [
        "mcp tools",
        "mcp production",
        "mcp server tools",
        "mcp client server",
        "mcp registry",
        "agent mcp integration",
    ],
}

REDDIT_SOURCES = {
    "r/AIAgents": "AIAgents",
    "r/LangChain": "LangChain",
    "r/entrepreneur": "entrepreneur",
    "r/startups": "startups",
}

HEADERS = {"User-Agent": "naive-query-discovery/0.2 (growth signal tuner)"}

QUESTION_PREFIXES = (
    "how do",
    "how can",
    "how are",
    "how would",
    "what are",
    "what is",
    "what would",
    "which",
    "why is",
    "is there",
    "are there",
)

HELP_PATTERNS = (
    "looking for",
    "recommend",
    "anyone know",
    "does anyone",
    "help with",
    "best way",
    "advice",
    "need help",
)

CORE_INFRA_TERMS = (
    "formation",
    "incorporate",
    "incorporation",
    "llc",
    "bank",
    "banking",
    "payment",
    "payments",
    "invoice",
    "invoicing",
    "bill pay",
    "expense",
    "spend",
    "card",
    "virtual card",
    "kyc",
    "identity",
    "verification",
    "oauth",
    "credential",
    "mcp",
    "tool",
    "mcp tools",
    "tool registry",
    "choose your tool",
    "discover your tool",
    "agent discovery",
    "tracing",
    "evaluation",
    "deploy",
    "deployment",
    "integration",
    "infrastructure",
    "guardrail",
    "observability",
    "monitor",
)

AGENT_CONTEXT_TERMS = ("agent", "agents", "ai", "ai agent", "autonomous", "llm", "mcp")

BLOCKLIST = (
    "openclaw",
    "beat the market",
    "sci-fi",
    "dall-e",
    "superhuman",
    "vibecoder",
    "medieval",
    "village economy",
    "first $10k",
    "startup wishlist",
    "hot take",
    "unpopular opinion",
    "i will not promote",
    "phd",
    "literature review",
    "macbook",
    "run llms local",
    "local llm",
)

PRESETS = {
    "tight": {
        "recency_days": 90,
        "max_results": 15,
        "post_types": ["questions", "help", "ask_hn"],
        "floors": {"r/AIAgents": 5, "r/LangChain": 5, "r/entrepreneur": 10, "r/startups": 10, "Hacker News": 10, "Stack Overflow": 2},
    },
    "balanced": {
        "recency_days": 180,
        "max_results": 60,
        "post_types": ["questions", "help", "discussion", "ask_hn"],
        "floors": {"r/AIAgents": 3, "r/LangChain": 3, "r/entrepreneur": 8, "r/startups": 8, "Hacker News": 5, "Stack Overflow": 1},
    },
    "wide": {
        "recency_days": 365,
        "max_results": 120,
        "post_types": ["questions", "help", "discussion"],
        "floors": {"r/AIAgents": 1, "r/LangChain": 1, "r/entrepreneur": 3, "r/startups": 3, "Hacker News": 1, "Stack Overflow": 0},
    },
}


@dataclass
class ScrapedItem:
    text: str
    source: str
    url: str
    activity_score: int


def resolve_options(options: ScrapeOptions | None) -> ScrapeOptions:
    resolved = options or ScrapeOptions()
    preset = PRESETS.get(resolved.intent_mode, PRESETS["balanced"])
    if not resolved.user_overrides:
        resolved.recency_days = preset["recency_days"]
        resolved.max_results = preset["max_results"]
        resolved.post_types = list(preset["post_types"])
        resolved.source_floors = dict(preset["floors"])
    return resolved


def selected_keywords(categories: list[str]) -> list[str]:
    keywords: list[str] = []
    for category in categories:
        keywords.extend(CATEGORY_KEYWORDS.get(category, []))
    return sorted(set(keywords))


def cutoff_for(days: int) -> int:
    return int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())


def clean_title(title: str) -> str:
    title = unescape(re.sub(r"<[^>]+>", "", title or ""))
    if "â" in title or "Ã" in title:
        try:
            title = title.encode("latin1").decode("utf-8")
        except UnicodeError:
            pass
    return re.sub(r"\s+", " ", title).strip()


def title_type(title: str) -> str:
    lowered = title.lower().strip()
    if lowered.endswith("?") or any(lowered.startswith(prefix) for prefix in QUESTION_PREFIXES):
        return "questions"
    if any(pattern in lowered for pattern in HELP_PATTERNS):
        return "help"
    return "discussion"


def has_signal_intent(title: str, mode: str) -> bool:
    lowered = title.lower()
    if any(blocked in lowered for blocked in BLOCKLIST):
        return False
    has_core = any(term in lowered for term in CORE_INFRA_TERMS)
    has_agent = any(term in lowered for term in AGENT_CONTEXT_TERMS)
    if mode == "wide":
        return has_core or (has_agent and title_type(title) != "discussion")
    return has_core and has_agent


def allowed_post_type(title: str, post_types: list[str]) -> bool:
    return title_type(title) in set(post_types)


def collect_parallel(tasks, fetch, max_workers: int, timeout: int) -> list[ScrapedItem]:
    executor = ThreadPoolExecutor(max_workers=max_workers)
    futures = [executor.submit(fetch, *task) if isinstance(task, tuple) else executor.submit(fetch, task) for task in tasks]
    items: list[ScrapedItem] = []
    try:
        for future in as_completed(futures, timeout=timeout):
            try:
                items.extend(future.result())
            except Exception:
                continue
    except TimeoutError:
        for future in futures:
            future.cancel()
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    return items


def scrape_reddit(options: ScrapeOptions, keywords: list[str], cutoff: int) -> list[ScrapedItem]:
    active_sources = [source for source in options.sources if source in REDDIT_SOURCES]

    def fetch(source: str, keyword: str) -> list[ScrapedItem]:
        subreddit = REDDIT_SOURCES[source]
        response = requests.get(
            f"https://www.reddit.com/r/{subreddit}/search.json",
            params={"q": keyword, "restrict_sr": 1, "sort": "relevance", "limit": 20, "t": "year"},
            headers=HEADERS,
            timeout=8,
        )
        response.encoding = "utf-8"
        response.raise_for_status()
        found: list[ScrapedItem] = []
        floor = options.source_floors.get(source, 5)
        for child in response.json().get("data", {}).get("children", []):
            data = child.get("data", {})
            title = clean_title(data.get("title") or "")
            upvotes = int(data.get("ups") or 0)
            comments = int(data.get("num_comments") or 0)
            created_utc = int(data.get("created_utc") or 0)
            if not title or created_utc < cutoff or upvotes < floor:
                continue
            if not allowed_post_type(title, options.post_types) or not has_signal_intent(title, options.intent_mode):
                continue
            permalink = data.get("permalink") or ""
            found.append(
                ScrapedItem(
                    text=title,
                    source=source,
                    url=f"https://www.reddit.com{permalink}" if permalink else data.get("url") or "",
                    activity_score=upvotes + comments,
                )
            )
        return found

    return collect_parallel([(source, keyword) for source in active_sources for keyword in keywords], fetch, 10, 24)


def scrape_hn(options: ScrapeOptions, keywords: list[str], cutoff: int) -> list[ScrapedItem]:
    if "Hacker News" not in options.sources:
        return []
    ask_only = "ask_hn" in options.post_types

    def fetch(keyword: str) -> list[ScrapedItem]:
        params = {"query": keyword, "numericFilters": f"created_at_i>={cutoff}"}
        if ask_only:
            params["tags"] = "ask_hn"
        response = requests.get("https://hn.algolia.com/api/v1/search", params=params, headers=HEADERS, timeout=8)
        response.encoding = "utf-8"
        response.raise_for_status()
        found: list[ScrapedItem] = []
        floor = options.source_floors.get("Hacker News", 10)
        for hit in response.json().get("hits", []):
            title = clean_title(hit.get("title") or hit.get("story_title") or "")
            points = int(hit.get("points") or 0)
            created = int(hit.get("created_at_i") or 0)
            if not title or created < cutoff or points < floor:
                continue
            if ask_only and not title.startswith("Ask HN:"):
                continue
            cleaned = title.removeprefix("Ask HN:").strip()
            if not allowed_post_type(cleaned, options.post_types) and not ask_only:
                continue
            if not has_signal_intent(cleaned, options.intent_mode):
                continue
            object_id = hit.get("objectID")
            found.append(
                ScrapedItem(
                    text=title,
                    source="Hacker News",
                    url=hit.get("url") or f"https://news.ycombinator.com/item?id={object_id}",
                    activity_score=points + int(hit.get("num_comments") or 0),
                )
            )
        return found

    return collect_parallel(keywords, fetch, 6, 18)


def scrape_stackoverflow(options: ScrapeOptions, keywords: list[str], cutoff: int) -> list[ScrapedItem]:
    if "Stack Overflow" not in options.sources:
        return []

    def fetch(keyword: str) -> list[ScrapedItem]:
        response = requests.get(
            "https://api.stackexchange.com/2.3/search/advanced",
            params={"order": "desc", "sort": "relevance", "q": keyword, "site": "stackoverflow", "pagesize": 20, "filter": "default", "fromdate": cutoff},
            headers=HEADERS,
            timeout=8,
        )
        response.encoding = "utf-8"
        response.raise_for_status()
        found: list[ScrapedItem] = []
        floor = options.source_floors.get("Stack Overflow", 2)
        for entry in response.json().get("items", []):
            title = clean_title(entry.get("title") or "")
            score = int(entry.get("score") or 0)
            created = int(entry.get("creation_date") or 0)
            if not title or created < cutoff or score < floor:
                continue
            if not has_signal_intent(title, options.intent_mode):
                continue
            found.append(
                ScrapedItem(
                    text=title,
                    source="Stack Overflow",
                    url=entry.get("link") or f"https://stackoverflow.com/search?q={quote_plus(keyword)}",
                    activity_score=score + int(entry.get("answer_count") or 0),
                )
            )
        return found

    return collect_parallel(keywords, fetch, 6, 18)


def scrape_all(options: ScrapeOptions | None = None) -> tuple[list[dict], list[str]]:
    options = resolve_options(options)
    keywords = selected_keywords(options.categories)
    cutoff = cutoff_for(options.recency_days)
    errors: list[str] = []
    scraped: list[ScrapedItem] = []
    for name, scraper in [("reddit", scrape_reddit), ("hacker_news", scrape_hn), ("stackoverflow", scrape_stackoverflow)]:
        try:
            scraped.extend(scraper(options, keywords, cutoff))
        except Exception as exc:
            errors.append(f"{name}: {exc}")

    seen: set[str] = set()
    unique_items: list[ScrapedItem] = []
    for item in scraped:
        key = item.text.lower()
        if key in seen:
            continue
        seen.add(key)
        unique_items.append(item)
    active_source_count = max(1, len([source for source in options.sources if source in {item.source for item in unique_items}]))
    per_source_cap = max(5, options.max_results // active_source_count)
    balanced_items: list[ScrapedItem] = []
    for source in options.sources:
        source_items = [item for item in unique_items if item.source == source]
        source_items.sort(key=lambda item: item.activity_score, reverse=True)
        balanced_items.extend(source_items[:per_source_cap])
    balanced_items.sort(key=lambda item: item.activity_score, reverse=True)
    unique_items = balanced_items[: options.max_results]

    def classify_item(item: ScrapedItem) -> dict:
        raw = normalize_raw_score(item.activity_score)
        comp = competition_score(item.text)
        return {
            "text": item.text[:1200],
            "source": item.source,
            "url": item.url,
            "raw_score": raw,
            "category": classify_category(item.text),
            "competition_score": comp,
            "opportunity_score": opportunity(raw, comp),
            "naive_has_content": naive_has_content(item.text),
        }

    rows: list[dict] = []
    executor = ThreadPoolExecutor(max_workers=8)
    futures = [executor.submit(classify_item, item) for item in unique_items]
    try:
        for future in as_completed(futures, timeout=60):
            try:
                rows.append(future.result())
            except Exception as exc:
                errors.append(f"classifier: {exc}")
    except TimeoutError:
        errors.append("classifier: timed out before all rows finished scoring")
        for future in futures:
            future.cancel()
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
    return rows, errors

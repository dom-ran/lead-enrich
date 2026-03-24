"""Claude-powered enrichment — turns raw web content into structured company profiles."""

from __future__ import annotations

import json
import logging
from typing import Any

import anthropic

from lead_enrich.models import CompanyProfile
from lead_enrich.researcher import ScrapedContent

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are a company research analyst. Given raw text scraped from a company's website, \
extract structured company information. Return ONLY valid JSON matching the schema below. \
If a field cannot be determined from the content, use null.

JSON schema:
{
  "name": "string (company name)",
  "domain": "string or null",
  "description": "string or null (one-paragraph company description)",
  "industry": "string or null",
  "company_size": "string or null (e.g. '51-200 employees')",
  "location": "string or null (HQ location)",
  "founded_year": "integer or null",
  "tech_stack": ["list of technologies mentioned"],
  "social_links": {"platform": "url", ...},
  "key_services": ["list of main products/services"],
  "contact_email": "string or null",
  "phone": "string or null"
}
"""


def _build_user_message(scraped: ScrapedContent, original_query: str) -> str:
    parts = [
        f"Company query: {original_query}",
        f"Domain: {scraped.domain}",
        "",
        "=== HOMEPAGE CONTENT ===",
        scraped.homepage_text,
    ]
    if scraped.about_text:
        parts += ["", "=== ABOUT PAGE CONTENT ===", scraped.about_text]
    return "\n".join(parts)


def _parse_profile(raw: str, domain: str) -> CompanyProfile:
    """Parse Claude's JSON response into a CompanyProfile, handling minor issues."""
    # Strip markdown code fences if present
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
    if cleaned.endswith("```"):
        cleaned = cleaned.rsplit("```", 1)[0]
    cleaned = cleaned.strip()

    data: dict[str, Any] = json.loads(cleaned)
    # Ensure domain is set
    if not data.get("domain"):
        data["domain"] = domain
    return CompanyProfile(**data)


def enrich_company(
    scraped: ScrapedContent,
    original_query: str,
    *,
    model: str = "claude-sonnet-4-20250514",
    api_key: str | None = None,
) -> CompanyProfile:
    """Send scraped content to Claude and return a structured CompanyProfile."""
    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    message = client.messages.create(
        model=model,
        max_tokens=1500,
        system=_SYSTEM_PROMPT,
        messages=[
            {"role": "user", "content": _build_user_message(scraped, original_query)},
        ],
    )
    raw_text = message.content[0].text
    try:
        return _parse_profile(raw_text, scraped.domain)
    except (json.JSONDecodeError, Exception) as exc:
        logger.warning("Failed to parse enrichment response: %s", exc)
        # Return minimal profile
        return CompanyProfile(name=original_query, domain=scraped.domain)


def enrich_many(
    scraped_items: list[tuple[str, ScrapedContent]],
    *,
    model: str = "claude-sonnet-4-20250514",
    api_key: str | None = None,
) -> list[CompanyProfile]:
    """Enrich multiple scraped results sequentially (respects API rate limits)."""
    profiles: list[CompanyProfile] = []
    for query, scraped in scraped_items:
        profile = enrich_company(scraped, query, model=model, api_key=api_key)
        profiles.append(profile)
    return profiles

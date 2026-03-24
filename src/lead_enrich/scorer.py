"""ICP fit scoring — uses Claude to score a company against an ideal customer profile."""

from __future__ import annotations

import json
import logging
from typing import Any

import anthropic
import yaml

from lead_enrich.models import CompanyProfile, ICPConfig, ScoredLead

logger = logging.getLogger(__name__)

_SCORE_SYSTEM = """\
You are a sales intelligence analyst. Given a company profile and an ideal customer profile \
(ICP), score how well the company fits the ICP on a scale of 0-100. Return ONLY valid JSON:

{
  "fit_score": <integer 0-100>,
  "fit_reasoning": "<2-3 sentence explanation>"
}
"""


def load_icp_from_yaml(path: str) -> ICPConfig:
    """Load an ICP configuration from a YAML file."""
    with open(path) as f:
        data = yaml.safe_load(f)
    return ICPConfig(**data)


def load_icp_from_string(description: str) -> ICPConfig:
    """Create an ICP config from a free-text description."""
    return ICPConfig(description=description)


def _build_score_prompt(company: CompanyProfile, icp: ICPConfig) -> str:
    lines = [
        "=== COMPANY PROFILE ===",
        company.model_dump_json(indent=2),
        "",
        "=== IDEAL CUSTOMER PROFILE ===",
        icp.to_prompt(),
    ]
    return "\n".join(lines)


def _parse_score(raw: str) -> tuple[int, str]:
    """Parse Claude's scoring response."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
    if cleaned.endswith("```"):
        cleaned = cleaned.rsplit("```", 1)[0]
    cleaned = cleaned.strip()

    data: dict[str, Any] = json.loads(cleaned)
    score = max(0, min(100, int(data["fit_score"])))
    reasoning = str(data.get("fit_reasoning", "No reasoning provided."))
    return score, reasoning


def score_lead(
    company: CompanyProfile,
    icp: ICPConfig,
    *,
    enrichment_source: str = "website",
    model: str = "claude-sonnet-4-20250514",
    api_key: str | None = None,
) -> ScoredLead:
    """Score a single company against an ICP using Claude."""
    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    message = client.messages.create(
        model=model,
        max_tokens=500,
        system=_SCORE_SYSTEM,
        messages=[
            {"role": "user", "content": _build_score_prompt(company, icp)},
        ],
    )
    raw_text = message.content[0].text
    try:
        fit_score, fit_reasoning = _parse_score(raw_text)
    except (json.JSONDecodeError, KeyError, Exception) as exc:
        logger.warning("Failed to parse scoring response: %s", exc)
        fit_score = 0
        fit_reasoning = f"Scoring failed: {exc}"

    return ScoredLead(
        company=company,
        fit_score=fit_score,
        fit_reasoning=fit_reasoning,
        enrichment_source=enrichment_source,
    )


def score_many(
    companies: list[CompanyProfile],
    icp: ICPConfig,
    *,
    enrichment_source: str = "website",
    model: str = "claude-sonnet-4-20250514",
    api_key: str | None = None,
) -> list[ScoredLead]:
    """Score multiple companies sequentially."""
    return [
        score_lead(
            c,
            icp,
            enrichment_source=enrichment_source,
            model=model,
            api_key=api_key,
        )
        for c in companies
    ]

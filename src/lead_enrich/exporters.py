"""Export enriched data to JSON, CSV, or enriched-CSV formats."""

from __future__ import annotations

import csv
import json
import sys
from io import StringIO
from pathlib import Path
from typing import Any

from lead_enrich.models import CompanyProfile, OutreachMessage, ScoredLead

# Flat CSV columns for a company profile
_PROFILE_COLUMNS = [
    "name",
    "domain",
    "description",
    "industry",
    "company_size",
    "location",
    "founded_year",
    "tech_stack",
    "key_services",
    "contact_email",
    "phone",
    "social_links",
]

_SCORED_EXTRA_COLUMNS = [
    "fit_score",
    "fit_reasoning",
    "enrichment_source",
    "enriched_at",
]


def _flatten_profile(profile: CompanyProfile) -> dict[str, Any]:
    """Convert a CompanyProfile to a flat dict suitable for CSV export."""
    d = profile.model_dump()
    d["tech_stack"] = "; ".join(d.get("tech_stack") or [])
    d["key_services"] = "; ".join(d.get("key_services") or [])
    links = d.get("social_links") or {}
    d["social_links"] = "; ".join(f"{k}={v}" for k, v in links.items())
    return d


def _flatten_scored(lead: ScoredLead) -> dict[str, Any]:
    flat = _flatten_profile(lead.company)
    flat["fit_score"] = lead.fit_score
    flat["fit_reasoning"] = lead.fit_reasoning
    flat["enrichment_source"] = lead.enrichment_source
    flat["enriched_at"] = lead.enriched_at
    return flat


# ---------------------------------------------------------------------------
# JSON export
# ---------------------------------------------------------------------------


def profiles_to_json(profiles: list[CompanyProfile]) -> str:
    """Serialize a list of company profiles to a JSON string."""
    return json.dumps([p.model_dump() for p in profiles], indent=2, default=str)


def scored_to_json(leads: list[ScoredLead]) -> str:
    """Serialize scored leads to a JSON string."""
    return json.dumps([lead.model_dump() for lead in leads], indent=2, default=str)


# ---------------------------------------------------------------------------
# CSV export
# ---------------------------------------------------------------------------


def profiles_to_csv(profiles: list[CompanyProfile]) -> str:
    """Serialize profiles to CSV."""
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=_PROFILE_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for p in profiles:
        writer.writerow(_flatten_profile(p))
    return buf.getvalue()


def scored_to_csv(leads: list[ScoredLead]) -> str:
    """Serialize scored leads to CSV."""
    columns = _PROFILE_COLUMNS + _SCORED_EXTRA_COLUMNS
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for lead in leads:
        writer.writerow(_flatten_scored(lead))
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Outreach export
# ---------------------------------------------------------------------------

_OUTREACH_COLUMNS = [
    "recipient_company",
    "recipient_email",
    "subject",
    "body",
    "fit_score",
    "sent",
]


def outreach_to_json(messages: list[OutreachMessage]) -> str:
    """Serialize outreach messages to JSON."""
    return json.dumps([m.model_dump() for m in messages], indent=2, default=str)


def outreach_to_csv(messages: list[OutreachMessage]) -> str:
    """Serialize outreach messages to CSV."""
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=_OUTREACH_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for m in messages:
        writer.writerow(m.model_dump())
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Write helpers
# ---------------------------------------------------------------------------


def write_output(content: str, path: str | None) -> None:
    """Write content to a file or stdout."""
    if path:
        Path(path).write_text(content, encoding="utf-8")
    else:
        sys.stdout.write(content)


# ---------------------------------------------------------------------------
# Input parsing
# ---------------------------------------------------------------------------


def parse_input_file(path: str) -> list[dict[str, str | None]]:
    """Parse a CSV or JSON input file into a list of dicts with company_name / domain keys.

    Supports:
    - CSV with columns ``company_name`` and/or ``domain``
    - JSON array of objects with the same keys
    - CSV/JSON with just a ``company`` column (treated as company_name)
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    suffix = p.suffix.lower()
    if suffix == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("JSON input must be an array of objects")
        rows = data
    elif suffix in {".csv", ".tsv"}:
        with open(p, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
    else:
        raise ValueError(f"Unsupported input format: {suffix}")

    results: list[dict[str, str | None]] = []
    for row in rows:
        company_name = row.get("company_name") or row.get("company") or row.get("name")
        domain = row.get("domain") or row.get("website") or row.get("url")
        if company_name or domain:
            results.append({"company_name": company_name, "domain": domain})

    return results

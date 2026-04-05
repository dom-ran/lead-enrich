"""Pydantic data models for lead enrichment."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field


class CompanyProfile(BaseModel):
    """Structured profile of a company extracted from web research."""

    name: str
    domain: str | None = None
    description: str | None = None
    industry: str | None = None
    company_size: str | None = None  # e.g., "51-200 employees"
    location: str | None = None
    founded_year: int | None = None
    tech_stack: list[str] = Field(default_factory=list)
    social_links: dict[str, str] = Field(default_factory=dict)
    key_services: list[str] = Field(default_factory=list)
    contact_email: str | None = None
    phone: str | None = None


class ScoredLead(BaseModel):
    """A company profile scored against an ideal customer profile."""

    company: CompanyProfile
    fit_score: int = Field(ge=0, le=100)  # 0-100
    fit_reasoning: str
    enrichment_source: str  # "website", "search", etc.
    enriched_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class ICPConfig(BaseModel):
    """Ideal Customer Profile configuration."""

    description: str
    industry: list[str] = Field(default_factory=list)
    min_employees: int | None = None
    max_employees: int | None = None
    preferred_tech: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    notes: str | None = None

    def to_prompt(self) -> str:
        """Render the ICP as a descriptive prompt for Claude."""
        parts = [self.description]
        if self.industry:
            parts.append(f"Target industries: {', '.join(self.industry)}")
        if self.min_employees is not None or self.max_employees is not None:
            low = self.min_employees or 1
            high = self.max_employees or "any"
            parts.append(f"Company size: {low}-{high} employees")
        if self.preferred_tech:
            parts.append(f"Preferred tech stack: {', '.join(self.preferred_tech)}")
        if self.preferred_locations:
            parts.append(f"Preferred locations: {', '.join(self.preferred_locations)}")
        if self.notes:
            parts.append(f"Additional notes: {self.notes}")
        return "\n".join(parts)


class OutreachConfig(BaseModel):
    """Configuration for outreach email generation."""

    sender_name: str
    sender_title: str  # e.g., "AI Automation Engineer at Acme"
    value_proposition: str  # What you offer
    call_to_action: str = "Would you be open to a quick 15-minute call this week?"
    tone: str | None = None  # e.g., "friendly and direct", "professional"


class OutreachMessage(BaseModel):
    """A generated outreach email ready to send or export."""

    recipient_company: str
    recipient_email: str | None = None
    subject: str
    body: str
    fit_score: int = Field(ge=0, le=100)
    sent: bool = False


class EnrichmentInput(BaseModel):
    """A single input item to enrich — either a company name or a domain."""

    company_name: str | None = None
    domain: str | None = None

    def label(self) -> str:
        return self.company_name or self.domain or "unknown"

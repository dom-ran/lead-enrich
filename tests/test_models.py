"""Tests for Pydantic data models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from lead_enrich.models import CompanyProfile, EnrichmentInput, ICPConfig, ScoredLead


class TestCompanyProfile:
    def test_minimal(self):
        p = CompanyProfile(name="Acme")
        assert p.name == "Acme"
        assert p.domain is None
        assert p.tech_stack == []
        assert p.social_links == {}

    def test_full(self):
        p = CompanyProfile(
            name="Stripe",
            domain="stripe.com",
            description="Financial infrastructure",
            industry="Fintech",
            company_size="1001-5000 employees",
            location="San Francisco, CA",
            founded_year=2010,
            tech_stack=["Ruby", "Go", "React"],
            social_links={"linkedin": "https://linkedin.com/company/stripe"},
            key_services=["Payments", "Billing", "Connect"],
            contact_email="support@stripe.com",
            phone="+1-555-0100",
        )
        assert p.founded_year == 2010
        assert "Ruby" in p.tech_stack
        assert p.social_links["linkedin"].startswith("https://")

    def test_serialization_round_trip(self):
        p = CompanyProfile(name="Test", tech_stack=["Python"])
        data = p.model_dump()
        p2 = CompanyProfile(**data)
        assert p == p2


class TestScoredLead:
    def test_valid_score(self):
        lead = ScoredLead(
            company=CompanyProfile(name="Acme"),
            fit_score=85,
            fit_reasoning="Great fit for B2B SaaS.",
            enrichment_source="website",
        )
        assert lead.fit_score == 85

    def test_score_bounds(self):
        with pytest.raises(ValidationError):
            ScoredLead(
                company=CompanyProfile(name="X"),
                fit_score=150,
                fit_reasoning="",
                enrichment_source="website",
            )

    def test_score_lower_bound(self):
        with pytest.raises(ValidationError):
            ScoredLead(
                company=CompanyProfile(name="X"),
                fit_score=-5,
                fit_reasoning="",
                enrichment_source="website",
            )

    def test_enriched_at_auto(self):
        lead = ScoredLead(
            company=CompanyProfile(name="X"),
            fit_score=50,
            fit_reasoning="OK",
            enrichment_source="website",
        )
        assert lead.enriched_at  # auto-populated


class TestICPConfig:
    def test_from_description(self):
        icp = ICPConfig(description="B2B SaaS, 50-500 employees")
        assert "B2B SaaS" in icp.to_prompt()

    def test_full_prompt(self):
        icp = ICPConfig(
            description="Growth-stage B2B SaaS",
            industry=["SaaS", "Fintech"],
            min_employees=50,
            max_employees=500,
            preferred_tech=["Python", "React"],
            preferred_locations=["US", "EU"],
            notes="Bonus: open-source friendly",
        )
        prompt = icp.to_prompt()
        assert "SaaS" in prompt
        assert "50-500" in prompt
        assert "Python" in prompt
        assert "open-source" in prompt


class TestEnrichmentInput:
    def test_name_only(self):
        inp = EnrichmentInput(company_name="Stripe")
        assert inp.label() == "Stripe"

    def test_domain_only(self):
        inp = EnrichmentInput(domain="stripe.com")
        assert inp.label() == "stripe.com"

    def test_fallback(self):
        inp = EnrichmentInput()
        assert inp.label() == "unknown"

"""Tests for the enricher module — uses mocked Claude responses."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from lead_enrich.enricher import _parse_profile, enrich_company
from lead_enrich.models import CompanyProfile
from lead_enrich.researcher import ScrapedContent


class TestParseProfile:
    def test_basic_json(self):
        raw = json.dumps(
            {
                "name": "Stripe",
                "domain": "stripe.com",
                "description": "Financial infrastructure for the internet.",
                "industry": "Fintech",
                "company_size": "1001-5000 employees",
                "location": "San Francisco, CA",
                "founded_year": 2010,
                "tech_stack": ["Ruby", "Go"],
                "social_links": {"linkedin": "https://linkedin.com/company/stripe"},
                "key_services": ["Payments", "Billing"],
                "contact_email": "support@stripe.com",
                "phone": None,
            }
        )
        profile = _parse_profile(raw, "stripe.com")
        assert profile.name == "Stripe"
        assert profile.founded_year == 2010
        assert "Ruby" in profile.tech_stack

    def test_code_fences(self):
        data = {"name": "Linear", "domain": "linear.app", "industry": "Developer Tools"}
        raw = f"```json\n{json.dumps(data)}\n```"
        profile = _parse_profile(raw, "linear.app")
        assert profile.name == "Linear"

    def test_domain_fallback(self):
        raw = json.dumps({"name": "FooCorp"})
        profile = _parse_profile(raw, "foocorp.com")
        assert profile.domain == "foocorp.com"

    def test_minimal_fields(self):
        raw = json.dumps({"name": "Bare"})
        profile = _parse_profile(raw, "bare.io")
        assert profile.name == "Bare"
        assert profile.tech_stack == []


class TestEnrichCompany:
    @patch("lead_enrich.enricher.anthropic.Anthropic")
    def test_enrich_success(self, mock_anthropic_cls):
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(
                text=json.dumps(
                    {
                        "name": "Notion",
                        "domain": "notion.so",
                        "description": "All-in-one workspace.",
                        "industry": "Productivity",
                        "tech_stack": ["React", "Kotlin"],
                    }
                )
            )
        ]
        mock_client.messages.create.return_value = mock_response

        scraped = ScrapedContent(
            domain="notion.so",
            homepage_text="Notion is the all-in-one workspace for notes, docs, and projects.",
        )
        profile = enrich_company(scraped, "Notion", api_key="test-key")

        assert profile.name == "Notion"
        assert profile.domain == "notion.so"
        assert "React" in profile.tech_stack

    @patch("lead_enrich.enricher.anthropic.Anthropic")
    def test_enrich_bad_response(self, mock_anthropic_cls):
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="totally not json")]
        mock_client.messages.create.return_value = mock_response

        scraped = ScrapedContent(domain="bad.com", homepage_text="Some text.")
        profile = enrich_company(scraped, "BadCo", api_key="test-key")

        # Should return a minimal profile instead of crashing
        assert isinstance(profile, CompanyProfile)
        assert profile.name == "BadCo"

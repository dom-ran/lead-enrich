"""Tests for scoring logic — uses mocked Claude responses."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from lead_enrich.models import CompanyProfile, ICPConfig
from lead_enrich.scorer import _parse_score, load_icp_from_string, score_lead


class TestParseScore:
    def test_basic_json(self):
        raw = json.dumps({"fit_score": 82, "fit_reasoning": "Good match."})
        score, reasoning = _parse_score(raw)
        assert score == 82
        assert reasoning == "Good match."

    def test_with_code_fences(self):
        raw = '```json\n{"fit_score": 90, "fit_reasoning": "Excellent fit."}\n```'
        score, reasoning = _parse_score(raw)
        assert score == 90

    def test_clamps_high(self):
        raw = json.dumps({"fit_score": 200, "fit_reasoning": "Over."})
        score, _ = _parse_score(raw)
        assert score == 100

    def test_clamps_low(self):
        raw = json.dumps({"fit_score": -10, "fit_reasoning": "Under."})
        score, _ = _parse_score(raw)
        assert score == 0


class TestScoreLead:
    @patch("lead_enrich.scorer.anthropic.Anthropic")
    def test_score_lead_mock(self, mock_anthropic_cls):
        # Set up mock
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(text=json.dumps({"fit_score": 75, "fit_reasoning": "Decent fit."}))
        ]
        mock_client.messages.create.return_value = mock_response

        company = CompanyProfile(name="TestCo", industry="SaaS")
        icp = load_icp_from_string("B2B SaaS companies")
        lead = score_lead(company, icp, api_key="test-key")

        assert lead.fit_score == 75
        assert lead.fit_reasoning == "Decent fit."
        mock_client.messages.create.assert_called_once()

    @patch("lead_enrich.scorer.anthropic.Anthropic")
    def test_score_lead_parse_failure(self, mock_anthropic_cls):
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="not valid json at all")]
        mock_client.messages.create.return_value = mock_response

        company = CompanyProfile(name="TestCo")
        icp = ICPConfig(description="Any")
        lead = score_lead(company, icp, api_key="test-key")

        assert lead.fit_score == 0
        assert "failed" in lead.fit_reasoning.lower() or "Scoring" in lead.fit_reasoning

"""Tests for input parsing and export formatting."""

from __future__ import annotations

import csv
import json
from io import StringIO

import pytest

from lead_enrich.exporters import (
    parse_input_file,
    profiles_to_csv,
    profiles_to_json,
    scored_to_csv,
    scored_to_json,
)
from lead_enrich.models import CompanyProfile, ScoredLead


@pytest.fixture
def sample_profiles() -> list[CompanyProfile]:
    return [
        CompanyProfile(name="Alpha", domain="alpha.com", industry="SaaS"),
        CompanyProfile(name="Beta", domain="beta.io", tech_stack=["Python", "Go"]),
    ]


@pytest.fixture
def sample_scored(sample_profiles) -> list[ScoredLead]:
    return [
        ScoredLead(
            company=sample_profiles[0],
            fit_score=80,
            fit_reasoning="Strong fit.",
            enrichment_source="website",
        ),
        ScoredLead(
            company=sample_profiles[1],
            fit_score=45,
            fit_reasoning="Partial fit.",
            enrichment_source="website",
        ),
    ]


class TestProfilesJson:
    def test_round_trip(self, sample_profiles):
        output = profiles_to_json(sample_profiles)
        data = json.loads(output)
        assert len(data) == 2
        assert data[0]["name"] == "Alpha"


class TestProfilesCsv:
    def test_has_header_and_rows(self, sample_profiles):
        output = profiles_to_csv(sample_profiles)
        reader = csv.DictReader(StringIO(output))
        rows = list(reader)
        assert len(rows) == 2
        assert rows[0]["name"] == "Alpha"
        assert rows[1]["tech_stack"] == "Python; Go"


class TestScoredJson:
    def test_includes_score(self, sample_scored):
        output = scored_to_json(sample_scored)
        data = json.loads(output)
        assert data[0]["fit_score"] == 80


class TestScoredCsv:
    def test_includes_score_columns(self, sample_scored):
        output = scored_to_csv(sample_scored)
        reader = csv.DictReader(StringIO(output))
        rows = list(reader)
        assert "fit_score" in rows[0]
        assert rows[0]["fit_score"] == "80"


class TestParseInputFile:
    def test_csv_input(self, tmp_path):
        csv_file = tmp_path / "leads.csv"
        csv_file.write_text("company_name,domain\nStripe,stripe.com\nNotion,\n")
        rows = parse_input_file(str(csv_file))
        assert len(rows) == 2
        assert rows[0]["company_name"] == "Stripe"
        assert rows[0]["domain"] == "stripe.com"
        assert rows[1]["company_name"] == "Notion"

    def test_json_input(self, tmp_path):
        json_file = tmp_path / "leads.json"
        data = [{"company_name": "Vercel"}, {"domain": "supabase.com"}]
        json_file.write_text(json.dumps(data))
        rows = parse_input_file(str(json_file))
        assert len(rows) == 2
        assert rows[0]["company_name"] == "Vercel"
        assert rows[1]["domain"] == "supabase.com"

    def test_missing_file(self):
        with pytest.raises(FileNotFoundError):
            parse_input_file("/nonexistent/file.csv")

    def test_unsupported_format(self, tmp_path):
        f = tmp_path / "data.xml"
        f.write_text("<root/>")
        with pytest.raises(ValueError, match="Unsupported"):
            parse_input_file(str(f))

    def test_alternative_column_names(self, tmp_path):
        csv_file = tmp_path / "leads.csv"
        csv_file.write_text("company,website\nLinear,linear.app\n")
        rows = parse_input_file(str(csv_file))
        assert rows[0]["company_name"] == "Linear"
        assert rows[0]["domain"] == "linear.app"

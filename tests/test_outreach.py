"""Tests for the outreach module — uses mocked Claude responses."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from lead_enrich.models import (
    CompanyProfile,
    OutreachConfig,
    OutreachMessage,
    ScoredLead,
)
from lead_enrich.outreach import (
    _parse_outreach,
    generate_many,
    generate_outreach,
    send_email,
)


def _make_config() -> OutreachConfig:
    return OutreachConfig(
        sender_name="Edgar",
        sender_title="AI Automation Engineer",
        value_proposition="I build custom AI automation pipelines that save 10+ hours/week",
        call_to_action="Would a 15-minute call this week work?",
        tone="friendly and direct",
    )


def _make_lead(score: int = 85, email: str | None = "cto@acme.com") -> ScoredLead:
    return ScoredLead(
        company=CompanyProfile(
            name="Acme Corp",
            domain="acme.com",
            description="SaaS platform for project management.",
            industry="SaaS",
            company_size="51-200 employees",
            tech_stack=["Python", "React"],
            key_services=["Project Management", "Task Automation"],
            contact_email=email,
        ),
        fit_score=score,
        fit_reasoning="Strong SaaS fit with relevant tech stack.",
        enrichment_source="website",
    )


class TestParseOutreach:
    def test_basic_json(self):
        raw = json.dumps({
            "subject": "Quick question about Acme's automation",
            "body": "Hi,\n\nI noticed Acme Corp uses Python...",
        })
        subject, body = _parse_outreach(raw)
        assert subject == "Quick question about Acme's automation"
        assert "Python" in body

    def test_code_fences(self):
        data = {
            "subject": "Automation idea for Acme",
            "body": "Hi there,\n\nI saw your platform...",
        }
        raw = f"```json\n{json.dumps(data)}\n```"
        subject, body = _parse_outreach(raw)
        assert subject == "Automation idea for Acme"

    def test_raises_on_bad_json(self):
        import pytest

        with pytest.raises(json.JSONDecodeError):
            _parse_outreach("not json at all")

    def test_raises_on_missing_key(self):
        raw = json.dumps({"subject": "Hello"})
        import pytest

        with pytest.raises(KeyError):
            _parse_outreach(raw)


class TestGenerateOutreach:
    @patch("lead_enrich.outreach.anthropic.Anthropic")
    def test_generate_success(self, mock_anthropic_cls):
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(
                text=json.dumps({
                    "subject": "Automation idea for Acme Corp",
                    "body": "Hi,\n\nI noticed Acme uses Python and React.",
                })
            )
        ]
        mock_client.messages.create.return_value = mock_response

        lead = _make_lead()
        config = _make_config()
        msg = generate_outreach(lead, config, api_key="test-key")

        assert isinstance(msg, OutreachMessage)
        assert msg.subject == "Automation idea for Acme Corp"
        assert msg.recipient_company == "Acme Corp"
        assert msg.recipient_email == "cto@acme.com"
        assert msg.fit_score == 85
        assert not msg.sent

    @patch("lead_enrich.outreach.anthropic.Anthropic")
    def test_generate_bad_response_fallback(self, mock_anthropic_cls):
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="totally broken json")]
        mock_client.messages.create.return_value = mock_response

        lead = _make_lead()
        config = _make_config()
        msg = generate_outreach(lead, config, api_key="test-key")

        assert isinstance(msg, OutreachMessage)
        assert "Acme Corp" in msg.subject
        assert config.sender_name in msg.body

    @patch("lead_enrich.outreach.anthropic.Anthropic")
    def test_generate_no_email(self, mock_anthropic_cls):
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(
                text=json.dumps({
                    "subject": "Hello",
                    "body": "Body text",
                })
            )
        ]
        mock_client.messages.create.return_value = mock_response

        lead = _make_lead(email=None)
        config = _make_config()
        msg = generate_outreach(lead, config, api_key="test-key")

        assert msg.recipient_email is None


class TestGenerateMany:
    @patch("lead_enrich.outreach.anthropic.Anthropic")
    def test_filters_by_min_score(self, mock_anthropic_cls):
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(
                text=json.dumps({
                    "subject": "Hi",
                    "body": "Body",
                })
            )
        ]
        mock_client.messages.create.return_value = mock_response

        leads = [_make_lead(score=90), _make_lead(score=50), _make_lead(score=75)]
        config = _make_config()
        messages = generate_many(leads, config, min_score=70, api_key="test-key")

        # Should only generate for score 90 and 75 (2 of 3)
        assert len(messages) == 2

    @patch("lead_enrich.outreach.anthropic.Anthropic")
    def test_no_filter_with_zero(self, mock_anthropic_cls):
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [
            MagicMock(text=json.dumps({"subject": "Hi", "body": "Body"}))
        ]
        mock_client.messages.create.return_value = mock_response

        leads = [_make_lead(score=10), _make_lead(score=5)]
        config = _make_config()
        messages = generate_many(leads, config, min_score=0, api_key="test-key")

        assert len(messages) == 2


class TestSendEmail:
    @patch("lead_enrich.outreach.smtplib.SMTP")
    def test_send_success_tls(self, mock_smtp_cls):
        mock_server = MagicMock()
        mock_smtp_cls.return_value = mock_server

        msg = OutreachMessage(
            recipient_company="Acme Corp",
            recipient_email="cto@acme.com",
            subject="Hello",
            body="Body text",
            fit_score=85,
        )
        result = send_email(
            msg,
            smtp_host="smtp.gmail.com",
            smtp_port=587,
            smtp_user="user@gmail.com",
            smtp_password="app-password",
            from_email="user@gmail.com",
            use_tls=True,
        )

        assert result is True
        mock_server.starttls.assert_called_once()
        mock_server.login.assert_called_once_with("user@gmail.com", "app-password")
        mock_server.sendmail.assert_called_once()
        mock_server.quit.assert_called_once()

    @patch("lead_enrich.outreach.smtplib.SMTP_SSL")
    def test_send_success_ssl(self, mock_smtp_ssl_cls):
        mock_server = MagicMock()
        mock_smtp_ssl_cls.return_value = mock_server

        msg = OutreachMessage(
            recipient_company="Acme Corp",
            recipient_email="cto@acme.com",
            subject="Hello",
            body="Body text",
            fit_score=85,
        )
        result = send_email(
            msg,
            smtp_host="smtp.gmail.com",
            smtp_port=465,
            smtp_user="user@gmail.com",
            smtp_password="app-password",
            from_email="user@gmail.com",
            use_tls=False,
        )

        assert result is True
        mock_smtp_ssl_cls.assert_called_once_with("smtp.gmail.com", 465)

    def test_send_no_recipient(self):
        msg = OutreachMessage(
            recipient_company="Acme Corp",
            recipient_email=None,
            subject="Hello",
            body="Body",
            fit_score=85,
        )
        result = send_email(
            msg,
            smtp_host="smtp.gmail.com",
            smtp_port=587,
            smtp_user="user@gmail.com",
            smtp_password="app-password",
            from_email="user@gmail.com",
        )
        assert result is False

    @patch("lead_enrich.outreach.smtplib.SMTP")
    def test_send_smtp_failure(self, mock_smtp_cls):
        mock_smtp_cls.side_effect = ConnectionRefusedError("Connection refused")

        msg = OutreachMessage(
            recipient_company="Acme Corp",
            recipient_email="cto@acme.com",
            subject="Hello",
            body="Body",
            fit_score=85,
        )
        result = send_email(
            msg,
            smtp_host="smtp.gmail.com",
            smtp_port=587,
            smtp_user="user@gmail.com",
            smtp_password="app-password",
            from_email="user@gmail.com",
        )
        assert result is False

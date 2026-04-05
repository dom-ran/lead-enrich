"""AI-powered outreach — generates personalized emails from enriched leads and sends via SMTP."""

from __future__ import annotations

import json
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

import anthropic

from lead_enrich.models import OutreachConfig, OutreachMessage, ScoredLead

logger = logging.getLogger(__name__)

_OUTREACH_SYSTEM = """\
You are an expert B2B outreach copywriter. Given a company profile, ICP fit score, and the \
sender's value proposition, write a personalized cold outreach email. The email should:

1. Reference something specific about the recipient's company (not generic)
2. Connect the sender's offer to the recipient's actual needs
3. Be concise (under 150 words for the body)
4. Have a clear, non-salesy call to action
5. Sound human, not AI-generated — no buzzwords, no "hope this finds you well"

Return ONLY valid JSON:
{
  "subject": "string (compelling subject line, under 60 chars)",
  "body": "string (email body text, plain text, use \\n for line breaks)"
}
"""


def _build_outreach_prompt(lead: ScoredLead, config: OutreachConfig) -> str:
    lines = [
        "=== RECIPIENT COMPANY ===",
        f"Name: {lead.company.name}",
        f"Domain: {lead.company.domain or 'unknown'}",
        f"Industry: {lead.company.industry or 'unknown'}",
        f"Description: {lead.company.description or 'No description'}",
        f"Size: {lead.company.company_size or 'unknown'}",
        f"Key services: {', '.join(lead.company.key_services or [])}",
        f"Tech stack: {', '.join(lead.company.tech_stack or [])}",
        f"ICP Fit Score: {lead.fit_score}/100",
        f"Fit Reasoning: {lead.fit_reasoning}",
        "",
        "=== SENDER INFO ===",
        f"Sender name: {config.sender_name}",
        f"Sender company/title: {config.sender_title}",
        f"Value proposition: {config.value_proposition}",
        f"Call to action: {config.call_to_action}",
    ]
    if config.tone:
        lines.append(f"Tone: {config.tone}")
    return "\n".join(lines)


def _parse_outreach(raw: str) -> tuple[str, str]:
    """Parse Claude's outreach JSON response into (subject, body)."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
    if cleaned.endswith("```"):
        cleaned = cleaned.rsplit("```", 1)[0]
    cleaned = cleaned.strip()

    data: dict[str, Any] = json.loads(cleaned)
    subject = str(data["subject"])
    body = str(data["body"])
    return subject, body


def generate_outreach(
    lead: ScoredLead,
    config: OutreachConfig,
    *,
    model: str = "claude-sonnet-4-20250514",
    api_key: str | None = None,
) -> OutreachMessage:
    """Generate a personalized outreach email for a scored lead using Claude."""
    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    message = client.messages.create(
        model=model,
        max_tokens=800,
        system=_OUTREACH_SYSTEM,
        messages=[
            {"role": "user", "content": _build_outreach_prompt(lead, config)},
        ],
    )
    raw_text = message.content[0].text
    try:
        subject, body = _parse_outreach(raw_text)
    except (json.JSONDecodeError, KeyError, Exception) as exc:
        logger.warning("Failed to parse outreach response: %s", exc)
        subject = f"Quick question for {lead.company.name}"
        body = (
            f"Hi,\n\nI noticed {lead.company.name} and thought"
            f" we might be a good fit.\n\n{config.call_to_action}"
            f"\n\nBest,\n{config.sender_name}"
        )

    recipient = lead.company.contact_email
    return OutreachMessage(
        recipient_company=lead.company.name,
        recipient_email=recipient,
        subject=subject,
        body=body,
        fit_score=lead.fit_score,
    )


def generate_many(
    leads: list[ScoredLead],
    config: OutreachConfig,
    *,
    min_score: int = 0,
    model: str = "claude-sonnet-4-20250514",
    api_key: str | None = None,
) -> list[OutreachMessage]:
    """Generate outreach emails for multiple leads, filtering by minimum score."""
    filtered = [lead for lead in leads if lead.fit_score >= min_score]
    return [
        generate_outreach(lead, config, model=model, api_key=api_key)
        for lead in filtered
    ]


def send_email(
    msg: OutreachMessage,
    *,
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    from_email: str,
    use_tls: bool = True,
) -> bool:
    """Send a single outreach email via SMTP. Returns True on success."""
    if not msg.recipient_email:
        logger.warning("No recipient email for %s — skipping send", msg.recipient_company)
        return False

    mime = MIMEMultipart("alternative")
    mime["From"] = from_email
    mime["To"] = msg.recipient_email
    mime["Subject"] = msg.subject
    mime.attach(MIMEText(msg.body, "plain"))

    try:
        if use_tls:
            server = smtplib.SMTP(smtp_host, smtp_port)
            server.starttls()
        else:
            server = smtplib.SMTP_SSL(smtp_host, smtp_port)
        server.login(smtp_user, smtp_password)
        server.sendmail(from_email, msg.recipient_email, mime.as_string())
        server.quit()
        logger.info("Sent email to %s (%s)", msg.recipient_email, msg.recipient_company)
        return True
    except Exception as exc:
        logger.error("Failed to send email to %s: %s", msg.recipient_email, exc)
        return False


def send_many(
    messages: list[OutreachMessage],
    *,
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    from_email: str,
    use_tls: bool = True,
) -> list[OutreachMessage]:
    """Send multiple outreach emails. Returns list of successfully sent messages."""
    sent = []
    for msg in messages:
        success = send_email(
            msg,
            smtp_host=smtp_host,
            smtp_port=smtp_port,
            smtp_user=smtp_user,
            smtp_password=smtp_password,
            from_email=from_email,
            use_tls=use_tls,
        )
        if success:
            msg.sent = True
            sent.append(msg)
    return sent

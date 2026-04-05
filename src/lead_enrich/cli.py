"""Click CLI for lead-enrich."""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from lead_enrich import __version__
from lead_enrich.enricher import enrich_company
from lead_enrich.exporters import (
    outreach_to_csv,
    outreach_to_json,
    parse_input_file,
    profiles_to_csv,
    profiles_to_json,
    scored_to_csv,
    scored_to_json,
    write_output,
)
from lead_enrich.models import CompanyProfile, ICPConfig, OutreachConfig, ScoredLead
from lead_enrich.outreach import generate_outreach, send_email
from lead_enrich.researcher import ScrapedContent, scrape_company
from lead_enrich.scorer import load_icp_from_string, load_icp_from_yaml, score_lead

console = Console(stderr=True)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )


def _detect_format(output_path: str | None, explicit: str | None) -> str:
    if explicit:
        return explicit
    if output_path:
        suffix = Path(output_path).suffix.lower()
        if suffix == ".csv":
            return "csv"
    return "json"


def _research_one(
    query: str, *, model: str, api_key: str | None,
) -> tuple[CompanyProfile, ScrapedContent] | None:
    """Scrape and enrich a single company. Returns (profile, scraped) or None."""
    scraped = asyncio.run(scrape_company(query))
    if scraped is None:
        console.print(f"[yellow]Could not fetch website for '{query}' — skipping[/yellow]")
        return None
    profile = enrich_company(scraped, query, model=model, api_key=api_key)
    return profile, scraped


def _display_profile(profile: CompanyProfile) -> None:
    table = Table(title=f"Company: {profile.name}", show_header=False, title_style="bold cyan")
    table.add_column("Field", style="bold")
    table.add_column("Value")
    for field, value in profile.model_dump().items():
        if value is None or value == [] or value == {}:
            continue
        if isinstance(value, list):
            value = ", ".join(str(v) for v in value)
        elif isinstance(value, dict):
            value = ", ".join(f"{k}: {v}" for k, v in value.items())
        table.add_row(field.replace("_", " ").title(), str(value))
    console.print(table)


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------


@click.group()
@click.version_option(__version__)
def cli() -> None:
    """lead-enrich: Automated lead research and enrichment engine."""


# ---------------------------------------------------------------------------
# research command
# ---------------------------------------------------------------------------


@cli.command()
@click.argument("companies", nargs=-1, required=True)
@click.option(
    "--format", "fmt", type=click.Choice(["json", "csv"]),
    default=None, help="Output format.",
)
@click.option("--output", "-o", default=None, help="Output file path (default: stdout).")
@click.option("--model", default="claude-sonnet-4-20250514", help="Claude model to use.")
@click.option("--api-key", envvar="ANTHROPIC_API_KEY", default=None, help="Anthropic API key.")
@click.option("--verbose", "-v", is_flag=True, help="Verbose logging.")
def research(
    companies: tuple[str, ...],
    fmt: str | None,
    output: str | None,
    model: str,
    api_key: str | None,
    verbose: bool,
) -> None:
    """Research one or more companies by name or domain.

    Examples:

        lead-enrich research "Stripe"

        lead-enrich research stripe.com linear.app --format csv
    """
    _configure_logging(verbose)
    out_fmt = _detect_format(output, fmt)
    profiles: list[CompanyProfile] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        for company in companies:
            task = progress.add_task(f"Researching {company}...", total=None)
            result = _research_one(company, model=model, api_key=api_key)
            if result:
                profile, _ = result
                profiles.append(profile)
                _display_profile(profile)
            progress.remove_task(task)

    if not profiles:
        console.print("[red]No companies could be enriched.[/red]")
        raise SystemExit(1)

    content = profiles_to_csv(profiles) if out_fmt == "csv" else profiles_to_json(profiles)
    write_output(content, output)
    if output:
        console.print(f"[green]Wrote {len(profiles)} profiles to {output}[/green]")


# ---------------------------------------------------------------------------
# enrich command
# ---------------------------------------------------------------------------


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--output", "-o", default=None, help="Output file path (default: stdout).")
@click.option(
    "--format", "fmt", type=click.Choice(["json", "csv"]),
    default=None, help="Output format.",
)
@click.option("--icp", default=None, help="ICP description or path to YAML file.")
@click.option("--model", default="claude-sonnet-4-20250514", help="Claude model to use.")
@click.option("--api-key", envvar="ANTHROPIC_API_KEY", default=None, help="Anthropic API key.")
@click.option("--verbose", "-v", is_flag=True, help="Verbose logging.")
def enrich(
    input_file: str,
    output: str | None,
    fmt: str | None,
    icp: str | None,
    model: str,
    api_key: str | None,
    verbose: bool,
) -> None:
    """Enrich companies from a CSV or JSON file.

    Examples:

        lead-enrich enrich leads.csv --output enriched.json

        lead-enrich enrich leads.csv --icp "B2B SaaS, 50-500 employees" --output scored.csv
    """
    _configure_logging(verbose)
    out_fmt = _detect_format(output, fmt)

    # Parse input
    try:
        rows = parse_input_file(input_file)
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[red]Error reading input: {exc}[/red]")
        raise SystemExit(1) from exc

    if not rows:
        console.print("[red]No companies found in input file.[/red]")
        raise SystemExit(1)

    console.print(f"[cyan]Found {len(rows)} companies to enrich.[/cyan]")

    # Resolve ICP
    icp_config: ICPConfig | None = None
    if icp:
        if Path(icp).is_file():
            icp_config = load_icp_from_yaml(icp)
            console.print("[cyan]Loaded ICP from YAML file.[/cyan]")
        else:
            icp_config = load_icp_from_string(icp)

    profiles: list[CompanyProfile] = []
    scored: list[ScoredLead] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        for row in rows:
            query = row.get("domain") or row.get("company_name") or ""
            task = progress.add_task(f"Enriching {query}...", total=None)
            result = _research_one(query, model=model, api_key=api_key)
            if result:
                profile, scraped = result
                profiles.append(profile)
                _display_profile(profile)

                if icp_config:
                    lead = score_lead(
                        profile,
                        icp_config,
                        enrichment_source=scraped.source,
                        model=model,
                        api_key=api_key,
                    )
                    scored.append(lead)
                    console.print(
                        f"  [bold]Fit score:[/bold] {lead.fit_score}/100 — {lead.fit_reasoning}"
                    )
            progress.remove_task(task)

    if not profiles:
        console.print("[red]No companies could be enriched.[/red]")
        raise SystemExit(1)

    # Export
    if icp_config and scored:
        content = scored_to_csv(scored) if out_fmt == "csv" else scored_to_json(scored)
        count = len(scored)
    else:
        content = profiles_to_csv(profiles) if out_fmt == "csv" else profiles_to_json(profiles)
        count = len(profiles)

    write_output(content, output)
    if output:
        console.print(f"[green]Wrote {count} enriched leads to {output}[/green]")
    else:
        console.print(f"\n[green]Enriched {count} leads.[/green]")


# ---------------------------------------------------------------------------
# outreach command
# ---------------------------------------------------------------------------


@cli.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--icp", required=True, help="ICP description or path to YAML file.")
@click.option("--sender-name", required=True, help="Your name for the outreach email.")
@click.option("--sender-title", required=True, help="Your title/company.")
@click.option("--value-prop", required=True, help="Your value proposition.")
@click.option(
    "--cta",
    default="Would you be open to a quick 15-minute call this week?",
    help="Call to action.",
)
@click.option("--tone", default=None, help="Email tone (e.g., 'friendly').")
@click.option("--min-score", default=70, type=int, help="Min ICP score (default: 70).")
@click.option("-o", "--output", default=None, help="Output file path (default: stdout).")
@click.option(
    "--format", "fmt",
    type=click.Choice(["json", "csv"]),
    default=None, help="Output format.",
)
@click.option("--send", is_flag=True, help="Send emails via SMTP (requires SMTP env vars).")
@click.option("--smtp-host", envvar="SMTP_HOST", default="smtp.gmail.com", help="SMTP host.")
@click.option("--smtp-port", envvar="SMTP_PORT", default=587, type=int, help="SMTP port.")
@click.option("--smtp-user", envvar="SMTP_USER", default=None, help="SMTP username.")
@click.option("--smtp-password", envvar="SMTP_PASSWORD", default=None, help="SMTP password.")
@click.option("--from-email", envvar="FROM_EMAIL", default=None, help="Sender email address.")
@click.option("--model", default="claude-sonnet-4-20250514", help="Claude model to use.")
@click.option("--api-key", envvar="ANTHROPIC_API_KEY", default=None, help="Anthropic API key.")
@click.option("--verbose", "-v", is_flag=True, help="Verbose logging.")
def outreach(
    input_file: str,
    icp: str,
    sender_name: str,
    sender_title: str,
    value_prop: str,
    cta: str,
    tone: str | None,
    min_score: int,
    output: str | None,
    fmt: str | None,
    send: bool,
    smtp_host: str,
    smtp_port: int,
    smtp_user: str | None,
    smtp_password: str | None,
    from_email: str | None,
    model: str,
    api_key: str | None,
    verbose: bool,
) -> None:
    """Generate personalized outreach emails from a lead list.

    Full pipeline: enrich → score → filter by ICP fit → generate emails.

    Examples:

        lead-enrich outreach leads.csv \\
          --icp "B2B SaaS, 50-500 employees" \\
          --sender-name "Edgar" \\
          --sender-title "AI Automation Engineer" \\
          --value-prop "I build custom AI automation pipelines that cut manual work by 80%" \\
          --output drafts.csv

        lead-enrich outreach leads.csv \\
          --icp icp_config.yaml \\
          --sender-name "Edgar" \\
          --sender-title "AI Automation Engineer" \\
          --value-prop "Custom AI automation pipelines" \\
          --min-score 80 --send
    """
    _configure_logging(verbose)
    out_fmt = _detect_format(output, fmt)

    # Parse input
    try:
        rows = parse_input_file(input_file)
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[red]Error reading input: {exc}[/red]")
        raise SystemExit(1) from exc

    if not rows:
        console.print("[red]No companies found in input file.[/red]")
        raise SystemExit(1)

    # Resolve ICP
    if Path(icp).is_file():
        icp_config = load_icp_from_yaml(icp)
        console.print("[cyan]Loaded ICP from YAML file.[/cyan]")
    else:
        icp_config = load_icp_from_string(icp)

    outreach_config = OutreachConfig(
        sender_name=sender_name,
        sender_title=sender_title,
        value_proposition=value_prop,
        call_to_action=cta,
        tone=tone,
    )

    console.print(f"[cyan]Processing {len(rows)} companies (min score: {min_score})...[/cyan]")

    from lead_enrich.models import OutreachMessage

    messages: list[OutreachMessage] = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        for row in rows:
            query = row.get("domain") or row.get("company_name") or ""
            task = progress.add_task(f"Processing {query}...", total=None)

            # Step 1: Research
            result = _research_one(query, model=model, api_key=api_key)
            if not result:
                progress.remove_task(task)
                continue

            profile, scraped = result

            # Step 2: Score
            lead = score_lead(
                profile, icp_config,
                enrichment_source=scraped.source,
                model=model, api_key=api_key,
            )

            if lead.fit_score < min_score:
                console.print(
                    f"  [dim]{lead.company.name}: {lead.fit_score}/100"
                    " — below threshold, skipping[/dim]"
                )
                progress.remove_task(task)
                continue

            console.print(
                f"  [green]{lead.company.name}: {lead.fit_score}/100"
                " — generating outreach[/green]"
            )

            # Step 3: Generate outreach
            msg = generate_outreach(lead, outreach_config, model=model, api_key=api_key)
            messages.append(msg)

            console.print(f"    Subject: [bold]{msg.subject}[/bold]")
            progress.remove_task(task)

    if not messages:
        console.print("[yellow]No leads met the minimum score threshold.[/yellow]")
        raise SystemExit(0)

    # Step 4: Optionally send
    if send:
        if not all([smtp_user, smtp_password, from_email]):
            console.print("[red]--send requires SMTP_USER, SMTP_PASSWORD, and FROM_EMAIL.[/red]")
            raise SystemExit(1)

        sent_count = 0
        for msg in messages:
            success = send_email(
                msg,
                smtp_host=smtp_host,
                smtp_port=smtp_port,
                smtp_user=smtp_user,  # type: ignore[arg-type]
                smtp_password=smtp_password,  # type: ignore[arg-type]
                from_email=from_email,  # type: ignore[arg-type]
                use_tls=smtp_port == 587,
            )
            if success:
                msg.sent = True
                sent_count += 1
        console.print(f"[green]Sent {sent_count}/{len(messages)} emails.[/green]")

    # Export
    content = outreach_to_csv(messages) if out_fmt == "csv" else outreach_to_json(messages)
    write_output(content, output)
    if output:
        console.print(f"[green]Wrote {len(messages)} outreach drafts to {output}[/green]")
    else:
        console.print(f"\n[green]Generated {len(messages)} outreach emails.[/green]")


if __name__ == "__main__":
    cli()

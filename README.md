# lead-enrich

Turn a list of company names into enriched, scored leads — then generate personalized outreach emails and send them.

**lead-enrich** is a CLI tool and Python library that researches companies on the web, uses Claude to extract structured profiles, scores each lead against your ideal customer profile (ICP), and generates personalized outreach emails ready to send via Gmail/SMTP.

## Features

- **Input flexibility** — CSV, JSON, or command-line company names/domains
- **Web research** — Scrapes homepage and about pages automatically
- **AI enrichment** — Claude extracts company description, industry, size, tech stack, contacts, and more
- **ICP scoring** — Score each lead 0-100 against your ideal customer profile with reasoning
- **AI outreach generation** — Claude writes personalized cold emails based on each company's profile
- **Email sending** — Send outreach via Gmail/SMTP with one command, or export as draft CSV
- **Batch processing** — Process lists of companies with progress bars
- **Multi-format output** — JSON or CSV, stdout or file

## Installation

```bash
pip install -e .
```

Requires Python 3.11+ and an [Anthropic API key](https://console.anthropic.com/).

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

## Quick Start

```bash
# Enrich a single company
lead-enrich research "Stripe"

# Enrich from a CSV file
lead-enrich enrich leads.csv --output enriched.json

# Enrich with ICP scoring
lead-enrich enrich leads.csv \
  --icp "B2B SaaS, 50-500 employees, uses Python" \
  --output scored.csv

# Research multiple domains
lead-enrich research stripe.com linear.app notion.so --format csv

# Full pipeline: enrich → score → generate outreach emails
lead-enrich outreach leads.csv \
  --icp "B2B SaaS, 50-500 employees, uses Python" \
  --sender-name "Edgar" \
  --sender-title "AI Automation Engineer" \
  --value-prop "I build custom AI pipelines that cut manual work by 80%" \
  --output drafts.csv

# Generate and send via Gmail
lead-enrich outreach leads.csv \
  --icp icp_config.yaml \
  --sender-name "Edgar" \
  --sender-title "AI Automation Engineer" \
  --value-prop "Custom AI automation pipelines" \
  --min-score 80 --send

# Verbose mode with progress
lead-enrich enrich leads.csv --verbose --output results.json
```

## Input Format

### CSV

Any CSV file with a `company_name`, `company`, or `name` column. Optionally include a `domain`, `website`, or `url` column.

```csv
company_name,domain
Stripe,stripe.com
Linear,linear.app
Notion,
```

### JSON

A JSON array of objects with the same keys:

```json
[
  {"company_name": "Stripe", "domain": "stripe.com"},
  {"company_name": "Linear"}
]
```

## ICP Configuration

### Free-text

```bash
lead-enrich enrich leads.csv --icp "B2B SaaS, 50-500 employees, uses Python"
```

### YAML file

Create a YAML config for more detailed ICP criteria:

```yaml
description: >
  Growth-stage B2B SaaS companies building developer tools

industry:
  - SaaS
  - Developer Tools

min_employees: 50
max_employees: 500

preferred_tech:
  - Python
  - TypeScript
  - Go

preferred_locations:
  - United States
  - Europe

notes: >
  Bonus points for open-source presence.
```

```bash
lead-enrich enrich leads.csv --icp icp_config.yaml --output scored.json
```

See [`examples/icp_config.yaml`](examples/icp_config.yaml) for a complete example.

## CLI Reference

### `lead-enrich research`

Research one or more companies by name or domain.

```
lead-enrich research [OPTIONS] COMPANIES...

Options:
  --format [json|csv]   Output format (default: json)
  -o, --output PATH     Output file (default: stdout)
  --model TEXT           Claude model (default: claude-sonnet-4-20250514)
  --api-key TEXT         Anthropic API key (or set ANTHROPIC_API_KEY)
  -v, --verbose          Verbose logging
```

### `lead-enrich enrich`

Enrich companies from a CSV or JSON file, optionally scoring against an ICP.

```
lead-enrich enrich [OPTIONS] INPUT_FILE

Options:
  -o, --output PATH     Output file (default: stdout)
  --format [json|csv]   Output format (auto-detected from filename)
  --icp TEXT            ICP description or path to YAML file
  --model TEXT          Claude model (default: claude-sonnet-4-20250514)
  --api-key TEXT        Anthropic API key (or set ANTHROPIC_API_KEY)
  -v, --verbose          Verbose logging
```

### `lead-enrich outreach`

Full pipeline: enrich companies, score against ICP, generate personalized outreach emails, and optionally send via SMTP.

```
lead-enrich outreach [OPTIONS] INPUT_FILE

Options:
  --icp TEXT            ICP description or path to YAML file (required)
  --sender-name TEXT    Your name (required)
  --sender-title TEXT   Your title/company (required)
  --value-prop TEXT     Your value proposition (required)
  --cta TEXT            Call to action (default: "Would you be open to a
                        quick 15-minute call this week?")
  --tone TEXT           Email tone (e.g., 'friendly', 'professional')
  --min-score INT       Minimum ICP fit score (default: 70)
  -o, --output PATH    Output file (default: stdout)
  --format [json|csv]  Output format
  --send               Send emails via SMTP (requires SMTP env vars)
  --smtp-host TEXT     SMTP host (default: smtp.gmail.com, or SMTP_HOST)
  --smtp-port INT      SMTP port (default: 587, or SMTP_PORT)
  --smtp-user TEXT     SMTP username (or SMTP_USER)
  --smtp-password TEXT SMTP password (or SMTP_PASSWORD)
  --from-email TEXT    Sender email (or FROM_EMAIL)
  --model TEXT         Claude model
  --api-key TEXT       Anthropic API key
  -v, --verbose         Verbose logging
```

#### SMTP Setup (Gmail)

1. Enable 2-Factor Authentication on your Google account
2. Generate an [App Password](https://myaccount.google.com/apppasswords)
3. Set environment variables:

```bash
export SMTP_USER="you@gmail.com"
export SMTP_PASSWORD="your-app-password"
export FROM_EMAIL="you@gmail.com"
```

## Python API

Use lead-enrich as a library:

```python
import asyncio
from lead_enrich.researcher import scrape_company
from lead_enrich.enricher import enrich_company
from lead_enrich.scorer import score_lead, load_icp_from_string

# Scrape a company website
scraped = asyncio.run(scrape_company("stripe.com"))

# Enrich with Claude
profile = enrich_company(scraped, "Stripe")
print(profile.name, profile.industry, profile.tech_stack)

# Score against ICP
icp = load_icp_from_string("B2B SaaS, 50-500 employees")
lead = score_lead(profile, icp)
print(f"Score: {lead.fit_score}/100 - {lead.fit_reasoning}")

# Generate outreach email
from lead_enrich.models import OutreachConfig
from lead_enrich.outreach import generate_outreach

config = OutreachConfig(
    sender_name="Edgar",
    sender_title="AI Automation Engineer",
    value_proposition="I build AI pipelines that save 10+ hours/week",
    call_to_action="Quick 15-min call this week?",
)
msg = generate_outreach(lead, config)
print(f"Subject: {msg.subject}")
print(f"Body:\n{msg.body}")
```

## Output

### JSON (default)

```json
{
  "company": {
    "name": "Stripe",
    "domain": "stripe.com",
    "description": "Financial infrastructure for the internet.",
    "industry": "Fintech",
    "company_size": "1001-5000 employees",
    "tech_stack": ["Ruby", "Go", "React"],
    "key_services": ["Payments", "Billing", "Connect"]
  },
  "fit_score": 92,
  "fit_reasoning": "Strong B2B SaaS fit with modern tech stack.",
  "enrichment_source": "website",
  "enriched_at": "2026-03-24T12:00:00+00:00"
}
```

See [`examples/output_sample.json`](examples/output_sample.json) for full output.

## Architecture

```
Input (CSV/JSON/CLI args)
  |
  v
Researcher (httpx + BeautifulSoup)
  |  - Resolves domain from company name
  |  - Fetches homepage + /about page
  |  - Cleans HTML to plain text
  v
Enricher (Claude API)
  |  - Sends scraped text to Claude
  |  - Extracts structured CompanyProfile
  v
Scorer (Claude API)
  |  - Scores profile against ICP
  |  - Returns 0-100 score + reasoning
  v
Outreach Generator (Claude API, optional)
  |  - Filters leads by minimum fit score
  |  - Generates personalized email per lead
  |  - Subject line + body tailored to company
  v
Sender (SMTP, optional)
  |  - Sends via Gmail/SMTP
  |  - Or exports as draft CSV/JSON
  v
Output file or stdout
```

## Rate Limiting

- Web scraping: bounded to 5 concurrent requests by default
- Claude API: calls are sequential to respect API rate limits
- For large lists (100+ companies), expect ~2-3 seconds per company

## Development

```bash
# Install with dev dependencies
pip install -e ".[dev]"

# Run tests
pytest -v

# Lint
ruff check src/ tests/
```

## n8n Integration

This tool integrates with [n8n](https://n8n.io) for workflow automation. See the [`n8n/`](./n8n/) directory for importable workflow templates.

For a complete collection of n8n AI workflow templates, see [n8n-ai-workflows](https://github.com/dom-ran/n8n-ai-workflows).

## License

MIT

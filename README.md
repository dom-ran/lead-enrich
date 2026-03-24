# lead-enrich

Turn a list of company names into enriched, scored leads in minutes.

**lead-enrich** is a CLI tool and Python library that researches companies on the web, uses Claude to extract structured profiles, and scores each lead against your ideal customer profile (ICP).

## Features

- **Input flexibility** — CSV, JSON, or command-line company names/domains
- **Web research** — Scrapes homepage and about pages automatically
- **AI enrichment** — Claude extracts company description, industry, size, tech stack, contacts, and more
- **ICP scoring** — Score each lead 0-100 against your ideal customer profile with reasoning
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
Scorer (Claude API, optional)
  |  - Scores profile against ICP
  |  - Returns 0-100 score + reasoning
  v
Exporter (JSON / CSV)
  |  - Formats and writes output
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

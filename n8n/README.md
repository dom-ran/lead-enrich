# n8n Integration

## Using lead-enrich with n8n

### Workflow: Google Sheets → lead-enrich → Enriched Sheet

**What it does:**
1. Watches a Google Sheet for new company entries
2. Calls lead-enrich to research and score each company
3. Writes enriched data back to the sheet
4. Alerts via Slack for high-score leads (>80)

### Setup
1. Install lead-enrich: `pip install -e .`
2. Import `workflow.json` into n8n
3. Set up your Google Sheet with a "Company" column
4. Configure ICP in the workflow settings

### Alternative: Direct Claude API
See `../../../n8n-ai-workflows/workflows/02-lead-enrichment-pipeline/` for a pure n8n version.

# Probate Lead Engine

Harris County TX probate lead generation engine for wholesale real estate investing.

Monitors probate court filings, cross-references with property records, and produces actionable leads.

## Architecture

```
[County Clerk Portal] --> [Probate Scraper (Jina/Spider)] --> SQLite
[HCAD PDATA Bulk]     --> [Property Loader]                --> SQLite
                                                               |
                           [Matching Engine (rapidfuzz)]  <----+
                                                               |
                           [Export (CSV/JSON)]            <----+
                           [Enrichment Plugins]           <----+
```

## Quick Start

```bash
# Install
cd projects/probate-lead-engine
pip install -e .

# Configure
cp .env.example .env
# Edit .env with your Jina/Spider API keys

# Initialize database
probate-engine init

# Load HCAD property data (~500K+ records, downloads ~200MB)
probate-engine load-hcad

# Scrape recent probate filings
probate-engine scrape --days 30

# Match probate decedents to property records
probate-engine match --threshold 85

# Export leads
probate-engine export --format csv --min-confidence 85 --min-value 50000

# Or run the full pipeline at once
probate-engine pipeline --days 30

# View summary stats
probate-engine summary
```

## Commands

| Command | Description |
|---------|-------------|
| `init` | Create database tables and indexes |
| `load-hcad` | Download and import HCAD property data |
| `scrape` | Scrape probate filings from County Clerk |
| `match` | Cross-reference probate decedents with property owners |
| `export` | Export leads to CSV or JSON |
| `summary` | Show database statistics |
| `enrich` | Run enrichment plugins (skip trace, obituary, tax) |
| `pipeline` | Run scrape -> match -> export in sequence |

## Enrichment Plugins

Add new data sources by subclassing `Enricher`:

```python
from probate_engine.enrichment.base import Enricher, EnrichmentResult, register_enricher

@register_enricher
class MyEnricher(Enricher):
    name = "my_source"
    requires_api_key = True
    rate_limit_per_second = 2.0

    def enrich(self, lead: dict) -> EnrichmentResult:
        # Call your API here
        return EnrichmentResult(source=self.name, data={...})
```

Available stubs (implement when ready):
- `skip_trace` — Tracerfy API ($0.02/record)
- `obituary_search` — Google CSE for obituaries
- `tax_delinquency` — Harris County tax records

## Data Sources

| Source | Type | Cost | URL |
|--------|------|------|-----|
| Harris County Clerk | Web scrape | Free | cclerk.hctx.net |
| HCAD PDATA | Bulk download | Free | hcad.org/pdata |
| Tracerfy | REST API | $0.02/rec | tracerfy.com |
| BatchData | REST API | $0.01/rec | batchdata.io |

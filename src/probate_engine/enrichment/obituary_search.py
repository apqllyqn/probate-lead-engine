"""Obituary search enrichment — stub for pre-probate lead identification.

Potential sources:
- Google Custom Search API (~$5/1000 queries)
- Legacy.com (TOS prohibits scraping; consider licensing)
- Dignity Memorial (lighter protections)
- Local newspaper RSS feeds

To activate: implement and set appropriate API keys in .env
"""

from probate_engine.enrichment.base import Enricher, EnrichmentResult, register_enricher


@register_enricher
class ObituarySearchEnricher(Enricher):
    """Search obituaries for additional decedent/family information."""

    name = "obituary_search"
    requires_api_key = True
    rate_limit_per_second = 1.0

    def enrich(self, lead: dict) -> EnrichmentResult:
        """TODO: Implement obituary search.

        Expected flow:
        1. Search Google CSE for "{decedent_name} obituary Houston Texas"
        2. Parse obituary text for: surviving family, funeral home, age, city
        3. Extract heir names for skip tracing
        """
        return EnrichmentResult(
            source=self.name,
            data={"status": "stub", "message": "Configure obituary search API to enable"},
            success=False,
            error="Not implemented",
        )

"""Skip tracing enrichment — stub for Tracerfy API integration.

Tracerfy API: https://www.tracerfy.com/skip-tracing-api
Rate: ~$0.02/record, REST API, webhook support, DNC scrubbing

To activate: set TRACERFY_API_KEY in .env and run:
  probate-engine enrich --source skip_trace
"""

from probate_engine.enrichment.base import Enricher, EnrichmentResult, register_enricher


@register_enricher
class SkipTraceEnricher(Enricher):
    """Skip trace personal representatives via Tracerfy API."""

    name = "skip_trace"
    requires_api_key = True
    rate_limit_per_second = 2.0

    def enrich(self, lead: dict) -> EnrichmentResult:
        """TODO: Implement Tracerfy API call.

        Expected flow:
        1. POST to https://api.tracerfy.com/trace/ with name + address
        2. Response includes: phone numbers, emails, relatives, aliases
        3. Store results for outreach use
        """
        # Stub — return empty result until API key is configured
        return EnrichmentResult(
            source=self.name,
            data={"status": "stub", "message": "Configure TRACERFY_API_KEY to enable"},
            success=False,
            error="Not implemented — waiting for API key",
        )

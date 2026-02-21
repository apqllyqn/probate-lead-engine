"""Tax delinquency enrichment — stub for cross-referencing with tax data.

Harris County tax delinquency data can be obtained from:
- Harris County Tax Office (tax.co.harris.tx.us)
- TaxNetUSA API (taxnetusa.com)
- PropStream

Properties in probate + tax delinquent = highest motivation signal.
"""

from probate_engine.enrichment.base import Enricher, EnrichmentResult, register_enricher


@register_enricher
class TaxDelinquencyEnricher(Enricher):
    """Check if a property has delinquent taxes."""

    name = "tax_delinquency"
    requires_api_key = False
    rate_limit_per_second = 1.0

    def enrich(self, lead: dict) -> EnrichmentResult:
        """TODO: Implement tax delinquency lookup.

        Expected flow:
        1. Query Harris County tax records by account number
        2. Check for delinquent status, years delinquent, amount owed
        3. Flag approaching tax sale dates
        """
        return EnrichmentResult(
            source=self.name,
            data={"status": "stub", "message": "Tax delinquency check not yet implemented"},
            success=False,
            error="Not implemented",
        )

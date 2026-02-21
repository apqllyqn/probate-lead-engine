"""Enrichment protocol — base class for all enrichment data sources.

To add a new enrichment source:
1. Create a new file in enrichment/ (e.g., tracerfy.py)
2. Subclass Enricher and implement enrich()
3. Register in ENRICHERS dict below
"""

import json
import sqlite3
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass
class EnrichmentResult:
    """Result from an enrichment source."""
    source: str
    data: dict
    success: bool = True
    error: str | None = None


class Enricher(ABC):
    """Base class for enrichment data sources."""

    name: str = "base"
    requires_api_key: bool = False
    rate_limit_per_second: float = 5.0  # max requests/sec

    def __init__(self, api_key: str = ""):
        self.api_key = api_key
        self._last_call_time = 0.0

    def _respect_rate_limit(self):
        """Sleep if needed to respect rate limits."""
        if self.rate_limit_per_second <= 0:
            return
        min_interval = 1.0 / self.rate_limit_per_second
        elapsed = time.time() - self._last_call_time
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
        self._last_call_time = time.time()

    @abstractmethod
    def enrich(self, lead: dict) -> EnrichmentResult:
        """Enrich a single lead with additional data.

        Args:
            lead: Dict with lead fields (personal_rep_name, site_address,
                  decedent_name, etc.)

        Returns:
            EnrichmentResult with enriched data.
        """
        ...

    def enrich_batch(self, leads: list[dict]) -> list[EnrichmentResult]:
        """Enrich multiple leads. Override for batch API support."""
        results = []
        for lead in leads:
            self._respect_rate_limit()
            try:
                result = self.enrich(lead)
            except Exception as e:
                result = EnrichmentResult(
                    source=self.name,
                    data={},
                    success=False,
                    error=str(e),
                )
            results.append(result)
        return results


def save_enrichment(conn: sqlite3.Connection, lead_id: int,
                    result: EnrichmentResult) -> None:
    """Save an enrichment result to the database."""
    conn.execute("""
        INSERT INTO enrichment_results (lead_id, source, data_json)
        VALUES (?, ?, ?)
    """, (lead_id, result.source, json.dumps(result.data)))
    conn.commit()


# Registry of available enrichers — add new ones here
ENRICHERS: dict[str, type[Enricher]] = {}


def register_enricher(cls: type[Enricher]) -> type[Enricher]:
    """Decorator to register an enricher class."""
    ENRICHERS[cls.name] = cls
    return cls

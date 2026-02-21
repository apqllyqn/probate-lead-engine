"""People search enrichment via Spider.cloud + CyberBackgroundChecks.

Uses Spider.cloud's scrape API to render CyberBackgroundChecks pages
(bypasses CloudFlare), then parses addresses and phone numbers from
the returned markdown.

Cost: ~$0.0004 per request via Spider.cloud.
"""

import json
import re
from urllib.parse import quote

import httpx

from probate_engine.config import SPIDER_API_KEY
from probate_engine.enrichment.base import (
    Enricher,
    EnrichmentResult,
    register_enricher,
)

_SPIDER_SCRAPE_URL = "https://api.spider.cloud/scrape"
_CBC_BASE = "https://www.cyberbackgroundchecks.com/people"

# CBC markdown uses: [ADDRESS](url) inside "Lives at" / "Used to live" sections
# Address format: "350 W 57th St UNIT 14DG, New York, NY 10019 3758"
# Note: zip has SPACE instead of dash (10019 3758 not 10019-3758)
_CBC_ADDR_RE = re.compile(
    r"\[(\d{1,6}\s+[A-Za-z0-9\s.#]+"
    r"(?:St|Ave|Blvd|Dr|Ln|Ct|Rd|Way|Cir|Pl|Pkwy|Hwy|Loop|Trail|Trl|Ter|Pt)"
    r"[^,\]\n]*,\s*[A-Za-z\s]+,\s*[A-Z]{2}\s+\d{5}(?:[\s-]\d{4})?)\]",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(r"\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}")


def _format_name_for_url(name: str) -> str:
    """Format a probate name for CyberBackgroundChecks URL.

    Probate names: "JOHN DOE SMITH JR" or "Smith, John Doe"
    CBC expects URL: /people/john-smith/houston-tx (first-last, lowercase)
    """
    # Strip suffixes
    name = re.sub(
        r"\b(JR|SR|II|III|IV|ESQ|ATTY)\b\.?", "", name, flags=re.IGNORECASE
    )
    name = name.strip().strip(",").strip()

    # Handle "LAST, FIRST MIDDLE" format
    if "," in name:
        parts = name.split(",", 1)
        name = parts[1].strip() + " " + parts[0].strip()

    tokens = name.split()
    if not tokens:
        return ""

    # First + last only (skip middle names for better matching)
    if len(tokens) >= 2:
        first = tokens[0].lower()
        last = tokens[-1].lower()
        return f"{first}-{last}"
    return tokens[0].lower()


def _extract_person(text: str) -> dict | None:
    """Extract address/phone/age data from a chunk of CBC markdown."""
    # Current address: "Lives at" section
    lives_match = re.search(r"Lives at\s*\n\[([^\]]+)\]", text)
    current = lives_match.group(1).strip() if lives_match else ""

    # Previous addresses: "Used to live" section
    used_to_section = re.search(
        r"Used to live\s*\n(.*?)(?=##|\Z)", text, re.DOTALL
    )
    previous = []
    if used_to_section:
        previous = re.findall(
            r"\[(\d{1,6}[^\]]+)\]", used_to_section.group(1)
        )[:5]

    # Phones: "Phones" section (runs until next ## or end)
    phones_section = re.search(r"Phones\s*\n(.*?)(?=##|\Z)", text, re.DOTALL)
    phones = []
    if phones_section:
        raw_phones = _PHONE_RE.findall(phones_section.group(1))
        # Deduplicate by digits (CBC lists both "(713) 555-1234" and "713-555-1234")
        seen_digits = set()
        for p in raw_phones:
            digits = re.sub(r"\D", "", p)
            if digits not in seen_digits:
                seen_digits.add(digits)
                phones.append(p)
            if len(phones) >= 5:
                break

    # Age
    age_match = re.search(r"Age:\s*\n?(\d{2,3}|Deceased)", text)
    age = age_match.group(1) if age_match else ""

    if current or phones:
        return {
            "current_address": current,
            "phone_numbers": phones,
            "previous_addresses": previous,
            "age": age,
        }
    return None


def _parse_markdown(md: str) -> list[dict]:
    """Parse CBC markdown for person records.

    CBC markdown has sections separated by "## **" but sections belong to
    the SAME person (name, lives-at, phones are all separate ## blocks).
    Person boundaries are identified by the name+age pattern that starts
    each person's data.
    """
    # Find person boundaries: name line followed by "Age:" line
    # Each person starts with: ## \n**\n{Name}\nAge:\n{age}
    person_starts = [
        m.start() for m in re.finditer(
            r"##\s*\n?\*\*\s*\n[A-Z][a-zA-Z\s'-]+\nAge:", md
        )
    ]

    results = []

    if person_starts:
        # Split at actual person boundaries
        for i, start in enumerate(person_starts[:5]):
            end = person_starts[i + 1] if i + 1 < len(person_starts) else len(md)
            person = _extract_person(md[start:end])
            if person:
                results.append(person)
    else:
        # No person boundaries found — parse entire content as one block
        person = _extract_person(md)
        if person:
            results.append(person)

    # Fallback: generic regex if structured parsing found nothing
    if not results:
        addrs = _CBC_ADDR_RE.findall(md)
        phones = _PHONE_RE.findall(md)
        if addrs or phones:
            results.append({
                "current_address": addrs[0].strip() if addrs else "",
                "phone_numbers": list(dict.fromkeys(phones))[:5],
                "previous_addresses": [a.strip() for a in addrs[1:6]],
                "age": "",
            })

    return results


@register_enricher
class PeopleSearchEnricher(Enricher):
    """Look up PR/applicant addresses via CyberBackgroundChecks + Spider.cloud."""

    name = "people_search"
    requires_api_key = False  # Uses SPIDER_API_KEY from config
    rate_limit_per_second = 0  # parallel ThreadPool handles concurrency

    def enrich(self, lead: dict) -> EnrichmentResult:
        """Look up the personal representative on CyberBackgroundChecks."""
        raw_name = (lead.get("personal_rep_name") or "").strip()
        if not raw_name:
            raw_name = (lead.get("applicant_name") or "").strip()
        if not raw_name:
            return EnrichmentResult(
                source=self.name, data={}, success=False,
                error="No PR or applicant name available",
            )

        name_slug = _format_name_for_url(raw_name)
        if not name_slug:
            return EnrichmentResult(
                source=self.name, data={}, success=False,
                error=f"Could not parse name: {raw_name}",
            )

        url = f"{_CBC_BASE}/{quote(name_slug, safe='-')}/houston-tx"

        if not SPIDER_API_KEY:
            return EnrichmentResult(
                source=self.name, data={"name_searched": raw_name},
                success=False, error="SPIDER_API_KEY not configured",
            )

        results = self._scrape_via_spider(url)

        if not results:
            return EnrichmentResult(
                source=self.name,
                data={"name_searched": raw_name, "source_url": url},
                success=False,
                error="No results found",
            )

        top = results[0]
        return EnrichmentResult(
            source=self.name,
            data={
                "name_searched": raw_name,
                "current_address": top.get("current_address", ""),
                "phone_numbers": top.get("phone_numbers", []),
                "previous_addresses": top.get("previous_addresses", []),
                "age": top.get("age", ""),
                "source_url": url,
            },
            success=bool(top.get("current_address") or top.get("phone_numbers")),
        )

    def _scrape_via_spider(self, url: str, max_retries: int = 3) -> list[dict]:
        """Use Spider.cloud to render and extract from CBC.

        Retries up to max_retries times since Spider/CBC intermittently
        blocks with CloudFlare.
        """
        import time

        for attempt in range(max_retries):
            try:
                with httpx.Client(timeout=30) as client:
                    resp = client.post(
                        _SPIDER_SCRAPE_URL,
                        json={"url": url, "return_format": "markdown"},
                        headers={
                            "Authorization": f"Bearer {SPIDER_API_KEY}",
                            "Content-Type": "application/json",
                        },
                    )
                    if resp.status_code != 200:
                        if attempt < max_retries - 1:
                            time.sleep(2 * (attempt + 1))
                            continue
                        return []

                    data = resp.json()
                    if not data or not isinstance(data, list):
                        return []

                    # Check for Spider-level errors
                    error = data[0].get("error", "")
                    content = data[0].get("content", "")

                    if error or not content:
                        if attempt < max_retries - 1:
                            time.sleep(2 * (attempt + 1))
                            continue
                        return []

                    # Check for CloudFlare blocks
                    lower = content.lower()
                    if any(k in lower for k in
                           ["captcha", "blocked", "forbidden",
                            "attention required", "cloudflare"]):
                        if attempt < max_retries - 1:
                            time.sleep(2 * (attempt + 1))
                            continue
                        return []

                    return _parse_markdown(content)
            except (httpx.HTTPError, json.JSONDecodeError,
                    KeyError, IndexError):
                if attempt < max_retries - 1:
                    time.sleep(2 * (attempt + 1))
                    continue
                return []

        return []

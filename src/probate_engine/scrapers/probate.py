"""Harris County Clerk probate filing scraper.

Scrapes probate case data from the County Clerk's online portal.
Uses direct HTTP with ASP.NET ViewState handling (primary),
with Jina/Spider as fallbacks for rendered content.

Supports parallel scraping via asyncio + httpx.AsyncClient for
~5x speedup over sequential A-Z iteration.

Portal: https://www.cclerk.hctx.net/applications/websearch/CourtSearch.aspx?CaseType=Probate
"""

import asyncio
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from html.parser import HTMLParser

import httpx

from probate_engine.config import (
    HC_CLERK_PROBATE_URL,
    JINA_API_KEY,
    SCRAPE_DELAY_SECONDS,
    SCRAPE_MAX_RETRIES,
    SPIDER_API_KEY,
)
from probate_engine.db import get_connection, init_db
from probate_engine.names import normalize_name

# Max concurrent letter searches (each gets its own ViewState)
SCRAPE_CONCURRENCY = 6

_UA_HEADER = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)


@dataclass
class ProbateCase:
    """A single probate case extracted from court records."""
    case_number: str
    court: str = ""
    case_type: str = ""
    decedent_name: str = ""
    decedent_normalized: str = ""
    date_of_death: str = ""
    applicant_name: str = ""
    personal_rep_name: str = ""
    attorney_name: str = ""
    filing_date: str = ""
    case_status: str = ""
    source: str = "county_clerk"


class ASPFormParser(HTMLParser):
    """Extract ASP.NET hidden form fields (ViewState, etc.)."""

    def __init__(self):
        super().__init__()
        self.hidden_fields: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        if tag == "input":
            attr_dict = dict(attrs)
            if attr_dict.get("type") == "hidden" and attr_dict.get("name"):
                self.hidden_fields[attr_dict["name"]] = attr_dict.get("value", "")


class ResultTableParser(HTMLParser):
    """Parse the ListView results table from the County Clerk portal.

    The portal uses an ASP.NET ListView (not GridView), rendering
    results in a <table id="...itemPlaceholderContainer..."> with
    columns: Case No | Status | File Date | Role | Name | Style
    """

    def __init__(self):
        super().__init__()
        self.in_table = False
        self.in_header = False
        self.in_row = False
        self.in_cell = False
        self.current_row: list[str] = []
        self.rows: list[list[str]] = []
        self.current_text = ""
        self.table_id = ""

    def handle_starttag(self, tag, attrs):
        attr_dict = dict(attrs)
        if tag == "table":
            tid = attr_dict.get("id", "")
            # Match ListView table: itemPlaceholderContainer, or classic GridView
            if any(k in tid.lower() for k in
                   ("itemplaceholder", "listview", "grid", "gv", "result")):
                self.in_table = True
                self.table_id = tid
        if self.in_table:
            if tag == "thead":
                self.in_header = True
            elif tag == "tr":
                self.in_row = True
                self.current_row = []
            elif tag in ("td", "th"):
                self.in_cell = True
                self.current_text = ""

    def handle_endtag(self, tag):
        if self.in_table:
            if tag in ("td", "th") and self.in_cell:
                self.current_row.append(self.current_text.strip())
                self.in_cell = False
            elif tag == "tr" and self.in_row:
                if self.current_row:
                    self.rows.append(self.current_row)
                self.in_row = False
            elif tag == "thead":
                self.in_header = False
            elif tag == "table":
                self.in_table = False

    def handle_data(self, data):
        if self.in_cell:
            self.current_text += data


def parse_results_html(html: str) -> list[ProbateCase]:
    """Parse probate cases from the County Clerk's HTML results page.

    The portal uses an ASP.NET ListView with nested tables in the
    header that break simple HTMLParser-based approaches.  Instead we
    use regex on the highly consistent element-ID pattern:

      ctrl{N}_lbtnCaseNumber  -> case number
      ctrl{N}_Label1          -> status
      (plain td)              -> file date  (MM/DD/YYYY)
      ctrl{N}_lblRole         -> role (Deceased, Applicant, Attorney ...)
      ctrl{N}_btnSelect       -> party name
      ctrl{N}_lblStyle        -> case style / description

    Multiple rows share a case number with different roles; we merge
    them into a single ProbateCase.
    """
    case_map: dict[str, ProbateCase] = {}

    # Each data row block starts with lbtnCaseNumber and ends at the
    # next ctrl block or table close.  Capture one row at a time.
    row_re = re.compile(
        r'ctrl(\d+)_lbtnCaseNumber[^>]*>(\d{4,7})</a>'   # case number
        r'.*?'
        r'ctrl\1_Label1[^>]*>([^<]*)</span>'              # status
        r'.*?'
        r'(\d{1,2}/\d{1,2}/\d{4})'                       # file date
        r'.*?'
        r'ctrl\1_lblRole[^>]*>([^<]*)</span>'             # role
        r'.*?'
        r'ctrl\1_btnSelect[^>]*>([^<]*)</a>'              # name
        r'.*?'
        r'ctrl\1_lblStyle[^>]*>([^<]*)</span>',           # style
        re.DOTALL,
    )

    for m in row_re.finditer(html):
        case_num = m.group(2).strip()
        status = m.group(3).strip()
        file_date = m.group(4).strip()
        role = m.group(5).strip().lower()
        name = m.group(6).strip()
        style = m.group(7).strip()

        if case_num not in case_map:
            case_map[case_num] = ProbateCase(
                case_number=case_num,
                case_status=status,
                filing_date=file_date,
                case_type=style,
            )

        pc = case_map[case_num]

        # Assign name by role
        if "deceased" in role or "decedent" in role:
            pc.decedent_name = name
            pc.decedent_normalized = normalize_name(name)
        elif "applicant" in role or "petitioner" in role:
            pc.applicant_name = name
        elif any(k in role for k in ("personal", "representative",
                                      "executor", "administrator")):
            pc.personal_rep_name = name
        elif "attorney" in role:
            pc.attorney_name = name

    # Fill in decedent name from style when the Deceased row wasn't
    # in the search results (happens when searching by applicant name)
    for pc in case_map.values():
        if not pc.decedent_name and pc.case_type:
            m = re.search(
                r'ESTATE\s+OF:?\s*(.+?)\s*,?\s*DECEASED',
                pc.case_type, re.IGNORECASE,
            )
            if m:
                pc.decedent_name = m.group(1).strip().rstrip(",")
                pc.decedent_normalized = normalize_name(pc.decedent_name)

    cases = list(case_map.values())

    # Fallback: less structured regex
    if not cases:
        cases = _regex_extract_cases(html)

    return cases


def _regex_extract_cases(html: str) -> list[ProbateCase]:
    """Fallback: extract cases using regex on raw HTML.

    Looks for the ListView row pattern:
      <a ...lbtnCaseNumber...>NNNNNN</a> ... <span ...lblRole>Role</span>
    """
    cases_map: dict[str, ProbateCase] = {}

    # Pattern: each data row has a case-number link + role span nearby
    row_pattern = re.compile(
        r'lbtnCaseNumber[^>]*>(\d{4,7})</a>'   # case number
        r'.*?'
        r'(?:Label1[^>]*>([^<]*)</span>)?'      # status
        r'.*?'
        r'(\d{1,2}/\d{1,2}/\d{4})'             # file date
        r'.*?'
        r'lblRole[^>]*>([^<]*)</span>'          # role
        r'.*?'
        r'lblName[^>]*>([^<]*)</span>',         # name
        re.DOTALL | re.IGNORECASE,
    )

    for m in row_pattern.finditer(html):
        case_num = m.group(1).strip()
        status = (m.group(2) or "").strip()
        file_date = m.group(3).strip()
        role = m.group(4).strip().lower()
        name = m.group(5).strip()

        if case_num not in cases_map:
            cases_map[case_num] = ProbateCase(
                case_number=case_num,
                case_status=status,
                filing_date=file_date,
            )

        pc = cases_map[case_num]
        if "deceased" in role or "decedent" in role:
            pc.decedent_name = name
            pc.decedent_normalized = normalize_name(name)
        elif "applicant" in role or "petitioner" in role:
            pc.applicant_name = name
        elif "personal" in role or "representative" in role or "executor" in role:
            pc.personal_rep_name = name
        elif "attorney" in role:
            pc.attorney_name = name

    # Simple fallback if the above doesn't match (different markup)
    if not cases_map:
        for m in re.finditer(r'>(\d{5,7})</a>', html):
            case_num = m.group(1)
            if case_num not in cases_map:
                cases_map[case_num] = ProbateCase(case_number=case_num)

    return list(cases_map.values())


def _get_form_fields(html: str) -> dict[str, str]:
    """Extract ASP.NET hidden form fields from HTML."""
    parser = ASPFormParser()
    parser.feed(html)
    return parser.hidden_fields


def _build_form_data(fields: dict[str, str], start_date: str,
                     end_date: str, last_name: str) -> dict[str, str]:
    """Build the POST form data for a probate search."""
    return {
        **fields,
        "ctl00$ContentPlaceHolder1$txtLastName": last_name,
        "ctl00$ContentPlaceHolder1$txtFirstName": "",
        "ctl00$ContentPlaceHolder1$txtMiddleName": "",
        "ctl00$ContentPlaceHolder1$txtFrom2": start_date,
        "ctl00$ContentPlaceHolder1$txtTo2": end_date,
        "ctl00$ContentPlaceHolder1$btnSearch": "Search",
        "ctl00$ContentPlaceHolder1$ddlCourt": "All",
        "ctl00$ContentPlaceHolder1$DropDownListStatus": "-All",
        "ctl00$ContentPlaceHolder1$txtFileNo": "",
        "ctl00$ContentPlaceHolder1$txtFrom": "",
        "ctl00$ContentPlaceHolder1$txtTo": "",
        "ctl00$ContentPlaceHolder1$txtBarNo": "",
        "ctl00$ContentPlaceHolder1$rblPartyType": "Party",
    }


def _dedup_cases(all_cases: list[ProbateCase]) -> list[ProbateCase]:
    """Deduplicate cases by case_number, merging party info."""
    seen: set[str] = set()
    unique: list[ProbateCase] = []
    for case in all_cases:
        if case.case_number not in seen:
            seen.add(case.case_number)
            unique.append(case)
        else:
            # Merge additional party info into existing case
            existing = next(c for c in unique
                            if c.case_number == case.case_number)
            if case.decedent_name and not existing.decedent_name:
                existing.decedent_name = case.decedent_name
                existing.decedent_normalized = case.decedent_normalized
            if case.applicant_name and not existing.applicant_name:
                existing.applicant_name = case.applicant_name
            if case.personal_rep_name and not existing.personal_rep_name:
                existing.personal_rep_name = case.personal_rep_name
            if case.attorney_name and not existing.attorney_name:
                existing.attorney_name = case.attorney_name
    return unique


# ---------------------------------------------------------------------------
# Async scraper (primary — parallel letter searches)
# ---------------------------------------------------------------------------

class AsyncProbateScraper:
    """Async scraper for Harris County Clerk probate filings.

    Uses httpx.AsyncClient with a semaphore to run up to
    SCRAPE_CONCURRENCY letter searches in parallel.  Each letter
    gets its own GET (ViewState) -> POST (search) cycle, so they
    are fully independent.
    """

    def __init__(self, concurrency: int = SCRAPE_CONCURRENCY):
        self.concurrency = concurrency
        self._client: httpx.AsyncClient | None = None
        self._sem: asyncio.Semaphore | None = None

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            timeout=90,
            follow_redirects=True,
            headers={"User-Agent": _UA_HEADER},
        )
        self._sem = asyncio.Semaphore(self.concurrency)
        return self

    async def __aexit__(self, *args):
        if self._client:
            await self._client.aclose()

    async def _search_letter(self, start_date: str, end_date: str,
                             letter: str) -> list[ProbateCase]:
        """Search for a single letter with retries. Runs under semaphore."""
        async with self._sem:
            for attempt in range(SCRAPE_MAX_RETRIES):
                try:
                    # Step 1: GET fresh ViewState
                    resp = await self._client.get(HC_CLERK_PROBATE_URL)
                    if resp.status_code != 200:
                        print(f"  [{letter}] GET failed: {resp.status_code}")
                        await asyncio.sleep(SCRAPE_DELAY_SECONDS * (attempt + 2))
                        continue

                    fields = _get_form_fields(resp.text)
                    if not fields.get("__VIEWSTATE"):
                        print(f"  [{letter}] No ViewState")
                        break

                    await asyncio.sleep(SCRAPE_DELAY_SECONDS)

                    # Step 2: POST the search
                    form_data = _build_form_data(fields, start_date,
                                                 end_date, letter)
                    resp = await self._client.post(
                        HC_CLERK_PROBATE_URL,
                        data=form_data,
                        headers={"Content-Type": "application/x-www-form-urlencoded"},
                    )

                    if resp.status_code != 200:
                        print(f"  [{letter}] POST failed: {resp.status_code}")
                        await asyncio.sleep(SCRAPE_DELAY_SECONDS * (attempt + 2))
                        continue

                    html = resp.text

                    # Check for empty results
                    if "0 Record" in html or "no records" in html.lower():
                        return []

                    cases = parse_results_html(html)
                    if cases:
                        print(f"  [{letter}] {len(cases)} cases")
                        return cases

                    # Got HTML but nothing parsed — retry
                    if attempt < SCRAPE_MAX_RETRIES - 1:
                        await asyncio.sleep(SCRAPE_DELAY_SECONDS * (attempt + 1))

                except httpx.TimeoutException:
                    print(f"  [{letter}] timeout "
                          f"(attempt {attempt + 1}/{SCRAPE_MAX_RETRIES})")
                    await asyncio.sleep(SCRAPE_DELAY_SECONDS * (attempt + 2))
                except httpx.HTTPError as e:
                    print(f"  [{letter}] HTTP error: {e}")
                    await asyncio.sleep(SCRAPE_DELAY_SECONDS * (attempt + 2))

            return []

    async def scrape_date_range(self, start_date: str,
                                end_date: str) -> list[ProbateCase]:
        """Scrape all letters A-Z in parallel, dedup results."""
        letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        tasks = [
            self._search_letter(start_date, end_date, letter)
            for letter in letters
        ]
        results = await asyncio.gather(*tasks)

        all_cases: list[ProbateCase] = []
        for cases in results:
            all_cases.extend(cases)

        return _dedup_cases(all_cases)

    async def scrape_recent(self, days_back: int = 7) -> list[ProbateCase]:
        """Scrape recent probate filings (last N days)."""
        end = datetime.now()
        start = end - timedelta(days=days_back)
        start_str = start.strftime("%m/%d/%Y")
        end_str = end.strftime("%m/%d/%Y")
        print(f"Scraping probate filings from {start_str} to {end_str} "
              f"(parallel, {self.concurrency} concurrent)...")
        return await self.scrape_date_range(start_str, end_str)


# ---------------------------------------------------------------------------
# Sync scraper (fallback)
# ---------------------------------------------------------------------------

class ProbateScraper:
    """Sync scraper for Harris County Clerk probate filings.

    Primary strategy: direct HTTP with ASP.NET ViewState handling.
    Fallback: Jina/Spider for rendered content.

    For parallel scraping, prefer AsyncProbateScraper.
    """

    def __init__(self, jina_key: str = "", spider_key: str = ""):
        self.jina_key = jina_key or JINA_API_KEY
        self.spider_key = spider_key or SPIDER_API_KEY
        self.client = httpx.Client(
            timeout=90,
            follow_redirects=True,
            headers={"User-Agent": _UA_HEADER},
        )

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _search_direct(self, start_date: str, end_date: str,
                       last_name: str = "*") -> str | None:
        """Submit a search using direct HTTP with ViewState."""
        # Step 1: GET the search page to get ViewState
        print("  Fetching search form...")
        resp = self.client.get(HC_CLERK_PROBATE_URL)
        if resp.status_code != 200:
            print(f"  Failed to load search page: {resp.status_code}")
            return None

        fields = _get_form_fields(resp.text)
        if not fields.get("__VIEWSTATE"):
            print("  No ViewState found in form")
            return None

        print(f"  Got ViewState ({len(fields.get('__VIEWSTATE', ''))} chars)")
        time.sleep(SCRAPE_DELAY_SECONDS)

        # Step 2: POST the search form
        form_data = _build_form_data(fields, start_date, end_date, last_name)

        print(f"  Submitting search: last_name={last_name}, "
              f"dates={start_date} to {end_date}")

        resp = self.client.post(
            HC_CLERK_PROBATE_URL,
            data=form_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

        if resp.status_code != 200:
            print(f"  Search POST failed: {resp.status_code}")
            return None

        print(f"  Got response ({len(resp.text)} chars)")
        return resp.text

    def _fetch_with_jina(self, url: str) -> str | None:
        """Use Jina Reader API to extract page content as markdown."""
        if not self.jina_key:
            return None
        try:
            resp = self.client.get(
                f"https://r.jina.ai/{url}",
                headers={
                    "Authorization": f"Bearer {self.jina_key}",
                    "Accept": "text/markdown",
                },
                timeout=30,
            )
            resp.raise_for_status()
            return resp.text
        except httpx.HTTPError as e:
            print(f"  Jina failed: {e}")
            return None

    def scrape_date_range(self, start_date: str, end_date: str) -> list[ProbateCase]:
        """Scrape probate filings for a date range (sequential A-Z)."""
        all_cases: list[ProbateCase] = []

        letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        for letter in letters:
            for attempt in range(SCRAPE_MAX_RETRIES):
                try:
                    html = self._search_direct(start_date, end_date,
                                               last_name=letter)
                except httpx.TimeoutException:
                    print(f"    Letter '{letter}': timeout "
                          f"(attempt {attempt + 1}/{SCRAPE_MAX_RETRIES})")
                    time.sleep(SCRAPE_DELAY_SECONDS * (attempt + 2))
                    # Create a fresh client to avoid stale connections
                    self.client.close()
                    self.client = httpx.Client(
                        timeout=90,
                        follow_redirects=True,
                        headers=self.client.headers,
                    )
                    continue
                except httpx.HTTPError as e:
                    print(f"    Letter '{letter}': HTTP error {e}")
                    time.sleep(SCRAPE_DELAY_SECONDS * (attempt + 2))
                    continue

                if html:
                    cases = parse_results_html(html)
                    if cases:
                        print(f"    Letter '{letter}': {len(cases)} cases")
                        all_cases.extend(cases)
                        break

                    # Check for "0 Record(s)" -- letter has no filings
                    if "0 Record" in html or "no records" in html.lower():
                        break

                    # Got HTML but nothing parsed -- retry
                    if attempt < SCRAPE_MAX_RETRIES - 1:
                        time.sleep(SCRAPE_DELAY_SECONDS * (attempt + 1))
                        continue
                    break
                else:
                    # No response at all -- retry with backoff
                    if attempt < SCRAPE_MAX_RETRIES - 1:
                        time.sleep(SCRAPE_DELAY_SECONDS * (attempt + 2))

            time.sleep(SCRAPE_DELAY_SECONDS)

        return _dedup_cases(all_cases)

    def scrape_recent(self, days_back: int = 7) -> list[ProbateCase]:
        """Scrape recent probate filings (last N days)."""
        end = datetime.now()
        start = end - timedelta(days=days_back)

        start_str = start.strftime("%m/%d/%Y")
        end_str = end.strftime("%m/%d/%Y")

        print(f"Scraping probate filings from {start_str} to {end_str} "
              f"(sequential)...")
        return self.scrape_date_range(start_str, end_str)


# ---------------------------------------------------------------------------
# Pipeline entry points
# ---------------------------------------------------------------------------

def save_cases(conn: sqlite3.Connection, cases: list[ProbateCase]) -> int:
    """Save probate cases to database, skipping duplicates."""
    inserted = 0
    for case in cases:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO probate_cases
                (case_number, court, case_type, decedent_name,
                 decedent_normalized, date_of_death, applicant_name,
                 personal_rep_name, attorney_name, filing_date,
                 case_status, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                case.case_number, case.court, case.case_type,
                case.decedent_name, case.decedent_normalized,
                case.date_of_death, case.applicant_name,
                case.personal_rep_name, case.attorney_name,
                case.filing_date, case.case_status, case.source,
            ))
            inserted += 1
        except sqlite3.IntegrityError:
            pass

    conn.commit()
    return inserted


async def run_scraper_async(days_back: int = 7, db_path=None,
                            concurrency: int = SCRAPE_CONCURRENCY) -> dict:
    """Run the full scrape pipeline using async parallel scraper."""
    conn = get_connection(db_path)
    init_db(conn)

    conn.execute("""
        INSERT INTO scraper_runs
        (source, date_range_start, date_range_end, strategy_used)
        VALUES ('county_clerk', ?, ?, 'async_parallel')
    """, (
        (datetime.now() - timedelta(days=days_back)).isoformat(),
        datetime.now().isoformat(),
    ))
    run_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.commit()

    async with AsyncProbateScraper(concurrency=concurrency) as scraper:
        cases = await scraper.scrape_recent(days_back)

    inserted = save_cases(conn, cases)

    conn.execute("""
        UPDATE scraper_runs
        SET completed_at = datetime('now'),
            status = 'completed',
            records_found = ?
        WHERE id = ?
    """, (len(cases), run_id))
    conn.commit()

    result = {
        "total_scraped": len(cases),
        "new_inserted": inserted,
        "duplicates_skipped": len(cases) - inserted,
    }

    conn.close()
    return result


def run_scraper(days_back: int = 7, db_path=None,
                parallel: bool = True) -> dict:
    """Run the full scrape pipeline.

    Args:
        days_back: Number of days to scrape
        db_path: Path to SQLite database
        parallel: Use async parallel scraper (default True)
    """
    if parallel:
        return asyncio.run(
            run_scraper_async(days_back=days_back, db_path=db_path)
        )

    # Fallback: sequential sync scraper
    conn = get_connection(db_path)
    init_db(conn)

    conn.execute("""
        INSERT INTO scraper_runs (source, date_range_start, date_range_end)
        VALUES ('county_clerk', ?, ?)
    """, (
        (datetime.now() - timedelta(days=days_back)).isoformat(),
        datetime.now().isoformat(),
    ))
    run_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.commit()

    with ProbateScraper() as scraper:
        cases = scraper.scrape_recent(days_back)

    inserted = save_cases(conn, cases)

    conn.execute("""
        UPDATE scraper_runs
        SET completed_at = datetime('now'),
            status = 'completed',
            records_found = ?
        WHERE id = ?
    """, (len(cases), run_id))
    conn.commit()

    result = {
        "total_scraped": len(cases),
        "new_inserted": inserted,
        "duplicates_skipped": len(cases) - inserted,
    }

    conn.close()
    return result

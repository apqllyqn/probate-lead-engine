"""Tests for the probate scraper module."""

import asyncio
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

from probate_engine.scrapers.probate import (
    AsyncProbateScraper,
    ProbateCase,
    ProbateScraper,
    _build_form_data,
    _dedup_cases,
    _get_form_fields,
    parse_results_html,
)


# --- HTML parsing tests ---

SAMPLE_HTML = """
<table id="itemPlaceholderContainer">
<tr>
<td><a id="ctrl0_lbtnCaseNumber" href="#">123456</a></td>
<td><span id="ctrl0_Label1">Pending</span></td>
<td>01/15/2026</td>
<td><span id="ctrl0_lblRole">Deceased</span></td>
<td><a id="ctrl0_btnSelect" href="#">SMITH, JOHN</a></td>
<td><span id="ctrl0_lblStyle">IN THE ESTATE OF: JOHN SMITH, DECEASED</span></td>
</tr>
<tr>
<td><a id="ctrl1_lbtnCaseNumber" href="#">123456</a></td>
<td><span id="ctrl1_Label1">Pending</span></td>
<td>01/15/2026</td>
<td><span id="ctrl1_lblRole">Applicant</span></td>
<td><a id="ctrl1_btnSelect" href="#">DOE, JANE</a></td>
<td><span id="ctrl1_lblStyle">IN THE ESTATE OF: JOHN SMITH, DECEASED</span></td>
</tr>
<tr>
<td><a id="ctrl2_lbtnCaseNumber" href="#">789012</a></td>
<td><span id="ctrl2_Label1">Open</span></td>
<td>01/16/2026</td>
<td><span id="ctrl2_lblRole">Deceased</span></td>
<td><a id="ctrl2_btnSelect" href="#">GARCIA, MARIA</a></td>
<td><span id="ctrl2_lblStyle">IN THE ESTATE OF: MARIA GARCIA, DECEASED</span></td>
</tr>
</table>
"""

EMPTY_HTML = """
<div>0 Record(s) Found</div>
"""


class TestParseResultsHtml:
    def test_parses_cases_from_html(self):
        cases = parse_results_html(SAMPLE_HTML)
        assert len(cases) == 2
        case_nums = {c.case_number for c in cases}
        assert "123456" in case_nums
        assert "789012" in case_nums

    def test_merges_roles_for_same_case(self):
        cases = parse_results_html(SAMPLE_HTML)
        smith_case = next(c for c in cases if c.case_number == "123456")
        assert smith_case.decedent_name == "SMITH, JOHN"
        assert smith_case.applicant_name == "DOE, JANE"

    def test_empty_html_returns_empty(self):
        cases = parse_results_html(EMPTY_HTML)
        assert cases == []


class TestGetFormFields:
    def test_extracts_hidden_fields(self):
        html = """
        <form>
        <input type="hidden" name="__VIEWSTATE" value="abc123" />
        <input type="hidden" name="__EVENTVALIDATION" value="xyz789" />
        <input type="text" name="query" value="test" />
        </form>
        """
        fields = _get_form_fields(html)
        assert fields["__VIEWSTATE"] == "abc123"
        assert fields["__EVENTVALIDATION"] == "xyz789"
        assert "query" not in fields  # Not hidden


class TestBuildFormData:
    def test_includes_all_required_fields(self):
        fields = {"__VIEWSTATE": "abc"}
        data = _build_form_data(fields, "01/01/2026", "01/07/2026", "S")
        assert data["__VIEWSTATE"] == "abc"
        assert data["ctl00$ContentPlaceHolder1$txtLastName"] == "S"
        assert data["ctl00$ContentPlaceHolder1$txtFrom2"] == "01/01/2026"
        assert data["ctl00$ContentPlaceHolder1$txtTo2"] == "01/07/2026"
        assert data["ctl00$ContentPlaceHolder1$btnSearch"] == "Search"


class TestDedupCases:
    def test_dedup_by_case_number(self):
        cases = [
            ProbateCase(case_number="100", decedent_name="SMITH"),
            ProbateCase(case_number="200", decedent_name="DOE"),
            ProbateCase(case_number="100", applicant_name="JONES"),
        ]
        unique = _dedup_cases(cases)
        assert len(unique) == 2

    def test_merges_party_info(self):
        cases = [
            ProbateCase(case_number="100", decedent_name="SMITH"),
            ProbateCase(case_number="100", applicant_name="JONES",
                        attorney_name="LAWYER"),
        ]
        unique = _dedup_cases(cases)
        assert len(unique) == 1
        assert unique[0].decedent_name == "SMITH"
        assert unique[0].applicant_name == "JONES"
        assert unique[0].attorney_name == "LAWYER"

    def test_does_not_overwrite_existing_fields(self):
        cases = [
            ProbateCase(case_number="100", decedent_name="SMITH"),
            ProbateCase(case_number="100", decedent_name="SMYTHE"),
        ]
        unique = _dedup_cases(cases)
        assert unique[0].decedent_name == "SMITH"  # First wins


class TestAsyncProbateScraper:
    def test_scraper_is_async_context_manager(self):
        async def run():
            async with AsyncProbateScraper(concurrency=2) as scraper:
                assert scraper._client is not None
                assert scraper._sem is not None

        asyncio.run(run())

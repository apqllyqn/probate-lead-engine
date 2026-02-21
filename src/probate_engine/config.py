"""Configuration management."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).parent.parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", PROJECT_ROOT / "data"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", PROJECT_ROOT / "output"))
DB_PATH = Path(os.getenv("DB_PATH", DATA_DIR / "probate_leads.db"))

JINA_API_KEY = os.getenv("JINA_API_KEY", "")
SPIDER_API_KEY = os.getenv("SPIDER_API_KEY", "")

SCRAPE_DELAY_SECONDS = float(os.getenv("SCRAPE_DELAY_SECONDS", "2.5"))
SCRAPE_MAX_RETRIES = int(os.getenv("SCRAPE_MAX_RETRIES", "3"))

MATCH_THRESHOLD = int(os.getenv("MATCH_THRESHOLD", "85"))

# HCAD PDATA URLs
HCAD_BASE_URL = "https://hcad.org/pdata"
HCAD_FILES = {
    "real_acct_owner": f"{HCAD_BASE_URL}/pdata-property-downloads.html",
    "building_res": f"{HCAD_BASE_URL}/pdata-property-downloads.html",
}

# Harris County Clerk probate search
HC_CLERK_PROBATE_URL = (
    "https://www.cclerk.hctx.net/applications/websearch/CourtSearch.aspx"
    "?CaseType=Probate"
)

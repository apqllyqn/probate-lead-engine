"""HCAD PDATA bulk file downloader and SQLite importer.

Downloads free bulk property data from Harris County Appraisal District:
  https://hcad.org/pdata/pdata-property-downloads.html

Files are tab-delimited text inside zip archives.
"""

import csv
import io
import re
import sqlite3
import time
import zipfile
from pathlib import Path

import httpx
from tqdm import tqdm

from probate_engine.config import DATA_DIR
from probate_engine.db import get_connection, init_db
from probate_engine.names import normalize_name

# Direct download URLs for HCAD PDATA zip files
# Discovered via /actions/hcad-pdata/default/get-property-downloads API
HCAD_DOWNLOAD_BASE = "https://download.hcad.org/data/CAMA/2025"
HCAD_ZIP_URLS = {
    "Real_acct_owner": f"{HCAD_DOWNLOAD_BASE}/Real_acct_owner.zip",
    "Real_building_land": f"{HCAD_DOWNLOAD_BASE}/Real_building_land.zip",
}

# Field mappings matching actual HCAD PDATA file headers
# real_acct.txt: 71 tab-delimited columns (first row is header)
REAL_ACCT_FIELDS = [
    "acct", "yr",
    # Mailing address (cols 2-8) — tax bill destination
    "mailto", "mail_addr_1", "mail_addr_2",
    "mail_city", "mail_state", "mail_zip", "mail_country",
    "undeliverable",
    # Site address components (cols 10-16)
    "str_pfx", "str_num", "str_num_sfx",
    "str", "str_sfx", "str_sfx_dir", "str_unit",
    # Pre-built site address (cols 17-19)
    "site_addr_1", "site_addr_2", "site_addr_3",
    # Classification (cols 20-31)
    "state_class", "school_dist", "map_facet", "key_map",
    "neighborhood_code", "neighborhood_grp",
    "market_area_1", "market_area_1_dscr",
    "market_area_2", "market_area_2_dscr",
    "econ_area", "econ_bld_class",
    # Admin (cols 32-42)
    "center_code", "yr_impr", "yr_annexed", "splt_dt",
    "dsc_cd", "nxt_bld", "bld_ar", "land_ar",
    "acreage", "cap_acct", "shared_cad",
    # Values (cols 43-57)
    "land_val", "bld_val", "x_features_val", "ag_val",
    "assessed_val", "tot_appr_val", "tot_mkt_val",
    "prior_land_val", "prior_bld_val", "prior_x_features_val",
    "prior_ag_val", "prior_tot_appr_val", "prior_tot_mkt_val",
    "new_construction_val", "tot_rcn_val",
    # Status (cols 58-64)
    "value_status", "noticed", "notice_dt",
    "protested", "certified_date", "rev_dt", "rev_by",
    # Ownership / legal (cols 65-70)
    "new_own_dt", "lgl_1", "lgl_2", "lgl_3", "lgl_4", "jurs",
]

# owners.txt: 5 tab-delimited columns (first row is header)
# NOTE: No address columns — mailing addresses are in real_acct.txt
OWNER_FIELDS = [
    "acct", "ln_num", "name", "aka", "pct_own",
]

# building_res.txt fields (key ones we need)
BUILDING_RES_FIELDS = [
    "acct", "bld_num", "bld_type", "date_erected", "yr_remodel",
    "grade", "cdu_code", "class_cd", "class_structure",
    "external_wall_type", "roof_type", "total_living_area",
    "total_area_main", "pct_complete", "nbr_living_units",
    "nbr_bedrooms", "nbr_full_bath", "nbr_half_bath",
    "nbr_fixtures", "nbr_stories", "heat_type", "ac_type",
    "foundation", "attic_type", "attic_sqft",
]


def _verify_zip(path: Path) -> bool:
    """Check that a zip file can be opened and has no corrupt entries."""
    try:
        with zipfile.ZipFile(path, "r") as zf:
            bad = zf.testzip()
            if bad:
                print(f"  Corrupt entry in zip: {bad}")
                return False
        return True
    except (zipfile.BadZipFile, OSError):
        return False


def _download_with_curl(url: str, dest: Path) -> Path:
    """Use curl -C - as a resilient download fallback for large files."""
    import subprocess
    print(f"  Using curl to download {dest.name}...")
    result = subprocess.run(
        ["curl", "-L", "-C", "-", "--retry", "3", "--retry-delay", "5",
         "-o", str(dest), url],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"curl download failed (exit {result.returncode}): {result.stderr}")
    return dest


def download_file(url: str, dest: Path, timeout: float = 600,
                   max_retries: int = 5) -> Path:
    """Download a file with progress bar, resume-on-failure, and zip verification.

    On connection drop, resumes using HTTP Range header from where
    the previous attempt left off. Falls back to curl -C - after
    exhausting httpx retries (more reliable for 200MB+ files).
    Verifies zip integrity after download.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)

    for attempt in range(max_retries):
        existing_size = dest.stat().st_size if dest.exists() else 0
        headers = {}
        if existing_size > 0:
            headers["Range"] = f"bytes={existing_size}-"
            print(f"  Resuming from {existing_size:,} bytes (attempt {attempt + 1})")

        try:
            with httpx.stream("GET", url, follow_redirects=True,
                              timeout=timeout, headers=headers) as resp:
                # 206 = partial content (resume worked), 200 = full content
                if resp.status_code == 416:
                    # Range not satisfiable — file already complete
                    break
                resp.raise_for_status()

                if resp.status_code == 200:
                    # Server ignored Range or fresh download — start over
                    existing_size = 0
                    total = int(resp.headers.get("content-length", 0))
                    mode = "wb"
                else:
                    # 206 partial — append
                    content_range = resp.headers.get("content-range", "")
                    if "/" in content_range:
                        total = int(content_range.split("/")[-1])
                    else:
                        total = existing_size + int(
                            resp.headers.get("content-length", 0))
                    mode = "ab"

                with open(dest, mode) as f:
                    with tqdm(total=total, initial=existing_size,
                              unit="B", unit_scale=True,
                              desc=dest.name) as pbar:
                        for chunk in resp.iter_bytes(chunk_size=65536):
                            f.write(chunk)
                            pbar.update(len(chunk))

                # Verify completeness
                final_size = dest.stat().st_size
                if total > 0 and final_size < total:
                    print(f"  Incomplete: {final_size:,}/{total:,} bytes")
                    continue

                break  # Download complete, verify below

        except (httpx.HTTPError, httpx.StreamError, ConnectionError,
                OSError) as e:
            wait = (attempt + 1) * 5
            print(f"  Download error: {e}. Retrying in {wait}s...")
            time.sleep(wait)
            # On last httpx attempt, fall back to curl
            if attempt == max_retries - 2:
                try:
                    _download_with_curl(url, dest)
                    break
                except RuntimeError:
                    continue
    else:
        # All attempts exhausted — try curl as absolute last resort
        _download_with_curl(url, dest)

    # Verify zip integrity
    if dest.suffix == ".zip" and dest.exists():
        if not _verify_zip(dest):
            print(f"  WARNING: {dest.name} failed zip integrity check. "
                  f"Delete and re-download if needed.")

    return dest


def parse_tab_file(zip_path: Path, filename_pattern: str,
                   fields: list[str]) -> list[dict]:
    """Extract and parse a tab-delimited file from a zip archive."""
    rows = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        # Find the matching file inside the zip
        matching = [n for n in zf.namelist()
                    if re.search(filename_pattern, n, re.IGNORECASE)]
        if not matching:
            raise FileNotFoundError(
                f"No file matching '{filename_pattern}' in {zip_path}")

        target = matching[0]
        print(f"  Parsing {target} from {zip_path.name}...")

        with zf.open(target) as f:
            # HCAD files are typically Latin-1 encoded
            text = io.TextIOWrapper(f, encoding="latin-1")
            reader = csv.reader(text, delimiter="\t")
            for line_num, values in enumerate(reader):
                if not values or all(v.strip() == "" for v in values):
                    continue
                # Skip header row (first row has column names)
                if line_num == 0 and values[0].strip().lower() == fields[0].lower():
                    continue
                # Map values to field names, pad with empty strings if short
                padded = values + [""] * max(0, len(fields) - len(values))
                row = {fields[i]: padded[i].strip()
                       for i in range(len(fields))}
                rows.append(row)

    return rows


def safe_int(val: str) -> int | None:
    """Convert string to int, returning None for empty/invalid."""
    if not val:
        return None
    try:
        # Handle values like "1,234,567" or "1234567.00"
        cleaned = val.replace(",", "").split(".")[0]
        return int(cleaned) if cleaned else None
    except (ValueError, IndexError):
        return None


def safe_float(val: str) -> float | None:
    """Convert string to float, returning None for empty/invalid."""
    if not val:
        return None
    try:
        return float(val.replace(",", ""))
    except ValueError:
        return None


def build_site_address(row: dict) -> str:
    """Construct a site address from HCAD real_acct fields.

    Uses pre-built site_addr_1 (street), site_addr_2 (city),
    site_addr_3 (zip). Falls back to component fields if needed.
    """
    street = row.get("site_addr_1", "").strip()
    if not street:
        # Build from components: str_pfx + str_num + str_num_sfx + str + str_sfx + str_sfx_dir
        parts = [
            row.get("str_pfx", ""),
            row.get("str_num", ""),
            row.get("str_num_sfx", ""),
            row.get("str", ""),
            row.get("str_sfx", ""),
            row.get("str_sfx_dir", ""),
        ]
        street = " ".join(p for p in parts if p.strip())
    unit = row.get("str_unit", "").strip()
    if unit:
        street = f"{street} #{unit}"

    city = row.get("site_addr_2", "").strip()
    zip_code = row.get("site_addr_3", "").strip()

    if city and zip_code:
        return f"{street}, {city}, TX {zip_code}"
    elif city:
        return f"{street}, {city}"
    return street


def build_legal_desc(row: dict) -> str:
    """Construct a legal description from HCAD fields."""
    parts = [row.get(f"lgl_{i}", "") for i in range(1, 5)]
    return " ".join(p for p in parts if p).strip()


def build_mailing_address(row: dict) -> str:
    """Construct a mailing address from real_acct mail fields.

    Columns: mail_addr_1, mail_addr_2, mail_city, mail_state, mail_zip.
    """
    addr1 = row.get("mail_addr_1", "").strip()
    addr2 = row.get("mail_addr_2", "").strip()
    city = row.get("mail_city", "").strip()
    state = row.get("mail_state", "").strip()
    zip_code = row.get("mail_zip", "").strip()

    street_parts = [p for p in [addr1, addr2] if p]
    street = " ".join(street_parts)

    csz_parts = []
    if city:
        csz_parts.append(city)
    state_zip = " ".join(p for p in [state, zip_code] if p)
    if state_zip:
        csz_parts.append(state_zip)
    csz = ", ".join(csz_parts)

    if street and csz:
        return f"{street}, {csz}"
    return street or csz


def load_properties(conn: sqlite3.Connection, zip_path: Path) -> int:
    """Parse real_acct.txt and insert into properties table."""
    rows = parse_tab_file(zip_path, r"real_acct\.txt$", REAL_ACCT_FIELDS)
    print(f"  Parsed {len(rows)} property records")

    inserted = 0
    for row in tqdm(rows, desc="  Loading properties"):
        acct = row.get("acct", "").strip()
        if not acct:
            continue

        conn.execute("""
            INSERT OR REPLACE INTO properties
            (account_number, site_address, mailing_address, legal_description,
             appraised_value, land_value, improvement_value,
             neighborhood_code, state_class, acreage)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            acct,
            build_site_address(row),
            build_mailing_address(row),
            build_legal_desc(row),
            safe_int(row.get("tot_appr_val")),
            safe_int(row.get("land_val")),
            safe_int(row.get("bld_val")),
            row.get("neighborhood_code", ""),
            row.get("state_class", ""),
            safe_float(row.get("acreage")),
        ))
        inserted += 1

    conn.commit()
    return inserted


def load_owners(conn: sqlite3.Connection, zip_path: Path) -> int:
    """Parse owners.txt and insert into owners + FTS tables.

    Note: owners.txt has no address columns (only acct, ln_num, name, aka, pct_own).
    Mailing addresses are per-property in real_acct.txt, stored on the properties table.
    """
    rows = parse_tab_file(zip_path, r"owners\.txt$", OWNER_FIELDS)
    print(f"  Parsed {len(rows)} owner records")

    inserted = 0
    for row in tqdm(rows, desc="  Loading owners"):
        acct = row.get("acct", "").strip()
        name = row.get("name", "").strip()
        if not acct or not name:
            continue

        normalized = normalize_name(name)
        if not normalized:
            continue

        conn.execute("""
            INSERT INTO owners
            (account_number, owner_name, normalized_name, mailing_address)
            VALUES (?, ?, ?, ?)
        """, (
            acct,
            name,
            normalized,
            "",  # No per-owner address; use properties.mailing_address
        ))
        inserted += 1

    conn.commit()
    return inserted


def load_buildings(conn: sqlite3.Connection, zip_path: Path) -> int:
    """Parse building_res.txt and insert into buildings table."""
    rows = parse_tab_file(zip_path, r"building_res\.txt$", BUILDING_RES_FIELDS)
    print(f"  Parsed {len(rows)} building records")

    inserted = 0
    for row in tqdm(rows, desc="  Loading buildings"):
        acct = row.get("acct", "").strip()
        if not acct:
            continue

        conn.execute("""
            INSERT INTO buildings
            (account_number, year_built, total_sqft, bedrooms, bathrooms, stories)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            acct,
            safe_int(row.get("date_erected")),
            safe_float(row.get("total_living_area")),
            safe_int(row.get("nbr_bedrooms")),
            # Combine full + half baths
            safe_float(str(
                (safe_int(row.get("nbr_full_bath")) or 0)
                + (safe_int(row.get("nbr_half_bath")) or 0) * 0.5
            )) if row.get("nbr_full_bath") or row.get("nbr_half_bath") else None,
            safe_float(row.get("nbr_stories")),
        ))
        inserted += 1

    conn.commit()
    return inserted


def download_and_load(db_path: Path | None = None,
                      data_dir: Path | None = None,
                      skip_download: bool = False) -> dict:
    """Full pipeline: download HCAD files and load into SQLite.

    Returns dict with counts of records loaded.
    """
    data = data_dir or DATA_DIR
    data.mkdir(parents=True, exist_ok=True)

    conn = get_connection(db_path)
    init_db(conn)

    results = {}

    # Download zip files
    if not skip_download:
        for name, url in HCAD_ZIP_URLS.items():
            dest = data / f"{name}.zip"
            if dest.exists():
                print(f"  {dest.name} already exists, skipping download")
            else:
                print(f"  Downloading {name}...")
                download_file(url, dest)

    # Load real_acct_owner.zip (contains real_acct.txt + owners.txt)
    rao_zip = data / "Real_acct_owner.zip"
    if rao_zip.exists():
        print("\nLoading property records...")
        results["properties"] = load_properties(conn, rao_zip)

        print("\nLoading owner records...")
        results["owners"] = load_owners(conn, rao_zip)
    else:
        print(f"WARNING: {rao_zip} not found. Skipping property/owner load.")

    # Load Real_building_land.zip (contains building_res.txt)
    bld_zip = data / "Real_building_land.zip"
    if bld_zip.exists():
        print("\nLoading building records...")
        results["buildings"] = load_buildings(conn, bld_zip)
    else:
        print(f"WARNING: {bld_zip} not found. Skipping building load.")

    conn.close()
    return results

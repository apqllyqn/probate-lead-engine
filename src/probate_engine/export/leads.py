"""Lead export in CSV and JSON formats with filtering."""

import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from probate_engine.config import OUTPUT_DIR
from probate_engine.db import get_connection


def build_lead_query(min_confidence: int = 0,
                     min_value: int = 0,
                     status: str | None = None) -> tuple[str, list]:
    """Build the SQL query for lead export with filters."""
    query = """
        SELECT
            l.id AS lead_id,
            l.confidence_score,
            l.match_method,
            l.lead_status,
            l.match_date,
            l.notes,
            pc.case_number,
            pc.court,
            pc.case_type,
            pc.decedent_name,
            pc.date_of_death,
            pc.applicant_name,
            pc.personal_rep_name,
            pc.attorney_name,
            pc.filing_date,
            pc.case_status,
            p.account_number,
            p.site_address,
            p.appraised_value,
            p.land_value,
            p.improvement_value,
            p.neighborhood_code,
            p.acreage,
            o.owner_name AS hcad_owner_name,
            p.mailing_address AS owner_mailing_address,
            b.year_built,
            b.total_sqft,
            b.bedrooms,
            b.bathrooms,
            b.stories,
            er.data_json AS enrichment_data
        FROM leads l
        JOIN probate_cases pc ON pc.case_number = l.case_number
        JOIN properties p ON p.account_number = l.account_number
        LEFT JOIN owners o ON o.account_number = l.account_number
        LEFT JOIN buildings b ON b.account_number = l.account_number
        LEFT JOIN enrichment_results er ON er.lead_id = l.id
            AND er.source = 'people_search'
        WHERE l.confidence_score >= ?
    """
    params: list = [min_confidence]

    if min_value > 0:
        query += " AND p.appraised_value >= ?"
        params.append(min_value)

    if status:
        query += " AND l.lead_status = ?"
        params.append(status)

    # Deduplicate owners (pick first if multiple)
    query += """
        GROUP BY l.id
        ORDER BY l.confidence_score DESC, p.appraised_value DESC
    """

    return query, params


def export_csv(db_path=None, output_dir: Path | None = None,
               min_confidence: int = 0, min_value: int = 0,
               status: str | None = None) -> Path:
    """Export leads to CSV file. Returns path to created file."""
    conn = get_connection(db_path)
    out = output_dir or OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)

    query, params = build_lead_query(min_confidence, min_value, status)
    rows = conn.execute(query, params).fetchall()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = out / f"probate_leads_{timestamp}.csv"

    if not rows:
        print("No leads found matching filters.")
        conn.close()
        return filename

    # Flatten enrichment JSON into pr_address, pr_phone columns
    flat_rows = []
    for row in rows:
        d = dict(row)
        enr = None
        if d.get("enrichment_data"):
            try:
                enr = json.loads(d["enrichment_data"])
            except (json.JSONDecodeError, TypeError):
                pass
        d["pr_address"] = enr.get("current_address", "") if enr else ""
        d["pr_phone"] = (enr.get("phone_numbers") or [""])[0] if enr else ""
        d.pop("enrichment_data", None)
        flat_rows.append(d)

    headers = flat_rows[0].keys()

    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        for row in flat_rows:
            writer.writerow(row)

    print(f"Exported {len(rows)} leads to {filename}")
    conn.close()
    return filename


def export_json(db_path=None, output_dir: Path | None = None,
                min_confidence: int = 0, min_value: int = 0,
                status: str | None = None) -> Path:
    """Export leads to JSON file. Returns path to created file."""
    conn = get_connection(db_path)
    out = output_dir or OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)

    query, params = build_lead_query(min_confidence, min_value, status)
    rows = conn.execute(query, params).fetchall()

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = out / f"probate_leads_{timestamp}.json"

    leads = [dict(row) for row in rows]

    with open(filename, "w", encoding="utf-8") as f:
        json.dump({"leads": leads, "count": len(leads),
                    "exported_at": datetime.now().isoformat()}, f, indent=2)

    print(f"Exported {len(leads)} leads to {filename}")
    conn.close()
    return filename


def get_summary(db_path=None) -> dict:
    """Get summary statistics about the current lead database."""
    conn = get_connection(db_path)

    stats = {}

    # Total probate cases
    row = conn.execute("SELECT COUNT(*) as cnt FROM probate_cases").fetchone()
    stats["total_probate_cases"] = row["cnt"]

    # Total leads (matched)
    row = conn.execute("SELECT COUNT(*) as cnt FROM leads").fetchone()
    stats["total_leads"] = row["cnt"]

    # Cases with matches
    row = conn.execute("""
        SELECT COUNT(DISTINCT case_number) as cnt FROM leads
    """).fetchone()
    stats["cases_with_property_match"] = row["cnt"]

    # Match rate
    if stats["total_probate_cases"] > 0:
        stats["match_rate_pct"] = round(
            stats["cases_with_property_match"] / stats["total_probate_cases"] * 100, 1
        )
    else:
        stats["match_rate_pct"] = 0

    # Average property value of matches
    row = conn.execute("""
        SELECT AVG(p.appraised_value) as avg_val,
               MIN(p.appraised_value) as min_val,
               MAX(p.appraised_value) as max_val
        FROM leads l
        JOIN properties p ON p.account_number = l.account_number
        WHERE p.appraised_value IS NOT NULL
    """).fetchone()
    stats["avg_property_value"] = round(row["avg_val"]) if row["avg_val"] else 0
    stats["min_property_value"] = row["min_val"] or 0
    stats["max_property_value"] = row["max_val"] or 0

    # By case type
    rows = conn.execute("""
        SELECT pc.case_type, COUNT(*) as cnt
        FROM leads l
        JOIN probate_cases pc ON pc.case_number = l.case_number
        GROUP BY pc.case_type
        ORDER BY cnt DESC
    """).fetchall()
    stats["by_case_type"] = {row["case_type"] or "Unknown": row["cnt"]
                             for row in rows}

    # By court
    rows = conn.execute("""
        SELECT pc.court, COUNT(*) as cnt
        FROM leads l
        JOIN probate_cases pc ON pc.case_number = l.case_number
        GROUP BY pc.court
        ORDER BY cnt DESC
    """).fetchall()
    stats["by_court"] = {row["court"] or "Unknown": row["cnt"] for row in rows}

    # Lead status breakdown
    rows = conn.execute("""
        SELECT lead_status, COUNT(*) as cnt FROM leads GROUP BY lead_status
    """).fetchall()
    stats["by_status"] = {row["lead_status"]: row["cnt"] for row in rows}

    # HCAD data stats
    row = conn.execute("SELECT COUNT(*) as cnt FROM properties").fetchone()
    stats["total_properties_loaded"] = row["cnt"]

    row = conn.execute("SELECT COUNT(*) as cnt FROM owners").fetchone()
    stats["total_owners_loaded"] = row["cnt"]

    conn.close()
    return stats


def print_summary(db_path=None) -> None:
    """Print a formatted summary to stdout."""
    stats = get_summary(db_path)

    print("\n=== Probate Lead Engine Summary ===\n")
    print(f"HCAD Properties Loaded:  {stats['total_properties_loaded']:,}")
    print(f"HCAD Owners Loaded:      {stats['total_owners_loaded']:,}")
    print(f"Probate Cases Ingested:  {stats['total_probate_cases']:,}")
    print(f"Cases with Property:     {stats['cases_with_property_match']:,}")
    print(f"Total Leads:             {stats['total_leads']:,}")
    print(f"Match Rate:              {stats['match_rate_pct']}%")
    print(f"\nAvg Property Value:      ${stats['avg_property_value']:,}")
    print(f"Min Property Value:      ${stats['min_property_value']:,}")
    print(f"Max Property Value:      ${stats['max_property_value']:,}")

    if stats["by_case_type"]:
        print("\nBy Case Type:")
        for ct, cnt in stats["by_case_type"].items():
            print(f"  {ct}: {cnt}")

    if stats["by_court"]:
        print("\nBy Court:")
        for court, cnt in stats["by_court"].items():
            print(f"  {court}: {cnt}")

    if stats["by_status"]:
        print("\nBy Lead Status:")
        for status, cnt in stats["by_status"].items():
            print(f"  {status}: {cnt}")

    print()

"""Lead matching engine.

Cross-references probate decedent names against HCAD property owner records
using fuzzy name matching to identify properties owned by the deceased.
"""

import sqlite3

from rapidfuzz import fuzz

from probate_engine.config import MATCH_THRESHOLD
from probate_engine.db import get_connection, init_db
from probate_engine.names import expand_nicknames, normalize_name


def find_owner_candidates(conn: sqlite3.Connection,
                          normalized_name: str,
                          limit: int = 50) -> list[dict]:
    """Find potential owner matches using FTS5 and exact lookups.

    Uses a two-phase approach:
    1. FTS5 full-text search for broad candidates
    2. Token-based search as fallback
    """
    candidates = []
    seen_ids = set()

    tokens = normalized_name.split()
    if not tokens:
        return []

    # Get all name variants (including nickname expansions)
    variants = expand_nicknames(normalized_name)

    for variant in variants:
        vtokens = variant.split()

        # Phase 1: FTS5 search — match all tokens
        fts_query = " ".join(vtokens)
        try:
            rows = conn.execute("""
                SELECT o.id, o.account_number, o.owner_name, o.normalized_name,
                       o.mailing_address
                FROM owners_fts fts
                JOIN owners o ON o.id = fts.rowid
                WHERE owners_fts MATCH ?
                LIMIT ?
            """, (fts_query, limit)).fetchall()
        except Exception:
            rows = []

        for row in rows:
            if row["id"] not in seen_ids:
                seen_ids.add(row["id"])
                candidates.append(dict(row))

    # Phase 2: If FTS returned few results, try last-name exact match
    if len(candidates) < 5 and len(tokens) >= 2:
        last_name = tokens[-1]  # Assume last token is last name
        rows = conn.execute("""
            SELECT id, account_number, owner_name, normalized_name,
                   mailing_address
            FROM owners
            WHERE normalized_name LIKE ?
            LIMIT ?
        """, (f"%{last_name}%", limit)).fetchall()

        for row in rows:
            if row["id"] not in seen_ids:
                seen_ids.add(row["id"])
                candidates.append(dict(row))

    return candidates


def score_match(decedent_name: str, owner_name: str) -> float:
    """Score the similarity between a decedent name and an owner name.

    Uses multiple fuzzy matching strategies and returns the best score.
    """
    # Token sort ratio handles word order differences
    # e.g., "SMITH ROBERT" vs "ROBERT SMITH" -> high score
    token_sort = fuzz.token_sort_ratio(decedent_name, owner_name)

    # Token set ratio handles extra words
    # e.g., "ROBERT SMITH" vs "ROBERT JAMES SMITH" -> high score
    token_set = fuzz.token_set_ratio(decedent_name, owner_name)

    # Partial ratio for substring matching
    # e.g., "R SMITH" vs "ROBERT SMITH" -> moderate score
    partial = fuzz.partial_ratio(decedent_name, owner_name)

    # Weight token_sort highest (handles LAST,FIRST vs FIRST LAST)
    return max(token_sort, token_set, partial * 0.9)


def match_case_to_properties(conn: sqlite3.Connection,
                             case_number: str,
                             decedent_normalized: str,
                             threshold: int | None = None) -> list[dict]:
    """Find property matches for a single probate case.

    Returns list of match dicts with property info and confidence scores.
    """
    threshold = threshold or MATCH_THRESHOLD
    candidates = find_owner_candidates(conn, decedent_normalized)

    matches = []
    for candidate in candidates:
        score = score_match(decedent_normalized, candidate["normalized_name"])

        if score >= threshold:
            # Get property details
            prop = conn.execute("""
                SELECT p.*, b.year_built, b.total_sqft, b.bedrooms, b.bathrooms
                FROM properties p
                LEFT JOIN buildings b ON b.account_number = p.account_number
                WHERE p.account_number = ?
            """, (candidate["account_number"],)).fetchone()

            if prop:
                match_method = "exact" if score == 100 else "fuzzy"
                matches.append({
                    "case_number": case_number,
                    "account_number": candidate["account_number"],
                    "owner_name": candidate["owner_name"],
                    "confidence_score": round(score, 1),
                    "match_method": match_method,
                    "site_address": prop["site_address"],
                    "appraised_value": prop["appraised_value"],
                    "land_value": prop["land_value"],
                    "improvement_value": prop["improvement_value"],
                    "year_built": prop["year_built"],
                    "total_sqft": prop["total_sqft"],
                    "bedrooms": prop["bedrooms"],
                    "bathrooms": prop["bathrooms"],
                    "owner_mailing_address": candidate["mailing_address"],
                })

    return matches


def run_matching(db_path=None, threshold: int | None = None,
                 reprocess: bool = False) -> dict:
    """Run matching for all unmatched probate cases.

    Args:
        db_path: Optional path to SQLite database
        threshold: Minimum confidence score (default from config)
        reprocess: If True, re-match all cases (not just unmatched)

    Returns:
        Summary dict with match statistics.
    """
    conn = get_connection(db_path)
    init_db(conn)

    # Get probate cases to process
    if reprocess:
        cases = conn.execute(
            "SELECT case_number, decedent_normalized FROM probate_cases"
        ).fetchall()
    else:
        # Only process cases without existing leads
        cases = conn.execute("""
            SELECT pc.case_number, pc.decedent_normalized
            FROM probate_cases pc
            LEFT JOIN leads l ON l.case_number = pc.case_number
            WHERE l.id IS NULL
        """).fetchall()

    total_cases = len(cases)
    total_matches = 0
    cases_with_matches = 0
    multi_property = 0

    print(f"Matching {total_cases} probate cases against HCAD property records...")

    for case in cases:
        matches = match_case_to_properties(
            conn, case["case_number"], case["decedent_normalized"], threshold
        )

        if matches:
            cases_with_matches += 1
            if len(matches) > 1:
                multi_property += 1

            for match in matches:
                try:
                    conn.execute("""
                        INSERT OR IGNORE INTO leads
                        (case_number, account_number, confidence_score, match_method)
                        VALUES (?, ?, ?, ?)
                    """, (
                        match["case_number"],
                        match["account_number"],
                        match["confidence_score"],
                        match["match_method"],
                    ))
                    total_matches += 1
                except sqlite3.IntegrityError:
                    pass  # Already matched

    conn.commit()

    match_rate = (cases_with_matches / total_cases * 100) if total_cases else 0

    result = {
        "total_cases": total_cases,
        "cases_with_matches": cases_with_matches,
        "total_matches": total_matches,
        "multi_property_cases": multi_property,
        "match_rate_pct": round(match_rate, 1),
    }

    conn.close()
    return result

"""CLI entry point for the Probate Lead Engine."""

import click

from probate_engine.config import DB_PATH, MATCH_THRESHOLD


@click.group()
@click.option("--db", default=None, type=click.Path(),
              help="Path to SQLite database (default: data/probate_leads.db)")
@click.pass_context
def cli(ctx, db):
    """Probate Lead Engine - Harris County TX wholesale RE lead generation."""
    from pathlib import Path
    ctx.ensure_object(dict)
    ctx.obj["db_path"] = Path(db) if db else DB_PATH


@cli.command()
@click.pass_context
def init(ctx):
    """Initialize the database with all tables and indexes."""
    from probate_engine.db import get_connection, init_db

    db_path = ctx.obj["db_path"]
    conn = get_connection(db_path)
    init_db(conn)
    conn.close()
    click.echo(f"Database initialized at {db_path}")


@cli.command("load-hcad")
@click.option("--skip-download", is_flag=True, help="Skip downloading, use existing zip files")
@click.pass_context
def load_hcad(ctx, skip_download):
    """Download and load HCAD property data into the database."""
    from probate_engine.loaders.hcad import download_and_load

    db_path = ctx.obj["db_path"]
    click.echo("Loading HCAD property data...")
    results = download_and_load(db_path=db_path, skip_download=skip_download)

    click.echo("\nHCAD Load Complete:")
    for key, count in results.items():
        click.echo(f"  {key}: {count:,}")


@cli.command("scrape")
@click.option("--days", default=7, help="Number of days back to scrape (default: 7)")
@click.option("--parallel/--no-parallel", default=True,
              help="Use parallel async scraper (default: parallel)")
@click.pass_context
def scrape(ctx, days, parallel):
    """Scrape recent probate filings from Harris County Clerk."""
    from probate_engine.scrapers.probate import run_scraper

    db_path = ctx.obj["db_path"]
    mode = "parallel" if parallel else "sequential"
    click.echo(f"Scraping probate filings (last {days} days, {mode})...")
    results = run_scraper(days_back=days, db_path=db_path, parallel=parallel)

    click.echo("\nScrape Complete:")
    click.echo(f"  Total scraped: {results['total_scraped']}")
    click.echo(f"  New inserted: {results['new_inserted']}")
    click.echo(f"  Duplicates skipped: {results['duplicates_skipped']}")


@cli.command("match")
@click.option("--threshold", default=MATCH_THRESHOLD, type=int,
              help=f"Minimum confidence score (default: {MATCH_THRESHOLD})")
@click.option("--reprocess", is_flag=True, help="Re-match all cases, not just new ones")
@click.pass_context
def match(ctx, threshold, reprocess):
    """Match probate decedents to HCAD property records."""
    from probate_engine.matching.engine import run_matching

    db_path = ctx.obj["db_path"]
    click.echo("Running lead matching...")
    results = run_matching(db_path=db_path, threshold=threshold, reprocess=reprocess)

    click.echo("\nMatching Complete:")
    click.echo(f"  Cases processed: {results['total_cases']}")
    click.echo(f"  Cases with matches: {results['cases_with_matches']}")
    click.echo(f"  Total leads created: {results['total_matches']}")
    click.echo(f"  Multi-property cases: {results['multi_property_cases']}")
    click.echo(f"  Match rate: {results['match_rate_pct']}%")


@cli.command("export")
@click.option("--format", "fmt", type=click.Choice(["csv", "json"]), default="csv",
              help="Export format (default: csv)")
@click.option("--min-confidence", default=0, type=int,
              help="Minimum confidence score filter")
@click.option("--min-value", default=0, type=int,
              help="Minimum appraised value filter")
@click.option("--status", default=None, help="Filter by lead status")
@click.pass_context
def export(ctx, fmt, min_confidence, min_value, status):
    """Export matched leads to CSV or JSON."""
    from probate_engine.export.leads import export_csv, export_json

    db_path = ctx.obj["db_path"]

    if fmt == "csv":
        path = export_csv(db_path=db_path, min_confidence=min_confidence,
                          min_value=min_value, status=status)
    else:
        path = export_json(db_path=db_path, min_confidence=min_confidence,
                           min_value=min_value, status=status)

    click.echo(f"Export complete: {path}")


@cli.command("summary")
@click.pass_context
def summary(ctx):
    """Show summary statistics for the lead database."""
    from probate_engine.export.leads import print_summary

    print_summary(db_path=ctx.obj["db_path"])


@cli.command("enrich")
@click.option("--source", required=True,
              help="Enrichment source (people_search, skip_trace, obituary_search, tax_delinquency)")
@click.option("--api-key", default="", help="API key for the enrichment source")
@click.option("--limit", default=0, type=int, help="Max leads to enrich (0 = all)")
@click.pass_context
def enrich(ctx, source, api_key, limit):
    """Enrich leads with additional data from external sources."""
    from probate_engine.enrichment.base import ENRICHERS, save_enrichment

    # Import all enrichers to trigger registration
    import probate_engine.enrichment.people_search  # noqa: F401
    import probate_engine.enrichment.skip_trace  # noqa: F401
    import probate_engine.enrichment.obituary_search  # noqa: F401
    import probate_engine.enrichment.tax_delinquency  # noqa: F401

    if source not in ENRICHERS:
        click.echo(f"Unknown source '{source}'. Available: {', '.join(ENRICHERS.keys())}")
        return

    enricher_cls = ENRICHERS[source]
    enricher = enricher_cls(api_key=api_key)

    if enricher.requires_api_key and not api_key:
        click.echo(f"Source '{source}' requires an API key. Use --api-key.")
        return

    from probate_engine.db import get_connection
    db_path = ctx.obj["db_path"]
    conn = get_connection(db_path)

    # Get leads to enrich (those not already enriched by this source)
    query = """
        SELECT l.id, l.case_number, l.account_number,
               pc.decedent_name, pc.personal_rep_name, pc.applicant_name,
               p.site_address, p.mailing_address
        FROM leads l
        JOIN probate_cases pc ON pc.case_number = l.case_number
        JOIN properties p ON p.account_number = l.account_number
        LEFT JOIN owners o ON o.account_number = l.account_number
        LEFT JOIN enrichment_results er
            ON er.lead_id = l.id AND er.source = ?
        WHERE er.id IS NULL
        GROUP BY l.id
    """
    params = [source]

    if limit > 0:
        query += " LIMIT ?"
        params.append(limit)

    rows = conn.execute(query, params).fetchall()

    # Group by unique PR/applicant name to avoid duplicate API calls
    name_groups = {}  # name_key -> {"lead": dict, "ids": [lead_ids]}
    for row in rows:
        lead = dict(row)
        name = (lead.get("personal_rep_name")
                or lead.get("applicant_name") or "").strip()
        name_key = name.upper() if name else f"_no_name_{lead['id']}"
        if name_key not in name_groups:
            name_groups[name_key] = {"lead": lead, "ids": []}
        name_groups[name_key]["ids"].append(lead["id"])

    unique = len(name_groups)
    click.echo(f"Enriching {len(rows)} leads ({unique} unique names) with '{source}' (5 parallel workers)...")

    from concurrent.futures import ThreadPoolExecutor, as_completed

    success = 0

    def _enrich_one(nk, info):
        return nk, enricher.enrich(info["lead"])

    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {
            pool.submit(_enrich_one, nk, info): nk
            for nk, info in name_groups.items()
        }
        for future in as_completed(futures):
            try:
                nk, result = future.result()
                for lid in name_groups[nk]["ids"]:
                    save_enrichment(conn, lid, result)
                if result.success:
                    success += len(name_groups[nk]["ids"])
            except Exception:
                pass

    conn.close()
    click.echo(f"Enrichment complete: {success}/{len(rows)} successful ({unique} API calls)")


@cli.command("pipeline")
@click.option("--days", default=7, help="Days back to scrape")
@click.option("--threshold", default=MATCH_THRESHOLD, type=int, help="Match threshold")
@click.pass_context
def pipeline(ctx, days, threshold):
    """Run the full pipeline: scrape -> match -> export."""
    ctx.invoke(scrape, days=days)
    click.echo()
    ctx.invoke(match, threshold=threshold)
    click.echo()
    ctx.invoke(export, fmt="csv", min_confidence=threshold, min_value=0, status=None)
    click.echo()
    ctx.invoke(summary)


@cli.command("dashboard")
@click.option("--port", default=8000, type=int, help="Port to serve on (default: 8000)")
@click.pass_context
def dashboard(ctx, port):
    """Launch the live web dashboard."""
    from probate_engine.dashboard import run_dashboard

    db_path = ctx.obj["db_path"]
    click.echo(f"Starting dashboard on http://localhost:{port}")
    run_dashboard(db_path=db_path, port=port)


if __name__ == "__main__":
    cli()

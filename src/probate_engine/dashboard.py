"""Live web dashboard for the Probate Lead Engine.

Single-file Flask app with:
- 5-step pipeline stepper (HCAD -> Scrape -> Match -> Enrich -> Export)
- Smart empty states with contextual CTAs
- Parallel A-Z scraper with letter grid progress visualization
- CyberBackgroundChecks enrichment for PR addresses via Spider.cloud
- Data tables for probate cases and matched leads
"""

import asyncio
import json
import threading
from datetime import datetime, timedelta

from flask import Flask, Response, jsonify, render_template_string, request

from probate_engine.config import DB_PATH, MATCH_THRESHOLD
from probate_engine.db import get_connection, init_db

app = Flask(__name__)

# Shared state for background task progress
_task_state = {
    "running": False,
    "task": None,
    "progress": [],
    "result": None,
    "letters": {},  # A-Z progress: "pending" | "active" | "done:N"
}
_task_lock = threading.Lock()

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Probate Lead Engine</title>
<style>
  :root {
    --bg: #0f172a; --surface: #1e293b; --border: #334155;
    --text: #e2e8f0; --muted: #94a3b8; --accent: #38bdf8;
    --green: #4ade80; --red: #f87171; --yellow: #fbbf24;
    --purple: #c084fc;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: 'Segoe UI', system-ui, sans-serif; background: var(--bg); color: var(--text); }
  .container { max-width: 1400px; margin: 0 auto; padding: 20px; }

  /* Header */
  header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
  header h1 { font-size: 1.5rem; font-weight: 700; }
  header h1 em { color: var(--accent); font-style: normal; }
  .last-scrape { color: var(--muted); font-size: 0.8rem; text-align: right; }

  /* Pipeline stepper */
  .pipeline {
    display: flex; align-items: stretch; gap: 0; margin-bottom: 24px;
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 14px 16px; overflow-x: auto;
  }
  .step { flex: 1; display: flex; align-items: center; gap: 10px; padding: 6px 10px; border-radius: 8px; min-width: 0; }
  .step-num {
    width: 28px; height: 28px; border-radius: 50%; display: flex; align-items: center;
    justify-content: center; font-weight: 700; font-size: 0.8rem; flex-shrink: 0;
    border: 2px solid var(--border); color: var(--muted); background: transparent;
  }
  .step-info { min-width: 0; }
  .step-label { font-size: 0.8rem; font-weight: 600; white-space: nowrap; }
  .step-value { font-size: 0.95rem; font-weight: 700; margin-top: 1px; }
  .step-hint { font-size: 0.65rem; color: var(--muted); margin-top: 1px; }
  .step-arrow { display: flex; align-items: center; padding: 0 6px; color: var(--border); font-size: 1rem; flex-shrink: 0; }

  .step-complete .step-num { border-color: var(--green); color: var(--green); background: rgba(74,222,128,0.1); }
  .step-complete .step-label { color: var(--green); }
  .step-current .step-num { border-color: var(--accent); color: var(--accent); background: rgba(56,189,248,0.1); }
  .step-current .step-label { color: var(--accent); }
  .step-current .step-value { color: var(--accent); }
  .step-current { background: rgba(56,189,248,0.05); }
  .step-disabled .step-label { color: var(--muted); }
  .step-disabled .step-value { color: var(--muted); }

  /* CTA Card */
  .cta-card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 32px; text-align: center; margin-bottom: 24px;
  }
  .cta-card h3 { font-size: 1.2rem; margin-bottom: 8px; }
  .cta-card p { color: var(--muted); font-size: 0.9rem; margin-bottom: 16px; line-height: 1.5; }
  .cta-buttons { display: flex; gap: 12px; justify-content: center; flex-wrap: wrap; }
  .cta-hint { color: var(--muted); font-size: 0.75rem; margin-top: 12px; }

  /* Buttons */
  .btn {
    padding: 10px 20px; border: none; border-radius: 8px; font-size: 0.9rem; font-weight: 600;
    cursor: pointer; transition: all 0.2s;
  }
  .btn:disabled { opacity: 0.4; cursor: not-allowed; }
  .btn:hover:not(:disabled) { transform: translateY(-1px); filter: brightness(1.1); }
  .btn-primary { background: var(--accent); color: #0f172a; }
  .btn-green { background: var(--green); color: #0f172a; }
  .btn-yellow { background: var(--yellow); color: #0f172a; }
  .btn-purple { background: var(--purple); color: #0f172a; }
  .btn-outline { background: transparent; color: var(--accent); border: 1px solid var(--accent); }
  .btn-sm { padding: 6px 14px; font-size: 0.8rem; }

  /* Actions bar */
  .actions { display: flex; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; align-items: center; }

  /* Letter grid */
  .letter-grid { display: flex; flex-wrap: wrap; gap: 6px; margin: 12px 0; }
  .lc {
    min-width: 50px; height: 36px; display: flex; align-items: center; justify-content: center;
    border-radius: 6px; font-size: 0.75rem; font-weight: 600; font-family: 'Cascadia Code', 'Consolas', monospace;
    transition: all 0.3s;
  }
  .lc-p { background: var(--surface); color: var(--muted); border: 1px solid var(--border); }
  .lc-a { background: rgba(56,189,248,0.15); color: var(--accent); border: 1px solid var(--accent); animation: pulse 1.2s ease-in-out infinite; }
  .lc-d { background: rgba(74,222,128,0.1); color: var(--green); border: 1px solid rgba(74,222,128,0.3); }
  .lc-d0 { background: var(--surface); color: var(--muted); border: 1px solid var(--border); }
  @keyframes pulse { 0%,100% { opacity:1 } 50% { opacity:0.5 } }

  /* Progress section */
  .progress-section {
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
    padding: 16px; margin-bottom: 24px; display: none;
  }
  .progress-section.visible { display: block; }
  .progress-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }
  .progress-header h3 { font-size: 0.95rem; }
  .progress-summary { color: var(--accent); font-size: 0.85rem; font-weight: 600; }
  #progress-log {
    max-height: 200px; overflow-y: auto; font-family: 'Cascadia Code', 'Consolas', monospace;
    font-size: 0.75rem; color: var(--muted); margin-top: 8px; border-top: 1px solid var(--border); padding-top: 8px;
  }
  #progress-log p { margin: 2px 0; }

  /* Stats (collapsible) */
  .stats-detail { margin-bottom: 24px; }
  .stats-detail summary { color: var(--muted); font-size: 0.85rem; cursor: pointer; padding: 8px 0; list-style: none; }
  .stats-detail summary::-webkit-details-marker { display: none; }
  .stats-detail summary::before { content: '\25B8 '; }
  .stats-detail[open] summary::before { content: '\25BE '; }
  .stats {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 12px; margin-top: 12px;
  }
  .stat-card { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 16px; }
  .stat-card .label { font-size: 0.75rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
  .stat-card .value { font-size: 1.5rem; font-weight: 700; margin-top: 4px; }
  .v-accent { color: var(--accent); }
  .v-green { color: var(--green); }
  .v-purple { color: var(--purple); }

  /* Tables */
  .section { margin-bottom: 28px; }
  .section h2 { font-size: 1rem; margin-bottom: 10px; color: var(--muted); }
  table { width: 100%; border-collapse: collapse; background: var(--surface); border-radius: 12px; overflow: hidden; }
  th { background: #0f172a; padding: 10px 14px; text-align: left; font-size: 0.7rem;
       text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }
  td { padding: 8px 14px; border-top: 1px solid var(--border); font-size: 0.8rem; }
  tr:hover td { background: rgba(56,189,248,0.04); }
  .badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 0.7rem; font-weight: 600; }
  .badge-green { background: rgba(74,222,128,0.15); color: var(--green); }
  .badge-blue { background: rgba(56,189,248,0.15); color: var(--accent); }
  .badge-yellow { background: rgba(251,191,36,0.15); color: var(--yellow); }
  .badge-purple { background: rgba(192,132,252,0.15); color: var(--purple); }
  .money { color: var(--green); }
  .score { font-weight: 700; }
  .score-high { color: var(--green); }
  .score-med { color: var(--yellow); }
  .score-low { color: var(--red); }
  .addr { font-size: 0.75rem; max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pagination { display:flex; align-items:center; gap:12px; margin:8px 0 12px; font-size:0.85rem; }
  .pagination button { background:var(--surface); border:1px solid var(--border); color:var(--text); padding:4px 14px; border-radius:6px; cursor:pointer; font-size:0.8rem; }
  .pagination button:hover:not(:disabled) { background:var(--border); }
  .pagination button:disabled { opacity:0.3; cursor:default; }
  .pagination .page-info { color:var(--muted); }
</style>
</head>
<body>
<div class="container">
  <header>
    <h1><em>Probate</em> Lead Engine</h1>
    <div class="last-scrape" id="last-scrape">Loading...</div>
  </header>

  <!-- Pipeline Stepper (5 steps) -->
  <div class="pipeline">
    <div class="step step-disabled" id="step-1">
      <div class="step-num" id="sn-1">1</div>
      <div class="step-info">
        <div class="step-label">HCAD Data</div>
        <div class="step-value" id="sv-1">--</div>
        <div class="step-hint" id="sh-1">Loading...</div>
      </div>
    </div>
    <div class="step-arrow">&rarr;</div>
    <div class="step step-disabled" id="step-2">
      <div class="step-num" id="sn-2">2</div>
      <div class="step-info">
        <div class="step-label">Scrape</div>
        <div class="step-value" id="sv-2">--</div>
        <div class="step-hint" id="sh-2">Loading...</div>
      </div>
    </div>
    <div class="step-arrow">&rarr;</div>
    <div class="step step-disabled" id="step-3">
      <div class="step-num" id="sn-3">3</div>
      <div class="step-info">
        <div class="step-label">Match</div>
        <div class="step-value" id="sv-3">--</div>
        <div class="step-hint" id="sh-3">Loading...</div>
      </div>
    </div>
    <div class="step-arrow">&rarr;</div>
    <div class="step step-disabled" id="step-4">
      <div class="step-num" id="sn-4">4</div>
      <div class="step-info">
        <div class="step-label">Enrich</div>
        <div class="step-value" id="sv-4">--</div>
        <div class="step-hint" id="sh-4">Loading...</div>
      </div>
    </div>
    <div class="step-arrow">&rarr;</div>
    <div class="step step-disabled" id="step-5">
      <div class="step-num" id="sn-5">5</div>
      <div class="step-info">
        <div class="step-label">Export</div>
        <div class="step-value" id="sv-5">--</div>
        <div class="step-hint" id="sh-5">Loading...</div>
      </div>
    </div>
  </div>

  <!-- Progress Section -->
  <div class="progress-section" id="progress-section">
    <div class="progress-header">
      <h3 id="progress-title">Working...</h3>
      <span class="progress-summary" id="progress-summary"></span>
    </div>
    <div class="letter-grid" id="letter-grid"></div>
    <div id="progress-log"></div>
  </div>

  <!-- Smart Content Area -->
  <div id="content-area"></div>
</div>

<script>
var D = null;
var polling = null;
var busy = false;
var leadsPage = 0, casesPage = 0, PAGE_SIZE = 50;

function fmt(n) {
  if (n == null) return '--';
  return Number(n).toLocaleString();
}
function fmtMoney(n) {
  if (!n) return '--';
  return '$' + Number(n).toLocaleString();
}
function scoreClass(s) {
  return s >= 95 ? 'score-high' : s >= 85 ? 'score-med' : 'score-low';
}
function timeAgo(iso) {
  if (!iso) return '';
  var ms = Date.now() - new Date(iso).getTime();
  var m = Math.floor(ms / 60000);
  if (m < 1) return 'just now';
  if (m < 60) return m + 'm ago';
  var h = Math.floor(m / 60);
  if (h < 24) return h + 'h ago';
  return Math.floor(h / 24) + 'd ago';
}
function esc(s) {
  if (!s) return '';
  var d = document.createElement('div');
  d.textContent = s;
  return d.innerHTML;
}
function parseEnrichment(jsonStr) {
  if (!jsonStr) return null;
  try { return JSON.parse(jsonStr); } catch(e) { return null; }
}

/* --- Pipeline Stepper (5 steps) --- */
function updatePipeline(s) {
  var props = s.properties || 0;
  var owners = s.owners || 0;
  var cases = s.probate_cases || 0;
  var leads = s.leads || 0;
  var enriched = s.enrichment_count || 0;

  // Step 1: HCAD
  var e1 = document.getElementById('step-1');
  if (props > 0) {
    e1.className = 'step step-complete';
    document.getElementById('sn-1').textContent = '\u2713';
    document.getElementById('sv-1').textContent = fmt(props) + ' props';
    document.getElementById('sh-1').textContent = fmt(owners) + ' owners';
  } else {
    e1.className = 'step step-current';
    document.getElementById('sn-1').textContent = '1';
    document.getElementById('sv-1').textContent = 'No data';
    document.getElementById('sh-1').textContent = 'Run HCAD loader';
  }

  // Step 2: Scrape
  var e2 = document.getElementById('step-2');
  if (cases > 0) {
    e2.className = 'step step-complete';
    document.getElementById('sn-2').textContent = '\u2713';
    document.getElementById('sv-2').textContent = fmt(cases) + ' cases';
    document.getElementById('sh-2').textContent = 'Scraped';
  } else if (props > 0) {
    e2.className = 'step step-current';
    document.getElementById('sn-2').textContent = '2';
    document.getElementById('sv-2').textContent = '0 cases';
    document.getElementById('sh-2').textContent = 'Ready to scrape';
  } else {
    e2.className = 'step step-disabled';
    document.getElementById('sn-2').textContent = '2';
    document.getElementById('sv-2').textContent = '--';
    document.getElementById('sh-2').textContent = 'Needs HCAD';
  }

  // Step 3: Match
  var e3 = document.getElementById('step-3');
  if (leads > 0) {
    e3.className = 'step step-complete';
    document.getElementById('sn-3').textContent = '\u2713';
    document.getElementById('sv-3').textContent = fmt(leads) + ' leads';
    document.getElementById('sh-3').textContent = s.match_rate + '% rate';
  } else if (cases > 0) {
    e3.className = 'step step-current';
    document.getElementById('sn-3').textContent = '3';
    document.getElementById('sv-3').textContent = '0 leads';
    document.getElementById('sh-3').textContent = 'Ready to match';
  } else {
    e3.className = 'step step-disabled';
    document.getElementById('sn-3').textContent = '3';
    document.getElementById('sv-3').textContent = '--';
    document.getElementById('sh-3').textContent = 'Needs cases';
  }

  // Step 4: Enrich
  var e4 = document.getElementById('step-4');
  if (leads > 0 && enriched > 0) {
    e4.className = 'step step-complete';
    document.getElementById('sn-4').textContent = '\u2713';
    document.getElementById('sv-4').textContent = enriched + '/' + leads;
    document.getElementById('sh-4').textContent = 'PR addresses';
  } else if (leads > 0) {
    e4.className = 'step step-current';
    document.getElementById('sn-4').textContent = '4';
    document.getElementById('sv-4').textContent = '0 enriched';
    document.getElementById('sh-4').textContent = 'Find PR addresses';
  } else {
    e4.className = 'step step-disabled';
    document.getElementById('sn-4').textContent = '4';
    document.getElementById('sv-4').textContent = '--';
    document.getElementById('sh-4').textContent = 'Needs leads';
  }

  // Step 5: Export
  var e5 = document.getElementById('step-5');
  if (leads > 0) {
    e5.className = 'step step-current';
    document.getElementById('sn-5').textContent = '5';
    document.getElementById('sv-5').textContent = 'Ready';
    document.getElementById('sh-5').textContent = fmt(leads) + ' leads';
  } else {
    e5.className = 'step step-disabled';
    document.getElementById('sn-5').textContent = '5';
    document.getElementById('sv-5').textContent = '--';
    document.getElementById('sh-5').textContent = 'Needs leads';
  }
}

/* --- Smart Content Area --- */
function updateContent(data) {
  var area = document.getElementById('content-area');
  var s = data.stats;
  var html = '';
  var dis = busy ? ' disabled' : '';

  if (s.properties === 0) {
    html = '<div class="cta-card"><h3>No Property Data Loaded</h3>' +
      '<p>Run the HCAD data loader to import Harris County property records:</p>' +
      '<p><code style="background:#0f172a;padding:8px 16px;border-radius:6px;font-size:0.85rem">python -m probate_engine hcad-load</code></p></div>';

  } else if (s.probate_cases === 0) {
    html = '<div class="cta-card">' +
      '<h3>Property Database Ready</h3>' +
      '<p><strong>' + fmt(s.properties) + '</strong> properties and <strong>' + fmt(s.owners) + '</strong> owners loaded from HCAD.<br>' +
      'Scrape Harris County probate filings to find leads.</p>' +
      '<div class="cta-buttons">' +
      '<button class="btn btn-primary" onclick="runScrape(30)"' + dis + '>Scrape Last 30 Days</button>' +
      '<button class="btn btn-outline" onclick="runScrape(7)"' + dis + '>Scrape Last 7 Days</button>' +
      '</div>' +
      '<div class="cta-hint">~25 seconds with parallel A-Z search (6 concurrent)</div>' +
      '</div>';

  } else if (s.leads === 0) {
    html = '<div class="cta-card" style="margin-bottom:24px">' +
      '<h3>' + fmt(s.probate_cases) + ' Probate Cases Found</h3>' +
      '<p>Match against <strong>' + fmt(s.properties) + '</strong> property records to identify leads with real estate.</p>' +
      '<div class="cta-buttons">' +
      '<button class="btn btn-green" onclick="runAction(\'match\')"' + dis + '>Run Matching</button>' +
      '<button class="btn btn-outline btn-sm" onclick="runScrape(30)"' + dis + '>Scrape Again</button>' +
      '</div></div>';
    html += buildCasesTable(data.cases);

  } else {
    // Full view with stats + actions + tables
    var enriched = s.enrichment_count || 0;

    // Stats
    html += '<details class="stats-detail" open><summary>Pipeline Statistics</summary><div class="stats">' +
      '<div class="stat-card"><div class="label">Properties</div><div class="value v-accent">' + fmt(s.properties) + '</div></div>' +
      '<div class="stat-card"><div class="label">Probate Cases</div><div class="value">' + fmt(s.probate_cases) + '</div></div>' +
      '<div class="stat-card"><div class="label">Matched Leads</div><div class="value v-green">' + fmt(s.leads) + '</div></div>' +
      '<div class="stat-card"><div class="label">Match Rate</div><div class="value v-accent">' + s.match_rate + '%</div></div>' +
      '<div class="stat-card"><div class="label">Enriched</div><div class="value v-purple">' + enriched + '/' + s.leads + '</div></div>' +
      '<div class="stat-card"><div class="label">Avg Value</div><div class="value v-green">' + fmtMoney(s.avg_value) + '</div></div>' +
      '</div></details>';

    // Enrich CTA if no enrichment yet
    if (enriched === 0) {
      html += '<div class="cta-card" style="margin-bottom:24px">' +
        '<h3>' + fmt(s.leads) + ' Leads Ready for Enrichment</h3>' +
        '<p>Look up personal representative addresses and phone numbers via CyberBackgroundChecks.<br>' +
        'This finds the <strong>contact address</strong> for each lead so you can send mail.</p>' +
        '<div class="cta-buttons">' +
        '<button class="btn btn-purple" onclick="runAction(\'enrich\')"' + dis + '>Enrich Leads (Find PR Addresses)</button>' +
        '</div>' +
        '<div class="cta-hint">~2 seconds per lead via Spider.cloud (~$0.0004/lead)</div>' +
        '</div>';
    }

    // Action buttons
    html += '<div class="actions">' +
      '<button class="btn btn-primary btn-sm" onclick="runScrape(30)"' + dis + '>Scrape Again</button>' +
      '<button class="btn btn-green btn-sm" onclick="runAction(\'match\')"' + dis + '>Re-Match</button>' +
      '<button class="btn btn-purple btn-sm" onclick="runAction(\'enrich\')"' + dis + '>Enrich</button>' +
      '<button class="btn btn-yellow btn-sm" onclick="window.location.href=\'/api/download\'">Export CSV</button>' +
      '</div>';

    html += buildCasesTable(data.cases);
    html += buildLeadsTable(data.leads);
  }

  area.innerHTML = html;
}

function buildCasesTable(cases) {
  if (!cases || cases.length === 0) return '';
  var total = cases.length;
  var pages = Math.ceil(total / PAGE_SIZE);
  casesPage = Math.min(casesPage, pages - 1);
  var start = casesPage * PAGE_SIZE;
  var slice = cases.slice(start, start + PAGE_SIZE);

  var h = '<div class="section"><h2>Probate Cases (' + total + ')</h2>';
  if (pages > 1) {
    h += '<div class="pagination">' +
      '<button onclick="changeCasesPage(-1)"' + (casesPage===0?' disabled':'') + '>&laquo; Prev</button>' +
      '<span class="page-info">Page ' + (casesPage+1) + ' of ' + pages + ' (' + (start+1) + '-' + (start+slice.length) + ')</span>' +
      '<button onclick="changeCasesPage(1)"' + (casesPage>=pages-1?' disabled':'') + '>Next &raquo;</button></div>';
  }
  h += '<table><thead><tr><th>Case #</th><th>Decedent</th><th>Applicant</th><th>Attorney</th>' +
    '<th>Filed</th><th>Status</th><th>Type</th></tr></thead><tbody>';
  for (var i = 0; i < slice.length; i++) {
    var c = slice[i];
    h += '<tr><td>' + esc(c.case_number) + '</td>' +
      '<td>' + esc(c.decedent_name || '--') + '</td>' +
      '<td>' + esc(c.applicant_name || '--') + '</td>' +
      '<td>' + esc(c.attorney_name || '--') + '</td>' +
      '<td>' + esc(c.filing_date || '--') + '</td>' +
      '<td><span class="badge badge-blue">' + esc(c.case_status || '--') + '</span></td>' +
      '<td style="max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="' +
      esc(c.case_type || '') + '">' + esc(c.case_type || '--') + '</td></tr>';
  }
  h += '</tbody></table></div>';
  return h;
}

function buildLeadsTable(leads) {
  if (!leads || leads.length === 0) return '';
  var total = leads.length;
  var pages = Math.ceil(total / PAGE_SIZE);
  leadsPage = Math.min(leadsPage, pages - 1);
  var start = leadsPage * PAGE_SIZE;
  var slice = leads.slice(start, start + PAGE_SIZE);

  var h = '<div class="section"><h2>Matched Leads (' + total + ')</h2>';
  if (pages > 1) {
    h += '<div class="pagination">' +
      '<button onclick="changeLeadsPage(-1)"' + (leadsPage===0?' disabled':'') + '>&laquo; Prev</button>' +
      '<span class="page-info">Page ' + (leadsPage+1) + ' of ' + pages + ' (' + (start+1) + '-' + (start+slice.length) + ')</span>' +
      '<button onclick="changeLeadsPage(1)"' + (leadsPage>=pages-1?' disabled':'') + '>Next &raquo;</button></div>';
  }
  h += '<table><thead><tr>' +
    '<th>Decedent</th><th>PR / Applicant</th><th>Mail-To Address</th>' +
    '<th>Property Address</th><th>Value</th><th>Confidence</th>' +
    '</tr></thead><tbody>';
  for (var i = 0; i < slice.length; i++) {
    var l = slice[i];
    var prName = esc(l.personal_rep_name || l.applicant_name || '--');
    var mailAddr = esc(l.tax_mailing_address || '--');
    var siteAddr = esc(l.site_address || '--');
    var mailDiff = l.tax_mailing_address && l.site_address &&
      l.tax_mailing_address.split(',')[0] !== l.site_address.split(',')[0];
    var mailBadge = mailDiff ? 'badge-purple' : '';

    h += '<tr>' +
      '<td>' + esc(l.decedent_name || '--') + '</td>' +
      '<td>' + prName + '</td>' +
      '<td class="addr" title="' + mailAddr + '">' +
        (mailBadge ? '<span class="badge ' + mailBadge + '">' + mailAddr + '</span>' : mailAddr) + '</td>' +
      '<td class="addr" title="' + siteAddr + '">' + siteAddr + '</td>' +
      '<td class="money">' + fmtMoney(l.appraised_value) + '</td>' +
      '<td><span class="score ' + scoreClass(l.confidence_score) + '">' + l.confidence_score + '%</span></td>' +
      '</tr>';
  }
  h += '</tbody></table></div>';
  return h;
}

/* --- Pagination --- */
function changeLeadsPage(delta) {
  leadsPage = Math.max(0, leadsPage + delta);
  if (D) updateContent(D);
}
function changeCasesPage(delta) {
  casesPage = Math.max(0, casesPage + delta);
  if (D) updateContent(D);
}

/* --- Letter Grid --- */
function updateLetterGrid(letters) {
  var grid = document.getElementById('letter-grid');
  if (!letters || Object.keys(letters).length === 0) {
    grid.innerHTML = '';
    return;
  }
  var done = 0, total = 0, found = 0;
  var html = '';
  var keys = Object.keys(letters);
  total = keys.length;
  for (var i = 0; i < keys.length; i++) {
    var L = keys[i], st = letters[L];
    var cls, txt;
    if (st === 'active') {
      cls = 'lc-a'; txt = L;
    } else if (typeof st === 'string' && st.indexOf('done:') === 0) {
      var n = parseInt(st.split(':')[1]) || 0;
      done++; found += n;
      cls = n > 0 ? 'lc-d' : 'lc-d0';
      txt = L + ' ' + n;
    } else {
      cls = 'lc-p'; txt = L;
    }
    html += '<div class="lc ' + cls + '">' + txt + '</div>';
  }
  grid.innerHTML = html;
  document.getElementById('progress-summary').textContent =
    done + '/' + total + ' letters | ' + found + ' cases';
}

/* --- Data Loading --- */
async function loadData() {
  try {
    var r = await fetch('/api/data');
    D = await r.json();
    updatePipeline(D.stats);
    if (!busy) updateContent(D);

    var ls = document.getElementById('last-scrape');
    if (D.last_scrape) {
      ls.textContent = 'Last scrape: ' + timeAgo(D.last_scrape.completed_at) +
        ' (' + D.last_scrape.records_found + ' cases)';
    } else {
      ls.textContent = 'No scrapes yet';
    }
  } catch(e) {
    console.error('Load error:', e);
  }
}

/* --- Actions --- */
function runScrape(days) {
  busy = true;
  showProgress('Scraping A-Z (6 concurrent)...');
  if (D) updateContent(D);
  fetch('/api/run/scrape', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({days: days})
  });
  startPolling();
}

function runAction(action) {
  busy = true;
  var titles = {match: 'Matching leads...', export: 'Exporting CSV...', enrich: 'Enriching leads...'};
  showProgress(titles[action] || 'Working...');
  if (D) updateContent(D);
  fetch('/api/run/' + action, {method: 'POST'});
  startPolling();
}

function showProgress(title) {
  var sec = document.getElementById('progress-section');
  sec.classList.add('visible');
  document.getElementById('progress-title').textContent = title;
  document.getElementById('progress-summary').textContent = '';
  document.getElementById('letter-grid').innerHTML = '';
  document.getElementById('progress-log').innerHTML = '';
}

function startPolling() {
  if (polling) clearInterval(polling);
  polling = setInterval(async function() {
    try {
      var r = await fetch('/api/status');
      var s = await r.json();
      if (s.letters) updateLetterGrid(s.letters);
      var log = document.getElementById('progress-log');
      log.innerHTML = s.progress.map(function(m) { return '<p>' + m + '</p>'; }).join('');
      log.scrollTop = log.scrollHeight;

      if (!s.running) {
        clearInterval(polling);
        polling = null;
        busy = false;
        if (s.result) {
          document.getElementById('progress-title').textContent = 'Done';
          log.innerHTML += '<p style="color:var(--green)">' + s.result + '</p>';
        }
        await loadData();
        setTimeout(function() {
          document.getElementById('progress-section').classList.remove('visible');
        }, 4000);
      }
    } catch(e) { console.error('Poll error:', e); }
  }, 800);
}

loadData();
setInterval(loadData, 30000);
</script>
</body>
</html>"""


@app.route("/")
def index():
    return render_template_string(DASHBOARD_HTML)


@app.route("/api/data")
def api_data():
    conn = get_connection(app.config.get("db_path"))
    try:
        stats = {}
        stats["properties"] = conn.execute(
            "SELECT COUNT(*) as c FROM properties").fetchone()["c"]
        stats["owners"] = conn.execute(
            "SELECT COUNT(*) as c FROM owners").fetchone()["c"]
        stats["probate_cases"] = conn.execute(
            "SELECT COUNT(*) as c FROM probate_cases").fetchone()["c"]
        stats["leads"] = conn.execute(
            "SELECT COUNT(*) as c FROM leads").fetchone()["c"]
        stats["enrichment_count"] = conn.execute(
            "SELECT COUNT(DISTINCT lead_id) as c FROM enrichment_results "
            "WHERE source = 'people_search'"
        ).fetchone()["c"]

        if stats["probate_cases"] > 0:
            matched = conn.execute(
                "SELECT COUNT(DISTINCT case_number) as c FROM leads"
            ).fetchone()["c"]
            stats["match_rate"] = round(
                matched / stats["probate_cases"] * 100, 1)
        else:
            stats["match_rate"] = 0

        row = conn.execute("""
            SELECT AVG(p.appraised_value) as v
            FROM leads l JOIN properties p ON p.account_number = l.account_number
            WHERE p.appraised_value IS NOT NULL
        """).fetchone()
        stats["avg_value"] = round(row["v"]) if row["v"] else 0

        # Recent cases (last 50)
        cases = [dict(r) for r in conn.execute("""
            SELECT case_number, decedent_name, applicant_name, attorney_name,
                   filing_date, case_status, case_type
            FROM probate_cases ORDER BY filing_date DESC, scraped_at DESC
        """).fetchall()]

        # Matched leads with enrichment + PR info
        leads = [dict(r) for r in conn.execute("""
            SELECT pc.decedent_name, pc.personal_rep_name, pc.applicant_name,
                   p.site_address, p.appraised_value,
                   b.total_sqft, b.year_built,
                   l.confidence_score, l.match_method,
                   p.mailing_address AS tax_mailing_address,
                   er.data_json AS enrichment_data
            FROM leads l
            JOIN probate_cases pc ON pc.case_number = l.case_number
            JOIN properties p ON p.account_number = l.account_number
            LEFT JOIN owners o ON o.account_number = l.account_number
            LEFT JOIN buildings b ON b.account_number = l.account_number
            LEFT JOIN enrichment_results er ON er.lead_id = l.id
                AND er.source = 'people_search'
            GROUP BY l.id
            ORDER BY l.confidence_score DESC, p.appraised_value DESC
        """).fetchall()]

        # Last scrape info
        last_run = conn.execute("""
            SELECT completed_at, records_found
            FROM scraper_runs
            WHERE status = 'completed'
            ORDER BY completed_at DESC LIMIT 1
        """).fetchone()
        last_scrape = None
        if last_run:
            last_scrape = {
                "completed_at": last_run["completed_at"],
                "records_found": last_run["records_found"],
            }

        return jsonify({
            "stats": stats, "cases": cases, "leads": leads,
            "last_scrape": last_scrape,
        })
    finally:
        conn.close()


@app.route("/api/status")
def api_status():
    with _task_lock:
        return jsonify({
            "running": _task_state["running"],
            "task": _task_state["task"],
            "progress": list(_task_state["progress"]),
            "result": _task_state["result"],
            "letters": dict(_task_state.get("letters", {})),
        })


@app.route("/api/run/<action>", methods=["POST"])
def api_run(action):
    with _task_lock:
        if _task_state["running"]:
            return jsonify({"error": "A task is already running"}), 409

    if action == "scrape":
        days = 30
        if request.is_json and request.json:
            days = request.json.get("days", 30)
        t = threading.Thread(target=_run_scrape, args=(days,), daemon=True)
    elif action == "match":
        t = threading.Thread(target=_run_match, daemon=True)
    elif action == "enrich":
        t = threading.Thread(target=_run_enrich, daemon=True)
    elif action == "export":
        t = threading.Thread(target=_run_export, daemon=True)
    else:
        return jsonify({"error": f"Unknown action: {action}"}), 400

    t.start()
    return jsonify({"started": action})


# --- Background task helpers ---

def _set_running(task_name):
    with _task_lock:
        _task_state["running"] = True
        _task_state["task"] = task_name
        _task_state["progress"] = []
        _task_state["result"] = None
        _task_state["letters"] = {}


def _add_progress(msg):
    with _task_lock:
        ts = datetime.now().strftime("%H:%M:%S")
        _task_state["progress"].append(f"[{ts}] {msg}")


def _set_done(result_msg):
    with _task_lock:
        _task_state["running"] = False
        _task_state["result"] = result_msg


# --- Background tasks ---

def _run_scrape(days_back=30):
    """Run the async parallel scraper with per-letter progress."""
    from probate_engine.scrapers.probate import (
        AsyncProbateScraper, save_cases, _dedup_cases,
    )

    db_path = app.config.get("db_path")
    _set_running("scrape")

    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    with _task_lock:
        _task_state["letters"] = {l: "pending" for l in letters}

    _add_progress(
        f"Scraping probate filings for last {days_back} days "
        f"(parallel A-Z, 6 concurrent)...")

    try:
        conn = get_connection(db_path)
        init_db(conn)

        end_dt = datetime.now()
        start_dt = end_dt - timedelta(days=days_back)
        start_str = start_dt.strftime("%m/%d/%Y")
        end_str = end_dt.strftime("%m/%d/%Y")

        async def scrape_with_progress():
            all_cases = []
            async with AsyncProbateScraper() as scraper:
                async def search_letter(letter):
                    with _task_lock:
                        _task_state["letters"][letter] = "active"
                    cases = await scraper._search_letter(
                        start_str, end_str, letter)
                    n = len(cases)
                    with _task_lock:
                        _task_state["letters"][letter] = f"done:{n}"
                    _add_progress(
                        f"[{letter}] {n} case{'s' if n != 1 else ''}")
                    return cases

                tasks = [search_letter(l) for l in letters]
                results = await asyncio.gather(*tasks)
                for batch in results:
                    all_cases.extend(batch)

            return _dedup_cases(all_cases)

        cases = asyncio.run(scrape_with_progress())
        _add_progress(f"Total: {len(cases)} unique cases (deduped)")

        inserted = save_cases(conn, cases)

        conn.execute("""
            INSERT INTO scraper_runs
            (source, date_range_start, date_range_end, strategy_used,
             completed_at, status, records_found)
            VALUES ('county_clerk', ?, ?, 'async_parallel',
                    datetime('now'), 'completed', ?)
        """, (start_dt.isoformat(), end_dt.isoformat(), len(cases)))
        conn.commit()

        _add_progress(
            f"Saved: {inserted} new, "
            f"{len(cases) - inserted} duplicates skipped")
        conn.close()
        _set_done(f"Scraped {len(cases)} cases, {inserted} new")
    except Exception as e:
        _add_progress(f"ERROR: {e}")
        _set_done(f"Failed: {e}")


def _run_match():
    from probate_engine.matching.engine import run_matching

    db_path = app.config.get("db_path")
    _set_running("match")
    _add_progress("Running lead matching...")

    try:
        results = run_matching(db_path=db_path, threshold=MATCH_THRESHOLD)
        _add_progress(f"Processed {results['total_cases']} cases")
        _add_progress(f"Created {results['total_matches']} leads "
                       f"({results['match_rate_pct']}% match rate)")
        _set_done(f"{results['total_matches']} leads, "
                  f"{results['match_rate_pct']}% match rate")
    except Exception as e:
        _add_progress(f"ERROR: {e}")
        _set_done(f"Failed: {e}")


def _run_enrich():
    """Enrich leads with PR addresses via Spider.cloud + CyberBackgroundChecks.

    Uses ThreadPoolExecutor for parallel lookups and name-level dedup
    so duplicate PR names (from multi-property cases) only hit the API once.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from probate_engine.enrichment.people_search import PeopleSearchEnricher
    from probate_engine.enrichment.base import save_enrichment

    db_path = app.config.get("db_path")
    _set_running("enrich")
    _add_progress("Starting PR address enrichment via CyberBackgroundChecks...")

    try:
        conn = get_connection(db_path)

        # Find leads without enrichment
        unenriched = conn.execute("""
            SELECT l.id AS lead_id,
                   pc.personal_rep_name, pc.applicant_name,
                   pc.decedent_name, p.site_address
            FROM leads l
            JOIN probate_cases pc ON pc.case_number = l.case_number
            JOIN properties p ON p.account_number = l.account_number
            LEFT JOIN enrichment_results er ON er.lead_id = l.id
                AND er.source = 'people_search'
            WHERE er.id IS NULL
        """).fetchall()

        total = len(unenriched)
        if total == 0:
            _add_progress("All leads already enriched")
            _set_done("No new leads to enrich")
            conn.close()
            return

        # Group leads by unique PR/applicant name (dedup)
        name_groups = {}  # name_key -> {"lead": dict, "ids": [lead_ids]}
        no_name_ids = []
        for lead_row in unenriched:
            lead = dict(lead_row)
            name = (lead.get("personal_rep_name")
                    or lead.get("applicant_name") or "").strip()
            if not name:
                no_name_ids.append(lead["lead_id"])
                continue
            name_key = name.upper()
            if name_key not in name_groups:
                name_groups[name_key] = {"lead": lead, "name": name, "ids": []}
            name_groups[name_key]["ids"].append(lead["lead_id"])

        unique = len(name_groups)
        dupes = total - unique - len(no_name_ids)
        _add_progress(
            f"Found {total} leads -> {unique} unique names "
            f"({dupes} duplicates skipped, {len(no_name_ids)} no name)")

        # Save "no name" leads immediately as failed
        from probate_engine.enrichment.base import EnrichmentResult
        for lid in no_name_ids:
            save_enrichment(conn, lid, EnrichmentResult(
                source="people_search", data={}, success=False,
                error="No PR or applicant name available"))

        enricher = PeopleSearchEnricher()
        success_count = 0
        done_count = 0

        def _enrich_one(name_key, info):
            return name_key, enricher.enrich(info["lead"])

        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {
                pool.submit(_enrich_one, nk, info): nk
                for nk, info in name_groups.items()
            }
            for future in as_completed(futures):
                done_count += 1
                try:
                    name_key, result = future.result()
                    info = name_groups[name_key]
                    name = info["name"]
                    lead_count = len(info["ids"])

                    # Save result to ALL leads sharing this name
                    for lid in info["ids"]:
                        save_enrichment(conn, lid, result)

                    if result.success:
                        addr = result.data.get("current_address", "")
                        tag = f" (x{lead_count})" if lead_count > 1 else ""
                        _add_progress(
                            f"[{done_count}/{unique}] {name}{tag} -> {addr}")
                        success_count += lead_count
                    else:
                        err = result.error or "no results"
                        _add_progress(
                            f"[{done_count}/{unique}] {name} -> {err}")
                except Exception as e:
                    nk = futures[future]
                    info = name_groups[nk]
                    _add_progress(
                        f"[{done_count}/{unique}] {info['name']} -> ERROR: {e}")

        conn.close()
        _set_done(
            f"Enriched {success_count}/{total} leads "
            f"({unique} unique lookups, 5 parallel workers)")
    except Exception as e:
        _add_progress(f"ERROR: {e}")
        _set_done(f"Failed: {e}")


def _run_export():
    from probate_engine.export.leads import export_csv

    db_path = app.config.get("db_path")
    _set_running("export")
    _add_progress("Exporting leads to CSV...")

    try:
        path = export_csv(db_path=db_path, min_confidence=MATCH_THRESHOLD)
        _add_progress(f"Exported to {path}")
        _set_done(f"Exported to {path.name}")
    except Exception as e:
        _add_progress(f"ERROR: {e}")
        _set_done(f"Failed: {e}")


@app.route("/api/download")
def download_csv():
    """Stream a CSV download directly to the browser."""
    import csv
    import io
    from probate_engine.export.leads import build_lead_query

    db_path = app.config.get("db_path") or DB_PATH
    conn = get_connection(db_path)
    query, params = build_lead_query(min_confidence=MATCH_THRESHOLD)
    rows = conn.execute(query, params).fetchall()
    conn.close()

    output = io.StringIO()
    if rows:
        flat = []
        for row in rows:
            d = dict(row)
            enr = None
            if d.get("enrichment_data"):
                try:
                    enr = json.loads(d["enrichment_data"])
                except Exception:
                    pass
            d["pr_address"] = enr.get("current_address", "") if enr else ""
            d["pr_phone"] = (enr.get("phone_numbers") or [""])[0] if enr else ""
            d.pop("enrichment_data", None)
            flat.append(d)
        writer = csv.DictWriter(output, fieldnames=flat[0].keys())
        writer.writeheader()
        writer.writerows(flat)

    csv_data = output.getvalue()
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=probate_leads.csv"},
    )


def run_dashboard(db_path=None, host="0.0.0.0", port=8000):
    """Start the dashboard server."""
    app.config["db_path"] = db_path or DB_PATH
    conn = get_connection(app.config["db_path"])
    init_db(conn)
    conn.close()
    print(f"Starting dashboard on http://localhost:{port}")
    print(f"Dashboard starting at http://localhost:{port}")
    app.run(host=host, port=port, debug=False)

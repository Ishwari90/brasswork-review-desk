"""Local FastAPI review web app for Brasswork Makerspace staff."""

from __future__ import annotations

import argparse
import html
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import uvicorn
from fastapi import FastAPI, Form, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response

from brasswork.decisions import (
    DECISION_LABELS,
    VALID_DECISIONS,
    export_decisions_csv,
    get_decision_history,
    get_latest_decisions,
    init_db,
    record_decision,
)
from brasswork.loader import load_applications
from brasswork.models import LoadedApplication, RuleCheckResult
from brasswork.rules import AreasConfig, evaluate_application_rules, load_areas_config

_BASE_CSS = """
* { box-sizing: border-box; }
body { font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif; margin: 0; min-height: 100vh; background: linear-gradient(180deg, #dcecff 0%, #edf4ff 38%, #f7f8fc 100%); color: #17233b; }
body::before { content: ""; position: fixed; inset: 0; pointer-events: none; z-index: -1; background: radial-gradient(circle at 80% 8%, rgba(255,255,255,.95) 0 8%, transparent 8.2%), radial-gradient(ellipse at 12% 17%, rgba(255,255,255,.72) 0 10%, transparent 10.2%), radial-gradient(ellipse at 48% 72%, rgba(127,181,226,.18) 0 22%, transparent 22.2%), linear-gradient(155deg, transparent 0 55%, rgba(58,125,169,.10) 55.2% 70%, transparent 70.2%); }
body::after { content: ""; position: fixed; left: -4vw; right: -4vw; bottom: -11vh; height: 28vh; pointer-events: none; z-index: -1; background: linear-gradient(170deg, transparent 0 27%, rgba(45,116,145,.20) 27.5% 52%, rgba(20,83,105,.25) 52.5% 100%); clip-path: polygon(0 40%, 12% 13%, 24% 45%, 36% 21%, 50% 52%, 65% 8%, 80% 39%, 92% 16%, 100% 42%, 100% 100%, 0 100%); }
header { position: sticky; top: 0; z-index: 5; background: rgba(13,62,71,.94); color: #fff; padding: 18px 30px; display: flex; justify-content: space-between; align-items: center; box-shadow: 0 8px 24px rgba(20,67,91,.16); backdrop-filter: blur(12px); }
header a { color: #fff; text-decoration: none; font-weight: 750; letter-spacing: .01em; }
header a:hover { color: #c9edff; }
main { max-width: 1240px; margin: 30px auto; padding: 0 22px 64px; }
h1, h2, h3 { color: #183551; letter-spacing: -.02em; }
h1 { font-size: clamp(1.5rem, 2.5vw, 2.2rem); margin: 10px 0 22px; }
.card { background: rgba(255,255,255,.84); border: 1px solid rgba(255,255,255,.92); border-radius: 18px; padding: 22px 24px; margin-bottom: 20px; box-shadow: 0 16px 40px rgba(36,83,124,.10); backdrop-filter: blur(16px); overflow-x: auto; }
.filters { display: flex; flex-wrap: wrap; gap: 12px; align-items: end; }
.filters label { display: flex; flex-direction: column; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; font-weight: 800; gap: 6px; color: #416179; }
input[type="text"], select, textarea { padding: 10px 12px; border: 1px solid #bfd1e3; background: rgba(255,255,255,.82); border-radius: 10px; font-size: 14px; font-family: inherit; color: #19314d; outline: none; }
input[type="text"]:focus, select:focus, textarea:focus { border-color: #3e9bc4; box-shadow: 0 0 0 3px rgba(62,155,196,.16); }
button, .btn { background: linear-gradient(135deg, #146273, #1b8791); color: #fff; border: none; border-radius: 10px; padding: 10px 16px; font-size: 14px; font-weight: 750; cursor: pointer; text-decoration: none; display: inline-block; box-shadow: 0 8px 18px rgba(17,102,115,.16); transition: transform .15s ease, box-shadow .15s ease, filter .15s ease; }
button:hover, .btn:hover { transform: translateY(-1px); filter: brightness(1.06); box-shadow: 0 11px 22px rgba(17,102,115,.22); }
.btn-secondary { background: rgba(73,101,125,.92); }
table { width: 100%; min-width: 880px; border-collapse: separate; border-spacing: 0; font-size: 14px; }
th, td { text-align: left; padding: 13px 12px; border-bottom: 1px solid #e1eaf2; vertical-align: top; }
th { background: rgba(224,237,249,.78); font-weight: 800; color: #284762; text-transform: uppercase; font-size: 11px; letter-spacing: .06em; }
tr:hover td { background: rgba(238,247,255,.72); }
td a { color: #126c91; font-weight: 800; }
.badge { display: inline-block; padding: 4px 9px; border-radius: 999px; font-size: 12px; font-weight: 800; margin: 1px 3px 1px 0; }
.pass { background: #d9f7e9; color: #08704c; }
.fail { background: #ffe1e4; color: #a5223d; }
.unclear { background: #fff0c2; color: #8a5b05; }
.tag { background: #dfeeff; color: #24527a; }
.pending { background: #e9eef5; color: #53677a; }
.draft-banner { background: linear-gradient(135deg, rgba(255,251,225,.94), rgba(255,244,203,.82)); border: 2px solid #e5ad3b; border-radius: 16px; padding: 20px 22px; margin-bottom: 20px; box-shadow: 0 12px 28px rgba(188,135,36,.12); }
.draft-label { font-size: 12px; font-weight: 900; letter-spacing: .08em; color: #80520a; background: #ffe39a; padding: 6px 10px; border-radius: 7px; display: inline-block; margin-bottom: 10px; }
.alert-ok { background: #ddf8ed; border: 1px solid #55c698; color: #075e43; padding: 12px 16px; border-radius: 10px; margin-bottom: 16px; }
.alert-err { background: #ffe5e7; border: 1px solid #e98a98; color: #9b253d; padding: 12px 16px; border-radius: 10px; margin-bottom: 16px; }
.grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
code { background: #edf3f8; color: #24506c; padding: 2px 5px; border-radius: 5px; }
dt { font-weight: 800; color: #416179; font-size: 12px; text-transform: uppercase; letter-spacing: .05em; margin-top: 10px; }
dd { margin: 3px 0 8px; color: #243d56; }
@media (max-width: 820px) { header { padding: 15px 18px; } header a:last-child { font-size: 12px; } main { margin: 20px auto; padding: 0 12px 42px; } .card { padding: 18px 16px; border-radius: 14px; } .grid-2 { grid-template-columns: 1fr; } }
"""


@dataclass
class ReviewDataset:
    """In-memory view of validated current applications, rule checks, and drafts."""

    apps_by_id: dict[str, LoadedApplication]
    ordered_apps: list[LoadedApplication]
    rules_by_id: dict[str, list[RuleCheckResult]]
    drafts_by_id: dict[str, dict[str, Any]]
    areas_config: AreasConfig


def load_review_dataset(input_dir: Path, output_dir: Path) -> ReviewDataset:
    """Load current applications, deterministic rule checks, and AI drafts."""
    load_result = load_applications(input_dir / "applications.jsonl")
    areas_config = load_areas_config(input_dir / "areas.json")

    rules_by_id: dict[str, list[RuleCheckResult]] = {}
    for app in load_result.current:
        rules_by_id[app.application_id] = evaluate_application_rules(app, areas_config)

    drafts_by_id: dict[str, dict[str, Any]] = {}
    drafts_path = output_dir / "drafts.jsonl"
    if drafts_path.is_file():
        for line in drafts_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            draft = json.loads(stripped)
            app_id = draft.get("application_id")
            if isinstance(app_id, str):
                drafts_by_id[app_id] = draft

    apps_by_id = {app.application_id: app for app in load_result.current}
    return ReviewDataset(
        apps_by_id=apps_by_id,
        ordered_apps=load_result.current,
        rules_by_id=rules_by_id,
        drafts_by_id=drafts_by_id,
        areas_config=areas_config,
    )


def _e(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def _page_shell(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{_e(title)} — Brasswork Review Desk</title>"
        f"<style>{_BASE_CSS}</style></head><body>"
        "<header><div><a href='/'>Brasswork Makerspace · Review Desk</a></div>"
        "<div><a href='/decisions.csv'>Download decisions.csv</a></div></header>"
        f"<main>{body}</main></body></html>"
    )


def _rule_summary(checks: list[RuleCheckResult]) -> tuple[int, int, int]:
    p = sum(1 for c in checks if c.result == "pass")
    f = sum(1 for c in checks if c.result == "fail")
    u = sum(1 for c in checks if c.result == "unclear")
    return p, f, u


def filter_applications(
    dataset: ReviewDataset,
    latest_decisions: dict[str, dict[str, Any]],
    q: str = "",
    area: str = "",
    decision: str = "",
    needs_review: str = "",
    rule_status: str = "",
) -> list[LoadedApplication]:
    """Filter current applications according to queue query parameters."""
    q_norm = q.strip().lower()
    filtered: list[LoadedApplication] = []

    for app in dataset.ordered_apps:
        app_id = app.application_id
        applicant_name = str(app.raw.get("applicant", {}).get("name") or "")
        req_areas = app.raw.get("requested_areas", [])
        checks = dataset.rules_by_id.get(app_id, [])
        draft = dataset.drafts_by_id.get(app_id, {})
        current_dec = latest_decisions.get(app_id)
        dec_val = current_dec["decision"] if current_dec else "pending"

        if q_norm and q_norm not in app_id.lower() and q_norm not in applicant_name.lower():
            continue
        if area and area not in req_areas:
            continue
        if decision and dec_val != decision:
            continue
        if needs_review == "true" and not bool(draft.get("needs_review")):
            continue
        if needs_review == "false" and bool(draft.get("needs_review")):
            continue

        _, fails, unclears = _rule_summary(checks)
        if rule_status == "issues" and (fails + unclears) == 0:
            continue
        if rule_status == "fail" and fails == 0:
            continue
        if rule_status == "unclear" and unclears == 0:
            continue

        filtered.append(app)

    return filtered


def _render_list_page(
    dataset: ReviewDataset,
    apps: list[LoadedApplication],
    latest_decisions: dict[str, dict[str, Any]],
    q: str,
    area: str,
    decision: str,
    needs_review: str,
    rule_status: str,
    exported_count: int | None = None,
) -> str:
    banner = ""
    if exported_count is not None:
        banner = f"<div class='alert-ok'>Exported {exported_count} decision(s) to <code>decisions.csv</code>.</div>"

    area_options = ["<option value=''>All areas</option>"]
    for a_id in sorted(dataset.areas_config.areas):
        sel = " selected" if area == a_id else ""
        area_options.append(f"<option value='{_e(a_id)}'{sel}>{_e(a_id)}</option>")

    def _opt(val: str, label: str, current: str) -> str:
        sel = " selected" if current == val else ""
        return f"<option value='{_e(val)}'{sel}>{_e(label)}</option>"

    filter_html = f"""
    <div class='card'>
      <form method='get' action='/' class='filters'>
        <label>Search ID or Name
          <input type='text' name='q' value='{_e(q)}' placeholder='APP-12345 or name'>
        </label>
        <label>Requested Area
          <select name='area'>{''.join(area_options)}</select>
        </label>
        <label>Staff Decision
          <select name='decision'>
            {_opt('', 'All decisions', decision)}
            {_opt('pending', 'Pending', decision)}
            {_opt('book_induction', 'Book an induction', decision)}
            {_opt('ask_more_info', 'Ask for more information', decision)}
            {_opt('decline', 'Decline', decision)}
          </select>
        </label>
        <label>Needs Review
          <select name='needs_review'>
            {_opt('', 'All', needs_review)}
            {_opt('true', 'Needs review', needs_review)}
            {_opt('false', 'No review flag', needs_review)}
          </select>
        </label>
        <label>Rule Checks
          <select name='rule_status'>
            {_opt('', 'All', rule_status)}
            {_opt('issues', 'Has fail or unclear', rule_status)}
            {_opt('fail', 'Has fail', rule_status)}
            {_opt('unclear', 'Has unclear', rule_status)}
          </select>
        </label>
        <button type='submit'>Filter</button>
        <a href='/' class='btn btn-secondary'>Reset</a>
      </form>
      <form method='post' action='/export' style='margin-top: 12px; display: flex; justify-content: space-between; align-items: center;'>
        <span>Showing <strong>{len(apps)}</strong> of <strong>{len(dataset.ordered_apps)}</strong> current applications ({len(latest_decisions)} decided)</span>
        <button type='submit'>Export decisions.csv</button>
      </form>
    </div>
    """

    rows_html: list[str] = []
    for app in apps:
        app_id = app.application_id
        name = app.raw.get("applicant", {}).get("name", "")
        areas = ", ".join(app.raw.get("requested_areas", []))
        p, f, u = _rule_summary(dataset.rules_by_id.get(app_id, []))
        rule_badges = (
            f"<span class='badge pass'>{p} pass</span> "
            f"<span class='badge fail'>{f} fail</span> "
            f"<span class='badge unclear'>{u} unclear</span>"
        )
        draft = dataset.drafts_by_id.get(app_id)
        if draft:
            tags_html = "".join(f"<span class='badge tag'>{_e(t)}</span>" for t in draft.get("tags", [])) or "—"
            nr_html = (
                "<span class='badge unclear'>Yes</span>"
                if draft.get("needs_review")
                else "<span class='badge pass'>No</span>"
            )
        else:
            tags_html = "<em>No draft</em>"
            nr_html = "—"

        dec = latest_decisions.get(app_id)
        if dec:
            d_key = dec["decision"]
            cls = "pass" if d_key == "book_induction" else ("unclear" if d_key == "ask_more_info" else "fail")
            dec_html = f"<span class='badge {cls}'>{_e(DECISION_LABELS.get(d_key, d_key))}</span>"
        else:
            dec_html = "<span class='badge pending'>Pending</span>"

        rows_html.append(
            "<tr>"
            f"<td><a href='/applications/{_e(app_id)}'><strong>{_e(app_id)}</strong></a></td>"
            f"<td>{_e(name)}</td>"
            f"<td>{_e(areas)}</td>"
            f"<td>{rule_badges}</td>"
            f"<td>{tags_html}</td>"
            f"<td>{nr_html}</td>"
            f"<td>{dec_html}</td>"
            "</tr>"
        )

    table_html = (
        "<div class='card'><table><thead><tr>"
        "<th>ID</th><th>Applicant</th><th>Requested Areas</th><th>Rule Summary</th>"
        "<th>AI Draft Tags</th><th>Needs Review</th><th>Staff Decision</th>"
        "</tr></thead><tbody>"
        + ("".join(rows_html) or "<tr><td colspan='7'>No matching applications.</td></tr>")
        + "</tbody></table></div>"
    )
    return _page_shell("Applications", banner + filter_html + table_html)


def _render_detail_page(
    app: LoadedApplication,
    checks: list[RuleCheckResult],
    draft: dict[str, Any] | None,
    history: list[dict[str, Any]],
    error_msg: str = "",
    saved_ok: bool = False,
) -> str:
    raw = app.raw
    applicant = raw.get("applicant") or {}
    guardian = raw.get("guardian")
    emergency = raw.get("emergency_contact") or {}
    avail = raw.get("availability") or {}
    inductions = raw.get("inductions") or []

    alerts = ""
    if error_msg:
        alerts += f"<div class='alert-err'>{_e(error_msg)}</div>"
    if saved_ok:
        alerts += "<div class='alert-ok'>Staff decision saved to history.</div>"

    windows_str = ", ".join(
        f"{w.get('day')} {w.get('from')}-{w.get('to')}" for w in (avail.get("windows") or [])
    ) or "None"
    inductions_str = ", ".join(
        f"{i.get('induction')} ({i.get('completed_on')})" for i in inductions
    ) or "None"
    guardian_str = (
        f"{guardian.get('name', '')} ({guardian.get('relationship', '')}, {guardian.get('phone', '')})"
        if isinstance(guardian, dict)
        else "None"
    )

    app_card = f"""
    <div class='card'>
      <h2>Application {_e(app.application_id)}</h2>
      <div class='grid-2'>
        <dl>
          <dt>Applicant</dt><dd>{_e(applicant.get('name'))}</dd>
          <dt>Email / Phone</dt><dd>{_e(applicant.get('email') or '—')} / {_e(applicant.get('phone') or '—')}</dd>
          <dt>DOB / Stated Age</dt><dd>{_e(applicant.get('date_of_birth') or '—')} (stated: {_e(applicant.get('stated_age') if applicant.get('stated_age') is not None else '—')})</dd>
          <dt>Channel / Submitted At</dt><dd>{_e(raw.get('channel'))} · {_e(raw.get('submitted_at'))}</dd>
          <dt>Requested Areas</dt><dd>{_e(', '.join(raw.get('requested_areas', [])))}</dd>
        </dl>
        <dl>
          <dt>Guardian</dt><dd>{_e(guardian_str)}</dd>
          <dt>Emergency Contact</dt><dd>{_e(emergency.get('name', '—'))} ({_e(emergency.get('relationship', '—'))}, {_e(emergency.get('phone', '—'))})</dd>
          <dt>Availability ({_e(avail.get('timezone') or 'missing timezone')})</dt><dd>{_e(windows_str)}</dd>
          <dt>Availability Notes</dt><dd>{_e(avail.get('notes') or '—')}</dd>
          <dt>Inductions on Record</dt><dd>{_e(inductions_str)}</dd>
        </dl>
      </div>
      <dl>
        <dt>Experience</dt><dd>{_e(raw.get('experience') or '—')}</dd>
        <dt>Project Idea</dt><dd>{_e(raw.get('project_idea') or '—')}</dd>
      </dl>
    </div>
    """

    rule_rows = "".join(
        "<tr>"
        f"<td><strong>{_e(rc.area_id)}</strong></td>"
        f"<td>{_e(rc.check)}</td>"
        f"<td><span class='badge {_e(rc.result)}'>{_e(rc.result)}</span></td>"
        f"<td>{_e(rc.detail)}</td>"
        "</tr>"
        for rc in checks
    )
    rules_card = (
        "<div class='card'><h3>Deterministic Rule Checks</h3>"
        "<table><thead><tr><th>Area</th><th>Check</th><th>Result</th><th>Detail</th></tr></thead>"
        f"<tbody>{rule_rows}</tbody></table></div>"
    )

    if draft:
        tags_html = "".join(f"<span class='badge tag'>{_e(t)}</span>" for t in draft.get("tags", [])) or "None"
        sug_html = "".join(
            f"<li><strong>{_e(s.get('area_id'))}</strong>: {_e(s.get('reason'))}</li>"
            for s in draft.get("suggested_areas", [])
        ) or "<li>None</li>"
        ev_html = "".join(
            f"<li><code>{_e(ev.get('field'))}</code>: “{_e(ev.get('quote'))}”</li>"
            for ev in draft.get("evidence", [])
        ) or "<li>None</li>"
        q_html = "".join(f"<li>{_e(q)}</li>" for q in draft.get("questions_for_staff", [])) or "<li>None</li>"
        rr_html = "".join(f"<li>{_e(r)}</li>" for r in draft.get("review_reasons", [])) or "<li>None</li>"
        draft_card = f"""
        <div class='draft-banner'>
          <div class='draft-label'>AI DRAFT — NOT A DECISION</div>
          <div style='font-size: 13px; color: #555; margin-bottom: 10px;'>
            Source: <code>{_e(draft.get('drafted_by'))}</code> · Model: <code>{_e(draft.get('model') or 'offline')}</code> ·
            Needs review: <strong>{_e(draft.get('needs_review'))}</strong>
          </div>
          <p><strong>Summary:</strong> {_e(draft.get('summary'))}</p>
          <p><strong>Tags:</strong> {tags_html}</p>
          <div class='grid-2'>
            <div><strong>Suggested Areas</strong><ul>{sug_html}</ul></div>
            <div><strong>Evidence</strong><ul>{ev_html}</ul></div>
            <div><strong>Questions for Staff</strong><ul>{q_html}</ul></div>
            <div><strong>Review Reasons</strong><ul>{rr_html}</ul></div>
          </div>
        </div>
        """
    else:
        draft_card = "<div class='draft-banner'><div class='draft-label'>AI DRAFT — NOT A DECISION</div><p>No draft found in output/drafts.jsonl.</p></div>"

    current_dec = history[0]["decision"] if history else ""
    form_card = f"""
    <div class='card'>
      <h3>Record Staff Decision</h3>
      <form method='post' action='/applications/{_e(app.application_id)}/decision'>
        <div style='display: flex; gap: 18px; margin-bottom: 12px; flex-wrap: wrap;'>
          <label><input type='radio' name='decision' value='book_induction' {'checked' if current_dec == 'book_induction' else ''} required> Book an induction</label>
          <label><input type='radio' name='decision' value='ask_more_info' {'checked' if current_dec == 'ask_more_info' else ''}> Ask for more information</label>
          <label><input type='radio' name='decision' value='decline' {'checked' if current_dec == 'decline' else ''}> Decline (reason required)</label>
        </div>
        <div style='margin-bottom: 10px;'>
          <label style='display:block; font-weight:600; font-size:13px; margin-bottom:4px;'>Reason / Staff Note</label>
          <textarea name='reason' rows='3' style='width: 100%; box-sizing: border-box;' placeholder='Required if declining; optional note otherwise'></textarea>
        </div>
        <div style='display: flex; gap: 12px; align-items: end;'>
          <label style='font-weight:600; font-size:13px;'>Reviewer
            <input type='text' name='reviewer' value='staff' style='display:block; margin-top:4px;'>
          </label>
          <button type='submit'>Save Decision</button>
        </div>
      </form>
    </div>
    """

    hist_rows = "".join(
        "<tr>"
        f"<td>{_e(h['decided_at'])}</td>"
        f"<td>{_e(DECISION_LABELS.get(h['decision'], h['decision']))}</td>"
        f"<td>{_e(h['reason'] or '—')}</td>"
        f"<td>{_e(h['reviewer'])}</td>"
        "</tr>"
        for h in history
    )
    empty_hist_row = "<tr><td colspan='4'>No decisions recorded yet.</td></tr>"
    history_card = (
        "<div class='card'><h3>Decision History</h3>"
        "<table><thead><tr><th>Timestamp (UTC)</th><th>Decision</th><th>Reason</th><th>Reviewer</th></tr></thead>"
        f"<tbody>{hist_rows or empty_hist_row}</tbody></table></div>"
    )

    back_link = "<p><a href='/'>&larr; Back to all applications</a></p>"
    return _page_shell(
        app.application_id,
        back_link + alerts + app_card + rules_card + draft_card + form_card + history_card,
    )


def create_app(input_dir: Path, output_dir: Path) -> FastAPI:
    """Create the FastAPI review application."""
    app = FastAPI(title="Brasswork Review Desk")
    db_path = output_dir / "decisions.db"
    csv_path = output_dir / "decisions.csv"
    init_db(db_path)

    @app.get("/", response_class=HTMLResponse)
    def list_applications(
        q: str = Query(default=""),
        area: str = Query(default=""),
        decision: str = Query(default=""),
        needs_review: str = Query(default=""),
        rule_status: str = Query(default=""),
        exported: int | None = Query(default=None),
    ) -> HTMLResponse:
        dataset = load_review_dataset(input_dir, output_dir)
        latest = get_latest_decisions(db_path)
        filtered = filter_applications(
            dataset, latest, q=q, area=area, decision=decision, needs_review=needs_review, rule_status=rule_status
        )
        return HTMLResponse(
            _render_list_page(
                dataset, filtered, latest, q, area, decision, needs_review, rule_status, exported_count=exported
            )
        )

    @app.get("/applications/{application_id}", response_class=HTMLResponse)
    def application_detail(
        application_id: str, saved: int = Query(default=0)
    ) -> HTMLResponse:
        dataset = load_review_dataset(input_dir, output_dir)
        loaded = dataset.apps_by_id.get(application_id)
        if loaded is None:
            raise HTTPException(status_code=404, detail=f"Application {application_id} not found")
        checks = dataset.rules_by_id.get(application_id, [])
        draft = dataset.drafts_by_id.get(application_id)
        history = get_decision_history(db_path, application_id)
        return HTMLResponse(
            _render_detail_page(loaded, checks, draft, history, saved_ok=bool(saved))
        )

    @app.post("/applications/{application_id}/decision", response_model=None)
    def save_decision(
        application_id: str,
        decision: str = Form(...),
        reason: str = Form(default=""),
        reviewer: str = Form(default="staff"),
    ) -> Response:
        dataset = load_review_dataset(input_dir, output_dir)
        loaded = dataset.apps_by_id.get(application_id)
        if loaded is None:
            raise HTTPException(status_code=404, detail=f"Application {application_id} not found")
        try:
            record_decision(db_path, application_id, decision, reason=reason, reviewer=reviewer)
        except ValueError as exc:
            checks = dataset.rules_by_id.get(application_id, [])
            draft = dataset.drafts_by_id.get(application_id)
            history = get_decision_history(db_path, application_id)
            return HTMLResponse(
                _render_detail_page(loaded, checks, draft, history, error_msg=str(exc)),
                status_code=400,
            )
        return RedirectResponse(url=f"/applications/{application_id}?saved=1", status_code=303)

    @app.post("/export")
    def export_decisions() -> RedirectResponse:
        count = export_decisions_csv(db_path, csv_path)
        query = urlencode({"exported": count})
        return RedirectResponse(url=f"/?{query}", status_code=303)

    @app.get("/decisions.csv")
    def download_decisions_csv() -> FileResponse:
        export_decisions_csv(db_path, csv_path)
        return FileResponse(csv_path, media_type="text/csv", filename="decisions.csv")

    return app


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="brasswork-app",
        description="Start the local Brasswork Makerspace review web app.",
    )
    parser.add_argument("--input", type=Path, default=Path("data"), help="Input data directory")
    parser.add_argument("--output", type=Path, default=Path("output"), help="Output directory")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    parser.add_argument("--port", type=int, default=8000, help="Bind port")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    web_app = create_app(args.input, args.output)
    uvicorn.run(web_app, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

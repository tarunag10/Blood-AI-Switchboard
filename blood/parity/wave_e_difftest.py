#!/usr/bin/env python3
"""Differential parity for wave_e (AI Switchboard insights/briefing/savings/activity)."""
import json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parent
BLOOD = os.environ.get("WAVE_E_BIN", str(ROOT.parent / "switchboard"))
REPO = Path("/home/tarun/work/Blood-AI-Switchboard")
SRC_LIB = REPO / "src" / "lib"
RUST_SRC = REPO / "src-tauri" / "src"
ORACLE_DIR = ROOT / "rust_oracle"
ORACLE_TARGET = Path("/tmp/we-rust-oracle-target")
ORACLE_BIN = ORACLE_TARGET / "debug" / "we-rust-oracle"

passed = 0
failed = 0
failures = []

def check(name, actual, expected, as_json=True):
    global passed, failed
    if as_json:
        try:
            a = json.loads(actual) if isinstance(actual, str) else actual
            e = json.loads(expected) if isinstance(expected, str) else expected
        except Exception as ex:
            ok = False; a = f"json-error:{ex}:{str(actual)[:200]}"; e = expected
        else:
            ok = a == e
    else:
        ok = actual == expected; a, e = actual, expected
    if ok:
        passed += 1
    else:
        failed += 1
        failures.append((name, a, e))
        print(f"FAIL {name}\n  actual:   {str(a)[:600]}\n  expected: {str(e)[:600]}")

def run(cmd, env=None, input_text=None):
    return subprocess.run(cmd, capture_output=True, text=True, env=env, input=input_text)

def ensure_rust_oracle():
    for f in ["models.rs", "analytics_models.rs", "analytics_normalization.rs", "insights.rs",
              "daily_briefing.rs", "analytics_store.rs", "activity_facts.rs"]:
        shutil.copyfile(RUST_SRC / f, ORACLE_DIR / "src" / f)
    store = ORACLE_DIR / "src" / "analytics_store.rs"
    text = store.read_text()
    marker = "pub fn oracle_safe_day_key"
    if marker not in text:
        with open(store, "a") as f:
            f.write('''

pub fn oracle_safe_day_key(k: &str) -> bool { safe_day_key(k) }
pub fn oracle_safe_event_id(k: &str) -> bool { safe_event_id(k) }
pub fn oracle_snapshot_path(root: &Path, day_key: &str) -> Option<String> {
    snapshot_path(root, day_key).ok().map(|p| p.to_string_lossy().to_string())
}
pub fn oracle_event_path(root: &Path, id: &str, occurred_at: &str) -> Option<String> {
    if !safe_event_id(id) { return None; }
    let dt = chrono::DateTime::parse_from_rfc3339(occurred_at).ok()?.with_timezone(&chrono::Utc);
    Some(events_directory(root).join(dt.date_naive().to_string()).join(format!("{id}.json")).to_string_lossy().to_string())
}
''')
    r = run(["cargo", "build", "--offline", "--manifest-path", str(ORACLE_DIR / "Cargo.toml")],
            env={**os.environ, "CARGO_TARGET_DIR": str(ORACLE_TARGET)})
    if r.returncode != 0:
        r = run(["cargo", "build", "--manifest-path", str(ORACLE_DIR / "Cargo.toml")],
                env={**os.environ, "CARGO_TARGET_DIR": str(ORACLE_TARGET)})
        if r.returncode != 0:
            print(r.stderr[-2000:]); sys.exit(1)

def run_rust_cases(cases):
    r = run([str(ORACLE_BIN)], input_text=json.dumps(cases), env={**os.environ, "TZ": "UTC"})
    if r.returncode != 0:
        print("Rust oracle failed:", r.stderr[-2000:]); sys.exit(1)
    return json.loads(r.stdout)

# ---------------- TS oracle ----------------
def prepare_ts(tmp):
    d = Path(tmp) / "ts"; d.mkdir(parents=True, exist_ok=True)
    s = (SRC_LIB / "savingsCalculator.ts").read_text().replace('from "./platformInfo"', 'from "./platformInfo.ts"')
    (d / "savingsCalculator.ts").write_text(s)
    (d / "platformInfo.ts").write_text('export function platformDisplayName(): string { return "AI Switchboard for Mac"; }\n')
    shutil.copyfile(ROOT / "ts_oracle.mjs", d / "ts_oracle.mjs")
    return d

def run_ts_cases(tmp, cases):
    d = prepare_ts(tmp)
    r = run(["node", str(d / "ts_oracle.mjs")], input_text=json.dumps(cases))
    if r.returncode != 0:
        print("TS oracle failed:", r.stderr[-2000:]); sys.exit(1)
    return json.loads(r.stdout)

def write_fixture(tmp, name, case):
    p = Path(tmp) / f"{name}.json"
    p.write_text(json.dumps(case))
    return str(p)

def saved_dashboard(full=False):
    base = {
        "sessionRequests": 4, "sessionEstimatedSavingsUsd": 1.5,
        "sessionEstimatedTokensSaved": 1500, "sessionSavingsPct": 12.5,
        "recentUsage": [{"estimatedInputTokens": 1000, "estimatedOutputTokens": 250},
                        {"estimatedInputTokens": 500, "estimatedOutputTokens": 50}],
        "lifetimeRequests": 10, "lifetimeEstimatedSavingsUsd": 2.5,
        "lifetimeEstimatedTokensSaved": 2500, "savingsHistoryLoaded": True,
        "dailySavings": [
            {"date": "2026-12-31", "estimatedSavingsUsd": 0.5, "estimatedTokensSaved": 500, "totalTokensSent": 2000},
            {"date": "2026-12-30", "estimatedSavingsUsd": 0.25, "estimatedTokensSaved": 250, "totalTokensSent": 1000},
            {"date": "2026-12-26", "estimatedSavingsUsd": 0.25, "estimatedTokensSaved": 250, "totalTokensSent": 1000},
            {"date": "2026-12-25", "estimatedSavingsUsd": 0.25, "estimatedTokensSaved": 250, "totalTokensSent": 1000},
            {"date": "2026-11-30", "estimatedSavingsUsd": 0.25, "estimatedTokensSaved": 250, "totalTokensSent": 1000},
        ],
    }
    if full:
        base.update({
            "appVersion": "0.0.2", "launchExperience": "dashboard", "bootstrapComplete": True,
            "pythonRuntimeInstalled": True, "outputReduction": None, "hourlySavings": [],
            "tools": [], "clients": [], "insights": [],
            "requiredTermsVersion": 0, "acceptedTermsVersion": 0, "termsUrl": "",
        })
        for ev in base["recentUsage"]:
            ev.setdefault("id", "u")
            ev.setdefault("timestamp", "2026-12-31T09:00:00Z")
            ev.setdefault("client", "a")
            ev.setdefault("workspace", "/w")
            ev.setdefault("upstreamTarget", "p")
            ev.setdefault("stages", [])
            ev.setdefault("estimatedCostSavingsUsd", 0.0)
            ev.setdefault("latencyMs", 1)
            ev.setdefault("outcome", "success")
    return base

def build_savings_cases():
    cases = []
    for b, o in [(480, 180), (0, 10), (-5, -3), (1400, 520), (3200, 900), (100, 100), (10, 0)]:
        cases.append({"op": "addon", "baselineTokens": b, "optimizedTokens": o})
    for sc in ["session", "repo", "today", "week", "month", "lifetime"]:
        cases.append({"op": "scope_label", "scope": sc, "today": "2026-12-31"})
        cases.append({"op": "scope_definition", "scope": sc, "today": "2026-12-31"})
    for sc in ["session", "repo", "today", "week", "month", "lifetime"]:
        cases.append({"op": "summary", "scope": sc, "today": "2026-12-31", "dashboard": saved_dashboard()})
    d_no_hist = saved_dashboard(); d_no_hist["savingsHistoryLoaded"] = False
    cases.append({"op": "summary", "scope": "lifetime", "today": "2026-12-31", "dashboard": d_no_hist})
    d_zero = saved_dashboard(); d_zero["recentUsage"] = []; d_zero["sessionEstimatedTokensSaved"] = 0; d_zero["sessionSavingsPct"] = 15
    cases.append({"op": "summary", "scope": "session", "today": "2026-12-31", "dashboard": d_zero})
    rt = {"runtimeStatus": {"rtk": {
        "totalSaved": 4096, "totalCommands": 3, "totalInput": 10000, "totalOutput": 500, "totalTimeMs": 1500,
        "daily": [
            {"date": "2026-12-31", "savedTokens": 1000, "commands": 2, "inputTokens": 3000, "outputTokens": 100, "totalTimeMs": 500},
            {"date": "2026-12-30", "savedTokens": 500, "commands": 1, "inputTokens": 1000},
        ]}},
        "repoSavings": {"bestPackTokensAvoided": 1200, "bestPack": {"title": "Auth pack"}},
        "cavemanSavings": {"tokensAvoided": 300},
        "ponytailSavings": {"tokensAvoided": 200},
        "markitdownSavings": {"tokensAvoided": 100},
        "rtkToday": {"savedTokens": 2048, "commands": 2, "inputTokens": 5000, "outputTokens": 200, "totalTimeMs": 999},
        "attributionEvents": [
            {"scope": "session", "source": "rtk", "confidence": "inferred", "deltaTokensSaved": 10, "deltaUsd": 0.1, "totalTokensSent": 0, "requestDelta": 1, "observedAt": "2026-12-31T09:00:00Z", "evidence": ["first"]},
            {"scope": "session", "source": "rtk", "confidence": "measured", "deltaTokensSaved": 20, "deltaUsd": 0.2, "totalTokensSent": 0, "requestDelta": 2, "observedAt": "2026-12-31T09:30:00Z", "evidence": []},
            {"scope": "session", "source": "headroom_engine", "confidence": "estimated", "deltaTokensSaved": 5, "deltaUsd": 0.05, "totalTokensSent": 100, "requestDelta": 1, "observedAt": "2026-12-31T09:10:00Z", "evidence": ["h"]},
            {"scope": "session", "source": "caveman", "confidence": "estimated", "deltaTokensSaved": 5, "deltaUsd": 0.0, "totalTokensSent": 0, "requestDelta": 0, "observedAt": "2026-12-31T09:20:00Z", "evidence": []},
            {"scope": "session", "source": "repo_intelligence", "confidence": "estimated", "deltaTokensSaved": 0, "deltaUsd": 0.0, "totalTokensSent": 0, "requestDelta": 0, "evidence": []},
        ]}
    for sc in ["session", "repo", "today", "week", "month", "lifetime"]:
        cases.append({"op": "breakdown", "scope": sc, "today": "2026-12-31", "dashboard": saved_dashboard(), "options": rt})
        cases.append({"op": "ledger", "scope": sc, "today": "2026-12-31", "recordedAt": "2026-12-31T10:00:00Z", "dashboard": saved_dashboard(), "options": rt})
    anom = {"attributionEvents": [
        {"scope": "session", "source": "rtk", "confidence": "measured", "deltaTokensSaved": -100, "deltaUsd": -0.5, "totalTokensSent": 60000, "requestDelta": 3, "observedAt": "2026-12-31T09:00:00Z", "evidence": ["ev"]},
        {"scope": "session", "source": "rtk", "confidence": "measured", "deltaTokensSaved": 100, "deltaUsd": 0.0, "totalTokensSent": 60000, "requestDelta": 1, "observedAt": "2026-12-31T10:00:00Z", "evidence": []},
        {"scope": "session", "source": "caveman", "confidence": "estimated", "deltaTokensSaved": -10, "deltaUsd": -0.01, "totalTokensSent": 100, "requestDelta": 1, "observedAt": "2026-12-31T08:00:00Z", "evidence": []},
    ]}
    for sc in ["session", "lifetime"]:
        cases.append({"op": "anomalies", "scope": sc, "recordedAt": "2026-12-31T11:00:00Z", "options": anom})
    cases.append({"op": "alerts_text", "scope": "session", "recordedAt": "2026-12-31T11:00:00Z", "options": anom})
    cases.append({"op": "alerts_text", "scope": "session", "recordedAt": "2026-12-31T11:00:00Z", "options": {"attributionEvents": []}})
    rows = [
        {"id": "headroom", "label": "Headroom", "source": "headroom_engine", "kind": "runtime", "confidence": "measured", "savedTokens": 1500, "savedUsd": 1.5, "detail": "Runtime compression measured in this app session.", "scope": "session", "recordedAt": "2026-12-31T09:30:00Z", "caveat": "Observed from local counters for this source."},
        {"id": "rtk_attribution_events", "label": "RTK", "source": "rtk", "kind": "command_output", "confidence": "measured", "savedTokens": 30, "savedUsd": 0.3, "detail": "2 measured RTK session events.", "scope": "session", "recordedAt": "2026-12-31T09:30:00Z", "caveat": "Observed from append-only backend attribution events."},
        {"id": "caveman", "label": "Caveman", "source": "caveman", "kind": "terse_output", "confidence": "inferred", "savedTokens": 300, "savedUsd": None, "detail": "Terse handoff.", "scope": "session", "recordedAt": "2026-12-31T10:00:00Z", "caveat": "Modelled from a template, context-pack, or workflow delta."},
    ]
    for flt in ["all", "measured", "estimated", "inferred"]:
        cases.append({"op": "filtered", "scope": "session", "recordedAt": "2026-12-31T10:00:00Z", "filter": flt, "rows": rows})
    for allc, flt in [(0, "all"), (3, "all"), (3, "measured")]:
        cases.append({"op": "empty", "allRowCount": allc, "filter": flt})
    cases.append({"op": "format_conf", "measuredTokens": 1234, "estimatedTokens": 50, "inferredTokens": 0})
    cases.append({"op": "format_conf", "measuredTokens": 0, "estimatedTokens": 1000000, "inferredTokens": 1234567})
    for t, m, e, i in [(0, 0, 0, 0), (100, 50, 25, 25), (3, 1, 1, 1), (7, 0, 0, 0)]:
        cases.append({"op": "format_attribution", "totalTokens": t, "measuredTokens": m, "estimatedTokens": e, "inferredTokens": i})
    cases.append({"op": "format_ledger_share", "scope": "session", "recordedAt": "2026-12-31T10:00:00Z", "filter": "all", "rows": rows, "options": {"attributionEvents": anom["attributionEvents"]}})
    cases.append({"op": "format_ledger_share", "scope": "today", "recordedAt": "2026-12-31T10:00:00Z", "filter": "measured", "rows": [], "options": {}})
    for sc in ["session", "lifetime"]:
        cases.append({"op": "format_calc_share", "scope": sc, "today": "2026-12-31", "recordedAt": "2026-12-31T10:00:00Z", "dashboard": saved_dashboard(), "options": rt})
    return cases

def run_savings_parity(tmp):
    cases = build_savings_cases()
    expected = run_ts_cases(tmp, cases)
    for idx, (case, exp) in enumerate(zip(cases, expected)):
        name = f"ts:{case['op']}:{idx}"
        p = write_fixture(tmp, f"sav_{idx}", case)
        text_ops = {"scope_label", "scope_definition", "alerts_text", "format_conf", "format_attribution", "format_ledger_share", "format_calc_share"}
        args = [BLOOD, "savings", p] + ([] if case["op"] in text_ops else ["--json"])
        br = run(args)
        if br.returncode != 0:
            check(name + ":rc", br.returncode, 0, as_json=False); continue
        out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
        if case["op"] in text_ops:
            check(name, out, exp, as_json=False)
        else:
            check(name, out, exp, as_json=True)

# ---------------- insights / briefing ----------------
def usage_event(eid="u1", ts="2026-12-31T09:00:00Z", client="a", upstream="p", inp=100, out=10, cost=0.0, outcome="success", saved=0):
    return {"id": eid, "timestamp": ts, "client": client, "workspace": "/w", "upstreamTarget": upstream,
            "stages": [{"stageId": "s", "stageName": "S", "applied": True, "estimatedTokensSaved": saved, "addedLatencyMs": 0, "notes": []}],
            "estimatedInputTokens": inp, "estimatedOutputTokens": out, "estimatedCostSavingsUsd": cost,
            "latencyMs": 5, "outcome": outcome}

def attr_event(aid="a1", ts="2026-12-31T09:00:00Z", source="rtk", conf="measured", tokens=10, usd=0.1, sent=100, req=1):
    return {"schemaVersion": 1, "id": aid, "observedAt": ts, "scope": "session", "source": source,
            "confidence": conf, "deltaTokensSaved": tokens, "deltaUsd": usd,
            "totalTokensSent": sent, "requestDelta": req, "evidence": ["fixture"]}

def today_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def dash(usage, attribution, daily=None, tools=None, insights=None, python=True):
    return {
        "appVersion": "0.0.2", "launchExperience": "dashboard", "bootstrapComplete": True,
        "pythonRuntimeInstalled": python, "lifetimeRequests": 0, "lifetimeEstimatedSavingsUsd": 0.0,
        "lifetimeEstimatedTokensSaved": 0, "sessionRequests": 0, "sessionEstimatedSavingsUsd": 0.0,
        "sessionEstimatedTokensSaved": 0, "sessionSavingsPct": 0.0, "outputReduction": None,
        "dailySavings": daily or [], "hourlySavings": [], "savingsHistoryLoaded": True,
        "tools": tools or [], "clients": [], "recentUsage": usage, "insights": insights or [],
        "requiredTermsVersion": 0, "acceptedTermsVersion": 0, "termsUrl": "",
    }

def run_insights_parity(tmp):
    cases = []
    usage_sets = [
        [],
        [usage_event(cost=1.234)],
        [usage_event(cost=0.5), usage_event("u2", cost=0.25)],
        [usage_event(cost=12.345), usage_event("u2", cost=0.005), usage_event("u3", cost=0.0)],
    ]
    for u in usage_sets:
        cases.append({"op": "insights", "usage": u})
    expected = run_rust_cases(cases)
    for idx, (case, exp) in enumerate(zip(cases, expected)):
        fx = {"nowSecs": 1767175200, "pythonRuntimeInstalled": True, "clients": [{"installed": True}],
              "recentUsage": case["usage"]}
        p = write_fixture(tmp, f"ins_{idx}", fx)
        br = run([BLOOD, "insights", p, "--json"])
        out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
        got = json.loads(out)["insights"]
        want = json.loads(json.dumps(exp))
        norm = lambda arr: [dict(x, id=re.sub(r"savings-\d+", "savings-NOW", x["id"])) for x in arr]
        check(f"insights:{idx}", json.dumps(norm(got)), json.dumps(norm(want)))

def run_briefing_parity(tmp, day, nowstr):
    cases = []
    # fixtures must be full usage events for Rust
    def dcase(usage, attrib, **kw):
        return {"op": "briefing", "dashboard": dash(usage, attrib, **kw), "attribution": attrib}
    cases.append(dcase([], []))
    cases.append(dcase([usage_event(inp=10, outcome="success")], []))
    cases.append(dcase([usage_event(inp=10, outcome="success")], [], daily=[{"date": day, "estimatedSavingsUsd": 1.0, "estimatedTokensSaved": 10, "actualCostUsd": 0.25, "totalTokensSent": 100}]))
    cases.append(dcase([usage_event(outcome="error"), usage_event("u2", ts=f"{day}T09:10:00Z", outcome="error")], []))
    cases.append(dcase([usage_event("u1", client="Codex", upstream="https://a", inp=50000), usage_event("u2", ts=f"{day}T09:10:00Z", client="codex", upstream="https://b", inp=500)], []))
    cases.append(dcase([usage_event("u1", client="Codex", upstream="https://A", inp=50000, outcome="error"), usage_event("u2", client="codex", upstream="https://a", outcome="error")],
                       [attr_event("same"), attr_event("same"), attr_event("repo", source="repo_intelligence", conf="estimated", tokens=30, usd=0.0)],
                       tools=[{"id": "t1", "name": "RTK", "description": "", "runtime": "x", "required": False, "enabled": True, "status": "degraded", "sourceUrl": "", "version": "1"},
                              {"id": "t2", "name": "Off", "description": "", "runtime": "x", "required": False, "enabled": False, "status": "degraded", "sourceUrl": "", "version": "1"}],
                       insights=[{"id": "i1", "category": "savings", "severity": "info", "title": "I", "recommendation": "r", "evidence": "e"},
                                 {"id": "i2", "category": "health", "severity": "critical", "title": "C", "recommendation": "fix", "evidence": "ev"}]))
    # low savings boundary with attribution
    for tokens in [4999, 5000]:
        cases.append(dcase([usage_event(inp=50000)], [attr_event(tokens=tokens, usd=0.1)], daily=[{"date": day, "estimatedSavingsUsd": 0.5, "estimatedTokensSaved": tokens, "actualCostUsd": 0.1, "totalTokensSent": 100}]))
    expected = run_rust_cases(cases)
    for idx, (case, exp) in enumerate(zip(cases, expected)):
        fx = dict(case["dashboard"])
        fx["attribution"] = case["attribution"]
        fx["now"] = nowstr; fx["dayKey"] = day; fx["timezone"] = "+00:00"
        p = write_fixture(tmp, f"br_{idx}", fx)
        br = run([BLOOD, "briefing", p, "--json"])
        out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
        got = json.loads(out); want = json.loads(json.dumps(exp))
        old_ts = want["briefing"]["generatedAt"]
        def norm(o):
            if isinstance(o, dict):
                return {k: norm(v) for k, v in o.items()}
            if isinstance(o, list):
                return [norm(v) for v in o]
            if isinstance(o, str) and o == old_ts:
                return nowstr
            return o
        want = norm(want)
        # Blood JSON pretty writes floats like 10.0 vs Rust 10.0; json comparison handles
        check(f"briefing:{idx}", json.dumps(got), json.dumps(want))
        # markdown exact
        check(f"briefing_md:{idx}", got["markdown"], want["markdown"], as_json=False)

def run_analytics_parity(tmp):
    cases = []
    for day in ["2026-07-11", "../../secret", "2026-7-11x", "2026/07/11", "2026-07-1", "abcd-ef-gh"]:
        for ev in ["usage-0123456789abcdef", "", "Upper", "under_score", "e-1"]:
            cases.append({"op": "analytics_safe", "dayKey": day, "eventId": ev})
    for day in ["2026-07-11", "../../secret", "2026/07/11"]:
        for ev in ["e-1", "Upper", ""]:
            cases.append({"op": "path_check", "root": "/tmp/root", "dayKey": day, "eventId": ev, "occurredAt": "2026-07-11T00:00:00Z"})
    for days, evc in [(["2026-07-10", "2026-07-11"], 0), (["2026-07-11"], 2), (["2026-07-09", "2026-07-11", "2026-07-10"], 3)]:
        cases.append({"op": "analytics_preview", "days": days, "eventCount": evc})
    expected = run_rust_cases(cases)
    for idx, (case, exp) in enumerate(zip(cases, expected)):
        if case["op"] == "analytics_safe":
            p = write_fixture(tmp, f"an_{idx}", case)
            br = run([BLOOD, "briefing", p, "--safe-check"])
            out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
            check(f"store_safe:{idx}", out, exp)
            continue
        elif case["op"] == "path_check":
            p = write_fixture(tmp, f"an_{idx}", case)
            br = run([BLOOD, "briefing", p, "--path-check"])
            out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
            check(f"store_path:{idx}", out, exp)
            continue
        else:
            p = write_fixture(tmp, f"an_{idx}", {"history": case["days"], "eventCount": case["eventCount"], "now": "2026-07-11T00:00:00Z"})
            br = run([BLOOD, "briefing", p, "--clear-preview"])
            out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
            got = json.loads(out); want = exp["preview"]
            check(f"store_preview:{idx}", json.dumps(got), json.dumps(want))
            # history flag
            br2 = run([BLOOD, "briefing", p, "--history"])
            out2 = br2.stdout[:-1] if br2.stdout.endswith("\n") else br2.stdout
            check(f"store_history:{idx}", out2.strip(), json.dumps(exp["history"]))
            continue
        # analytics_safe case is handled how? CLI briefing ignores fields; use insights? add direct CLI? we'll skip; use blood binary via savings? 

def run_activity_parity(tmp):
    cases = []
    base_proj_root = Path(tmp) / "projects"
    base_proj_root.mkdir(exist_ok=True)
    proj_seq = [0]
    def proj(path_suffix, sessions=5, learned=None, active_days=0, worked="2026-12-31T09:00:00Z", exists=True):
        proj_seq[0] += 1
        p = str(base_proj_root / f"p_{proj_seq[0]}" / path_suffix)
        if exists:
            Path(p).mkdir(parents=True, exist_ok=True)
        return {"id": f"c{proj_seq[0]}", "projectPath": p, "displayName": "P", "lastWorkedAt": worked,
                "sessionCount": sessions, "sessionsToday": 0, "lastLearnRanAt": learned,
                "hasPersistedLearnings": False, "activeDaysSinceLastLearn": active_days,
                "lastLearnPatternCount": None, "exists": exists}
    def trans(request_id, tokens, pct, ts, now, workspace=None):
        return {"op": "transformation", "observedAt": ts, "now": now, "event": {
            "requestId": request_id, "timestamp": ts, "provider": "p", "model": "m",
            "inputTokensOriginal": 5000, "inputTokensOptimized": 1000, "tokensSaved": tokens,
            "savingsPercent": pct, "transformsApplied": [], "workspace": workspace,
            "turnId": None, "requestMessages": None, "compressedMessages": None}}
    cases.append({"op": "activity", "actions": [trans("r1", 1000, 50.0, "2026-12-31T10:00:00Z", "2026-12-31T10:00:00Z")]})
    cases.append({"op": "activity", "actions": [
        trans("r1", 1000, 50.0, "2026-12-31T00:00:00Z", "2026-12-31T00:00:00Z"),
        trans("r2", 1100, 50.0, "2026-12-31T01:00:00Z", "2026-12-31T01:00:00Z"),
        trans("r3", 1500, 50.0, "2026-12-31T02:00:00Z", "2026-12-31T02:00:00Z")]})
    cases.append({"op": "activity", "actions": [
        trans("r1", 1000, 50.0, "2026-12-31T00:00:00Z", "2026-12-31T00:00:00Z"),
        trans("r2", 900, 50.0, "2026-12-30T01:00:00Z", "2026-12-31T01:00:00Z")]})
    cases.append({"op": "activity", "actions": [
        trans("r1", 1000, 50.0, "2026-12-31T00:00:00Z", "2026-12-31T00:00:00Z"),
        trans("r2", 1100, 50.0, "2027-01-01T01:00:00Z", "2027-01-01T01:00:00Z")]})
    cases.append({"op": "activity", "actions": [
        trans("r0", 999, 50.0, "2026-12-31T09:00:00Z", "2026-12-31T09:00:00Z"),
        trans("r1", 1500, 20.0, "2026-12-31T09:01:00Z", "2026-12-31T09:01:00Z"),
        trans("r2", 1500, 21.0, "2026-12-31T09:02:00Z", "2026-12-31T09:02:00Z"),
        trans("r3", 3000, 30.0, "2026-12-31T09:03:00Z", "2026-12-31T09:03:00Z"),
        trans("r4", 2000, 30.0, "2026-12-31T09:04:00Z", "2026-12-31T09:04:00Z"),
        trans("r5", 1800, 30.0, "2026-12-31T09:20:00Z", "2026-12-31T09:20:00Z")]})
    cases.append({"op": "activity", "actions": [
        {"op": "learnings", "observedAt": "2026-12-31T00:00:00Z", "patternsToday": 2, "activeProjectPath": "/p",
         "projectInputs": [{"projectPath": "/p", "projectDisplayName": "P", "claudeMdBullets": ["a", "b"], "memoryMdBullets": ["m"]}]},
        {"op": "learnings", "observedAt": "2026-12-31T05:00:00Z", "patternsToday": 3, "activeProjectPath": "/p",
         "projectInputs": [{"projectPath": "/p", "projectDisplayName": "P", "claudeMdBullets": ["a", "b", "c"], "memoryMdBullets": ["m", "n"]}]},
        {"op": "learnings", "observedAt": "2027-01-01T00:00:00Z", "patternsToday": 0, "projectInputs": []}]})
    cases.append({"op": "activity", "actions": [
        {"op": "trainSuggestions", "observedAt": "2026-12-31T10:00:00Z", "projects": [proj("a", 5, None, 0)]},
        {"op": "trainSuggestions", "observedAt": "2026-12-31T11:00:00Z", "projects": [proj("b", 4, None, 0)]}]})
    pr_stale = proj("s", 9, "2026-12-01T00:00:00Z", 3)
    pr_stale_idle = proj("i", 9, "2026-12-01T00:00:00Z", 3, worked="2026-12-20T09:00:00Z")
    cases.append({"op": "activity", "actions": [
        {"op": "trainSuggestions", "observedAt": "2026-12-31T10:00:00Z", "projects": [pr_stale]},
        {"op": "trainSuggestions", "observedAt": "2026-12-31T23:00:00Z", "projects": [pr_stale]}]})
    cases.append({"op": "activity", "actions": [
        {"op": "trainSuggestions", "observedAt": "2026-12-31T10:00:00Z", "projects": [pr_stale_idle]}]})
    pr_ghost = proj("ghost", 5, None, 0, exists=False)
    cases.append({"op": "activity", "actions": [
        {"op": "trainSuggestions", "observedAt": "2026-12-31T10:00:00Z", "projects": [pr_ghost]}]})
    cases.append({"op": "activity", "actions": [
        {"op": "weeklyRecap", "observedAt": "2026-04-27T10:00:00Z", "recapMonday": "2026-04-27",
         "totals": {"totalTokensSaved": 1000, "totalSavingsUsd": 1.5, "activeDays": 3}},
        {"op": "weeklyRecap", "observedAt": "2026-04-27T23:00:00Z", "recapMonday": "2026-04-27",
         "totals": {"totalTokensSaved": 1000, "totalSavingsUsd": 1.5, "activeDays": 3}},
        {"op": "weeklyRecap", "observedAt": "2026-04-28T11:00:00Z", "recapMonday": "2026-04-27",
         "totals": {"totalTokensSaved": 1000, "totalSavingsUsd": 1.5, "activeDays": 3}},
        {"op": "weeklyRecap", "observedAt": "2026-05-04T10:00:00Z", "recapMonday": "2026-05-04",
         "totals": {"totalTokensSaved": 500, "totalSavingsUsd": 0.5, "activeDays": 0}},
        {"op": "weeklyRecap", "observedAt": "2026-05-11T10:00:00Z", "recapMonday": "2026-05-11",
         "totals": {"totalTokensSaved": 500, "totalSavingsUsd": 0.5, "activeDays": 1}}]})
    # mixed sequence to exercise latch clearing / persistence across actions
    cases.append({"op": "activity", "actions": [
        trans("r1", 2000, 60.0, "2026-12-31T09:00:00Z", "2026-12-31T09:00:00Z", "/w"),
        trans("r2", 4000, 80.0, "2026-12-31T10:00:00Z", "2026-12-31T10:00:00Z", "/w2"),
        trans("r3", 4000, 80.0, "2026-12-31T11:00:00Z", "2026-12-31T11:00:00Z", "/w3")]})
    expected = run_rust_cases(cases)
    for idx, (case, exp) in enumerate(zip(cases, expected)):
        p = write_fixture(tmp, f"act_{idx}", case)
        br = run([BLOOD, "activity", p, "--json"])
        out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
        check(f"activity:{idx}", out, exp)

# ---------------- state/dashboard, insights rules, weekly/milestones ----------------
def full_tool(tid="t1", enabled=True, status="healthy", required=False):
    return {"id": tid, "name": "Tool " + tid, "description": "d", "runtime": "python",
            "required": required, "enabled": enabled, "status": status,
            "sourceUrl": "https://x", "version": "1.0", "checksum": None}

def full_client(cid="c1", installed=True, configured=True, health="healthy"):
    return {"id": cid, "name": "Client " + cid, "installed": installed, "configured": configured,
            "health": health, "notes": []}

def full_daily(date, usd=0.5, tokens=500, cost=0.1, sent=2000):
    return {"date": date, "estimatedSavingsUsd": usd, "estimatedTokensSaved": tokens,
            "actualCostUsd": cost, "totalTokensSent": sent}

def full_hourly(hour, usd=0.5, tokens=500, cost=0.1, sent=2000, by_provider=None):
    out = {"hour": hour, "estimatedSavingsUsd": usd, "estimatedTokensSaved": tokens,
           "actualCostUsd": cost, "totalTokensSent": sent}
    if by_provider is not None:
        out["byProvider"] = by_provider
    return out

def full_tracker(**kw):
    base = {"sessionRequests": 4, "sessionEstimatedSavingsUsd": 1.5,
            "sessionEstimatedTokensSaved": 1500, "sessionSavingsPct": 12.5,
            "lifetimeRequests": 10, "lifetimeEstimatedSavingsUsd": 2.5,
            "lifetimeEstimatedTokensSaved": 2500, "dailySavings": [], "hourlySavings": []}
    base.update(kw)
    return base

def dashboard_fixtures():
    t = lambda *a, **kw: full_tool(*a, **kw)
    c = lambda *a, **kw: full_client(*a, **kw)
    fx = []
    fx.append({"pythonRuntimeInstalled": True, "tools": [t()], "clients": [c()]})
    fx.append({"pythonRuntimeInstalled": False, "tools": [], "clients": []})
    fx.append({"pythonRuntimeInstalled": True, "tools": [t(status="degraded"), t("t2", enabled=False, status="degraded")],
               "clients": [c(installed=False, configured=False, health="not_detected")],
               "recentUsage": [usage_event(cost=0.75)]})
    fx.append({"pythonRuntimeInstalled": True, "clients": [c(), c("c2", installed=False, configured=False, health="attention")],
               "tracker": full_tracker(dailySavings=[full_daily("2026-12-30")],
                                        hourlySavings=[full_hourly("2026-12-30T09:00")]),
               "stats": {"sessionRequests": 7, "sessionEstimatedSavingsUsd": 3.25,
                         "sessionEstimatedTokensSaved": 3250, "sessionSavingsPct": 20.0,
                         "outputReduction": {"method": "measured", "reductionPercent": 11.5,
                                             "ciLowPercent": 9.0, "ciHighPercent": 14.0, "requests": 4}}})
    fx.append({"pythonRuntimeInstalled": False, "clients": [c()],
               "tracker": full_tracker(),
               "stats": {"outputReduction": None}})
    fx.append({"pythonRuntimeInstalled": True, "clients": [c()],
               "tracker": full_tracker(sessionRequests=10, sessionEstimatedSavingsUsd=4.0,
                                        sessionEstimatedTokensSaved=4000, sessionSavingsPct=50.0,
                                        baseline={"sessionRequests": 3, "sessionEstimatedSavingsUsd": 1.25,
                                                  "sessionEstimatedTokensSaved": 1000, "sessionTotalTokensSent": 2000},
                                        lastObservationTotalTokensSent=10000)})
    history = {"lifetimeEstimatedSavingsUsd": 9.75, "lifetimeEstimatedTokensSaved": 9750,
               "daily": [
                   {"timestamp": "2026-12-28T10:00:00Z", "tokensSaved": 100, "compressionSavingsUsdDelta": 0.1,
                    "totalInputTokensDelta": 500, "totalInputCostUsdDelta": 0.05},
                   {"timestamp": "2026-12-31T10:00:00Z", "tokensSaved": 700, "compressionSavingsUsdDelta": 0.7,
                    "totalInputTokensDelta": 3000, "totalInputCostUsdDelta": 0.35},
                   {"timestamp": "2026-12-31T22:00:00Z", "tokensSaved": 50, "compressionSavingsUsdDelta": 0.05,
                    "totalInputTokensDelta": 100, "totalInputCostUsdDelta": 0.01}],
               "hourly": [
                   {"timestamp": "2026-12-31T10:00:00Z", "tokensSaved": 700, "compressionSavingsUsdDelta": 0.7,
                    "totalInputTokensDelta": 3000, "totalInputCostUsdDelta": 0.35,
                    "byProvider": [{"provider": "anthropic", "tokensSaved": 500, "compressionSavingsUsdDelta": 0.5,
                                    "totalInputTokensDelta": 2000, "totalInputCostUsdDelta": 0.2},
                                   {"provider": "openai", "tokensSaved": 200, "compressionSavingsUsdDelta": 0.2,
                                    "totalInputTokensDelta": 1000, "totalInputCostUsdDelta": 0.15}]}]}
    fx.append({"pythonRuntimeInstalled": True, "clients": [c()],
               "tracker": full_tracker(dailySavings=[full_daily("2026-12-31", usd=0.2, tokens=200),
                                                      full_daily("2026-12-01", usd=0.9, tokens=900)],
                                        hourlySavings=[full_hourly("2026-12-31T10:00", usd=0.2, tokens=200),
                                                       full_hourly("2026-12-01T10:00", usd=0.9, tokens=900)]),
               "history": history, "cutoffDate": "2026-12-20", "savingsHistoryLoaded": False})
    fx.append({"pythonRuntimeInstalled": True, "clients": [], "history": history,
               "cutoffDate": "2026-12-20", "launchProfile": {"launchExperience": "first_run", "acceptedTermsVersion": 0}})
    fx.append({"pythonRuntimeInstalled": True, "clients": [c()],
               "launchProfile": {"launchExperience": "resumed", "acceptedTermsVersion": 3}})
    fx.append({"pythonRuntimeInstalled": True, "clients": [c()],
               "launchExperience": "dashboard", "savingsHistoryLoaded": True,
               "tracker": full_tracker(sessionRequests=0, sessionEstimatedSavingsUsd=0.0,
                                        sessionEstimatedTokensSaved=0, sessionSavingsPct=15.0)})
    fx.append({"pythonRuntimeInstalled": True, "clients": [c()],
               "tracker": full_tracker(dailySavings=[full_daily("2026-12-31")])})
    return fx

def norm_insight_ids(arr):
    return [dict(x, id=re.sub(r"savings-\d+", "savings-NOW", x.get("id", ""))) for x in arr]

def run_state_parity(tmp):
    # build_insights runtime-missing / clients-missing rules
    clients_sets = [[], [full_client(installed=False, configured=False, health="not_detected")],
                    [full_client()], [full_client(), full_client("c2", installed=False, configured=False, health="not_detected")]]
    usage_sets = [[], [usage_event(cost=1.25)], [usage_event(cost=0.5), usage_event("u2", cost=0.25)]]
    cases = []
    for py in [True, False]:
        for ci, cl in enumerate(clients_sets):
            us = usage_sets[(ci + (0 if py else 1)) % len(usage_sets)]
            cases.append({"op": "build_insights", "usage": us, "clients": cl, "pythonRuntimeInstalled": py})
    expected = run_rust_cases(cases)
    for idx, (case, exp) in enumerate(zip(cases, expected)):
        fx = {"nowSecs": 1767175200, "pythonRuntimeInstalled": case["pythonRuntimeInstalled"],
              "clients": case["clients"], "recentUsage": case["usage"]}
        p = write_fixture(tmp, f"bi_{idx}", fx)
        br = run([BLOOD, "insights", p, "--json"])
        out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
        got = json.loads(out)["insights"]
        check(f"insights_rules:{idx}", json.dumps(norm_insight_ids(got)), json.dumps(norm_insight_ids(exp)))

    # dashboard shaping
    dfx = dashboard_fixtures()
    dcases = [dict({"op": "dashboard_build"}, **fx) for fx in dfx]
    dexp = run_rust_cases(dcases)
    for idx, (fx, exp) in enumerate(zip(dfx, dexp)):
        p = write_fixture(tmp, f"dash_{idx}", fx)
        br = run([BLOOD, "dashboard", p], env={**os.environ, "TZ": "UTC"})
        out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
        got = json.loads(out)
        got["insights"] = norm_insight_ids(got.get("insights", []))
        exp = dict(exp)
        exp["insights"] = norm_insight_ids(exp.get("insights", []))
        check(f"dashboard:{idx}", json.dumps(got), json.dumps(exp))

    # weekly totals, milestones, monday
    wcases = []
    daily = [("2026-04-19", 100, 1.0), ("2026-04-20", 500, 0.5), ("2026-04-22", 0, 0.0),
             ("2026-04-26", 250, 0.25), ("2026-04-27", 999, 9.0)]
    for start, end in [("2026-04-20", "2026-04-26"), ("2026-04-27", "2026-05-03"), ("2026-04-19", "2026-04-27"), ("2026-01-01", "2026-12-31")]:
        wcases.append({"op": "weekly_totals", "start": start, "end": end,
                       "daily": [{"date": d, "estimatedTokensSaved": t, "estimatedSavingsUsd": u} for d, t, u in daily]})
    wcases.append({"op": "weekly_totals", "start": "2026-04-20", "end": "2026-04-26",
                   "daily": [{"date": d, "estimatedTokensSaved": t, "estimatedSavingsUsd": u}
                             for d, t, u in [("2026-04-26", 250, 0.25), ("2026-04-20", 500, 0.5), ("2026-04-20", 300, 0.25)]]})
    wcases.append({"op": "weekly_totals", "start": "2026-04-20", "end": "2026-04-26", "daily": []})
    mcases = [{"op": "milestones_usd", "previous": p, "current": c} for p, c in
              [(0, 9.99), (9.99, 10.0), (0, 250.5), (100.5, 99.0), (250.9, 400.0), (-5.0, 50.0)]]
    mcases += [{"op": "milestones_tokens", "previous": p, "current": c} for p, c in
               [(0, 100000), (99999, 1000000), (0, 25000000), (5000000, 5000000), (9999999, 20000000), (0, 0)]]
    mcases += [{"op": "monday", "day": d} for d in ["2026-04-27", "2026-04-26", "2026-01-01", "2026-12-31", "2024-02-29"]]
    scases = wcases + mcases
    sexp = run_rust_cases(scases)
    for idx, (case, exp) in enumerate(zip(scases, sexp)):
        p = write_fixture(tmp, f"st_{idx}", case)
        br = run([BLOOD, "dashboard", p])
        out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
        check(f"state_op:{case['op']}:{idx}", out, json.dumps(exp))

    # local day/hour keys across timezones
    lfx = {"op": "local_keys", "now": "2026-03-01T23:30:00Z",
           "timestamps": ["2026-03-01T23:30:00Z", "2026-03-01T18:30:00-05:00",
                          "2026-01-01T00:00:00+05:30", "2026-07-01T12:00:00.500Z",
                          "2026-12-31T23:59:59Z"]}
    for tz in ["UTC", "Asia/Kolkata", "America/New_York", "Europe/Berlin", "Australia/Lord_Howe"]:
        env = {**os.environ, "TZ": tz}
        r = run([str(ORACLE_BIN)], env=env, input_text=json.dumps([dict(lfx, op="dashboard_local_keys")]))
        if r.returncode != 0:
            print("oracle local keys failed:", r.stderr[-1000:]); sys.exit(1)
        exp = json.loads(r.stdout)[0]
        p = write_fixture(tmp, "local_keys", lfx)
        br = run([BLOOD, "dashboard", p], env=env)
        out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
        check(f"local_keys:{tz}", out, exp)

# ---------------- analytics_store filesystem I/O ----------------
def briefing_full(day, generated="2026-07-11T00:00:00Z"):
    def metric():
        return {"value": None, "confidence": "unavailable", "source": "fixture",
                "observedAt": None, "caveat": "fixture"}
    return {"schemaVersion": 1, "dayKey": day, "timezone": "UTC", "generatedAt": generated,
            "completeness": "insufficient_data",
            "totals": {"requests": 0, "activeAgents": 0, "inputTokens": metric(), "outputTokens": metric(),
                       "savedTokens": metric(), "avoidedTokens": metric(),
                       "estimatedCostUsd": metric(), "estimatedSavingsUsd": metric()},
            "agents": [], "providers": [], "attentionItems": [], "recommendations": [],
            "evidenceCoverage": {"measuredSources": 0, "estimatedSources": 0, "inferredSources": 0,
                                 "unavailableMetrics": 8, "notes": []}}

def norm_event(eid, occurred):
    return {"schemaVersion": 1, "id": eid, "occurredAt": occurred, "kind": "usage",
            "label": "Agent request", "confidence": "estimated", "inputTokens": 1,
            "outputTokens": 0, "savedTokens": 0, "avoidedTokens": 0, "requestCount": 1,
            "latencyMs": None, "outcome": None, "source": "recent_usage"}

def run_store_fs_parity(tmp):
    today = datetime.now(timezone.utc)
    dk = lambda off: (today + timedelta(days=off)).strftime("%Y-%m-%d")
    nowstr = today.strftime("%Y-%m-%dT%H:%M:%SZ")
    scenarios = [
        [{"act": "save_snapshot", "briefing": briefing_full(dk(0))},
         {"act": "save_snapshot", "briefing": briefing_full(dk(-366))},
         {"act": "save_snapshot", "briefing": briefing_full(dk(-10))},
         {"act": "list_snapshot_days"},
         {"act": "list_files"},
         {"act": "save_events", "events": [norm_event("e-1", dk(0) + "T01:00:00Z"),
                                           norm_event("e-2", dk(0) + "T02:00:00Z")]},
         {"act": "list_events"},
         {"act": "preview"},
         {"act": "save_events", "events": [norm_event("e-old", dk(-31) + "T02:00:00Z"),
                                           norm_event("e-keep", dk(-30) + "T02:00:00Z")]},
         {"act": "list_files"},
         {"act": "preview"},
         {"act": "clear"},
         {"act": "list_files"},
         {"act": "preview"}],
        [{"act": "preview"}, {"act": "clear"}, {"act": "list_events"}],
    ]
    for sidx, steps in enumerate(scenarios):
        case = {"op": "analytics_fs", "steps": steps}
        r = run([str(ORACLE_BIN)], env={**os.environ, "TZ": "UTC"}, input_text=json.dumps([case]))
        if r.returncode != 0:
            print("oracle analytics_fs failed:", r.stderr[-1000:]); sys.exit(1)
        exp = json.loads(r.stdout)[0]
        root = str(Path(tmp) / f"store_{sidx}")
        Path(root).mkdir(parents=True, exist_ok=True)
        for sidx2, st in enumerate(steps):
            fx = {"root": root, "now": nowstr, "op": st["act"]}
            for k, v in st.items():
                if k != "act":
                    fx[k] = v
            p = write_fixture(tmp, f"store_{sidx}_{sidx2}", fx)
            br = run([BLOOD, "store", p], env={**os.environ, "TZ": "UTC"})
            out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
            check(f"store_fs:{sidx}:{sidx2}:{st['act']}", out, exp[sidx2])

# ---------------- activity_facts persistence ----------------
def run_facts_persist_parity(tmp):
    def trans(rid, tokens, pct, ts, now, msgs=None):
        return {"op": "transformation", "observedAt": ts, "now": now, "event": {
            "requestId": rid, "timestamp": ts, "provider": "p", "model": "m",
            "inputTokensOriginal": 5000, "inputTokensOptimized": 1000, "tokensSaved": tokens,
            "savingsPercent": pct, "transformsApplied": ["kompress"], "workspace": None,
            "turnId": None, "requestMessages": msgs, "compressedMessages": None}}
    proj_root = Path(tmp) / "facts_projects"
    proj_root.mkdir(exist_ok=True)
    ppath = str(proj_root / "a")
    Path(ppath).mkdir(exist_ok=True)
    proj = {"id": "c1", "projectPath": ppath, "displayName": "P",
            "lastWorkedAt": "2026-12-31T09:00:00Z", "sessionCount": 5, "sessionsToday": 0,
            "lastLearnRanAt": None, "hasPersistedLearnings": False,
            "activeDaysSinceLastLearn": 0, "lastLearnPatternCount": None}
    actions = [
        trans("r1", 2000, 60.0, "2026-12-31T09:00:00Z", "2026-12-31T09:00:00Z"),
        {"op": "learnings", "observedAt": "2026-12-31T10:00:00Z", "patternsToday": 2,
         "activeProjectPath": "/p", "projectInputs": [{"projectPath": "/p", "projectDisplayName": "P",
                                                       "claudeMdBullets": ["a", "b"], "memoryMdBullets": ["m"]}]},
        {"op": "trainSuggestions", "observedAt": "2026-12-31T10:00:00Z", "projects": [proj]},
        {"op": "weeklyRecap", "observedAt": "2026-04-27T10:00:00Z", "recapMonday": "2026-04-27",
         "totals": {"totalTokensSaved": 1000, "totalSavingsUsd": 1.5, "activeDays": 3}}]
    raw_tolerant = {"schemaVersion": 5, "allTimeRecordTokens": 123, "dailyRecord": None,
                    "lastWeeklyRecapWeekKey": None, "learningsSnapshotDay": None,
                    "learningsSnapshots": {}, "allTimeRecordEmittedAt": None,
                    "dailyRecordEmittedAt": None, "lastWeeklyRecapCheckAt": None,
                    "trainSuggestionsFired": [], "staleTrainSuggestionsFiredAt": {},
                    "lastTransformation": None, "lastRecord": {"observedAt": 5},
                    "lastLearningsMilestone": None,
                    "lastWeeklyRecap": {"observedAt": "2026-04-27T10:00:00Z", "weekStart": "2026-04-20",
                                        "weekEnd": "2026-04-26", "totalTokensSaved": 1000,
                                        "totalSavingsUsd": 1.5, "activeDays": 3},
                    "lastTrainSuggestion": None}
    big = [{"role": "user", "content": "x" * 600000}]
    cases = [
        {"actions": actions},
        {"actions": actions, "purge": True},
        {"raw": json.dumps({"schemaVersion": 4, "allTimeRecordTokens": 99}), "actions": []},
        {"rawSize": 3 * 1024 * 1024 + 1, "actions": []},
        {"raw": json.dumps(raw_tolerant), "actions": []},
        {"actions": [trans("r1", 2000, 60.0, "2026-12-31T09:00:00Z", "2026-12-31T09:00:00Z", big)]},
    ]
    ocases = [dict({"op": "activity_persist"}, **c) for c in cases]
    exp = run_rust_cases(ocases)
    for idx, (case, want) in enumerate(zip(cases, exp)):
        root = str(Path(tmp) / f"facts_{idx}")
        fx = {"baseDir": root, "now": "2026-12-31T00:00:00Z",
              "op": "purge" if case.get("purge") else "run"}
        for k, v in case.items():
            if k in ("actions", "raw", "rawSize"):
                fx[k] = v
        p = write_fixture(tmp, f"facts_{idx}", fx)
        br = run([BLOOD, "facts", p])
        out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
        check(f"facts_persist:{idx}", out, want)

def main():
    ensure_rust_oracle()
    tmp = tempfile.mkdtemp(prefix="we-difftest-")
    day = today_utc()
    nowstr = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    run_savings_parity(tmp)
    run_insights_parity(tmp)
    run_briefing_parity(tmp, day, nowstr)
    run_analytics_parity(tmp)
    run_activity_parity(tmp)
    run_state_parity(tmp)
    run_store_fs_parity(tmp)
    run_facts_persist_parity(tmp)
    print(f"passed={passed} failed={failed}")
    if failed:
        print(f"cases={passed+failed} match={passed} mismatches={failed}")
        sys.exit(1)
    print(f"cases={passed+failed} match={passed} mismatches=0")

if __name__ == "__main__":
    main()

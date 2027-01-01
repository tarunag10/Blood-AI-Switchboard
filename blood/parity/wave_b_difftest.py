#!/usr/bin/env python3
"""Differential parity tests for wave_b analytics/cache engines.

Oracles:
  * semantic cache experiment: Rust crate wrapping the real
    src-tauri/src/semantic_cache_experiment.rs (/tmp/wb-oracle)
  * token xray snapshot: Rust crate wrapping the real token_xray.rs and
    analytics_normalization.rs (/tmp/wb-xray-oracle)
  * key hash / exact cache inspect: independent Python contract + sqlite3
"""
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BLOOD = ROOT.parent / "switchboard"
SEM_ORACLE = Path("/tmp/wb-oracle/target/debug/wb-oracle")
XRAY_ORACLE = Path("/tmp/wb-xray-oracle/target/debug/wb-xray-oracle")
EXACT_ORACLE = Path("/tmp/wb-exact-oracle/target/debug/wb-exact-oracle")
SEM_ORACLE_SRC = ROOT / "semantic_oracle"
XRAY_ORACLE_SRC = ROOT / "xray_oracle"
EXACT_ORACLE_SRC = ROOT / "exact_oracle"
SEM_ORACLE_TARGET = "/tmp/wb-oracle/target"
XRAY_ORACLE_TARGET = "/tmp/wb-xray-oracle/target"
EXACT_ORACLE_TARGET = "/tmp/wb-exact-oracle/target"

passed = 0
failed = 0
failures = []


def ensure_oracles():
    if not SEM_ORACLE.exists():
        subprocess.run(["cargo", "build", "--manifest-path",
                        str(SEM_ORACLE_SRC / "Cargo.toml")], check=True,
                       env={**os.environ, "CARGO_TARGET_DIR": SEM_ORACLE_TARGET},
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not XRAY_ORACLE.exists():
        subprocess.run(["cargo", "build", "--manifest-path",
                        str(XRAY_ORACLE_SRC / "Cargo.toml")], check=True,
                       env={**os.environ, "CARGO_TARGET_DIR": XRAY_ORACLE_TARGET},
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not EXACT_ORACLE.exists():
        subprocess.run(["cargo", "build", "--manifest-path",
                        str(EXACT_ORACLE_SRC / "Cargo.toml")], check=True,
                       env={**os.environ, "CARGO_TARGET_DIR": EXACT_ORACLE_TARGET},
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run(cmd, env=None):
    return subprocess.run(cmd, capture_output=True, text=True, env=env)


def check(name, actual, expected):
    global passed, failed
    if actual == expected:
        passed += 1
    else:
        failed += 1
        failures.append((name, actual, expected))
        print(f"FAIL {name}\n  actual:   {actual[:400]}\n  expected: {expected[:400]}")


def write_json(tmp, name, obj):
    p = Path(tmp) / name
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
    return p


# ---------------- token xray fixtures ----------------

def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def usage_ev(base, id, client, upstream, inp, out, outcome="success", dts=0):
    return {
        "id": id, "timestamp": iso(base + timedelta(seconds=dts)),
        "client": client, "workspace": "/private/ws?secret=1",
        "upstreamTarget": upstream,
        "stages": [{"stageId": "s1", "stageName": "n", "applied": True,
                    "estimatedTokensSaved": 5, "addedLatencyMs": 1, "notes": []}],
        "estimatedInputTokens": inp, "estimatedOutputTokens": out,
        "estimatedCostSavingsUsd": 0.0, "latencyMs": 12, "outcome": outcome,
    }


def attr_ev(base, id, source, conf, tokens=10, usd=0.1, sent=100, delta=1,
            evidence=None, dts=0):
    return {
        "schemaVersion": 1, "id": id,
        "observedAt": iso(base + timedelta(seconds=dts)),
        "scope": "session", "source": source, "confidence": conf,
        "deltaTokensSaved": tokens, "deltaUsd": usd,
        "totalTokensSent": sent, "requestDelta": delta,
        "evidence": evidence or ["fixture"],
    }


def build_xray_cases():
    base = datetime.now(timezone.utc).replace(microsecond=0)
    now = iso(base)
    cases = []

    def add(name, root):
        r = {"now": now}
        r.update(root)
        cases.append((name, r))

    add("xray_empty", {})
    add("xray_empty_lists", {"usage": [], "attribution": [], "insights": []})

    # Pressure bands via model choice.
    for name, model, inp, out in [
        ("normal", "https://api.openai.com/v1/responses/gpt-4.1-mini", 10_000, 2_000),
        ("elevated", "https://api.openai.com/gpt-4o", 50_000, 14_000),
        ("high", "https://api.openai.com/gpt-4o", 96_000, 8_000),
        ("critical", "https://api.openai.com/gpt-4o", 112_000, 10_000),
        ("claude_sonnet4", "https://api.anthropic.com/v1/messages/claude-sonnet-4", 180_000, 1_000),
        ("gemini_pro", "https://generativelanguage.googleapis.com/gemini-2.5-pro", 400_000, 5_000),
        ("gpt41_nano", "https://api.openai.com/gpt-4.1-nano", 900_000, 1_000),
    ]:
        add(f"xray_pressure_{name}", {
            "usage": [usage_ev(base, "fixture-event-id", "codex?token=should-not-leak",
                               model, inp, out, dts=-30)],
        })

    add("xray_unknown_model_latest", {
        "usage": [usage_ev(base, "u1", "cursor", "https://example.test/model=latest", 10, 2, dts=-30)],
    })
    add("xray_unknown_model_keeps_agent_provider", {
        "usage": [usage_ev(base, "u1", "windsurf?x=1", "https://some-provider.test/v1", 10, 2, dts=-30)],
    })

    # Agent/provider/model label allowlists.
    for i, (client, upstream) in enumerate([
        ("CLAUDE_code?secret", "https://api.anthropic.com/v1"),
        ("codex", "https://api.openai.com/v1/o3"),
        ("cursor?token=1", "https://generativelanguage.googleapis.com/gemini-2.0-flash"),
        ("windsurf", "http://localhost:11434/api/chat"),
        ("arbitrary-agent?key=2", "https://unknown.example/model"),
        ("claude", "https://api.openai.com/gpt-4o-mini"),
    ]):
        add(f"xray_labels_{i}", {
            "usage": [usage_ev(base, f"u{i}", client, upstream, 100 + i, 10, dts=-30)],
        })

    # Freshness buckets.
    for name, dts in [("live", -60), ("recent", -600), ("stale", -3600)]:
        add(f"xray_freshness_{name}", {
            "usage": [usage_ev(base, "u1", "codex", "https://api.openai.com/gpt-4o", 10, 2, dts=dts)],
        })

    # Attribution dedupe, repo avoided, confidence/evidence aggregation.
    add("xray_attr_dedupe", {
        "attribution": [attr_ev(base, "same", "rtk", "measured", dts=-20),
                        attr_ev(base, "same", "rtk", "measured", dts=-10)],
    })
    add("xray_attr_repo_intelligence", {
        "attribution": [attr_ev(base, "repo", "repo_intelligence", "measured", tokens=40, usd=0.4, dts=-20)],
    })
    add("xray_attr_multi_sources_evidence", {
        "attribution": [
            attr_ev(base, "a1", "headroom_engine", "measured", tokens=10, usd=0.2,
                    sent=50, delta=2, evidence=["e1", "e2", "e3"], dts=-15),
            attr_ev(base, "a2", "rtk", "estimated", tokens=5, usd=0.05,
                    sent=20, delta=1, evidence=["r1", "r2", "r3"], dts=-12),
            attr_ev(base, "a3", "caveman", "inferred", tokens=7, usd=-1.0,
                    sent=30, delta=3, evidence=["c1"], dts=-11),
            attr_ev(base, "a4", "ponytail", "measured", tokens=3, usd=0.03,
                    sent=10, delta=1, dts=-10),
            attr_ev(base, "a5", "markitdown", "estimated", tokens=4, usd=0.04,
                    sent=11, delta=1, dts=-9),
            attr_ev(base, "a6", "compact_chinese", "measured", tokens=6, usd=0.06,
                    sent=12, delta=1, dts=-8),
            attr_ev(base, "a7", "agent_memory", "inferred", tokens=8, usd=0.08,
                    sent=13, delta=1, dts=-7),
            attr_ev(base, "a8", "rtk", "measured", tokens=9, usd=0.09,
                    sent=14, delta=1, dts=-6),
        ],
    })
    add("xray_attr_only_no_usage", {
        "attribution": [attr_ev(base, "a1", "rtk", "measured", dts=-30)],
    })

    # Cache metrics.
    add("xray_cache_metrics", {
        "usage": [usage_ev(base, "u1", "codex", "https://api.openai.com/gpt-4o", 96_000, 8_000, dts=-30)],
        "cacheMetrics": {"promptTokens": 100000, "completionTokens": 8000,
                         "cacheCreationTokens": 2000, "cacheReadTokens": 25000,
                         "observedAt": iso(base - timedelta(seconds=30))},
    })
    add("xray_cache_metrics_null", {"cacheMetrics": None})

    # Provider billed variants.
    for name, billed in [
        ("full", {"sent": 1000, "saved": 250}),
        ("sent_only", {"sent": 1000, "saved": None}),
        ("saved_only", {"sent": None, "saved": 250}),
        ("zero_sent", {"sent": 0, "saved": 5}),
        ("zero_saved", {"sent": 5, "saved": 0}),
        ("both_null", {"sent": None, "saved": None}),
        ("null_pair", None),
    ]:
        add(f"xray_billed_{name}", {"headroomProviderBilled": billed})

    # Content class variants.
    for name, cc in [
        ("all", {"toolResultTokens": 7, "historyTokens": 8, "userMessageTokens": 9}),
        ("partial", {"toolResultTokens": 7, "historyTokens": None, "userMessageTokens": 9}),
        ("missing_buckets", {}),
        ("null", None),
    ]:
        add(f"xray_content_class_{name}", {"contentClass": cc})

    # Insights anomalies.
    add("xray_insights", {
        "usage": [usage_ev(base, "u1", "codex", "https://api.openai.com/gpt-4o", 10, 2, dts=-30)],
        "insights": [
            {"id": "i1", "severity": "info", "title": "Info", "evidence": "e1"},
            {"id": "i2", "severity": "warning", "title": "Warn", "evidence": "e2"},
            {"id": "i3", "severity": "critical", "title": "Crit", "evidence": "e3"},
        ],
    })

    # Failure outcome and timeline sorting/bounds/ties.
    add("xray_failure_outcome", {
        "usage": [usage_ev(base, "u1", "codex", "https://api.openai.com/gpt-4o", 10, 2,
                           outcome="error", dts=-30),
                  usage_ev(base, "u2", "codex", "https://api.openai.com/gpt-4o", 11, 2,
                           outcome="bypassed", dts=-20)],
    })
    many_usage = [usage_ev(base, f"m{i}", "codex", "https://api.openai.com/gpt-4o",
                           1, 1, dts=-30 - (i % 5)) for i in range(60)]
    add("xray_timeline_limit_and_ties", {"usage": many_usage})
    add("xray_timeline_usage_and_attr_order", {
        "usage": [usage_ev(base, "u1", "codex", "https://api.openai.com/gpt-4o", 10, 2, dts=-30)],
        "attribution": [attr_ev(base, "a1", "rtk", "measured", dts=-30)],
    })
    return cases


# ---------------- semantic experiment fixtures ----------------

def sem_ns():
    return {"workspaceId": "workspace-a", "accountId": "account-a", "modelId": "model-a"}


def sem_rep(emb=None, encoder="encoder", version="1", fp="sha256:provider",
            verified=True, source="query"):
    return {
        "encoderId": encoder, "encoderVersion": version,
        "providerImplementationFingerprint": fp, "providerVerified": verified,
        "quantizedEmbedding": emb if emb is not None else [100, 50, 25],
        "sourceFingerprint": source,
    }


def sem_constraints(**kw):
    c = {
        "taskFamily": "explain", "intent": "question_answer",
        "turnKind": "plain_text", "repositoryState": "stable",
        "actionRisk": "low", "deterministic": True, "temperatureMilli": 0,
    }
    c.update(kw)
    return c


def sem_code(rev="abc", deps=None):
    return {"repositoryRevision": rev,
            "dependencyFingerprints": deps if deps is not None else {"src/lib.rs": "hash-a"}}


def sem_lookup(**kw):
    l = {
        "namespace": sem_ns(), "representation": sem_rep(),
        "taskConstraints": sem_constraints(), "currentCode": sem_code(),
        "minimumSimilarityBasisPoints": 9500,
    }
    l.update(kw)
    return l


def sem_entry(id="entry-a", **kw):
    e = {
        "id": id, "namespace": sem_ns(),
        "representation": sem_rep(source="cached"),
        "taskConstraints": sem_constraints(), "codeFreshness": sem_code(),
    }
    e.update(kw)
    return e


def build_sem_cases():
    cases = []
    base = sem_lookup()
    ebase = sem_entry()

    def add(name, lookup, entries):
        cases.append((name, {"lookup": lookup, "entries": entries}))

    add("hit_exact", base, [ebase])
    add("hit_empty_entries", base, [])
    add("namespace_account_mismatch", base,
        [sem_entry(namespace={"workspaceId": "workspace-a", "accountId": "other", "modelId": "model-a"})])
    add("namespace_workspace_mismatch", base,
        [sem_entry(namespace={"workspaceId": "w2", "accountId": "account-a", "modelId": "model-a"})])
    add("namespace_model_mismatch", base,
        [sem_entry(namespace={"workspaceId": "workspace-a", "accountId": "account-a", "modelId": "m2"})])
    add("stale_code_rev", base,
        [sem_entry(codeFreshness=sem_code(rev="old"))])
    add("stale_code_deps", base,
        [sem_entry(codeFreshness=sem_code(deps={"src/lib.rs": "hash-b"}))])
    add("stale_code_missing_dep", base,
        [sem_entry(codeFreshness=sem_code(deps={}))])
    add("task_family_mismatch", base,
        [sem_entry(taskConstraints=sem_constraints(taskFamily="summarize"))])
    add("task_intent_mismatch", base,
        [sem_entry(taskConstraints=sem_constraints(intent="summarization"))])
    add("task_temp_mismatch", base,
        [sem_entry(taskConstraints=sem_constraints(temperatureMilli=50))])
    add("task_deterministic_mismatch", base,
        [sem_entry(taskConstraints=sem_constraints(deterministic=False))])
    add("threshold_below_similarity", sem_lookup(representation=sem_rep(emb=[100, 50, 0])),
        [sem_entry()])
    add("threshold_9000_boundary", sem_lookup(minimumSimilarityBasisPoints=9000),
        [sem_entry()])
    add("threshold_10000_boundary", sem_lookup(minimumSimilarityBasisPoints=10000),
        [sem_entry()])
    add("threshold_8999_invalid", sem_lookup(minimumSimilarityBasisPoints=8999),
        [sem_entry()])
    add("threshold_10001_invalid", sem_lookup(minimumSimilarityBasisPoints=10001),
        [sem_entry()])
    for name, kw in [
        ("turn_tool", {"turnKind": "tool_turn"}),
        ("repo_changing", {"repositoryState": "changing"}),
        ("risk_high", {"actionRisk": "high"}),
        ("intent_codegen", {"intent": "arbitrary_code_generation"}),
        ("nondeterministic", {"deterministic": False}),
        ("temp_201", {"temperatureMilli": 201}),
        ("temp_200_ok", {"temperatureMilli": 200}),
    ]:
        add(f"hard_{name}", sem_lookup(taskConstraints=sem_constraints(**kw)), [ebase])
    for name, rep in [
        ("empty_encoder", sem_rep(encoder="")),
        ("blank_encoder", sem_rep(encoder="   ")),
        ("empty_version", sem_rep(version="")),
        ("empty_fp", sem_rep(fp="")),
        ("unverified", sem_rep(verified=False)),
        ("empty_source", sem_rep(source="")),
        ("short_embedding", sem_rep(emb=[1, 2])),
        ("zero_embedding", sem_rep(emb=[0, 0, 0])),
    ]:
        add(f"invalid_rep_{name}", sem_lookup(representation=rep), [ebase])

    add("candidate_provider_fp_mismatch", base,
        [sem_entry(representation=sem_rep(fp="sha256:different-provider-build", source="cached"))])
    add("candidate_encoder_version_mismatch", base,
        [sem_entry(representation=sem_rep(version="2", source="cached"))])
    add("candidate_encoder_id_mismatch", base,
        [sem_entry(representation=sem_rep(encoder="other", source="cached"))])
    add("candidate_unverified", base,
        [sem_entry(representation=sem_rep(verified=False, source="cached"))])
    add("candidate_short_embedding", base,
        [sem_entry(representation=sem_rep(emb=[100, 50], source="cached"))])
    add("candidate_zero_embedding", base,
        [sem_entry(representation=sem_rep(emb=[0, 0, 0], source="cached"))])
    add("candidate_embedding_len_mismatch", sem_lookup(representation=sem_rep(emb=[100, 50, 25, 10])),
        [sem_entry()])
    add("candidate_negative_dot_clamps_zero",
        sem_lookup(representation=sem_rep(emb=[-100, -50, -25])),
        [sem_entry()])
    add("multi_candidates_tie_lower_id", base,
        [sem_entry("entry-b"), sem_entry("entry-a"), sem_entry("entry-c")])
    add("multi_candidates_best_similarity", base,
        [sem_entry("a", representation=sem_rep(emb=[100, 50, 0], source="cached")),
         sem_entry("b", representation=sem_rep(emb=[100, 50, 24], source="cached")),
         sem_entry("c", representation=sem_rep(emb=[100, 50, 26], source="cached"))])
    add("multi_candidates_mixed_rejections", base,
        [sem_entry("b", namespace={"workspaceId": "x", "accountId": "account-a", "modelId": "model-a"}),
         sem_entry("a", codeFreshness=sem_code(rev="old")),
         sem_entry("c", representation=sem_rep(emb=[100, 50, 24], source="cached"))])
    add("multi_candidates_sorted_by_id", base,
        [sem_entry("z"), sem_entry("m"), sem_entry("a"), sem_entry("q")])
    add("representation_source_fingerprint_ignored", base,
        [sem_entry(representation=sem_rep(source="anything"))])
    add("empty_dependency_maps", sem_lookup(currentCode=sem_code(deps={})),
        [sem_entry(codeFreshness=sem_code(deps={}))])
    add("unicode_task_family", sem_lookup(taskConstraints=sem_constraints(taskFamily="説明")),
        [sem_entry(taskConstraints=sem_constraints(taskFamily="説明"))])
    return cases


# ---------------- key hash / gating fixtures ----------------

def ns_hash(ns):
    ns_json = json.dumps({
        "provider": ns.get("provider", ""), "model": ns.get("model", ""),
        "account": ns.get("account", ""), "workspace": ns.get("workspace", ""),
        "policy": ns.get("policy", ""),
        "request_variant": ns.get("request_variant", ns.get("requestVariant", "")),
    }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return ns_json


def key_hash(req):
    ns_json = ns_hash(req.get("namespace", {}))
    prompt = req.get("prompt", "").encode("utf-8")
    h = hashlib.sha256()
    h.update(len(ns_json).to_bytes(8, "big"))
    h.update(ns_json)
    h.update(len(prompt).to_bytes(8, "big"))
    h.update(prompt)
    return h.hexdigest()


def bypass_reasons(req):
    reasons = []
    for k, v in [("streaming", "streaming"), ("has_tools_or_mcp", "tools_or_mcp"),
                 ("sensitive_data", "sensitive_data")]:
        if req.get(k, False):
            reasons.append(v)
    if req.get("temperature", 0.0) > 0.7:
        reasons.append("high_temperature")
    for k, v in [("repo_state_changed_rapidly", "rapid_repo_state"),
                 ("open_tool_calls", "open_tool_calls"), ("no_cache", "no_cache_marker")]:
        if req.get(k, False):
            reasons.append(v)
    return reasons


def ns_scoped(ns):
    return all(str(ns.get(k, "")).strip() != "" for k in ["provider", "model", "account", "workspace", "policy"])


def build_key_cases():
    base_ns = {"provider": "local", "model": "m", "account": "a",
               "workspace": "w", "policy": "p", "request_variant": ""}

    def req(**kw):
        r = {"namespace": dict(base_ns), "prompt": "hello", "streaming": False,
             "has_tools_or_mcp": False, "sensitive_data": False, "temperature": 0.0,
             "repo_state_changed_rapidly": False, "open_tool_calls": False,
             "no_cache": False}
        r.update(kw)
        return r

    cases = [("basic", req())]
    prompts = ["", "Hello", "hello", "hello ", "x" * 240 + "left", "x" * 240 + "right",
               "line1\nline2\t\"quoted\" \\", "日本語のプロンプト", "emoji 🚀"]
    for i, p in enumerate(prompts):
        cases.append((f"prompt_{i}", req(prompt=p)))
    for i, field in enumerate(["provider", "model", "account", "workspace", "policy", "request_variant"]):
        r = req()
        r["namespace"][field] = "值-${i}-\"q\""
        cases.append((f"ns_field_{i}", r))
    cases.append(("unscoped_account", req(namespace={**base_ns, "account": "  "})))
    cases.append(("unscoped_provider", req(namespace={**base_ns, "provider": ""})))
    cases.append(("bypass_streaming", req(streaming=True)))
    cases.append(("bypass_tools", req(has_tools_or_mcp=True)))
    cases.append(("bypass_sensitive", req(sensitive_data=True)))
    cases.append(("temp_exact_07", req(temperature=0.7)))
    cases.append(("temp_above_07", req(temperature=0.7001)))
    cases.append(("bypass_rapid_repo", req(repo_state_changed_rapidly=True)))
    cases.append(("bypass_open_tools", req(open_tool_calls=True)))
    cases.append(("bypass_no_cache", req(no_cache=True)))
    cases.append(("bypass_all", req(streaming=True, has_tools_or_mcp=True, sensitive_data=True,
                                    temperature=0.9, repo_state_changed_rapidly=True,
                                    open_tool_calls=True, no_cache=True)))
    return cases


# ---------------- exact cache inspect fixtures ----------------

def namespace_id(ns):
    h = hashlib.sha256()
    for v in [ns["provider"], ns["model"], ns["account"], ns["workspace"], ns["policy"]]:
        b = v.encode("utf-8")
        h.update(len(b).to_bytes(8, "big"))
        h.update(b)
    return "sha256:" + h.hexdigest()


def build_exact_inspect_case(tmp, name, now, rows, stats, create_stats=True):
    db_path = Path(tmp) / f"{name}.sqlite"
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA journal_mode=DELETE")
    con.execute("""CREATE TABLE IF NOT EXISTS semantic_cache (
      key_hash TEXT PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL,
      account TEXT NOT NULL, workspace TEXT NOT NULL, policy TEXT NOT NULL, request_variant TEXT NOT NULL DEFAULT '',
      response TEXT NOT NULL, metadata TEXT NOT NULL, status_code INTEGER NOT NULL DEFAULT 200, expires_at INTEGER NOT NULL,
      no_cache INTEGER NOT NULL DEFAULT 0, invalidated INTEGER NOT NULL DEFAULT 0)""")
    if create_stats:
        con.execute("""CREATE TABLE IF NOT EXISTS semantic_cache_namespace_stats (
          provider TEXT NOT NULL, model TEXT NOT NULL, account TEXT NOT NULL, workspace TEXT NOT NULL, policy TEXT NOT NULL,
          hits INTEGER NOT NULL DEFAULT 0, misses INTEGER NOT NULL DEFAULT 0, last_hit_at INTEGER,
          PRIMARY KEY (provider, model, account, workspace, policy))""")
    for i, r in enumerate(rows):
        con.execute("""INSERT INTO semantic_cache (key_hash,provider,model,account,workspace,policy,request_variant,response,metadata,status_code,expires_at,no_cache,invalidated)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (f"key-{i}", r["provider"], r["model"], r["account"], r["workspace"],
                     r["policy"], "", "body", "{}", 200, r["expires_at"],
                     1 if r.get("no_cache") else 0, 1 if r.get("invalidated") else 0))
    for s in stats:
        con.execute("""INSERT INTO semantic_cache_namespace_stats (provider,model,account,workspace,policy,hits,misses,last_hit_at)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (s["provider"], s["model"], s["account"], s["workspace"], s["policy"],
                     s["hits"], s["misses"], s.get("last_hit_at")))
    con.commit()
    # Compute expected JSON via sqlite semantics.
    cur = con.cursor()
    cur.execute("DELETE FROM semantic_cache WHERE expires_at <= ? OR invalidated != 0", (now,))
    cur.execute("SELECT COUNT(*) FROM semantic_cache WHERE invalidated=0 AND expires_at>?", (now,))
    entries = cur.fetchone()[0]
    if create_stats:
        cur.execute("""SELECT s.provider, s.model, s.account, s.workspace, s.policy, s.hits, s.misses, s.last_hit_at,
                              COALESCE(e.entries,0)
                       FROM semantic_cache_namespace_stats s
                       LEFT JOIN (SELECT provider,model,account,workspace,policy,COUNT(*) AS entries
                                  FROM semantic_cache WHERE invalidated=0 AND expires_at>? GROUP BY provider,model,account,workspace,policy) e
                         ON e.provider=s.provider AND e.model=s.model AND e.account=s.account AND e.workspace=s.workspace AND e.policy=s.policy
                       ORDER BY s.last_hit_at DESC, s.hits DESC, s.provider, s.model""", (now,))
        ns_rows = cur.fetchall()
    else:
        ns_rows = []
    con.close()
    out = {"entries": entries, "namespaces": []}
    for p, m, a, w, pol, hits, misses, last, ent in ns_rows:
        out["namespaces"].append({
            "namespaceId": namespace_id({"provider": p, "model": m, "account": a,
                                         "workspace": w, "policy": pol}),
            "entries": ent, "hits": hits, "misses": misses,
        })
    return db_path, json.dumps(out, separators=(",", ":"))


# ---------------- DashboardState-shaped fixtures ----------------

def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def ds_insight(id, severity, title, evidence, category="savings"):
    return {"id": id, "category": category, "severity": severity,
            "title": title, "recommendation": "r", "evidence": evidence,
            "relatedWorkspace": None}


def dashboard_state(usage, insights=None, output_reduction=None):
    return {
        "appVersion": "1.2.3", "launchExperience": "dashboard",
        "bootstrapComplete": True, "pythonRuntimeInstalled": False,
        "lifetimeRequests": 3, "lifetimeEstimatedSavingsUsd": 1.25,
        "lifetimeEstimatedTokensSaved": 125, "sessionRequests": 1,
        "sessionEstimatedSavingsUsd": 0.5, "sessionEstimatedTokensSaved": 25,
        "sessionSavingsPct": 20.0, "outputReduction": output_reduction,
        "dailySavings": [{"date": "2026-12-31", "estimatedSavingsUsd": 0.5,
                          "estimatedTokensSaved": 25, "actualCostUsd": 0.01,
                          "totalTokensSent": 100}],
        "hourlySavings": [{"hour": "2026-12-31T10:00:00Z",
                           "estimatedSavingsUsd": 0.5,
                           "estimatedTokensSaved": 25, "actualCostUsd": 0.01,
                           "totalTokensSent": 100, "byProvider": []}],
        "savingsHistoryLoaded": True,
        "tools": [{"id": "t1", "name": "headroom", "description": "d",
                   "runtime": "python", "required": True, "enabled": True,
                   "status": "healthy", "sourceUrl": "https://example.test",
                   "version": "1.0", "checksum": None}],
        "clients": [{"id": "codex", "name": "Codex", "installed": True,
                     "configured": False, "health": "attention",
                     "notes": []}],
        "recentUsage": usage,
        "insights": insights if insights is not None else [],
        "requiredTermsVersion": 1, "acceptedTermsVersion": 1,
        "termsUrl": "https://example.test/terms",
    }


def build_dashboard_state_cases():
    base = datetime.now(timezone.utc).replace(microsecond=0)
    now = iso(base)
    usage = [usage_ev(base, "ds1", "codex?token=should-not-leak",
                      "https://api.openai.com/gpt-4o", 96_000, 8_000, dts=-30)]
    cases = []
    ds = dashboard_state(usage, [
        ds_insight("i1", "info", "Info", "e1"),
        ds_insight("i2", "warning", "Warn", "e2"),
    ])
    ds["now"] = now
    cases.append(("ds_plain", ds))

    ds2 = dashboard_state([], [ds_insight("i1", "critical", "Crit", "e1")],
                          output_reduction={
                              "method": "measured", "reductionPercent": 12.5,
                              "ciLowPercent": 8.0, "ciHighPercent": 17.0,
                              "requests": 4})
    ds2["now"] = now
    cases.append(("ds_no_usage", ds2))

    ds3 = dashboard_state(usage, [])
    ds3["attribution"] = [attr_ev(base, "a1", "repo_intelligence", "measured", dts=-20)]
    ds3["cacheMetrics"] = {"promptTokens": 1, "completionTokens": 2,
                           "cacheCreationTokens": 3, "cacheReadTokens": 4,
                           "observedAt": iso(base - timedelta(seconds=30))}
    ds3["headroomProviderBilled"] = {"sent": 1000, "saved": 250}
    ds3["contentClass"] = {"toolResultTokens": 7, "historyTokens": 8, "userMessageTokens": 9}
    ds3["now"] = now
    cases.append(("ds_with_extensions", ds3))

    ds4 = dashboard_state([
        usage_ev(base, f"m{i}", "claude", "https://api.anthropic.com/claude-sonnet-4",
                 i * 100, 50, outcome="bypassed" if i % 2 else "success", dts=-100 + i)
        for i in range(6)
    ])
    ds4["launchExperience"] = "resume"
    ds4["tools"][0]["status"] = "not_installed"
    ds4["clients"][0]["health"] = "not_detected"
    ds4["now"] = now
    cases.append(("ds_multi_usage", ds4))

    ds5 = dashboard_state(usage)
    ds5["launchExperience"] = "first_run"
    ds5["outputReduction"] = None
    ds5["now"] = now
    cases.append(("ds_first_run", ds5))
    return cases


def build_xray_live_cases():
    base = datetime.now(timezone.utc).replace(microsecond=0)
    now = iso(base)
    return [
        ("live_basic", {"now": now, "usage": [
            usage_ev(base, "u1", "codex", "https://api.openai.com/gpt-4o", 10, 2, dts=-30)]}),
        ("live_empty", {"now": now}),
        ("live_bounded", {"now": now, "usage": [
            usage_ev(base, f"u{i:03d}", "codex", "https://api.openai.com/gpt-4o", i, 1, dts=-500 + i)
            for i in range(20)]}),
    ]


def build_coalescer_cases():
    base = datetime.now(timezone.utc).replace(microsecond=0)
    now = iso(base)
    first = {"now": now, "usage": [
        usage_ev(base, "u1", "codex", "https://api.openai.com/gpt-4o", 10, 2, dts=-30)]}
    same = json.loads(json.dumps(first))
    changed = {"now": now, "usage": [
        usage_ev(base, "u1", "codex", "https://api.openai.com/gpt-4o", 11, 2, dts=-30)]}
    return [("emit", first), ("suppress", same), ("emit_changed", changed)]


def build_day_key_cases():
    return [
        "2023-11-14T23:30:00Z",
        "2023-11-15T00:30:00Z",
        "2024-02-29T12:00:00Z",
        "2023-01-01T00:00:00Z",
        "2023-12-31T23:59:59Z",
        "2026-01-01T00:00:00+05:30",
    ]


# ---------------- semantic quality gate fixtures ----------------

def build_quality_cases():
    passing = {
        "measured": True, "sampleCount": 200, "truePositiveHits": 100,
        "falsePositiveHits": 2, "successfulCachedTasks": 99, "unsafeHits": 0,
    }
    rep = sem_rep()
    return [
        ("passing_verified", {**passing, "representation": rep}),
        ("passing_unverified", {**passing, "representation": {**rep, "providerVerified": False}}),
        ("passing_no_representation", {**passing}),
        ("passing_null_representation", {**passing, "representation": None}),
        ("passing_nested_benchmark", {"benchmark": passing, "representation": rep}),
        ("unmeasured", {**passing, "measured": False, "representation": rep}),
        ("insufficient_samples_99", {**passing, "sampleCount": 99, "representation": rep}),
        ("boundary_samples_100", {**passing, "sampleCount": 100, "representation": rep}),
        ("unsafe_hit", {**passing, "unsafeHits": 1, "representation": rep}),
        ("precision_boundary", {**passing, "truePositiveHits": 980, "falsePositiveHits": 20,
                                "successfulCachedTasks": 980, "representation": rep}),
        ("precision_below", {**passing, "truePositiveHits": 979, "falsePositiveHits": 21,
                             "successfulCachedTasks": 979, "representation": rep}),
        ("precision_ok_tasks_below", {**passing, "truePositiveHits": 100,
                                      "falsePositiveHits": 0, "successfulCachedTasks": 97,
                                      "representation": rep}),
        ("no_hits", {**passing, "truePositiveHits": 0, "falsePositiveHits": 0,
                     "successfulCachedTasks": 0, "representation": rep}),
        ("only_false_positive", {**passing, "truePositiveHits": 0, "falsePositiveHits": 5,
                                 "successfulCachedTasks": 0, "representation": rep}),
        ("empty_representation_encoder", {**passing, "representation": {**rep, "encoderId": " "}}),
        ("zero_embedding", {**passing, "representation": {**rep, "quantizedEmbedding": [0, 0, 0]}}),
        ("short_embedding", {**passing, "representation": {**rep, "quantizedEmbedding": [1, 2]}}),
        ("missing_fields", {"measured": True, "representation": rep}),
    ]


# ---------------- exact cache service scenarios ----------------

def service_request(prompt, ns=None):
    return {
        "namespace": ns or {"provider": "local", "model": "m", "account": "a",
                            "workspace": "w", "policy": "p"},
        "prompt": prompt,
    }


def service_response(body="world", metadata=None, ttl=3600, no_cache=False, status=200):
    return {"body": body, "metadata": metadata if metadata is not None else {"tokens": 2},
            "ttlSeconds": ttl, "noCache": no_cache, "statusCode": status}


def normalize_service_result(text):
    try:
        root = json.loads(text)
    except Exception:
        return text

    def walk(v):
        if isinstance(v, dict):
            out = {}
            for k, val in v.items():
                if k in ("databasePath", "storagePath"):
                    out[k] = "<PATH>"
                elif k == "lastHitAt":
                    out[k] = "<TS>" if val is not None else None
                else:
                    out[k] = walk(val)
            return out
        if isinstance(v, list):
            return [walk(x) for x in v]
        return v

    return json.dumps({"results": [walk(x) for x in root.get("results", [])]},
                      separators=(",", ":"))


def build_service_scenarios(tmp, now):
    name = {"provider": "local", "model": "m", "account": "a",
            "workspace": "w", "policy": "p"}
    req = service_request("hello")
    resp = service_response()
    full = [
        {"op": "status"},
        {"op": "diagnostics"},
        {"op": "stats"},
        {"op": "get", "request": req},
        {"op": "setSemanticV2Enabled", "enabled": True},
        {"op": "setEnabled", "enabled": True},
        {"op": "put", "request": req, "response": resp},
        {"op": "get", "request": req},
        {"op": "get", "request": service_request("miss")},
        {"op": "put", "request": service_request("nocache"),
         "response": service_response(ttl=0)},
        {"op": "put", "request": service_request("marked"),
         "response": service_response(no_cache=True)},
        {"op": "put", "request": service_request("unscoped", {**name, "account": ""}),
         "response": service_response()},
        {"op": "status"},
        {"op": "stats"},
        {"op": "diagnostics"},
        {"op": "clearConfirmed", "confirmationPhrase": "wrong"},
        {"op": "clearWithReceipt"},
        {"op": "status"},
        {"op": "setEnabled", "enabled": False},
        {"op": "status"},
        {"op": "setEnabled", "enabled": True},
        {"op": "put", "request": req, "response": resp},
        {"op": "clearNamespaceConfirmed", "request": {
            **name, "confirmationPhrase": "clear cache namespace"}},
        {"op": "status"},
    ]
    varied = [
        {"op": "status"},
        {"op": "setSemanticV2Enabled", "enabled": False},
        {"op": "setEnabled", "enabled": True},
        {"op": "put", "request": service_request("p1", {**name, "request_variant": "v1"}),
         "response": service_response(body="v1-response", status=201)},
        {"op": "put", "request": service_request("p1"),
         "response": service_response(body="base-response")},
        {"op": "put", "request": service_request("p1", {**name, "workspace": "w2"}),
         "response": service_response(body="w2-response")},
        {"op": "get", "request": service_request("p1", {**name, "request_variant": "v1"})},
        {"op": "get", "request": service_request("p1")},
        {"op": "get", "request": service_request("p1", {**name, "workspace": "w2"})},
        {"op": "stats"},
        {"op": "clearNamespace", "namespace": name},
        {"op": "stats"},
        {"op": "status"},
    ]
    scenarios = [
        ("legacy_camel_v2_migrated", '{"version":1,"enabled":true,"semanticV2Enabled":true}', full),
        ("legacy_snake_v2_migrated", '{"version":1,"enabled":true,"semantic_v2_enabled":true}', full),
        ("fresh_state", None, full),
        ("legacy_v2_disabled", '{"version":1,"enabled":false,"semanticV2Enabled":false}', varied),
        ("enabled_only_state", '{"version":1,"enabled":true}', [
            {"op": "status"},
            {"op": "put", "request": req, "response": resp},
            {"op": "get", "request": req},
            {"op": "status"},
        ]),
        ("malformed_state_defaults_disabled", '{not json', [
            {"op": "status"},
            {"op": "put", "request": req, "response": resp},
            {"op": "get", "request": req},
            {"op": "status"},
        ]),
        ("wrong_shape_state_defaults_disabled", '{"version":"x","enabled":true}', [
            {"op": "status"},
            {"op": "get", "request": req},
            {"op": "status"},
        ]),
        ("state_summary_after_enable", None, [
            {"op": "setEnabled", "enabled": True},
            {"op": "stateSummary"},
            {"op": "setSemanticV2Enabled", "enabled": True},
            {"op": "stateSummary"},
            {"op": "setEnabled", "enabled": False},
            {"op": "stateSummary"},
        ]),
    ]
    cases = []
    for i, (cname, state_content, steps) in enumerate(scenarios):
        d1 = Path(tmp) / f"svc_oracle_{i}_{cname}"
        d2 = Path(tmp) / f"svc_blood_{i}_{cname}"
        d1.mkdir(parents=True, exist_ok=True)
        d2.mkdir(parents=True, exist_ok=True)
        for d in (d1, d2):
            if state_content is not None:
                (d / "semantic-cache.json").write_text(state_content)
        scen1 = {"databasePath": str(d1 / "semantic-cache.sqlite3"),
                 "statePath": str(d1 / "semantic-cache.json"), "now": now, "steps": steps}
        scen2 = {"databasePath": str(d2 / "semantic-cache.sqlite3"),
                 "statePath": str(d2 / "semantic-cache.json"), "now": now, "steps": steps}
        p1 = write_json(tmp, f"svc_oracle_{i}_{cname}.json", scen1)
        p2 = write_json(tmp, f"svc_blood_{i}_{cname}.json", scen2)
        cases.append((cname, p1, p2, str(d1 / "semantic-cache.json"),
                      str(d2 / "semantic-cache.json")))
    return cases


def main():
    ensure_oracles()
    tmp = tempfile.mkdtemp(prefix="wb-diff-")

    # Token X-Ray differential cases.
    for name, root in build_xray_cases():
        p = write_json(tmp, name + ".json", root)
        a = run([str(BLOOD), "--print-token-xray", "--input", str(p)])
        b = run([str(XRAY_ORACLE), str(p)])
        if a.returncode != 0 or b.returncode != 0:
            check(name, f"rc {a.returncode}/{b.returncode} {a.stderr} {b.stderr}", "rc 0/0")
            continue
        aa = re.sub(r'"generatedAt":"[^"]*"', '"generatedAt":"X"', a.stdout.strip())
        bb = re.sub(r'"generatedAt":"[^"]*"', '"generatedAt":"X"', b.stdout.strip())
        check(name, aa, bb)

    # Semantic experiment differential cases.
    for name, case in build_sem_cases():
        p = write_json(tmp, name + ".json", case)
        a = run([str(BLOOD), "--semantic-cache-experiment", str(p)])
        b = run([str(SEM_ORACLE), str(p)])
        if a.returncode != 0 or b.returncode != 0:
            check(name, f"rc {a.returncode}/{b.returncode} {a.stderr} {b.stderr}", "rc 0/0")
            continue
        check("sem_" + name, a.stdout.strip(), b.stdout.strip())

    # Batch semantic case (single invocation) parity.
    batch = {"cases": [c for _, c in build_sem_cases()]}
    p = write_json(tmp, "semantic_batch.json", batch)
    a = run([str(BLOOD), "--semantic-cache-experiment", str(p)])
    b = run([str(SEM_ORACLE), str(p)])
    check("sem_batch", a.stdout.strip(), b.stdout.strip())

    # Key hash / gating parity against Python contract mirroring Rust.
    for name, req in build_key_cases():
        p = write_json(tmp, name + ".json", req)
        a = run([str(BLOOD), "--key-hash", str(p)])
        ns = req["namespace"]
        expected = json.dumps({
            "keyHash": key_hash(req),
            "cacheable": (len(bypass_reasons(req)) == 0 and ns_scoped(ns)),
            "bypassReasons": bypass_reasons(req),
        }, ensure_ascii=False, separators=(",", ":"))
        if a.returncode != 0:
            check("key_" + name, f"rc {a.returncode} {a.stderr}", "rc 0")
            continue
        check("key_" + name, a.stdout.strip(), expected)

    # Exact cache SQLite schema read parity against sqlite3 fixtures.
    rows = [
        {"provider": "local", "model": "m", "account": "a", "workspace": "w", "policy": "p", "expires_at": 2000},
        {"provider": "local", "model": "m", "account": "a", "workspace": "w", "policy": "p", "expires_at": 1500},
        {"provider": "local", "model": "m", "account": "b", "workspace": "w2", "policy": "p", "expires_at": 3000},
        {"provider": "local", "model": "m", "account": "c", "workspace": "w3", "policy": "p", "expires_at": 3000, "no_cache": True},
        {"provider": "local", "model": "m", "account": "d", "workspace": "w4", "policy": "p", "expires_at": 3000, "invalidated": True},
    ]
    stats = [
        {"provider": "local", "model": "m", "account": "a", "workspace": "w", "policy": "p", "hits": 3, "misses": 1, "last_hit_at": 1200},
        {"provider": "local", "model": "m", "account": "b", "workspace": "w2", "policy": "p", "hits": 1, "misses": 2, "last_hit_at": None},
    ]
    for i, (rows_i, stats_i, now) in enumerate([(rows, stats, 1000), (rows[:2], [], 1000), ([], [], 1000)]):
        dbp, expected = build_exact_inspect_case(tmp, f"inspect{i}", now, rows_i, stats_i)
        a = run([str(BLOOD), "--exact-cache-inspect", str(dbp), "--now", str(now)])
        if a.returncode != 0:
            check(f"exact_inspect_{i}", f"rc {a.returncode} {a.stderr}", "rc 0")
        else:
            check(f"exact_inspect_{i}", a.stdout.strip(), expected)

    # DashboardState-shaped Token X-Ray differential cases.
    for name, ds in build_dashboard_state_cases():
        p = write_json(tmp, name + ".json", ds)
        a = run([str(BLOOD), "--print-token-xray", "--dashboard-state", str(p)])
        b = run([str(XRAY_ORACLE), str(p), "--dashboard-state"])
        if a.returncode != 0 or b.returncode != 0:
            check(name, f"rc {a.returncode}/{b.returncode} {a.stderr} {b.stderr}", "rc 0/0")
            continue
        aa = re.sub(r'"generatedAt":"[^"]*"', '"generatedAt":"X"', a.stdout.strip())
        bb = re.sub(r'"generatedAt":"[^"]*"', '"generatedAt":"X"', b.stdout.strip())
        check(name, aa, bb)

    # DashboardState schema validation errors (Blood CLI rejects malformed state).
    base_ds = build_dashboard_state_cases()[0][1]
    bad_cases = [
        ("missing_app_version", {k: v for k, v in base_ds.items() if k != "appVersion"}, "missing dashboardState.appVersion"),
        ("bad_launch_experience", {**base_ds, "launchExperience": "bogus"}, "bad dashboardState.launchExperience"),
        ("bad_usage_timestamp", {**base_ds, "recentUsage": [{**base_ds["recentUsage"][0], "timestamp": "nope"}]}, "bad recentUsage[0].timestamp"),
        ("bad_usage_outcome", {**base_ds, "recentUsage": [{**base_ds["recentUsage"][0], "outcome": "weird"}]}, "bad recentUsage[0].outcome"),
        ("bad_insight_category", {**base_ds, "insights": [{**ds_insight("i1", "info", "T", "E"), "category": "other"}]}, "bad insights[0].category"),
        ("bad_output_reduction", {**base_ds, "outputReduction": {"method": "x"}}, "missing outputReduction.reductionPercent"),
        ("bad_tool_status", {**base_ds, "tools": [{**base_ds["tools"][0], "status": "exploded"}]}, "bad tools[0].status"),
        ("missing_terms_url", {k: v for k, v in base_ds.items() if k != "termsUrl"}, "missing dashboardState.termsUrl"),
    ]
    for name, ds, needle in bad_cases:
        p = write_json(tmp, "bad_" + name + ".json", ds)
        a = run([str(BLOOD), "--print-token-xray", "--dashboard-state", str(p)])
        ok = a.returncode == 1 and needle in a.stderr and a.stdout.strip() == ""
        check("ds_validate_" + name, ok, True)

    # Rust-emitted DashboardState fixtures (serde_json serialization from models).
    for name, root in build_xray_cases()[:6]:
        p = write_json(tmp, "ds_src_" + name + ".json", root)
        out_path = Path(tmp) / ("ds_emit_" + name + ".json")
        r = run([str(XRAY_ORACLE), str(p), "--emit-dashboard-state", str(out_path)])
        if r.returncode != 0 or not out_path.exists():
            check("ds_emit_" + name, f"rc {r.returncode} {r.stderr}", "rc 0")
            continue
        emitted = json.loads(out_path.read_text())
        emitted["now"] = root["now"]
        ep = write_json(tmp, "ds_emitted_" + name + ".json", emitted)
        a = run([str(BLOOD), "--print-token-xray", "--dashboard-state", str(ep)])
        b = run([str(XRAY_ORACLE), str(ep), "--dashboard-state"])
        if a.returncode != 0 or b.returncode != 0:
            check("ds_emit_" + name, f"rc {a.returncode}/{b.returncode} {a.stderr} {b.stderr}", "rc 0/0")
            continue
        aa = re.sub(r'"generatedAt":"[^"]*"', '"generatedAt":"X"', a.stdout.strip())
        bb = re.sub(r'"generatedAt":"[^"]*"', '"generatedAt":"X"', b.stdout.strip())
        check("ds_emit_" + name, aa, bb)

    # Live projection differential cases.
    for name, root in build_xray_live_cases():
        p = write_json(tmp, name + ".json", root)
        a = run([str(BLOOD), "--xray-live", "--input", str(p), "--revision", "7"])
        b = run([str(XRAY_ORACLE), str(p), "--live", "7"])
        if a.returncode != 0 or b.returncode != 0:
            check(name, f"rc {a.returncode}/{b.returncode} {a.stderr} {b.stderr}", "rc 0/0")
            continue
        try:
            parsed = json.loads(a.stdout)
            actual_text = json.dumps(parsed["update"], separators=(",", ":"))
        except Exception as exc:
            check(name, f"bad output {a.stdout[:200]} {exc}", "json")
            continue
        aa = re.sub(r'"generatedAt":"[^"]*"', '"generatedAt":"X"', actual_text)
        bb = re.sub(r'"generatedAt":"[^"]*"', '"generatedAt":"X"', b.stdout.strip())
        check(name, aa, bb)

    # Coalescer sequence differential: oracle runs one in-process coalescer;
    # Blood persists coalescer state in a file between invocations.
    seq = build_coalescer_cases()
    seq_paths = [str(write_json(tmp, "coal_" + n + ".json", r)) for n, r in seq]
    oracle_cmd = [str(XRAY_ORACLE), "--coalesce"]
    for p in seq_paths:
        oracle_cmd.extend([p, "1"])
    o = run(oracle_cmd)
    coal_state = Path(tmp) / "coalescer-state.json"
    blood_out = []
    for idx, p in enumerate(seq_paths):
        cmd = [str(BLOOD), "--xray-live", "--input", p, "--revision", "1",
               "--state", str(coal_state)]
        a = run(cmd)
        if a.returncode != 0:
            blood_out.append("rc")
            continue
        parsed = json.loads(a.stdout)
        blood_out.append("null" if not parsed.get("emitted")
                         else json.dumps(parsed["update"], separators=(",", ":")))
    oracle_lines = o.stdout.strip().splitlines() if o.returncode == 0 else []
    for i, (name, _) in enumerate(seq):
        ob = oracle_lines[i] if i < len(oracle_lines) else f"missing rc {o.returncode}"
        aa = re.sub(r'"generatedAt":"[^"]*"', '"generatedAt":"X"', blood_out[i]) if blood_out[i] != "null" else "null"
        bb = re.sub(r'"generatedAt":"[^"]*"', '"generatedAt":"X"', ob) if ob != "null" else "null"
        check("coalesce_" + name, aa, bb)

    # analytics_normalization local_day_key/is_today parity across timezones.
    for tz in ["UTC", "America/New_York", "Asia/Kolkata", "Europe/Berlin"]:
        env = {**os.environ, "TZ": tz}
        for ts in build_day_key_cases():
            for day_key in [None, "2023-11-14", "2023-11-15"]:
                cmd = [str(BLOOD), "--local-day-key", ts]
                if day_key:
                    cmd.extend(["--day-key", day_key])
                a = run(cmd, env=env)
                ocmd = [str(XRAY_ORACLE), "--day-key", ts]
                if day_key:
                    ocmd.append(day_key)
                b = run(ocmd, env=env)
                label = f"daykey_{tz}_{ts}_{day_key}"
                if a.returncode != 0 or b.returncode != 0:
                    check(label, f"rc {a.returncode}/{b.returncode} {a.stderr} {b.stderr}", "rc 0/0")
                    continue
                check(label, a.stdout.strip(), b.stdout.strip())

    # Semantic quality benchmark / promotion gate parity.
    for name, case in build_quality_cases():
        p = write_json(tmp, "qg_" + name + ".json", case)
        a = run([str(BLOOD), "--semantic-quality-gate", str(p)])
        b = run([str(SEM_ORACLE), "--quality-gate", str(p)])
        label = "quality_" + name
        if a.returncode != 0 or b.returncode != 0:
            check(label, a.returncode != 0 and b.returncode != 0, True)
            continue
        try:
            check(label, json.loads(a.stdout), json.loads(b.stdout))
        except Exception as exc:
            check(label, f"bad json {a.stdout[:120]} {b.stdout[:120]} {exc}", "json")

    fixture = Path("/home/tarun/work/Blood-AI-Switchboard/benchmarks/fixtures/semantic-cache-quality-evidence.json")
    if fixture.exists():
        raw = json.loads(fixture.read_text())
        for name, case in [
            ("repo_fixture_bare", raw),
            ("repo_fixture_with_rep", {**raw, "representation": sem_rep()}),
        ]:
            p = write_json(tmp, name + ".json", case)
            a = run([str(BLOOD), "--semantic-quality-gate", str(p)])
            b = run([str(SEM_ORACLE), "--quality-gate", str(p)])
            if a.returncode != 0 or b.returncode != 0:
                check(name, a.returncode != 0 and b.returncode != 0, True)
                continue
            check(name, json.loads(a.stdout), json.loads(b.stdout))

    # Exact cache service scenarios vs real Rust ExactResponseCacheService.
    svc_now = int(datetime.now(timezone.utc).timestamp())
    for cname, p_oracle, p_blood, st_oracle, st_blood in build_service_scenarios(tmp, svc_now):
        b = run([str(EXACT_ORACLE), str(p_oracle)])
        a = run([str(BLOOD), "--exact-cache-service", str(p_blood)])
        label = "service_" + cname
        if a.returncode != 0 or b.returncode != 0:
            check(label, f"rc {a.returncode}/{b.returncode} {a.stderr[:200]} {b.stderr[:200]}", "rc 0/0")
            continue
        check(label, normalize_service_result(a.stdout), normalize_service_result(b.stdout))

        def state_summary(path):
            try:
                st = json.loads(Path(path).read_text())
            except Exception:
                return None
            v2 = st.get("semantic_v2_enabled", st.get("semanticV2Enabled", False))
            return {"enabled": st.get("enabled"), "semanticV2Enabled": v2}

        check(label + "_state", json.dumps(state_summary(st_blood)),
              json.dumps(state_summary(st_oracle)))

    # Blood extension: persisted counters survive reopen (Rust counters reset).
    reopen_dir = Path(tmp) / "svc_reopen_persistence"
    reopen_dir.mkdir(parents=True, exist_ok=True)
    reopen_state = str(reopen_dir / "semantic-cache.json")
    reopen_req = service_request("hello")
    reopen_resp = service_response()
    reopen_scen = {
        "databasePath": str(reopen_dir / "semantic-cache.sqlite3"),
        "statePath": reopen_state,
        "now": svc_now,
        "steps": [
            {"op": "setEnabled", "enabled": True},
            {"op": "put", "request": reopen_req, "response": reopen_resp},
            {"op": "get", "request": reopen_req},
            {"op": "get", "request": service_request("miss")},
            {"op": "reopen"},
            {"op": "status"},
            {"op": "diagnostics"},
        ],
    }
    rp = write_json(tmp, "svc_reopen_persistence.json", reopen_scen)
    a = run([str(BLOOD), "--exact-cache-service", str(rp)])
    if a.returncode != 0:
        check("service_reopen_persisted_counters", f"rc {a.returncode} {a.stderr}", "rc 0")
    else:
        res = json.loads(a.stdout)["results"]
        st_after = res[5]
        diag_after = res[6]
        persisted = (st_after.get("entries") == 1 and st_after.get("hits") == 1
                     and st_after.get("misses") == 1 and st_after.get("enabled") is True
                     and diag_after.get("hits") == 1 and diag_after.get("misses") == 1
                     and diag_after.get("entries") == 1)
        check("service_reopen_persisted_counters", persisted, True)
        try:
            sf = json.loads(Path(reopen_state).read_text())
        except Exception:
            sf = {}
        check("service_state_v2_counters",
              {"version": sf.get("version"), "enabled": sf.get("enabled"),
               "semantic_v2_enabled": sf.get("semantic_v2_enabled"),
               "hits": sf.get("hits"), "misses": sf.get("misses"),
               "read_failures": sf.get("read_failures"),
               "write_failures": sf.get("write_failures")},
              {"version": 2, "enabled": True, "semantic_v2_enabled": False,
               "hits": 1, "misses": 1, "read_failures": 0, "write_failures": 0})

    total = passed + failed
    print(f"cases={total} match={passed} mismatches={failed}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

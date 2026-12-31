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
SEM_ORACLE_SRC = ROOT / "semantic_oracle"
XRAY_ORACLE_SRC = ROOT / "xray_oracle"
SEM_ORACLE_TARGET = "/tmp/wb-oracle/target"
XRAY_ORACLE_TARGET = "/tmp/wb-xray-oracle/target"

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


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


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

    total = passed + failed
    print(f"cases={total} match={passed} mismatches={failed}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

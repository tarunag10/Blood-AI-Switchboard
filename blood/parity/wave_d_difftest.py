#!/usr/bin/env python3
"""Differential parity for wave_d (AI Switchboard doctor + rollback port).

Oracles:
  1. src/lib/managedChanges.ts (TypeScript, run with Node 26 strip-types):
     rollback inventory, plans, execution previews, undo-all preview,
     dry-run diff/apply contracts, block apply/remove.
  2. parity/doctor_oracle (Rust cargo harness including the real
     src-tauri/src/doctor.rs + doctor/connector_issues.rs + models.rs):
     doctor pure checks (mode inference, repair-action gating, connector
     issues, repo-memory/repo-intelligence issues, desktop exec parsing).

The Rust desktop binary has no headless doctor/rollback flags, so these two
oracles provide the differential ground truth.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BLOOD = os.environ.get("WAVE_D_BIN", str(ROOT.parent / "switchboard"))
REPO = Path("/home/tarun/work/Blood-AI-Switchboard")
SRC_LIB = REPO / "src" / "lib"
RUST_SRC = REPO / "src-tauri" / "src"
ORACLE_DIR = ROOT / "doctor_oracle"
ORACLE_TARGET = Path("/tmp/wd-doctor-oracle-target")
ORACLE_BIN = ORACLE_TARGET / "debug" / "wd-doctor-oracle"

passed = 0
failed = 0
failures = []


def check(name, actual, expected, as_json=False):
    global passed, failed
    if as_json:
        try:
            a = json.loads(actual)
            e = expected if not isinstance(expected, str) else json.loads(expected)
        except Exception as ex:
            ok = False
            a = f"json-error:{ex}:{str(actual)[:200]}"
            e = expected
        else:
            ok = a == e
    else:
        ok = actual == expected
        a, e = actual, expected
    if ok:
        passed += 1
    else:
        failed += 1
        failures.append((name, a, e))
        print(f"FAIL {name}\n  actual:   {str(a)[:300]}\n  expected: {str(e)[:300]}")


def run(cmd, env=None, input_text=None):
    return subprocess.run(cmd, capture_output=True, text=True, env=env, input=input_text)


def ensure_rust_oracle():
    doc = ORACLE_DIR / "src" / "doctor.rs"
    ci = ORACLE_DIR / "src" / "doctor" / "connector_issues.rs"
    # refresh copies from the real Rust sources (read-only on the repo)
    shutil.copyfile(RUST_SRC / "doctor.rs", doc)
    with open(doc, "a") as f:
        f.write("\npub(crate) fn repo_memory_mcp_doctor_issue_probe(rt: &RuntimeStatus) -> Option<DoctorIssue> {\n    repo_memory_mcp_doctor_issue(rt)\n}\n")
    shutil.copyfile(RUST_SRC / "doctor" / "connector_issues.rs", ci)
    with open(ci, "a") as f:
        f.write("\npub(crate) fn repo_memory_probe(rt: &crate::models::RuntimeStatus) -> Option<crate::models::DoctorIssue> {\n    crate::doctor::repo_memory_mcp_doctor_issue_probe(rt)\n}\n")
    r = run(["cargo", "build", "--offline", "--manifest-path", str(ORACLE_DIR / "Cargo.toml")], env={**os.environ, "CARGO_TARGET_DIR": str(ORACLE_TARGET)})
    if r.returncode != 0:
        r = run(["cargo", "build", "--manifest-path", str(ORACLE_DIR / "Cargo.toml")], env={**os.environ, "CARGO_TARGET_DIR": str(ORACLE_TARGET)})
        if r.returncode != 0:
            print(r.stderr[-2000:])
            sys.exit(1)


# ---------------- Node / TS oracle ----------------
def prepare_ts(tmp):
    d = Path(tmp) / "ts"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SRC_LIB / "managedChanges.ts", d / "managedChanges.ts")
    ident = (SRC_LIB / "switchboardIdentity.ts").read_text()
    old = '''export enum SwitchboardIdentitySlug {
  AiSwitchboard = "ai-switchboard",
  LegacyMacAiSwitchboard = "mac-ai-switchboard",
  LegacyHeadroom = "headroom",
}'''
    new = '''export const SwitchboardIdentitySlug = {
  AiSwitchboard: "ai-switchboard",
  LegacyMacAiSwitchboard: "mac-ai-switchboard",
  LegacyHeadroom: "headroom",
} as const;
export type SwitchboardIdentitySlug = (typeof SwitchboardIdentitySlug)[keyof typeof SwitchboardIdentitySlug];'''
    ident = ident.replace(old, new)
    (d / "switchboardIdentity.ts").write_text(ident)
    s = (d / "managedChanges.ts").read_text().replace('from "./switchboardIdentity"', 'from "./switchboardIdentity.ts"')
    (d / "managedChanges.ts").write_text(s)
    shutil.copyfile(ROOT / "ts_oracle.ts", d / "ts_oracle.ts")
    return d


def build_ts_cases():
    cases = [
        {"op": "inventory_text"},
        {"op": "inventory_json"},
        {"op": "undo_text"},
        {"op": "undo_json"},
    ]
    records = [
        "claude-code-routing", "codex-routing", "gemini-routing", "opencode-routing",
        "cursor-routing", "grok-routing", "grok-sidecar-routing", "aider-provider-routing",
        "aider-routing", "continue-routing", "continue-provider-routing", "goose-routing",
        "goose-provider-routing", "qwen-code-routing", "amazon-q-routing",
        "windsurf-routing", "zed-ai-routing", "managed-hooks", "managed-storage",
        "repo-intelligence", "login-item", "app-state", "plugins-backups",
    ]
    for rid in records:
        cases.append({"op": "plan_text", "id": rid})
        cases.append({"op": "plan_json", "id": rid})
        cases.append({"op": "exec_text", "id": rid})
        cases.append({"op": "exec_json", "id": rid})
    # block helpers
    cases += [
        {"op": "block_apply", "existing": "user config\n", "marker": "ai-switchboard:test", "block": "  body  "},
        {"op": "block_apply", "existing": "no-newline", "marker": "ai-switchboard:test", "block": "body"},
        {"op": "block_apply", "existing": "a\n# >>> headroom:test >>>\nold\n# <<< headroom:test <<<\n\ntail\n", "marker": "ai-switchboard:test", "block": "new"},
        {"op": "block_apply", "existing": "x\n", "marker": "ai-switchboard:test", "block": "   "},
        {"op": "block_apply", "existing": "# >>> ai-switchboard:test >>>\nbody\n", "marker": "ai-switchboard:test", "block": "new"},
        {"op": "block_remove", "existing": "a\n# >>> ai-switchboard:test >>>\nx\n# <<< ai-switchboard:test <<<\nb\n", "marker": "ai-switchboard:test"},
        {"op": "block_remove", "existing": "plain\n", "marker": "ai-switchboard:test"},
        {"op": "block_remove", "existing": "# >>> ai-switchboard:test >>>\nx\n", "marker": "ai-switchboard:test"},
        {"op": "block_remove", "existing": "# >>> mac-ai-switchboard:continue >>>\nx\n# <<< mac-ai-switchboard:continue <<<\nkeep\n", "marker": "ai-switchboard:continue"},
    ]
    # diff preview / apply plan
    cases += [
        {"op": "diff_json", "id": "claude-code-routing", "target": "  ~/.zshrc  ", "current": None, "block": "  block  "},
        {"op": "diff_text", "id": "claude-code-routing", "target": "~/.zshrc", "current": "  ", "block": "block"},
        {"op": "diff_json", "id": "claude-code-routing", "target": "~/.zshrc", "current": "# >>> ai-switchboard:claude_code >>>\nold\n# <<< ai-switchboard:claude_code <<<", "block": "new"},
        {"op": "diff_json", "id": "managed-storage", "target": "~/x", "current": None, "block": "block"},
        {"op": "diff_json", "id": "claude-code-routing", "target": "  ", "current": None, "block": "block"},
        {"op": "diff_json", "id": "claude-code-routing", "target": "~/.zshrc", "current": None, "block": "  "},
        {"op": "apply_json", "id": "claude-code-routing", "target": "~/.zshrc", "current": None, "block": "block", "existing": "x\n", "confirm": "wrong"},
        {"op": "apply_json", "id": "claude-code-routing", "target": "~/.zshrc", "current": None, "block": "block", "existing": "x\n", "confirm": "Apply ai-switchboard:claude_code to ~/.zshrc"},
        {"op": "apply_text", "id": "claude-code-routing", "target": "~/.zshrc", "current": None, "block": "block", "existing": "x\n", "confirm": "Apply ai-switchboard:claude_code to ~/.zshrc"},
        {"op": "apply_json", "id": "codex-routing", "target": "~/.codex/config.toml", "current": "old", "block": "new", "existing": "pre\n", "confirm": "Apply ai-switchboard:codex_cli to ~/.codex/config.toml"},
    ]
    return cases


def blood_args_for_ts_case(case, tmp):
    op = case["op"]
    if op == "inventory_text":
        return ["rollback", "inventory"]
    if op == "inventory_json":
        return ["rollback", "inventory", "--json"]
    if op == "plan_text":
        return ["rollback", "plan", case["id"]]
    if op == "plan_json":
        return ["rollback", "plan", case["id"], "--json"]
    if op == "exec_text":
        return ["rollback", "exec-preview", case["id"]]
    if op == "exec_json":
        return ["rollback", "exec-preview", case["id"], "--json"]
    if op == "undo_text":
        return ["rollback", "undo-all-preview"]
    if op == "undo_json":
        return ["rollback", "undo-all-preview", "--json"]
    if op in ("block_apply", "block_remove"):
        f = Path(tmp) / f"existing_{abs(hash(json.dumps(case, sort_keys=True)))}.txt"
        f.write_text(case["existing"])
        args = ["rollback", "block-apply" if op == "block_apply" else "block-remove",
                "--marker", case["marker"], "--existing", str(f)]
        if op == "block_apply":
            args += ["--block", case["block"]]
        return args
    if op in ("diff_json", "diff_text"):
        args = ["rollback", "diff-preview", case["id"], "--target", case["target"], "--block", case["block"]]
        if case.get("current") is not None:
            args += ["--current", case["current"]]
        if op == "diff_json":
            args.append("--json")
        return args
    if op in ("apply_json", "apply_text"):
        f = Path(tmp) / f"apply_{abs(hash(json.dumps(case, sort_keys=True)))}.txt"
        f.write_text(case["existing"])
        args = ["rollback", "apply-plan", case["id"], "--target", case["target"],
                "--block", case["block"], "--existing", str(f), "--confirm", case["confirm"]]
        if case.get("current") is not None:
            args += ["--current", case["current"]]
        if op == "apply_json":
            args.append("--json")
        return args
    raise ValueError(op)


def run_ts_parity(tmp):
    d = prepare_ts(tmp)
    cases = build_ts_cases()
    inp = json.dumps(cases)
    r = run(["node", str(d / "ts_oracle.ts")], input_text=inp)
    if r.returncode != 0:
        print("TS oracle failed:", r.stderr[-2000:])
        sys.exit(1)
    expected = json.loads(r.stdout)
    for case, exp in zip(cases, expected):
        name = f"ts:{case['op']}:{case.get('id', '')}:{abs(hash(json.dumps(case, sort_keys=True))) % 1000}"
        args = blood_args_for_ts_case(case, tmp)
        br = run([BLOOD] + args)
        if "error" in exp:
            actual = br.stderr.strip()
            check(name + ":error", actual, exp["error"], as_json=False)
            if br.returncode == 0:
                check(name + ":rc", 0, 1)
        else:
            want = exp["ok"]
            if br.returncode != 0:
                check(name + ":rc", br.returncode, 0)
                continue
            out = br.stdout[:-1] if br.stdout.endswith("\n") else br.stdout
            as_json = case["op"].endswith("_json") or case["op"] in ("block_apply", "block_remove")
            check(name, out, want, as_json=as_json)


# ---------------- Rust doctor oracle ----------------
def conn_json(cid, name, support="managed", installed=True, enabled=False, verified=False,
              sources=None, evidence=None, locations=None, gates=None, manual=None, steps=None):
    return json.dumps({
        "clientId": cid, "name": name, "supportStatus": support,
        "setupPhase": "managed", "setupHint": "h", "category": "cli",
        "detectionSources": sources or ["test"], "detectionEvidence": evidence or ["detected"],
        "configLocations": locations or ["~/.config/test"], "automationGates": gates or [],
        "manualWorkflow": manual or [], "configCreationSteps": steps or [],
        "installed": installed, "enabled": enabled, "verified": verified, "lastConfiguredAt": None,
    }, separators=(",", ":"))


def summary_json(repo_root, indexed_at, indexer_version="path-graph-v13", parser_version="tree-sitter-graph-v2",
                 cache_state="new", fingerprints=None, metadata=True):
    fp = []
    for p in (fingerprints if fingerprints is not None else []):
        fp.append({"path": p, "bytes": 1, "modifiedUnixMs": 1, "fingerprint": "f"})
    md = None
    if metadata:
        md = {
            "schemaVersion": 1, "indexerVersion": indexer_version, "parserVersion": parser_version,
            "cacheKey": "k", "cacheState": cache_state, "generatedAt": indexed_at,
            "previousIndexedAt": None, "fileCount": len(fp), "indexedFileCount": len(fp),
            "skippedFileCount": 0, "fileFingerprints": fp, "skippedFiles": [], "graphInputs": [],
        }
    return json.dumps({
        "indexedAt": indexed_at, "repoRoot": str(repo_root), "indexerVersion": indexer_version,
        "totalFiles": len(fp), "indexedFiles": len(fp), "skippedFiles": 0,
        "estimatedFullScanTokens": 0, "roleCounts": {}, "indexMetadata": md,
        "graph": None, "packs": [],
    }, separators=(",", ":"))


def run_rust_parity(tmp):
    ensure_rust_oracle()
    cases = []  # (name, oracle_args, blood_args, json_flag)

    actions = ["repair_runtime", "repair_client_setups", "repair_client_setup:gemini_cli",
               "repair_codex_setup", "repair_all", "verify_off_mode", "repair_rtk_runtime",
               "enable_semantic_cache", "clear_repo_intelligence_index"]
    for a in actions:
        cases.append((f"rust:restores:{a}", ["restores", a], ["doctor-pure", "restores", a], None, "bool"))
    for m in ["off", "rtk", "headroom", "full", "none"]:
        for a in ["repair_runtime", "repair_client_setup:aider", "verify_off_mode", "repair_rtk_runtime", "repair_all"]:
            cases.append((f"rust:blocks:{m}:{a}", ["blocks", m, a], ["doctor-pure", "blocks", m, a], None, "bool"))
    for runv in ["0", "1"]:
        for reach in ["0", "1"]:
            for rtk in ["0", "1"]:
                for cnt in ["0", "2"]:
                    cases.append((f"rust:infer:{runv}{reach}{rtk}:{cnt}",
                                  ["infer", runv, reach, rtk, cnt],
                                  ["doctor-pure", "infer", runv, reach, rtk, cnt], None, "text"))
    for cfg in ["none", "false", "true"]:
        for status in ["unknown", "smoke_failed", "stale_config", "service_unhealthy",
                       "restart_required", "unknown_active", "active", "relaunch_pending",
                       "relaunch_failed", "verified_active"]:
            for err in ["-", "repo-memory missing from Claude MCP config"]:
                cases.append((f"rust:repo_memory:{cfg}:{status}:{err[:8]}",
                              ["repo-memory", cfg, status, err],
                              ["doctor-pure", "repo-memory", cfg, status, err], True, "json"))
    # connectors
    codex_fixtures = [
        conn_json("codex", "Codex", "managed", True, False, False),
        conn_json("codex", "Codex", "managed", True, True, False),
        conn_json("codex", "Codex", "managed", True, True, True),
        conn_json("codex", "Codex", "managed", False, False, False),
    ]
    for i, cj in enumerate(codex_fixtures):
        for mode in ["full", "headroom", "rtk"]:
            for matches in ["0", "1"]:
                cja = "[" + cj + "]"
                cases.append((f"rust:codex_issue:{i}:{mode}:{matches}",
                              ["codex-issue", cja, mode, matches],
                              ["doctor-pure", "codex-issue", cja, mode, matches], True, "json"))
    unrouted_fixtures = [
        "[" + conn_json("codex", "Codex") + "," + conn_json("gemini_cli", "Gemini CLI", installed=True, enabled=False) + "]",
        "[" + conn_json("amazon_q", "Amazon Q Developer CLI") + "]",
        "[" + conn_json("aider", "Aider", "planned") + "]",
        "[" + conn_json("gemini_cli", "Gemini CLI", installed=False) + "]",
    ]
    for i, cj in enumerate(unrouted_fixtures):
        for mode in ["full", "rtk"]:
            cases.append((f"rust:unrouted:{i}:{mode}", ["unrouted", cj, mode],
                          ["doctor-pure", "unrouted", cj, mode], True, "json"))
    unverified_fixtures = [
        "[" + conn_json("gemini_cli", "Gemini CLI", enabled=True, verified=False) + "," + conn_json("opencode", "OpenCode", enabled=True, verified=True) + "]",
        "[" + conn_json("cursor", "Cursor", "planned", enabled=True, verified=False) + "]",
        "[" + conn_json("codex", "Codex", enabled=True, verified=False) + "]",
        "[]",
    ]
    for i, cj in enumerate(unverified_fixtures):
        cases.append((f"rust:unverified:{i}", ["unverified", cj],
                      ["doctor-pure", "unverified", cj], True, "json"))
    planned_fixtures = [
        "[" + conn_json("gemini_cli", "Gemini CLI", "planned",
                        sources=["PATH: gemini", "~/.gemini", "~/.config/gemini", "extra1", "extra2"],
                        evidence=["Detected at /opt/homebrew/bin/gemini", "e2", "e3", "e4"],
                        locations=["~/.gemini", "~/.config/gemini", "l3", "l4"],
                        gates=["g1", "g2", "g3", "g4"], manual=["m1", "m2", "m3", "m4"],
                        steps=["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8"]) + "]",
        "[" + conn_json("cursor", "Cursor", "planned") + "," + conn_json("aider", "Aider", "planned") + "]",
    ]
    for i, cj in enumerate(planned_fixtures):
        cases.append((f"rust:planned_body:{i}", ["planned-body", cj],
                      ["doctor-pure", "planned-body", cj], None, "text"))
    for i, text in enumerate([
        "[Desktop Entry]\nExec=/opt/ai-switchboard/ai-switchboard --autostart\n",
        'Exec="/home/me/Apps/AI Switchboard.AppImage" --autostart',
        "Name=AI Switchboard\n",
        "Exec=\n",
        "Exec=\"unterminated\n",
    ]):
        cases.append((f"rust:desktop:{i}", ["desktop", text], ["doctor-pure", "desktop", text], None, "text"))
    # repo intelligence fixtures
    repo_ok = Path(tmp) / "repo_ok"
    repo_ok.mkdir(parents=True, exist_ok=True)
    (repo_ok / "main.rs").write_text("fn main() {}\n")
    repo_empty = Path(tmp) / "repo_empty"
    repo_empty.mkdir(parents=True, exist_ok=True)
    now = "2026-12-31T00:00:00Z"
    summaries = [
        ("missing_root", summary_json(Path(tmp) / "missing_repo", "2026-12-30T00:00:00Z")),
        ("moved", summary_json(repo_empty, "2026-12-30T00:00:00Z", fingerprints=["gone.rs"])),
        ("health_bad_parser", summary_json(repo_ok, "2026-12-30T00:00:00Z", parser_version="old-parser", fingerprints=["main.rs"])),
        ("health_missing_meta", summary_json(repo_ok, "2026-12-30T00:00:00Z", metadata=False)),
        ("health_bad_indexer", summary_json(repo_ok, "2026-12-30T00:00:00Z", indexer_version="old-indexer", fingerprints=["main.rs"])),
        ("stale", summary_json(repo_ok, "2020-01-01T00:00:00Z", fingerprints=["main.rs"])),
        ("fresh", summary_json(repo_ok, "2026-12-30T00:00:00Z", fingerprints=["main.rs"])),
        ("fresh_no_fp", summary_json(repo_ok, "2026-12-30T00:00:00Z", fingerprints=[])),
    ]
    for name, sj in summaries:
        cases.append((f"rust:repo_intel:{name}", ["repo-intel", sj, now],
                      ["doctor-pure", "repo-intel", sj, now], True, "json"))

    for name, oargs, bargs, jf, kind in cases:
        ro = run([str(ORACLE_BIN)] + oargs)
        rb = run([BLOOD] + bargs)
        if ro.returncode != 0:
            check(name + ":oracle_rc", ro.returncode, 0)
            continue
        if rb.returncode != 0:
            check(name + ":blood_rc", rb.returncode, 0)
            continue
        o = ro.stdout.rstrip("\n")
        b = rb.stdout.rstrip("\n")
        if kind == "bool":
            check(name, b, "1" if o == "true" else "0")
        elif kind == "json":
            check(name, b, o, as_json=True)
        else:
            check(name, b, o)
    # platform issues in isolated env with a stale autostart entry
    home = Path(tmp) / "platform-home"
    (home / ".config" / "autostart").mkdir(parents=True, exist_ok=True)
    (home / ".config" / "autostart" / "ai-switchboard.desktop").write_text(
        "[Desktop Entry]\nExec=/missing/ai-switchboard --autostart\n")
    env = {"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"), "PATH": "/nonexistent"}
    ro = run([str(ORACLE_BIN), "platform"], env=env)
    rb = run([BLOOD, "doctor-pure", "platform"], env=env)
    check("rust:platform_issues", rb.stdout, ro.stdout, as_json=True)
    ro = run([str(ORACLE_BIN), "autostart_path"], env=env)
    rb = run([BLOOD, "doctor-pure", "autostart-path"], env=env)
    check("rust:autostart_path", rb.stdout.rstrip("\n"), ro.stdout.rstrip("\n"))


def run_extended_parity(tmp):
    # ---- connector manifest metadata parity (13 Rust oracle cases) ----
    manifest = json.loads((REPO / "connectors" / "manifest.json").read_text())
    for m in manifest:
        cid = m["id"]
        ro = run([str(ORACLE_BIN), "connector-meta", cid])
        rb = run([BLOOD, "doctor-pure", "connector-meta", cid])
        if ro.returncode != 0 or rb.returncode != 0:
            check(f"ext:connector_meta:{cid}:rc", (ro.returncode, rb.returncode), (0, 0))
            continue
        check(f"ext:connector_meta:{cid}", rb.stdout, ro.stdout, as_json=True)

    # ---- proc probe fixtures (6 cases, deterministic fixture /proc trees) ----
    fixtures = [
        ("proxy_only", {
            "net/tcp": "  sl  local_address rem_address   st\n   0: 0100007F:1A6F 00000000:0000 0A 0\n",
            "101/cmdline": "python3\0-m\0headroom.proxy\0",
        }, {
            "listeningPorts": [6767], "proxyPids": [101], "headroomPid": 101,
            "clientProcesses": [], "detectedClients": [], "proxyRunning": True,
            "proxyReachable": True, "proxyBindAddress": "127.0.0.1:6767",
        }),
        ("fallback_6771", {
            "net/tcp": "  sl  local_address rem_address   st\n   0: 0100007F:1A73 00000000:0000 0A 0\n",
            "55/cmdline": "/opt/headroom/bin/headroom\0serve\0",
        }, {
            "listeningPorts": [6771], "proxyPids": [55], "headroomPid": 55,
            "clientProcesses": [], "detectedClients": [], "proxyRunning": True,
            "proxyReachable": True, "proxyBindAddress": "127.0.0.1:6771",
        }),
        ("tcp6_6772", {
            "net/tcp": "  sl  local_address rem_address   st\n",
            "net/tcp6": "  sl  local_address rem_address   st\n   0: 00000000000000000000000001000000:1A74 00000000000000000000000000000000:0000 0A 0\n",
            "7/cmdline": "headroom-proxy\0--port\0",
        }, {
            "listeningPorts": [6772], "proxyPids": [7], "headroomPid": 7,
            "clientProcesses": [], "detectedClients": [], "proxyRunning": True,
            "proxyReachable": True, "proxyBindAddress": "127.0.0.1:6772",
        }),
        ("clients_only", {
            "net/tcp": "  sl  local_address rem_address   st\n",
            "202/cmdline": "/usr/bin/claude\0--chat\0",
            "303/cmdline": "node\0/usr/lib/node_modules/codex/cli.js\0",
            "404/cmdline": "gemini\0",
        }, {
            "listeningPorts": [], "proxyPids": [], "headroomPid": None,
            "clientProcesses": [{"clientId": "claude_code", "pid": 202}, {"clientId": "codex", "pid": 303}, {"clientId": "gemini_cli", "pid": 404}],
            "detectedClients": ["claude_code", "codex", "gemini_cli"], "proxyRunning": False,
            "proxyReachable": False, "proxyBindAddress": "127.0.0.1:6767",
        }),
        ("bridge_app", {
            "net/tcp": "  sl  local_address rem_address   st\n   0: 0100007F:1A6F 00000000:0000 0A 0\n",
            "900/cmdline": "/usr/bin/mac-ai-switchboard\0--autostart\0",
        }, {
            "listeningPorts": [6767], "proxyPids": [900], "headroomPid": 900,
            "clientProcesses": [], "detectedClients": [], "proxyRunning": True,
            "proxyReachable": True, "proxyBindAddress": "127.0.0.1:6767",
        }),
        ("empty", {"net/tcp": "  sl  local_address rem_address   st\n"}, {
            "listeningPorts": [], "proxyPids": [], "headroomPid": None,
            "clientProcesses": [], "detectedClients": [], "proxyRunning": False,
            "proxyReachable": False, "proxyBindAddress": "127.0.0.1:6767",
        }),
        ("all_ports", {"net/tcp": "  sl  local_address rem_address   st\n   0: 0100007F:1A73 00000000:0000 0A 0\n   1: 0100007F:1A6F 00000000:0000 0A 0\n   2: 0100007F:1A74 00000000:0000 0A 0\n"}, {
            "listeningPorts": [6767, 6771, 6772], "proxyPids": [], "headroomPid": None,
            "clientProcesses": [], "detectedClients": [], "proxyRunning": False,
            "proxyReachable": True, "proxyBindAddress": "127.0.0.1:6767",
        }),
        ("non_headroom_port_ignored", {"net/tcp": "  sl  local_address rem_address   st\n   0: 0100007F:1F90 00000000:0000 0A 0\n"}, {
            "listeningPorts": [], "proxyPids": [], "headroomPid": None,
            "clientProcesses": [], "detectedClients": [], "proxyRunning": False,
            "proxyReachable": False, "proxyBindAddress": "127.0.0.1:6767",
        }),
    ]
    for name, files, expected in fixtures:
        root = Path(tmp) / f"proc-{name}"
        (root / "net").mkdir(parents=True, exist_ok=True)
        for rel, content in files.items():
            fp = root / rel
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_bytes(content.encode().replace((chr(92) + "0").encode(), b"\x00"))
        rb = run([BLOOD, "doctor-pure", "proc-probe", str(root)])
        if rb.returncode != 0:
            check(f"ext:proc_probe:{name}:rc", rb.returncode, 0)
            continue
        try:
            got = json.loads(rb.stdout)
        except Exception as ex:
            check(f"ext:proc_probe:{name}:json", rb.stdout, str(ex))
            continue
        exp = {"procRoot": str(root), **expected}
        check(f"ext:proc_probe:{name}", json.dumps(got), exp, as_json=True)

    # ---- platform-aware inventory paths in Linux mode (12 cases) ----
    ts_inv = run_ts_cases_json(tmp)
    mac_inv = ts_inv.get("inventory_json")
    if mac_inv is not None:
        exp_lin = json.loads(json.dumps(mac_inv))
        linux_paths = {
            "cursor-routing": ["~/.config/Cursor/ai-switchboard-routing.md"],
            "goose-provider-routing": ["~/.config/goose/config.yaml"],
            "windsurf-routing": ["~/.config/Windsurf/User/settings.json"],
            "managed-storage": ["~/.local/share/ai-switchboard", "~/.local/share/Mac AI Switchboard", "~/.local/share/Headroom", "~/.headroom"],
            "repo-intelligence": ["~/.local/share/ai-switchboard/config/repo-intelligence-latest.json"],
            "login-item": ["~/.config/autostart/ai-switchboard.desktop", "~/.config/autostart/AI Switchboard.desktop"],
            "app-state": ["~/.config/autostart/ai-switchboard.desktop", "~/.config/autostart/AI Switchboard.desktop", "~/.local/share/com.tarunagarwal.mac-ai-switchboard", "~/.cache/com.tarunagarwal.mac-ai-switchboard", "~/.local/share/headroom"],
        }
        for rec in (exp_lin if isinstance(exp_lin, list) else exp_lin.get("records", [])):
            rid = rec.get("recordId") or rec.get("id")
            if rid in linux_paths:
                rec["targetSummary"] = ", ".join(linux_paths[rid])
        rb = run([BLOOD, "rollback", "inventory", "--json", "--platform", "linux"])
        check("ext:platform_linux:inventory_json", rb.stdout, exp_lin, as_json=True)
        for rid in ["cursor-routing", "goose-provider-routing", "windsurf-routing", "managed-storage", "repo-intelligence", "login-item", "app-state"]:
            bp = run([BLOOD, "rollback", "plan", rid, "--json", "--platform", "linux"])
            if bp.returncode != 0:
                check(f"ext:platform_linux:plan:{rid}:rc", bp.returncode, 0)
                continue
            plan = json.loads(bp.stdout)
            check(f"ext:platform_linux:plan_paths:{rid}", plan.get("targetSummary"), ", ".join(linux_paths[rid]))
        bm = run([BLOOD, "rollback", "inventory", "--json"])
        check("ext:platform_macos:inventory_json", bm.stdout, mac_inv, as_json=True)

    # ---- repair CLI file execution end-to-end (5 cases) ----
    home = Path(tmp) / "repair-home"
    (home / ".local" / "share" / "ai-switchboard" / "config").mkdir(parents=True, exist_ok=True)
    (home / ".local" / "share" / "ai-switchboard" / "config" / "client-setup.json").write_text(
        json.dumps({"configuredClients": {}, "rememberedClients": {}, "managedShellFiles": {}, "rememberedShellFiles": {}, "rtkDisabled": False, "switchboardMode": "headroom"}))
    (home / ".gemini").mkdir(parents=True, exist_ok=True)
    proc = Path(tmp) / "repair-proc"
    (proc / "net").mkdir(parents=True, exist_ok=True)
    (proc / "net" / "tcp").write_text("  sl  local_address rem_address   st\n   0: 0100007F:1A6F 00000000:0000 0A 0\n")
    (proc / "77").mkdir(parents=True, exist_ok=True)
    (proc / "77" / "cmdline").write_bytes(b"python3\0-m\0headroom.proxy\0")
    env = {"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"), "XDG_DATA_HOME": str(home / ".local/share"),
           "XDG_CACHE_HOME": str(home / ".cache"), "PATH": "/nonexistent", "SHELL": "/bin/bash"}
    bp = run([BLOOD, "doctor", "--dry-run", "--proc-root", str(proc)], env=env)
    try:
        plan = json.loads(bp.stdout)
    except Exception:
        plan = {}
    check("ext:repair:dry_run_json", plan.get("dryRun"), True)
    check("ext:repair:dry_run_plan_has_executable", "repair_runtime" in plan.get("executableActions", []), True)
    br = run([BLOOD, "doctor", "--repair", "--proc-root", str(proc)], env=env)
    try:
        rep = json.loads(br.stdout)
    except Exception:
        rep = {}
    check("ext:repair:runtime_executed", "repair_runtime" in rep.get("executed", []), True)
    check("ext:repair:gemini_client_setup_executed", "repair_client_setup:gemini_cli" in rep.get("executed", []), True)
    check("ext:repair:gemini_sidecar_written", (home / ".gemini" / "ai-switchboard-routing.md").exists(), True)
    check("ext:repair:gemini_shell_block_written", "GOOGLE_GEMINI_BASE_URL" in (home / ".bashrc").read_text() if (home / ".bashrc").exists() else False, True)
    state_path = home / ".local" / "share" / "ai-switchboard" / "config" / "client-setup.json"
    try:
        st = json.loads(state_path.read_text())
    except Exception:
        st = {}
    check("ext:repair:gemini_state_configured", "gemini_cli" in st.get("configuredClients", {}), True)
    check("ext:repair:dry_run_no_deferred", plan.get("deferredActions"), [])
    ts_cc = None
    for item in (mac_inv if isinstance(mac_inv, list) else []):
        if item.get("recordId") == "claude-code-routing":
            ts_cc = item.get("targetSummary")
            break
    if ts_cc is not None:
        bp_cc = run([BLOOD, "rollback", "plan", "claude-code-routing", "--json", "--platform", "linux"])
        try:
            pcc = json.loads(bp_cc.stdout)
        except Exception:
            pcc = {}
        check("ext:platform_linux:unchanged_plan_paths", pcc.get("targetSummary"), ts_cc)
    bp_cc_txt = run([BLOOD, "rollback", "plan", "cursor-routing", "--platform", "linux"])
    check("ext:platform_linux:plan_text_mentions_linux_path", "~/.config/Cursor/ai-switchboard-routing.md" in bp_cc_txt.stdout, True)


def run_ts_cases_json(tmp):
    d = prepare_ts(tmp)
    out = {}
    cp = run(["node", str(d / "ts_oracle.ts")], input_text=json.dumps([{"op": "inventory_json"}]))
    try:
        parsed = json.loads(cp.stdout)
        out["inventory_json"] = parsed[0]["ok"]
    except Exception:
        out["inventory_json"] = None
    return out


def main():
    tmp = tempfile.mkdtemp(prefix="wd-parity-")
    try:
        run_ts_parity(tmp)
        run_rust_parity(tmp)
        run_extended_parity(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"parity cases={passed + failed} passed={passed} failed={failed}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

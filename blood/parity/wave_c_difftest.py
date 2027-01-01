#!/usr/bin/env python3
"""Differential parity tests for wave_c gates + Repo Memory MCP management.

Oracle: temp cargo crate parity/oracle wrapping the real Rust sources
(lmcache_promotion_gate.rs, plugin_promotion_gate.rs, gateway_readiness.rs,
semantic_cache_experiment.rs, mcp_registry.rs, tool_manager/repo_memory.rs).
Built into /tmp/wc-oracle unless present.
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BLOOD = ROOT.parent / "switchboard"
ORACLE = Path("/tmp/wc-oracle/target/debug/wc-oracle")
ORACLE_SRC = ROOT / "oracle"
ORACLE_TARGET = "/tmp/wc-oracle/target"
REPO = Path("/home/tarun/work/Blood-AI-Switchboard")
FIX = REPO / "benchmarks" / "fixtures"

passed = 0
failed = 0
failures = []
counts = {}


def ensure_oracle():
    if not ORACLE.exists():
        subprocess.run(
            ["cargo", "build", "--manifest-path", str(ORACLE_SRC / "Cargo.toml"), "--offline"],
            check=True,
            env={**os.environ, "CARGO_TARGET_DIR": ORACLE_TARGET},
        )


def bubble(group, name, actual, expected):
    global passed, failed
    counts[group] = counts.get(group, 0) + 1
    if actual == expected:
        passed += 1
    else:
        failed += 1
        failures.append((group, name, actual, expected))
        print(f"FAIL [{group}] {name}\n  actual:   {str(actual)[:500]}\n  expected: {str(expected)[:500]}")


def canon(text):
    try:
        return json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"))
    except Exception:
        return text.strip()


def run(cmd, stdin=None):
    return subprocess.run(cmd, capture_output=True, text=True, input=stdin)


def write_json(tmp, name, obj):
    p = Path(tmp) / name
    p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    return p


def oracle_json(cmd, path):
    r = run([str(ORACLE), cmd, str(path)])
    if r.returncode != 0:
        raise RuntimeError(f"oracle {cmd} failed: {r.stderr}")
    return r.stdout.strip()


def blood_gate(flag, path):
    return run([str(BLOOD), flag, str(path)])


def fixture_load(name):
    return json.loads((FIX / name).read_text())


# ---------------- LMcache ----------------

def lmcache_cases(tmp):
    base = fixture_load("lmcache-promotion-evidence.json")

    def add(name, mut=None, policy=None, expect_error=False):
        ev = copy.deepcopy(base)
        if mut:
            mut(ev)
        if policy:
            ev["policy"] = policy
        p = write_json(tmp, f"lmc_{name}.json", ev)
        o = oracle_json("lmcache", p)
        b = blood_gate("--gate-lmcache", p)
        bubble("lmcache", name, canon(b.stdout), canon(o))

    add("fixture_pass")
    add("unpinned", lambda e: e.update(sourceRevision="main"))
    add("baseline_unmeasured", lambda e: e["nativePrefixOnly"].update(measured=False))
    add("candidate_unmeasured", lambda e: e["nativePrefixPlusLmcache"].update(measured=False))
    add("native_prefix_baseline", lambda e: e["nativePrefixOnly"].update(nativePrefixCacheEnabled=False))
    add("native_prefix_candidate", lambda e: e["nativePrefixPlusLmcache"].update(nativePrefixCacheEnabled=False))
    add("samples_99", lambda e: e["nativePrefixOnly"].update(sampleCount=99))
    add("samples_100", lambda e: (e["nativePrefixOnly"].update(sampleCount=100),
                                  e["nativePrefixPlusLmcache"].update(sampleCount=100)))
    add("ttft_exact_1500", lambda e: e["nativePrefixPlusLmcache"].update(medianTtftMicros=85000))
    add("ttft_1499", lambda e: e["nativePrefixPlusLmcache"].update(medianTtftMicros=85001))
    add("ttft_baseline_zero", lambda e: e["nativePrefixOnly"].update(medianTtftMicros=0))
    add("gpu_exact_10pct", lambda e: e["nativePrefixPlusLmcache"].update(gpuPrefillMillis=45000))
    add("gpu_below_10pct", lambda e: e["nativePrefixPlusLmcache"].update(gpuPrefillMillis=45001))
    add("cost_exact_10pct", lambda e: e["nativePrefixPlusLmcache"].update(successfulTaskCostMicrousd=9000))
    add("cost_below_10pct", lambda e: e["nativePrefixPlusLmcache"].update(successfulTaskCostMicrousd=9001))
    add("success_regression_50", lambda e: e["nativePrefixPlusLmcache"].update(taskSuccessRateBasisPoints=9900))
    add("success_regression_51", lambda e: e["nativePrefixPlusLmcache"].update(taskSuccessRateBasisPoints=9899))
    add("success_improved", lambda e: e["nativePrefixPlusLmcache"].update(taskSuccessRateBasisPoints=9990))
    add("complexity_score_50", lambda e: (e["nativePrefixOnly"].update(operationalComplexityScore=40),
                                          e["nativePrefixPlusLmcache"].update(operationalComplexityScore=50)))
    add("complexity_score_51", lambda e: (e["nativePrefixOnly"].update(operationalComplexityScore=40),
                                          e["nativePrefixPlusLmcache"].update(operationalComplexityScore=51)))
    add("complexity_increase_20", lambda e: (e["nativePrefixOnly"].update(operationalComplexityScore=20),
                                             e["nativePrefixPlusLmcache"].update(operationalComplexityScore=40)))
    add("complexity_increase_25", lambda e: (e["nativePrefixOnly"].update(operationalComplexityScore=20),
                                             e["nativePrefixPlusLmcache"].update(operationalComplexityScore=45)))
    add("candidate_worse", lambda e: e["nativePrefixPlusLmcache"].update(medianTtftMicros=120000))
    add("policy_min_samples_50", lambda e: e["nativePrefixOnly"].update(sampleCount=50),
        policy={"minimumSamplesPerArm": 50})
    add("policy_min_ttft_4000", None, policy={"minimumTtftGainBasisPoints": 4000})
    add("all_reasons", lambda e: (e.update(sourceRevision="x"),
                                  e["nativePrefixOnly"].update(measured=False, nativePrefixCacheEnabled=False,
                                                               sampleCount=1, medianTtftMicros=0,
                                                               taskSuccessRateBasisPoints=10000),
                                  e["nativePrefixPlusLmcache"].update(taskSuccessRateBasisPoints=0,
                                                                      operationalComplexityScore=99)))


# ---------------- plugin ----------------

def plugin_cases(tmp):
    base = fixture_load("plugin-promotion-candidate.json")

    def add(name, mut=None, policy=None, category=None):
        c = copy.deepcopy(base)
        if category:
            c["category"] = category
        # reset contract fields for category pass/fail shape
        if category:
            c["contract"] = {
                "manifest": c["contract"]["manifest"],
                "lifecycleControl": True,
                "requestTransformContract": "transform-v1",
                "boundedAction": "cache-order",
                "hostEngineRequired": True,
                "readOnlyContext": True,
                "contextPackSchema": "context-pack-v1",
                "clientId": "fixture",
                "detectPlanApplyVerifyContract": True,
                "protocol": "openai-compatible",
                "explicitUserEnrollment": True,
                "contentFreeSchema": True,
                "localOnlySupported": True,
            }
        if mut:
            mut(c)
        if policy:
            c["policy"] = policy
        p = write_json(tmp, f"plg_{name}.json", c)
        o = oracle_json("plugin", p)
        b = blood_gate("--gate-plugin", p)
        bubble("plugin", name, canon(b.stdout), canon(o))

    def m(c):
        return c["contract"]["manifest"]

    add("fixture_pass")
    add("id_whitespace", lambda c: m(c).update(id="  "))
    add("provenance_missing", lambda c: m(c).update(provenance=None))
    add("provenance_bad_url", lambda c: m(c)["provenance"].update(sourceUrl="http://x.invalid"))
    add("provenance_http_url", lambda c: m(c)["provenance"].update(sourceUrl="https://example.invalid/x?q=1"))
    add("provenance_userinfo", lambda c: m(c)["provenance"].update(sourceUrl="https://u:p@example.invalid/x"))
    add("revision_empty", lambda c: m(c)["provenance"].update(sourceRevision=""))
    add("revision_main", lambda c: m(c)["provenance"].update(sourceRevision="main"))
    add("revision_space", lambda c: m(c)["provenance"].update(sourceRevision=" 0123456789"))
    add("artifact_digest_bad", lambda c: m(c)["provenance"].update(artifactSha256="zz"))
    add("license_missing", lambda c: m(c).update(license=None))
    add("license_bad_url", lambda c: m(c)["license"].update(licenseSourceUrl="ftp://x"))
    add("license_not_allowed", lambda c: m(c)["license"].update(spdxId="GPL-3.0"))
    add("network_missing", lambda c: m(c).update(network={"kind": "missing"}))
    add("no_network_fixture_missing", lambda c: m(c).update(network={"kind": "no_network"}))
    add("no_network_fixture_empty", lambda c: m(c).update(network={"kind": "no_network", "deterministic_verification_fixture": " "}))
    add("declared_empty", lambda c: m(c).update(network={"kind": "declared_destinations", "destinations": [], "explicit_user_opt_in": True, "secrets_redacted": True}))
    add("declared_insecure", lambda c: m(c).update(network={"kind": "declared_destinations", "destinations": ["http://a.invalid"], "explicit_user_opt_in": True, "secrets_redacted": True}))
    add("declared_no_optin", lambda c: m(c).update(network={"kind": "declared_destinations", "destinations": ["https://a.invalid"], "explicit_user_opt_in": False, "secrets_redacted": True}))
    add("declared_no_redact", lambda c: m(c).update(network={"kind": "declared_destinations", "destinations": ["https://a.invalid"], "explicit_user_opt_in": True, "secrets_redacted": False}))
    add("declared_pass", lambda c: m(c).update(network={"kind": "declared_destinations", "destinations": ["https://a.invalid/v1"], "explicit_user_opt_in": True, "secrets_redacted": True}))
    add("fixtures_missing", lambda c: m(c).update(deterministicFixtures=None))
    add("fixtures_count_zero", lambda c: m(c)["deterministicFixtures"].update(fixtureCount=0))
    add("fixtures_not_deterministic", lambda c: m(c)["deterministicFixtures"].update(deterministicReplay=False))
    add("fixtures_bad_digest", lambda c: m(c)["deterministicFixtures"].update(fixtureBundleSha256="AA"))
    add("quality_missing", lambda c: m(c).update(quality=None))
    add("quality_not_measured", lambda c: m(c)["quality"].update(measured=False))
    add("quality_samples_29", lambda c: m(c)["quality"].update(sampleCount=29))
    add("quality_samples_30", lambda c: m(c)["quality"].update(sampleCount=30))
    add("quality_rate_9799", lambda c: m(c)["quality"].update(successfulTaskRateBasisPoints=9799))
    add("quality_rate_9800", lambda c: m(c)["quality"].update(successfulTaskRateBasisPoints=9800))
    add("omission_100", lambda c: m(c)["quality"].update(wrongOmissionRateBasisPoints=100))
    add("omission_101", lambda c: m(c)["quality"].update(wrongOmissionRateBasisPoints=101))
    add("quality_rate_invalid", lambda c: m(c)["quality"].update(successfulTaskRateBasisPoints=10001))
    add("write_state_missing", lambda c: m(c).update(stateEffect={"kind": "writes_state"}))
    add("write_state_empty_strings", lambda c: m(c).update(stateEffect={"kind": "writes_state", "rollback_contract": " ", "uninstall_contract": "", "deterministic_write_verification_fixture": None}))
    add("state_read_only", lambda c: m(c).update(stateEffect={"kind": "read_only"}))
    add("pin_latest", lambda c: m(c).update(versionPin="latest"))
    add("pin_caret", lambda c: m(c).update(versionPin="^1.4.2"))
    add("pin_no_digit", lambda c: m(c).update(versionPin="v-next"))
    add("pin_space", lambda c: m(c).update(versionPin=" 1.4.2 "))
    add("update_missing", lambda c: m(c).update(updateSource=None))
    add("update_http", lambda c: m(c).update(updateSource="http://example.invalid/releases"))
    add("update_bad_port", lambda c: m(c).update(updateSource="https://example.invalid:99999"))
    add("all_six_pass_1", category="OptimizationEngine")
    add("all_six_pass_2", category="OptimizationAddon")
    add("all_six_pass_3", category="ContextProvider")
    add("all_six_pass_4", category="CodingClientAdapter")
    add("all_six_pass_5", category="InferenceEndpointProfile")
    add("all_six_pass_6", category="TelemetryExporter")
    add("cat_engine_fail", category="OptimizationEngine", mut=lambda c: c["contract"].update(lifecycleControl=False, requestTransformContract=" "))
    add("cat_addon_fail", category="OptimizationAddon", mut=lambda c: c["contract"].update(boundedAction="", hostEngineRequired=False))
    add("cat_context_fail", category="ContextProvider", mut=lambda c: c["contract"].update(readOnlyContext=False, contextPackSchema=""))
    add("cat_adapter_fail", category="CodingClientAdapter", mut=lambda c: c["contract"].update(clientId=" ", detectPlanApplyVerifyContract=False))
    add("cat_endpoint_fail", category="InferenceEndpointProfile", mut=lambda c: c["contract"].update(protocol="", explicitUserEnrollment=False))
    add("cat_telemetry_fail", category="TelemetryExporter", mut=lambda c: c["contract"].update(contentFreeSchema=False, localOnlySupported=False))
    add("policy_samples_10", lambda c: m(c)["quality"].update(sampleCount=10), policy={"minimumQualitySamples": 10})
    add("policy_custom_spdx", lambda c: m(c)["license"].update(spdxId="GPL-3.0"), policy={"allowedSpdxLicenses": ["GPL-3.0"]})
    add("policy_custom_rate", lambda c: m(c)["quality"].update(successfulTaskRateBasisPoints=9000),
        policy={"minimumSuccessfulTaskRateBasisPoints": 9000, "maximumWrongOmissionRateBasisPoints": 500})


# ---------------- gateway ----------------

def gateway_cases(tmp):
    def add(name, obj):
        p = write_json(tmp, f"gw_{name}.json", obj)
        o = oracle_json("gateway", p)
        b = blood_gate("--gate-gateway", p)
        bubble("gateway", name, canon(b.stdout), canon(o))

    add("litellm_present", {"profileId": "litellm-local-cache",
                            "env": {"LITELLM_BASE_URL": "http://127.0.0.1:4000", "LITELLM_API_KEY": "k"}})
    add("litellm_empty_key", {"profileId": "litellm-local-cache",
                              "env": {"LITELLM_BASE_URL": " ", "LITELLM_API_KEY": ""}})
    add("langfuse_present", {"profileId": "langfuse-export",
                             "env": {"LANGFUSE_HOST": "https://lf", "LANGFUSE_PUBLIC_KEY": "p", "LANGFUSE_SECRET_KEY": "s"}})
    add("langfuse_missing", {"profileId": "langfuse-export", "env": {}})
    add("cloudflare_remote_probe_ignored", {"profileId": "cloudflare-ai-gateway", "runLocalConnectivity": True,
                                            "env": {"CLOUDFLARE_AI_GATEWAY_BASE_URL": "https://cf"}})
    add("kong_present", {"profileId": "kong-enterprise-gateway",
                         "env": {"KONG_GATEWAY_BASE_URL": "https://k", "KONG_GATEWAY_TOKEN": "t"}})
    add("litellm_probe_missing_env", {"profileId": "litellm-local-cache", "runLocalConnectivity": True, "env": {}})
    add("litellm_probe_bad_hostname", {"profileId": "litellm-local-cache", "runLocalConnectivity": True,
                                       "env": {"LITELLM_BASE_URL": "http://localhost:4000"}})
    add("litellm_probe_bad_port", {"profileId": "litellm-local-cache", "runLocalConnectivity": True,
                                   "env": {"LITELLM_BASE_URL": "http://127.0.0.1:99999"}})
    add("litellm_probe_remote_ip", {"profileId": "litellm-local-cache", "runLocalConnectivity": True,
                                    "env": {"LITELLM_BASE_URL": "https://10.0.0.1:4000/v1"}})
    add("litellm_probe_default_port_unreachable", {"profileId": "litellm-local-cache", "runLocalConnectivity": True,
                                                   "env": {"LITELLM_BASE_URL": "127.0.0.1"}})
    add("litellm_probe_loopback_unreachable", {"profileId": "litellm-local-cache", "runLocalConnectivity": True,
                                               "env": {"LITELLM_BASE_URL": "http://127.0.0.1:1/v1"}})
    add("litellm_probe_reachable", {"profileId": "litellm-local-cache", "runLocalConnectivity": True,
                                    "probeReachable": True, "listen": True,
                                    "env": {"LITELLM_BASE_URL": "http://127.0.0.1:9/v1"}})
    add("litellm_probe_ipv6_unreachable", {"profileId": "litellm-local-cache", "runLocalConnectivity": True,
                                           "env": {"LITELLM_BASE_URL": "http://[::1]:1/"}})
    # live loopback listener: oracle and Blood both perform real TCP connects
    import socket
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(16)
    live_port = srv.getsockname()[1]
    add("litellm_probe_live_listener_reachable", {"profileId": "litellm-local-cache", "runLocalConnectivity": True,
                                                  "env": {"LITELLM_BASE_URL": f"http://127.0.0.1:{live_port}/v1"}})
    srv.close()
    dead = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    dead.bind(("127.0.0.1", 0))
    dead_port = dead.getsockname()[1]
    dead.close()
    add("litellm_probe_live_closed_unreachable", {"profileId": "litellm-local-cache", "runLocalConnectivity": True,
                                                  "env": {"LITELLM_BASE_URL": f"http://127.0.0.1:{dead_port}/v1"}})
    # explicit probeReachable remains a pure override
    add("litellm_probe_override_false_pure", {"profileId": "litellm-local-cache", "runLocalConnectivity": True,
                                              "probeReachable": False,
                                              "env": {"LITELLM_BASE_URL": f"http://127.0.0.1:{live_port}/v1"}})
    # unknown profile error
    p = write_json(tmp, "gw_unknown.json", {"profileId": "unknown"})
    o = run([str(ORACLE), "gateway", str(p)])
    b = blood_gate("--gate-gateway", p)
    ob = json.loads(o.stdout)
    bubble("gateway", "unknown_profile_error", ob.get("error") in b.stderr, True)


# ---------------- semantic ----------------

def semantic_cases(tmp):
    base = fixture_load("semantic-cache-quality-evidence.json")
    rep = {
        "encoderId": "encoder", "encoderVersion": "1",
        "providerImplementationFingerprint": "sha256:provider",
        "providerVerified": True,
        "quantizedEmbedding": [100, 50, 25],
        "sourceFingerprint": "query",
    }

    def add(name, bench_mut=None, rep_mut=None, include_rep=True):
        bench = copy.deepcopy(base)
        if bench_mut:
            bench_mut(bench)
        obj = {"benchmark": bench}
        if include_rep:
            r = copy.deepcopy(rep)
            if rep_mut:
                rep_mut(r)
            obj["representation"] = r
        p = write_json(tmp, f"sem_{name}.json", obj)
        o = oracle_json("semantic", p)
        b = blood_gate("--gate-semantic", p)
        bubble("semantic", name, canon(b.stdout), canon(o))

    add("fixture_with_rep")
    add("fixture_no_rep", include_rep=False)
    add("provider_unverified", rep_mut=lambda r: r.update(providerVerified=False))
    add("encoder_blank", rep_mut=lambda r: r.update(encoderId="  "))
    add("embedding_short", rep_mut=lambda r: r.update(quantizedEmbedding=[1, 2]))
    add("embedding_zero", rep_mut=lambda r: r.update(quantizedEmbedding=[0, 0, 0]))
    add("source_blank", rep_mut=lambda r: r.update(sourceFingerprint=" "))
    add("not_measured", lambda b: b.update(measured=False))
    add("samples_99", lambda b: b.update(sampleCount=99))
    add("samples_100", lambda b: b.update(sampleCount=100))
    add("unsafe_hit", lambda b: b.update(unsafeHits=1))
    add("precision_boundary_pass", lambda b: b.update(truePositiveHits=98, falsePositiveHits=2, successfulCachedTasks=97))
    add("precision_boundary_fail", lambda b: b.update(truePositiveHits=98, falsePositiveHits=3, successfulCachedTasks=98))
    add("task_success_boundary_pass", lambda b: b.update(truePositiveHits=50, falsePositiveHits=0, successfulCachedTasks=49))
    add("task_success_boundary_fail", lambda b: b.update(truePositiveHits=50, falsePositiveHits=0, successfulCachedTasks=48))
    add("no_hits", lambda b: b.update(truePositiveHits=0, falsePositiveHits=0, successfulCachedTasks=0))
    add("all_zero_rep_bench", lambda b: b.update(sampleCount=0, truePositiveHits=0, falsePositiveHits=0, successfulCachedTasks=0, unsafeHits=2))


# ---------------- MCP ----------------

def mcp_cases(tmp):
    # Claude merge byte parity
    def claude_merge_case(name, existing):
        h1 = Path(tmp) / f"mcp_o_{name}"
        h2 = Path(tmp) / f"mcp_b_{name}"
        for h in (h1, h2):
            h.mkdir(parents=True, exist_ok=True)
            if existing is not None:
                (h / ".claude.json").write_text(existing)
        r = run([str(ORACLE), "claude-merge", str(h1), "/usr/bin/node", "/app/repo-intelligence.mjs"])
        assert r.returncode == 0, r.stderr
        b = run([str(BLOOD), "mcp", "install", "--home", str(h2), "--node", "/usr/bin/node",
                 "--script", "/app/repo-intelligence.mjs", "--stamp", "1", "--agent", "claude"])
        assert b.returncode == 0, b.stderr
        o_bytes = (h1 / ".claude.json").read_text() if (h1 / ".claude.json").exists() else ""
        b_bytes = (h2 / ".claude.json").read_text() if (h2 / ".claude.json").exists() else ""
        bubble("mcp", f"claude_merge_{name}", b_bytes, o_bytes)

    claude_merge_case("existing", '{"theme":"dark","mcpServers":{"headroom":{"command":"headroom"}}}')
    claude_merge_case("fresh", None)
    claude_merge_case("invalid_existing", "{ broken")
    claude_merge_case("existing_no_mcp", '{"theme":"dark","other":[1,2,3]}')
    claude_merge_case("existing_unicode", '{"theme":"d\\u00e9","mcpServers":{"x":{"env":{"A":"b"}}}}')

    # configured parity
    def configured_case(name, with_server):
        h_or = Path(tmp) / f"cfg_o_{name}"
        h_b = Path(tmp) / f"cfg_b_{name}"
        for h in (h_or, h_b):
            h.mkdir(parents=True, exist_ok=True)
            (h / ".local/share/ai-switchboard/headroom/tools").mkdir(parents=True, exist_ok=True)
            (h / ".local/share/ai-switchboard/headroom/tools/repo-memory.json").write_text("{}")
        if with_server:
            content = '{"mcpServers":{"repo-memory":{"command":"node"}}}'
            (h_or / ".claude.json").write_text(content)
            (h_b / ".claude.json").write_text(content)
        else:
            (h_b / ".claude.json").write_text('{"mcpServers":{"headroom":{"command":"headroom"}}}')
            (h_or / ".claude.json").write_text('{"mcpServers":{"headroom":{"command":"headroom"}}}')
        o = run([str(ORACLE), "claude-configured", str(h_or)])
        b = run([str(BLOOD), "mcp", "verify", "--home", str(h_b), "--node", "/usr/bin/node",
                 "--script", "/tmp/nope.mjs"])
        bj = json.loads(b.stdout) if b.stdout.strip().startswith("{") else {}
        ob = o.stdout.strip()
        expected = "true" if with_server else "false"
        bubble("mcp", f"configured_{name}", f"{str(bj.get('configured')).lower()}|{bj.get('error')}",
               f"{ob}|" + ("None" if with_server else "repo-memory missing from Claude MCP config"))
        # verify status/registry structure present
        bubble("mcp", f"verify_shape_{name}", isinstance(bj.get("status"), dict) and isinstance(bj.get("registry"), dict), True)

    configured_case("present", True)
    configured_case("missing", False)

    # registry parity
    def registry_case(name, files):
        home = Path(tmp) / f"reg_{name}"
        home.mkdir(parents=True, exist_ok=True)
        for rel, content in files.items():
            p = home / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
        o = oracle_json("registry", home)
        b = run([str(BLOOD), "mcp", "registry", "--home", str(home), "--now", "T"])
        oj = json.loads(o)
        bj = json.loads(b.stdout)
        oj.pop("scannedAt", None)
        bj.pop("scannedAt", None)
        bubble("mcp", f"registry_{name}", canon(json.dumps(bj)), canon(json.dumps(oj)))

    registry_case("empty", {})
    registry_case("claude_projects", {
        ".claude.json": json.dumps({
            "mcpServers": {
                "repo-memory": {"command": "/usr/local/bin/node", "args": ["server.js", "--token", "secret"]},
                "remote-docs": {"type": "sse", "url": "https://user:pass@docs.example.com/sse?key=secret"},
            },
            "projects": {"/work/app": {"mcpServers": {"project-tool": {"command": "npx", "args": ["-y", "some-mcp"]}}}},
        })
    })
    registry_case("codex_toml", {
        ".codex/config.toml": '[mcp_servers.repo-memory]\ncommand = "/opt/homebrew/bin/node"\nargs = ["server.js"]\nurl = "https://ignored.example.com"\n\n[mcp_servers.repo-memory.env]\nTOKEN = "super-secret"\n\n[mcp_servers.docs_remote]\nurl = "https://mcp.example.org/v1"\n\n[profiles.fast]\nmodel = "gpt-5-mini"\n'
    })
    registry_case("opencode", {
        ".config/opencode/opencode.json": json.dumps({
            "mcp": {
                "ai-switchboard-repo-memory": {"type": "local", "command": ["node", "/x/server.js"]},
                "remote": {"type": "remote", "url": "https://mcp.example.net/api"},
            }
        })
    })
    registry_case("dedupe_notes", {
        ".claude.json": "{ broken",
        ".claude/settings.json": '{"mcpServers": {"dup": {"command": "node"}}}',
    })
    registry_case("all_three", {
        ".claude.json": '{"mcpServers":{"repo-memory":{"command":"/usr/bin/node"}}}',
        ".codex/config.toml": '[mcp_servers.repo-memory]\ncommand = "node"\n',
        ".config/opencode/opencode.json": '{"mcp":{"repo-memory":{"type":"local","command":["node"]}}}',
    })
    registry_case("bad_json_detail_expected_value", {".claude.json": '{"a": }'})
    registry_case("bad_json_detail_key_string", {".claude.json": "{ broken"})
    registry_case("bad_json_detail_eof_and_number", {".claude.json": '{"a": 1e999}'})
    registry_case("bad_json_detail_opencode", {
        ".config/opencode/opencode.json": '{"mcp": }'})
    registry_case("bad_json_detail_settings", {
        ".claude/settings.json": '[1,]'})

    # Blood Codex/OpenCode install extension stays readable by the Rust registry
    def agent_install_case(agent, rel, existing):
        home = Path(tmp) / f"inst_{agent}"
        home.mkdir(parents=True, exist_ok=True)
        cfg = home / rel
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text(existing)
        datadir = home / ".local/share/ai-switchboard"
        b = run([str(BLOOD), "mcp", "install", "--home", str(home), "--data-dir", str(datadir),
                 "--node", "/usr/bin/node", "--script", "/app/r.mjs", "--agent", agent, "--stamp", "1"])
        assert b.returncode == 0, b.stderr
        o = oracle_json("registry", home)
        br = run([str(BLOOD), "mcp", "registry", "--home", str(home), "--now", "T"])
        oj = json.loads(o); bj = json.loads(br.stdout)
        oj.pop("scannedAt", None); bj.pop("scannedAt", None)
        bubble("mcp", f"{agent}_install_rust_registry_parity", canon(json.dumps(bj)), canon(json.dumps(oj)))
        has_managed = any(s["name"] == "repo-memory" and s["managedBySwitchboard"] for s in oj.get("servers", []))
        bubble("mcp", f"{agent}_install_registry_sees_managed", has_managed, True)
        backup = Path(str(cfg) + ".headroom-backup-1")
        bubble("mcp", f"{agent}_install_backup_bytes", backup.read_text(), existing)
        bu = run([str(BLOOD), "mcp", "uninstall", "--home", str(home), "--data-dir", str(datadir),
                  "--agent", agent, "--stamp", "2", "--restore", "--backup", str(backup)])
        assert bu.returncode == 0, bu.stderr
        bubble("mcp", f"{agent}_uninstall_restore_original", cfg.read_text(), existing)

    agent_install_case("codex", ".codex/config.toml", 'model = "gpt-5-codex"\n[mcp_servers.other]\ncommand = "x"\n')
    agent_install_case("opencode", ".config/opencode/opencode.json",
                       '{"theme":"x","mcp":{"other":{"type":"remote","url":"https://mcp.example.net/api"}}}')

    # scannedAt default ISO-8601 when --now absent; explicit --now preserved
    import re
    now_home = Path(tmp) / "reg_default_now"
    now_home.mkdir(parents=True, exist_ok=True)
    b = run([str(BLOOD), "mcp", "registry", "--home", str(now_home)])
    bj = json.loads(b.stdout)
    iso_ok = bool(re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$", bj.get("scannedAt", "")))
    bubble("mcp", "scanned_at_iso_default", iso_ok, True)
    b2 = run([str(BLOOD), "mcp", "registry", "--home", str(now_home), "--now", "T"])
    bj2 = json.loads(b2.stdout)
    bubble("mcp", "scanned_at_now_override", bj2.get("scannedAt"), "T")
    b3 = run([str(BLOOD), "mcp", "verify", "--home", str(now_home), "--node", "/usr/bin/node", "--script", "/tmp/nope.mjs"])
    bj3 = json.loads(b3.stdout)
    iso_verify = bool(re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$", bj3.get("registry", {}).get("scannedAt", "")))
    bubble("mcp", "verify_scanned_at_iso_default", iso_verify, True)


# ---------------- HTTP MCP transport ----------------

def http_cases(tmp):
    import socket

    repo = Path(tmp) / "http_repo"
    files = {
        "src/app.js": "export function add(a, b) { return a + b; }\nexport const X = 1;\n",
        "src/util.js": "import { add } from \"./app.js\";\nexport function twice(x) { return add(x, x); }\n",
        "tests/app.test.js": "import { add } from \"../src/app.js\";\ntest(\"add\", () => { expect(add(1, 2)).toBe(3); });\n",
        "package.json": '{"name":"http-demo","scripts":{"test":"node tests/app.test.js"},"dependencies":{"left-pad":"1.0.0"}}\n',
        "README.md": "# HTTP Demo\n\nRead-only fixture.\n",
        "docs/guide.md": "# Guide\n\nSecret-like paths are excluded.\n",
        ".env": "SECRET=abc\n",
    }
    for rel, content in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    def send_http(port, method, path, body=b"", extra=None):
        hdrs = {"Host": f"127.0.0.1:{port}", "Connection": "close"}
        if body or method == "POST":
            hdrs["Content-Length"] = str(len(body))
            hdrs["Content-Type"] = "application/json"
        if extra:
            hdrs.update(extra)
        raw = f"{method} {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in hdrs.items()) + "\r\n"
        raw_b = raw.encode() + body
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        s.sendall(raw_b)
        chunks = []
        while True:
            b = s.recv(65536)
            if not b:
                break
            chunks.append(b)
        s.close()
        data = b"".join(chunks)
        head, _, resp_body = data.partition(b"\r\n\r\n")
        status_line = head.split(b"\r\n", 1)[0].decode("latin1")
        status = int(status_line.split(" ")[1]) if len(status_line.split(" ")) > 1 else 0
        return status, head.decode("latin1"), resp_body

    def stdio_line(req_text):
        r = run([str(BLOOD), "mcp-serve", "--repo", str(repo)], stdin=req_text + "\n")
        if r.returncode != 0:
            return f"<rc={r.returncode}>"
        return r.stdout[:-1] if r.stdout.endswith("\n") else r.stdout

    parity_reqs = [
        ("initialize", {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
        ("tools_list", {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        ("list_context_packs", {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                "params": {"name": "switchboard.list_context_packs"}}),
        ("build_context_pack", {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                                "params": {"name": "switchboard.build_context_pack",
                                           "arguments": {"packId": "implementation", "task": "add util", "budget_tokens": 150}}}),
        ("graph_summary", {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                           "params": {"name": "switchboard.get_repo_graph_summary"}}),
        ("repo_context_pack", {"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                               "params": {"name": "repo_context_pack", "arguments": {"packId": "implementation"}}}),
        ("repo_symbol_lookup", {"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                                "params": {"name": "repo_symbol_lookup", "arguments": {"query": "add", "depth": 2}}}),
        ("repo_dependents_of", {"jsonrpc": "2.0", "id": 8, "method": "tools/call",
                                "params": {"name": "repo_dependents_of", "arguments": {"target": "app", "depth": 2}}}),
        ("handoff_pack", {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                          "params": {"name": "repo_context_pack", "arguments": {"packId": "handoff"}}}),
        ("repo_symbol_limit_error", {"jsonrpc": "2.0", "id": 10, "method": "tools/call",
                                     "params": {"name": "repo_symbol_lookup", "arguments": {"max_tokens": 13000}}}),
        ("notification", {"jsonrpc": "2.0", "method": "notifications/initialized"}),
        ("bogus_method", {"jsonrpc": "2.0", "id": 11, "method": "bogus/method"}),
    ]
    # invalid JSON body is also a parity case (same error line as stdio)
    parity_reqs.append(("invalid_json", "{bad json"))

    extra_count = 7  # health, sse, plain get, host403, origin403, notfound, ping
    total = len(parity_reqs) + extra_count
    proc = subprocess.Popen(
        [str(BLOOD), "mcp-http", "--port", "0", "--repo", str(repo), "--max-requests", str(total)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    ready = proc.stdout.readline().strip()
    ok_ready = ready.startswith("mcp-http listening on 127.0.0.1:")
    bubble("http", "server_ready_ephemeral", ok_ready, True)
    port = 0
    if ok_ready:
        try:
            port = int(ready.rsplit(":", 1)[1])
        except Exception:
            port = 0
    bubble("http", "server_ephemeral_port_nonzero", port > 0, True)

    # loopback-only binding: /proc/net/tcp listener for port must be 0100007F (127.0.0.1)
    iphex = None
    try:
        with open("/proc/net/tcp") as f:
            for line in f.read().splitlines()[1:]:
                cols = line.split()
                if len(cols) >= 4 and cols[3] == "0A":
                    addr, phex = cols[1].split(":")
                    if int(phex, 16) == port:
                        iphex = addr
                        break
    except Exception:
        iphex = None
    bubble("http", "loopback_only_binding", iphex, "0100007F")

    for name, obj in parity_reqs:
        if not ok_ready:
            break
        if isinstance(obj, str):
            req_text = obj
        else:
            req_text = json.dumps(obj, separators=(",", ":"))
        status, head, body = send_http(port, "POST", "/mcp", req_text.encode())
        body_text = body.decode("utf-8", errors="replace")
        exp = stdio_line(req_text)
        if name == "notification":
            bubble("http", f"parity_{name}", f"{status}|{body_text}", "202|")
        else:
            bubble("http", f"parity_{name}", body_text, exp)

    if ok_ready:
        # extra HTTP semantics + local-only boundary
        st, hd, bd = send_http(port, "GET", "/health")
        bubble("http", "health", f"{st}|{bd.decode().find('readOnly') >= 0}", "200|True")
        st, hd, bd = send_http(port, "GET", "/mcp", extra={"Accept": "text/event-stream"})
        bubble("http", "sse_get", f"{st}|{'text/event-stream' in hd}|{bd.decode().strip()}", "200|True|: repo-memory mcp ready")
        st, hd, bd = send_http(port, "GET", "/mcp")
        bubble("http", "get_without_sse_405", st, 405)
        st, hd, bd = send_http(port, "POST", "/mcp", b"{}", extra={"Host": "evil.example"})
        bubble("http", "host_external_403", f"{st}|{'non-loopback Host' in bd.decode()}", "403|True")
        st, hd, bd = send_http(port, "POST", "/mcp", b"{}", extra={"Origin": "http://127.0.0.1"})
        bubble("http", "origin_403", f"{st}|{'browser Origin rejected' in bd.decode()}", "403|True")
        st, hd, bd = send_http(port, "POST", "/nope", b"{}")
        bubble("http", "not_found_404", st, 404)
        ping = '{"jsonrpc":"2.0","id":12,"method":"ping"}'
        st, hd, bd = send_http(port, "POST", "/mcp", ping.encode())
        bubble("http", "ping", f"{st}|{bd.decode()}", st and f"200|{stdio_line(ping)}")

    try:
        out, err = proc.communicate(timeout=5)
        rc = proc.returncode
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        rc = -9
    bubble("http", "clean_shutdown_exit0", f"{rc}|{err}", "0|")
    port_free = False
    if port > 0:
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=0.5)
            s.close()
            port_free = False
        except Exception:
            port_free = True
    bubble("http", "port_closed_after_shutdown", port_free, True)


def main():
    ensure_oracle()
    with tempfile.TemporaryDirectory(prefix="wc-parity-") as tmp:
        lmcache_cases(tmp)
        plugin_cases(tmp)
        gateway_cases(tmp)
        semantic_cases(tmp)
        mcp_cases(tmp)
        http_cases(tmp)
    print(f"groups={counts} total={passed + failed} passed={passed} failed={failed}")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()

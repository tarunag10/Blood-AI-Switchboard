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
        for j in (oj, bj):
            j["notes"] = [n.split(":")[0] for n in j.get("notes", [])]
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


def main():
    ensure_oracle()
    with tempfile.TemporaryDirectory(prefix="wc-parity-") as tmp:
        lmcache_cases(tmp)
        plugin_cases(tmp)
        gateway_cases(tmp)
        semantic_cases(tmp)
        mcp_cases(tmp)
    print(f"groups={counts} total={passed + failed} passed={passed} failed={failed}")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()

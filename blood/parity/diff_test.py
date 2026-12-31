#!/usr/bin/env python3
"""Differential verification: Rust switchboard CLI oracle vs Blood port core binary."""
import copy, json, subprocess, sys

RUST = "/home/tarun/work/Blood-AI-Switchboard/crates/switchboard-cli/target/debug/switchboard"
BLOOD = "/home/tarun/work/Blood-AI-Switchboard/blood/switchboard"
ROUTER = ["router", "endpoint", "plan"]
WB = ["workbench", "session", "serialize"]


def base_router():
    return {
        "schemaVersion": 1,
        "request": {"requestedModel": "model-a", "requiredFeatures": ["vision"], "privacy": "any"},
        "candidates": [
            {"id": "c1", "enabled": True, "verified": True, "health": "healthy", "privacy": "local",
             "features": ["vision", "tools"], "availableModels": ["model-a"]},
            {"id": "c2", "enabled": True, "verified": True, "health": "degraded", "privacy": "remote",
             "costMicrousdPerMillionInputTokens": 120, "queueLatencyMs": 30,
             "features": ["vision"], "availableModels": ["model-a", "model-b"]},
        ],
    }


def base_wb():
    return {
        "schemaVersion": 1, "sessionId": "s1",
        "workspaceDigest": "sha256:" + "0123456789abcdef" * 4,
        "taskClass": "coding", "status": "active",
        "createdAt": "2026-01-01T00:00:00Z", "updatedAt": "2026-01-01T00:00:00Z",
        "executionMode": "plan_only", "providerTraffic": "none",
        "events": [
            {"eventId": "e0", "sessionId": "s1", "sequence": 0, "kind": "started",
             "occurredAt": "2026-01-01T00:00:00Z"}
        ],
    }


def rd(d, *keys):
    for k in keys:
        d = d[k]
    return d


def router_cases():
    cases = []
    b = base_router()
    cases.append(("valid-base", json.dumps(b)))
    cases.append(("valid-compact-reordered", '{"candidates":' + json.dumps(b["candidates"]) + ',"request":' + json.dumps(b["request"]) + ',"schemaVersion":1}'))
    cases.append(("valid-pretty", json.dumps(b, indent=4)))
    cases.append(("valid-trailing-ws", json.dumps(b) + " \n\t "))

    d = base_router(); d["candidates"] = []
    cases.append(("empty-candidates", json.dumps(d)))

    d = base_router(); d["candidates"][0]["enabled"] = False
    cases.append(("disabled-blocker", json.dumps(d)))

    d = base_router(); d["candidates"][0]["verified"] = False
    cases.append(("unverified-blocker", json.dumps(d)))

    d = base_router(); d["candidates"][0]["health"] = "unknown"
    cases.append(("health-unknown", json.dumps(d)))

    d = base_router(); d["candidates"][0]["health"] = "unhealthy"
    cases.append(("health-unhealthy", json.dumps(d)))

    d = base_router(); d["request"]["privacy"] = "prefer_local"
    cases.append(("privacy-prefer-local", json.dumps(d)))

    d = base_router(); d["request"]["privacy"] = "require_local"
    cases.append(("privacy-require-local", json.dumps(d)))

    d = base_router(); d["request"]["preferredEndpointId"] = "c2"
    cases.append(("preferred-c2", json.dumps(d)))

    d = base_router(); d["request"]["preferredEndpointId"] = "missing-endpoint"
    cases.append(("preferred-missing", json.dumps(d)))

    d = base_router(); d["request"]["requestedModel"] = "model-b"
    cases.append(("model-availability", json.dumps(d)))

    d = base_router(); d["request"]["requiredFeatures"] = ["tools", "vision", "vision"]
    cases.append(("features-duplicate", json.dumps(d)))

    d = base_router(); d["request"]["requiredFeatures"] = ["vision", "zeta", "alpha"]
    cases.append(("features-unavailable-order", json.dumps(d)))

    d = base_router(); d["request"]["maximumCostMicrousdPerMillionInputTokens"] = 100
    cases.append(("cost-bounded", json.dumps(d)))

    d = base_router(); d["candidates"][0].pop("costMicrousdPerMillionInputTokens", None)
    cases.append(("cost-unknown-bounded", json.dumps(d)))

    d = base_router(); d["request"]["maximumCostMicrousdPerMillionInputTokens"] = 9007199254740991
    cases.append(("cost-safe-max", json.dumps(d)))

    d = base_router(); d["request"]["maximumCostMicrousdPerMillionInputTokens"] = 9007199254740992
    cases.append(("cost-unsafe", json.dumps(d)))

    d = base_router(); d["request"]["maximumQueueLatencyMs"] = 10
    cases.append(("queue-bounded", json.dumps(d)))

    d = base_router(); d["request"]["maximumQueueLatencyMs"] = None
    cases.append(("queue-null", json.dumps(d)))

    d = base_router(); d["candidates"][0]["queueLatencyMs"] = None
    d["candidates"][1]["queueLatencyMs"] = None
    cases.append(("queue-all-null", json.dumps(d)))

    d = base_router()
    d["candidates"].append({"id": "a0", "enabled": True, "verified": True, "health": "healthy",
                            "privacy": "local", "features": ["vision"], "availableModels": ["model-a"]})
    cases.append(("tie-order-id", json.dumps(d)))

    d = base_router()
    d["request"]["requestedModel"] = "m\"\\\u00e9\u2603"
    for c in d["candidates"]:
        c["availableModels"] = ["m\"\\\u00e9\u2603"]
    d["candidates"][0]["features"] = ['f"\\\u00e9']
    d["request"]["requiredFeatures"] = ['f"\\\u00e9']
    cases.append(("escapes-in-values", json.dumps(d)))

    # duplicate keys / unknown fields / missing fields / wrong types
    raw = json.dumps(b)
    cases.append(("dup-top-key", raw.replace('"schemaVersion": 1', '"schemaVersion": 1, "schemaVersion": 1')))
    cases.append(("dup-request-key", raw.replace('"requestedModel": "model-a"', '"requestedModel": "model-a", "requestedModel": "x"')))
    cases.append(("dup-candidate-key", raw.replace('"enabled": true', '"enabled": true, "enabled": false')))
    cases.append(("unknown-top", raw.replace('"schemaVersion": 1', '"schemaVersion": 1, "zzz": 1')))
    cases.append(("unknown-request", raw.replace('"privacy": "any"', '"privacy": "any", "nope": 1')))
    cases.append(("unknown-candidate", raw.replace('"enabled": true', '"enabled": true, "nope": 1')))

    for name, fn in [
        ("missing-schema", lambda d: d.pop("schemaVersion")),
        ("missing-request", lambda d: d.pop("request")),
        ("missing-candidates", lambda d: d.pop("candidates")),
        ("missing-request-model", lambda d: d["request"].pop("requestedModel")),
        ("missing-request-features", lambda d: d["request"].pop("requiredFeatures")),
        ("missing-request-privacy", lambda d: d["request"].pop("privacy")),
        ("missing-cand-id", lambda d: d["candidates"][0].pop("id")),
        ("missing-cand-enabled", lambda d: d["candidates"][0].pop("enabled")),
        ("missing-cand-verified", lambda d: d["candidates"][0].pop("verified")),
        ("missing-cand-health", lambda d: d["candidates"][0].pop("health")),
        ("missing-cand-privacy", lambda d: d["candidates"][0].pop("privacy")),
        ("missing-cand-features", lambda d: d["candidates"][0].pop("features")),
        ("missing-cand-models", lambda d: d["candidates"][0].pop("availableModels")),
        ("schema-zero", lambda d: d.__setitem__("schemaVersion", 0)),
        ("schema-two", lambda d: d.__setitem__("schemaVersion", 2)),
        ("schema-neg", lambda d: d.__setitem__("schemaVersion", -1)),
        ("schema-u32-overflow", lambda d: d.__setitem__("schemaVersion", 4294967296)),
        ("schema-huge", lambda d: d.__setitem__("schemaVersion", 99999999999999999999999999)),
        ("schema-float", lambda d: d.__setitem__("schemaVersion", 1.0)),
        ("schema-string", lambda d: d.__setitem__("schemaVersion", "1")),
        ("schema-null", lambda d: d.__setitem__("schemaVersion", None)),
        ("schema-bool", lambda d: d.__setitem__("schemaVersion", True)),
        ("model-num", lambda d: d["request"].__setitem__("requestedModel", 5)),
        ("model-empty", lambda d: d["request"].__setitem__("requestedModel", "")),
        ("model-space", lambda d: d["request"].__setitem__("requestedModel", "a b")),
        ("model-ctrl", lambda d: d["request"].__setitem__("requestedModel", "a\u0001b")),
        ("model-long", lambda d: d["request"].__setitem__("requestedModel", "a" * 129)),
        ("model-128", lambda d: (d["request"].__setitem__("requestedModel", "a" * 128), d["candidates"][0]["availableModels"].__setitem__(0, "a" * 128), d["candidates"][1]["availableModels"].__setitem__(0, "a" * 128))),
        ("features-null", lambda d: d["request"].__setitem__("requiredFeatures", None)),
        ("features-str", lambda d: d["request"].__setitem__("requiredFeatures", "x")),
        ("features-elem-num", lambda d: d["request"].__setitem__("requiredFeatures", [1])),
        ("features-elem-ws", lambda d: d["request"].__setitem__("requiredFeatures", ["a b"])),
        ("features-33", lambda d: d["request"].__setitem__("requiredFeatures", ["f%d" % i for i in range(33)])),
        ("privacy-bad", lambda d: d["request"].__setitem__("privacy", "local")),
        ("privacy-num", lambda d: d["request"].__setitem__("privacy", 1)),
        ("privacy-null", lambda d: d["request"].__setitem__("privacy", None)),
        ("preferred-num", lambda d: d["request"].__setitem__("preferredEndpointId", 4)),
        ("preferred-empty", lambda d: d["request"].__setitem__("preferredEndpointId", "")),
        ("cost-neg", lambda d: d["request"].__setitem__("maximumCostMicrousdPerMillionInputTokens", -5)),
        ("cost-float", lambda d: d["request"].__setitem__("maximumCostMicrousdPerMillionInputTokens", 1.5)),
        ("cost-str", lambda d: d["request"].__setitem__("maximumCostMicrousdPerMillionInputTokens", "5")),
        ("cost-bool", lambda d: d["request"].__setitem__("maximumCostMicrousdPerMillionInputTokens", True)),
        ("cost-max-u64", lambda d: d["request"].__setitem__("maximumCostMicrousdPerMillionInputTokens", 18446744073709551615)),
        ("cost-huge", lambda d: d["request"].__setitem__("maximumCostMicrousdPerMillionInputTokens", 99999999999999999999999999)),
        ("cand-enabled-num", lambda d: d["candidates"][0].__setitem__("enabled", 1)),
        ("cand-enabled-null", lambda d: d["candidates"][0].__setitem__("enabled", None)),
        ("cand-verified-str", lambda d: d["candidates"][0].__setitem__("verified", "true")),
        ("cand-health-bad", lambda d: d["candidates"][0].__setitem__("health", "sick")),
        ("cand-health-case", lambda d: d["candidates"][0].__setitem__("health", "Healthy")),
        ("cand-health-num", lambda d: d["candidates"][0].__setitem__("health", 1)),
        ("cand-health-null", lambda d: d["candidates"][0].__setitem__("health", None)),
        ("cand-health-bool", lambda d: d["candidates"][0].__setitem__("health", True)),
        ("cand-privacy-bad", lambda d: d["candidates"][0].__setitem__("privacy", "public")),
        ("cand-id-empty", lambda d: d["candidates"][0].__setitem__("id", "")),
        ("cand-id-ctrl", lambda d: d["candidates"][0].__setitem__("id", "a\tb")),
        ("cand-id-dup", lambda d: d["candidates"][1].__setitem__("id", "c1")),
        ("cand-features-null", lambda d: d["candidates"][0].__setitem__("features", None)),
        ("cand-models-129", lambda d: d["candidates"][0].__setitem__("availableModels", ["m%d" % i for i in range(129)])),
        ("cand-cost-neg", lambda d: d["candidates"][0].__setitem__("costMicrousdPerMillionInputTokens", -1)),
        ("cand-queue-float", lambda d: d["candidates"][0].__setitem__("queueLatencyMs", 2.5)),
        ("cands-65", lambda d: d.__setitem__("candidates", [{"id": "c%d" % i, "enabled": True, "verified": True, "health": "healthy", "privacy": "local", "features": [], "availableModels": ["model-a"]} for i in range(65)])),
        ("cands-64", lambda d: d.__setitem__("candidates", [{"id": "c%d" % i, "enabled": True, "verified": True, "health": "healthy", "privacy": "local", "features": [], "availableModels": ["model-a"]} for i in range(64)])),
    ]:
        d = base_router(); fn(d)
        cases.append((name, json.dumps(d)))

    # malformed / token level
    ok = json.dumps(b)
    for name, raw in [
        ("empty", ""), ("ws-only", " \n\t\r "), ("vt-only", "\x0b\x0c"),
        ("truncated", ok[:-1]), ("trailing-garbage", ok + "x"), ("trailing-object", ok + "{}"),
        ("array-top", "[]"), ("null-top", "null"), ("number-top", "5"), ("string-top", '"x"'),
        ("missing-colon", '{"schemaVersion" 1}'),
        ("trailing-comma-top", ok[:-1] + ',}'),
        ("leading-zero", ok.replace('"schemaVersion": 1', '"schemaVersion": 01')),
        ("bad-escape", ok.replace('"model-a"', '"model-\\q"')),
        ("bad-unicode-escape", ok.replace('"model-a"', '"model-\\u00zz"')),
        ("lone-surrogate", ok.replace('"model-a"', '"model-\\ud83d"')),
        ("valid-surrogate", ok.replace('"model-a"', '"model-\\ud83d\\ude00"')),
        ("raw-control-in-string", ok.replace('"model-a"', '"model-\u0001"')),
        ("invalid-utf8", ok.encode().replace(b"model-a", b"model-\xff")),
        ("negative-zero-schema", ok.replace('"schemaVersion": 1', '"schemaVersion": -0')),
        ("exp-schema", ok.replace('"schemaVersion": 1', '"schemaVersion": 1e2')),
    ]:
        cases.append((name, raw))

    # additional token/edge cases
    ok = json.dumps(b)
    for name, raw in [
        ("edge-num-plus", ok.replace('"schemaVersion": 1', '"schemaVersion": +1')),
        ("edge-num-dot5", ok.replace('"schemaVersion": 1', '"schemaVersion": .5')),
        ("edge-num-1dot", ok.replace('"schemaVersion": 1', '"schemaVersion": 1.')),
        ("edge-exp-overflow", ok.replace('"schemaVersion": 1', '"schemaVersion": 1e999')),
        ("edge-neg-exp-overflow", ok.replace('"schemaVersion": 1', '"schemaVersion": -1e999')),
        ("edge-upper-E", ok.replace('"schemaVersion": 1', '"schemaVersion": 1E2')),
        ("edge-huge-neg", ok.replace('"schemaVersion": 1', '"schemaVersion": -99999999999999999999999')),
        ("edge-u64-overflow", ok.replace('"schemaVersion": 1', '"schemaVersion": 18446744073709551616')),
        ("edge-unknown-first", ok.replace('"schemaVersion": 1', '"zz":1,"schemaVersion": 1')),
        ("edge-unknown-bad-value", ok.replace('"schemaVersion": 1', '"zz":tru,"schemaVersion": 1')),
        ("edge-typeerr-syntax", ok.replace('"schemaVersion": 1', '"schemaVersion": "x"')[:-3]),
        ("edge-trailing-null", ok + "null"),
        ("edge-key-escape", ok.replace('"schemaVersion"', '"schema\\u0056ersion"')),
        ("edge-empty-key", ok.replace('"schemaVersion"', '""')),
        ("edge-bom", b"\xef\xbb\xbf" + ok.encode()),
        ("edge-crlf-ws", ok.replace(': ', ':\r\n')),
        ("edge-float-in-opt", ok.replace('"privacy": "any"', '"privacy": "any", "maximumQueueLatencyMs": -0')),
        ("edge-exp-in-opt", ok.replace('"privacy": "any"', '"privacy": "any", "maximumQueueLatencyMs": 1e2')),
    ]:
        cases.append((name, raw))
    return cases
def wb_cases():
    cases = []
    b = base_wb()
    cases.append(("valid-base", json.dumps(b)))
    cases.append(("valid-pretty", json.dumps(b, indent=2)))
    cases.append(("valid-trailing-ws", json.dumps(b) + " \n"))
    cases.append(("valid-reordered", '{"events":' + json.dumps(b["events"]) + ',"providerTraffic":"none","executionMode":"plan_only","updatedAt":"2026-01-01T00:00:00Z","createdAt":"2026-01-01T00:00:00Z","status":"active","taskClass":"coding","workspaceDigest":"' + b["workspaceDigest"] + '","sessionId":"s1","schemaVersion":1}'))

    def with_events(events, **kw):
        d = base_wb(); d["events"] = events; d.update(kw); return json.dumps(d)

    def ev(eid, seq, kind, **kw):
        e = {"eventId": eid, "sessionId": "s1", "sequence": seq, "kind": kind, "occurredAt": "2026-01-01T00:00:00Z"}
        e.update(kw); return e

    cases.append(("paused", with_events([ev("e0", 0, "started"), ev("e1", 1, "paused")], status="paused")))
    cases.append(("paused-resumed", with_events([ev("e0", 0, "started"), ev("e1", 1, "paused"), ev("e2", 2, "resumed")], status="active")))
    cases.append(("cancelled", with_events([ev("e0", 0, "started"), ev("e1", 1, "cancelled")], status="cancelled")))
    cases.append(("completed", with_events([ev("e0", 0, "started"), ev("e1", 1, "completed")], status="completed")))
    cases.append(("attached-checkpoint", with_events([ev("e0", 0, "started"), ev("e1", 1, "attached"), ev("e2", 2, "checkpoint")])))
    cases.append(("paused-cancel", with_events([ev("e0", 0, "started"), ev("e1", 1, "paused"), ev("e2", 2, "cancelled")], status="cancelled")))
    cases.append(("paused-attached", with_events([ev("e0", 0, "started"), ev("e1", 1, "paused"), ev("e2", 2, "attached")], status="paused")))
    cases.append(("status-mismatch", with_events([ev("e0", 0, "started"), ev("e1", 1, "paused")], status="active")))
    cases.append(("paused-complete-invalid", with_events([ev("e0", 0, "started"), ev("e1", 1, "paused"), ev("e2", 2, "completed")], status="completed")))
    cases.append(("completed-cancel-invalid", with_events([ev("e0", 0, "started"), ev("e1", 1, "completed"), ev("e2", 2, "cancelled")], status="cancelled")))
    cases.append(("resume-from-active-invalid", with_events([ev("e0", 0, "started"), ev("e1", 1, "resumed")])))
    cases.append(("root-not-started", with_events([ev("e0", 0, "attached")])))
    cases.append(("root-paused", with_events([ev("e0", 0, "paused")], status="paused")))
    cases.append(("seq-gap", with_events([ev("e0", 0, "started"), ev("e1", 2, "paused")], status="paused")))
    cases.append(("seq-start-1", with_events([ev("e0", 1, "started")])))
    cases.append(("wrong-session-event", with_events([ev("e0", 0, "started"), ev("e1", 1, "attached", sessionId="s2")])))
    cases.append(("bad-event-id", with_events([ev("e0", 0, "started"), ev("e1", 1, "attached", eventId="bad id")])))
    cases.append(("empty-events", with_events([])))
    cases.append(("events-513", with_events([ev("e0", 0, "started")] + [ev("e%d" % i, i, "attached") for i in range(1, 513)])))
    cases.append(("events-512", with_events([ev("e0", 0, "started")] + [ev("e%d" % i, i, "attached") for i in range(1, 512)])))

    # fork session valid
    fork = base_wb()
    fork["parentSessionId"] = "s-parent"
    fork["forkEventId"] = "fork-evt"
    fork["createdAt"] = "2026-01-02T00:00:00+05:30"
    fork["updatedAt"] = "2026-01-02T00:00:00.123456Z"
    fork["events"] = [ev("e0", 0, "started", parentEventId="fork-evt"), ev("e1", 1, "forked")]
    cases.append(("fork-valid", json.dumps(fork)))
    f2 = copy.deepcopy(fork); f2["parentSessionId"] = "bad parent"
    cases.append(("fork-bad-parent", json.dumps(f2)))
    f3 = copy.deepcopy(fork); f3["forkEventId"] = None
    cases.append(("fork-missing-fork-event", json.dumps(f3)))
    f4 = copy.deepcopy(fork); f4["forkEventId"] = "other"
    cases.append(("fork-event-mismatch", json.dumps(f4)))
    f5 = copy.deepcopy(fork); f5["events"][0].pop("parentEventId")
    cases.append(("fork-root-no-parent", json.dumps(f5)))
    f6 = copy.deepcopy(fork); f6["parentSessionId"] = None
    cases.append(("root-with-fork-event", json.dumps(f6)))
    f7 = copy.deepcopy(fork); f7["parentSessionId"] = None; f7["forkEventId"] = None; f7["events"] = [ev("e0", 0, "started", parentEventId="x")]
    cases.append(("root-event-has-parent", json.dumps(f7)))

    # timestamps
    for i, ts in enumerate(["2026-02-30T00:00:00Z", "2024-02-29T00:00:00Z", "2026-13-01T00:00:00Z",
                            "2026-01-01T24:00:00Z", "2026-01-01T23:59:60Z", "2026-01-01T00:00:00+0530",
                            "0000-01-01T00:00:00Z", "0001-01-01T00:00:00Z", "10000-01-01T00:00:00Z",
                            "2026-1-01T00:00:00Z", "2026-01-01T00:00Z", "2026-01-01T00:00:00",
                            "2026-01-01T00:00:00.Z", "2026-01-01T00:00:00.5Z", "2026-01-01T00:00:00-00:00",
                            "2026-01-01 00:00:00Z", "2026-01-01t00:00:00z", "2026-01-01T00:00:00+24:00",
                            "2026-01-01T00:00:00+05:60", "2026-01-01T00:00:00+05:30", "1900-02-29T00:00:00Z",
                            "2000-02-29T00:00:00Z", "2026-04-31T00:00:00Z", "2026-12-31T23:59:59Z",
                            "not-a-timestamp", "", "2026-01-01T00:00:00Zx", "2026-01-01T00:00:00+05:30x"]):
        d = base_wb(); d["createdAt"] = ts
        cases.append(("created-ts-%d" % i, json.dumps(d)))
        d = base_wb(); d["updatedAt"] = ts
        cases.append(("updated-ts-%d" % i, json.dumps(d)))
        d = base_wb(); d["events"][0]["occurredAt"] = ts
        cases.append(("event-ts-%d" % i, json.dumps(d)))
    d = base_wb(); d["createdAt"] = "2026-01-01T00:00:00Z" + " " * 43
    cases.append(("created-len-64", json.dumps(d)))
    d = base_wb(); d["createdAt"] = "2026-01-01T00:00:00Z" + " " * 44
    cases.append(("created-len-65", json.dumps(d)))

    # task classes, digests, identifiers
    for i, tc in enumerate(["coding", "review", "analysis", "planning", "Coding", "other", "", " coding"]):
        d = base_wb(); d["taskClass"] = tc
        cases.append(("taskclass-%d" % i, json.dumps(d)))
    for i, dg in enumerate(["sha256:" + "A" * 64, "sha256:" + "g" * 64, "sha256:" + "0" * 63, "sha256:" + "0" * 65,
                            "SHA256:" + "0" * 64, "0" * 64, "sha256:" + "0" * 64 + " ", ""]):
        d = base_wb(); d["workspaceDigest"] = dg
        cases.append(("digest-%d" % i, json.dumps(d)))
    for i, sid in enumerate(["s-1_2:3.4", "has space", "", "a" * 129, "a" * 128, "s\u00e9", "s/1", "s@1"]):
        d = base_wb(); d["sessionId"] = sid; d["events"][0]["sessionId"] = sid
        cases.append(("sessionid-%d" % i, json.dumps(d)))
    for i, km in enumerate(["plan_only", "Plan_only", "observe_only", "plan-only", ""]):
        d = base_wb(); d["executionMode"] = km
        cases.append(("execmode-%d" % i, json.dumps(d)))
    for i, pt in enumerate(["none", "enabled", "", "NONE"]):
        d = base_wb(); d["providerTraffic"] = pt
        cases.append(("provider-%d" % i, json.dumps(d)))

    # structure / types
    for name, fn in [
        ("schema-0", lambda d: d.__setitem__("schemaVersion", 0)),
        ("schema-2", lambda d: d.__setitem__("schemaVersion", 2)),
        ("schema-neg", lambda d: d.__setitem__("schemaVersion", -1)),
        ("schema-str", lambda d: d.__setitem__("schemaVersion", "1")),
        ("schema-float", lambda d: d.__setitem__("schemaVersion", 1.0)),
        ("missing-schema", lambda d: d.pop("schemaVersion")),
        ("missing-session-id", lambda d: d.pop("sessionId")),
        ("missing-digest", lambda d: d.pop("workspaceDigest")),
        ("missing-task-class", lambda d: d.pop("taskClass")),
        ("missing-status", lambda d: d.pop("status")),
        ("missing-created", lambda d: d.pop("createdAt")),
        ("missing-updated", lambda d: d.pop("updatedAt")),
        ("missing-execmode", lambda d: d.pop("executionMode")),
        ("missing-traffic", lambda d: d.pop("providerTraffic")),
        ("missing-events", lambda d: d.pop("events")),
        ("parent-null-ok", lambda d: d.__setitem__("parentSessionId", None)),
        ("parent-str-no-fork", lambda d: d.__setitem__("parentSessionId", "p1")),
        ("parent-num", lambda d: d.__setitem__("parentSessionId", 1)),
        ("fork-num", lambda d: d.__setitem__("forkEventId", 1)),
        ("status-bad", lambda d: d.__setitem__("status", "running")),
        ("status-case", lambda d: d.__setitem__("status", "Active")),
        ("status-num", lambda d: d.__setitem__("status", 1)),
        ("status-null", lambda d: d.__setitem__("status", None)),
        ("status-bool", lambda d: d.__setitem__("status", True)),
        ("sessionid-num", lambda d: d.__setitem__("sessionId", 1)),
        ("digest-null", lambda d: d.__setitem__("workspaceDigest", None)),
        ("taskclass-num", lambda d: d.__setitem__("taskClass", 1)),
        ("events-null", lambda d: d.__setitem__("events", None)),
        ("events-obj", lambda d: d.__setitem__("events", {})),
        ("events-str", lambda d: d.__setitem__("events", "x")),
        ("event-missing-id", lambda d: d["events"][0].pop("eventId")),
        ("event-missing-session", lambda d: d["events"][0].pop("sessionId")),
        ("event-missing-seq", lambda d: d["events"][0].pop("sequence")),
        ("event-missing-kind", lambda d: d["events"][0].pop("kind")),
        ("event-missing-when", lambda d: d["events"][0].pop("occurredAt")),
        ("event-kind-bad", lambda d: d["events"][0].__setitem__("kind", "booted")),
        ("event-kind-num", lambda d: d["events"][0].__setitem__("kind", 0)),
        ("event-kind-null", lambda d: d["events"][0].__setitem__("kind", None)),
        ("event-seq-neg", lambda d: d["events"][0].__setitem__("sequence", -1)),
        ("event-seq-str", lambda d: d["events"][0].__setitem__("sequence", "0")),
        ("event-seq-float", lambda d: d["events"][0].__setitem__("sequence", 0.0)),
        ("event-parent-num", lambda d: d["events"][0].__setitem__("parentEventId", 3)),
        ("event-parent-empty", lambda d: d["events"][0].__setitem__("parentEventId", "")),
        ("event-unknown", lambda d: d["events"][0].__setitem__("extra", 1)),
        ("event-dup", lambda d: d["events"][0].update({"eventId": "dup"})),
    ]:
        d = base_wb(); fn(d)
        cases.append((name, json.dumps(d)))

    ok = json.dumps(b)
    for name, raw in [
        ("empty", ""), ("ws-only", " \n\t "), ("vt-only", "\x0b\x0c"),
        ("truncated", ok[:-1]), ("trailing-garbage", ok + "x"), ("trailing-obj", ok + "{}"),
        ("array-top", "[]"), ("null-top", "null"),
        ("dup-top-key", ok.replace('"schemaVersion": 1', '"schemaVersion": 1, "schemaVersion": 1')),
        ("dup-event-key", ok.replace('"eventId": "e0"', '"eventId": "e0", "eventId": "e1"')),
        ("unknown-top", ok.replace('"schemaVersion": 1', '"schemaVersion": 1, "zz": 1')),
        ("unknown-event", ok.replace('"eventId": "e0"', '"eventId": "e0", "zz": 1')),
        ("missing-colon", ok.replace('"schemaVersion": 1', '"schemaVersion" 1')),
        ("trailing-comma", ok[:-1] + ',}'),
        ("bad-escape", ok.replace('"s1"', '"s\\q"')),
        ("lone-surrogate", ok.replace('"s1"', '"s\\udc00"')),
        ("valid-surrogate", ok.replace('"s1"', '"s\\ud83d\\ude00"')),
        ("raw-control", ok.replace('"s1"', '"s\u0001"')),
        ("invalid-utf8", ok.encode().replace(b'"s1"', b'"s\xff"')),
        ("leading-zero", ok.replace('"schemaVersion": 1', '"schemaVersion": 01')),
    ]:
        cases.append((name, raw))

    # oversized inputs
    pad = 1048576 - len(ok.encode())
    cases.append(("exact-1mib", ok + " " * pad))
    cases.append(("over-1mib", (ok + " " * (pad + 1)).encode()))
    cases.append(("huge-spaces", b" " * 1048577))

    # additional token/edge cases
    ok = json.dumps(b)
    for name, raw in [
        ("edge-wb-seq-over", ok.replace('"sequence": 0', '"sequence": 18446744073709551616')),
        ("edge-wb-seq-float", ok.replace('"sequence": 0', '"sequence": 0.0')),
        ("edge-wb-seq-exp", ok.replace('"sequence": 0', '"sequence": 0e0')),
        ("edge-wb-ts-offset-max", ok.replace('2026-01-01T00:00:00Z', '2026-01-01T00:00:00+23:59')),
        ("edge-wb-ts-frac-long", ok.replace('2026-01-01T00:00:00Z', '2026-01-01T00:00:00.' + '1' * 40 + 'Z')),
        ("edge-wb-ts-year0-leap", ok.replace('2026-01-01T00:00:00Z', '0000-02-29T00:00:00Z')),
        ("edge-wb-ts-sec61", ok.replace('2026-01-01T00:00:00Z', '2026-01-01T00:00:61Z')),
        ("edge-wb-unknown-bad", ok.replace('"schemaVersion": 1', '"zz":tru,"schemaVersion": 1')),
        ("edge-wb-dup-status", ok.replace('"status": "active"', '"status": "active", "status": "paused"')),
        ("edge-wb-upper-E", ok.replace('"schemaVersion": 1', '"schemaVersion": 1E2')),
    ]:
        cases.append((name, raw))
    return cases


def cli_cases():
    return [
        ("help-long", ["--help"], b""), ("help-short", ["-h"], b""), ("help-word", ["help"], b""),
        ("no-args", [], b""), ("harness-only", ["harness"], b""), ("harness-bad", ["harness", "foo"], b""),
        ("harness-extra", ["harness", "status", "x"], b""), ("router-only", ["router"], b""),
        ("router-endpoint", ["router", "endpoint"], b""), ("router-bad", ["router", "foo", "plan"], b""),
        ("workbench-only", ["workbench"], b""), ("workbench-session", ["workbench", "session"], b""),
        ("workbench-bad", ["workbench", "session", "load"], b""), ("unknown", ["frobnicate"], b""),
        ("help-extra", ["--help", "x"], b""), ("status", ["harness", "status"], b""),
        ("flag-before", ["--help", "harness"], b""), ("empty-string-arg", [""], b""),
    ]


def run(binary, args, data):
    if isinstance(data, str):
        data = data.encode()
    p = subprocess.run([binary, *args], input=data, capture_output=True)
    return p.returncode, p.stdout, p.stderr


def check(cases, args, label, verbose=False):
    passed = 0
    fails = []
    for item in cases:
        if len(item) == 3:
            name, cargs, data = item
        else:
            name, data = item
            cargs = args
        r = run(RUST, cargs, data)
        b = run(BLOOD, cargs, data)
        if r == b:
            passed += 1
        else:
            fails.append((name, r, b))
    print("%s: %d/%d match" % (label, passed, len(cases)))
    for name, r, b in fails[:12]:
        print("  FAIL %s: rust(code=%d out=%d err=%r) blood(code=%d out=%d err=%r)" % (
            name, r[0], len(r[1]), r[2][:70], b[0], len(b[1]), b[2][:70]))
        if r[1] != b[1] and r[1][:60] != b[1][:60]:
            print("    rust out: %r" % r[1][:120])
            print("    blood out: %r" % b[1][:120])
    return passed, len(cases), fails


if __name__ == "__main__":
    total_p = total_n = 0
    for cases, args, label in [(router_cases(), ROUTER, "router endpoint plan"),
                               (wb_cases(), WB, "workbench session serialize"),
                               (cli_cases(), [], "cli dispatch")]:
        p, n, f = check(cases, args, label)
        total_p += p; total_n += n
    print("TOTAL: %d/%d match" % (total_p, total_n))
    sys.exit(0 if total_p == total_n else 1)

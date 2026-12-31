#!/usr/bin/env python3
"""Differential test: Rust AI Switchboard oracle vs Blood export port."""
import os, re, shutil, subprocess, sys, tempfile, time, datetime

ORACLE = "/tmp/aisb-deb/usr/bin/mac-ai-switchboard"
BLOOD = "/home/tarun/work/Blood-AI-Switchboard/blood/switchboard"
SYSROOT_ENV = "/home/tarun/aisb-sysroot/env.sh"

def sysroot_library_path():
    if "LIBRARY_PATH" in os.environ:
        return os.environ["LIBRARY_PATH"]
    out = subprocess.check_output(
        ["bash", "-lc", f"source {SYSROOT_ENV}; printf %s \"$LIBRARY_PATH\""]
    ).decode()
    return out

LIBPATH = sysroot_library_path()

FIXED_NS = 1767000000123000000  # 2026-01-01ish deterministic mtime

def write(root, rel, content, mtime_ns=FIXED_NS):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if isinstance(content, str):
        content = content.encode("utf-8")
    with open(p, "wb") as f:
        f.write(content)
    os.utime(p, ns=(mtime_ns, mtime_ns))

def mkdir(root, rel):
    os.makedirs(os.path.join(root, rel), exist_ok=True)

def env_for(home):
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": home,
        "XDG_CONFIG_HOME": home + "/.config",
        "XDG_DATA_HOME": home + "/.local/share",
        "XDG_CACHE_HOME": home + "/.cache",
    }
    env["LD_LIBRARY_PATH"] = LIBPATH
    return env

def run_oracle(home, args):
    return subprocess.run([ORACLE] + args, env=env_for(home),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)

def run_blood(home, args):
    return subprocess.run([BLOOD] + args, env=env_for(home),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)

TS_RE = re.compile(rb'"(generatedAt|scannedAt)": "[^"]*"')
def mask_ts(data):
    return TS_RE.sub(rb'"\1": "<TS>"', data)

# ---------------- fixtures ----------------

def fx_empty(root):
    pass

def fx_failover_valid(root):
    write(root, ".local/share/ai-switchboard/config/provider-failover.json", """{
  "schemaVersion": 1,
  "enabled": true,
  "chain": [
    {"provider": "openrouter", "model": "anthropic/claude-sonnet-4.5", "credentialAccount": "openrouter-key-1"},
    {"provider": " deepseek ", "model": "deepseek-chat", "extra": true},
    {"provider": "OpenAI", "model": "gpt-5", "credentialAccount": null}
  ],
  "retryOnStatuses": [429, 500, 502, 503, 504, 499],
  "maxAttempts": 5,
  "unknownField": {"a": 1}
}
""")

def fx_failover_disabled(root):
    write(root, ".local/share/ai-switchboard/config/provider-failover.json",
          '{"enabled": false, "maxAttempts": 8, "retryOnStatuses": [100, 599]}')

def fx_failover_invalid(root):
    write(root, ".local/share/ai-switchboard/config/provider-failover.json", """{
  "schemaVersion": 2,
  "maxAttempts": 0,
  "retryOnStatuses": [42, 429, 600, 700, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13],
  "chain": [
    {"provider": "OpenRouter", "model": "Model"},
    {"provider": "openrouter", "model": " model ", "credentialAccount": ""},
    {"provider": "  ", "model": "bad\\u0007model"},
    {"provider": "ok", "model": "fine"}
  ]
}""")

def fx_failover_missing_field(root):
    write(root, ".local/share/ai-switchboard/config/provider-failover.json",
          '{"chain": [{"provider": "openrouter"}]}')

def fx_failover_bad_json(root):
    write(root, ".local/share/ai-switchboard/config/provider-failover.json", "{ broken")

def ev_json(id_, occurred, **kw):
    base = {
        "schemaVersion": 1,
        "id": id_,
        "occurredAt": occurred,
        "kind": "savings",
        "label": "saved tokens",
        "confidence": "measured",
        "inputTokens": 1200,
        "outputTokens": 300,
        "savedTokens": 450,
        "avoidedTokens": 0,
        "requestCount": 2,
        "latencyMs": 250,
        "outcome": "ok",
        "source": "headroom",
    }
    base.update(kw)
    import json as _j
    return _j.dumps(base)

def fx_analytics_multi(root):
    write(root, ".local/share/ai-switchboard/config/keep", "")
    base = ".local/share/ai-switchboard/analytics/events"
    write(root, base + "/2026-12-28/evt-0001.json",
          ev_json("evt-0001", "2026-12-28T10:00:00Z"))
    write(root, base + "/2026-12-28/evt-0002.json",
          ev_json("evt-0002", "2026-12-28T10:00:00.123456+00:00",
                  kind="usage", label='saved, "quoted"\nline', confidence="estimated",
                  inputTokens=12, outputTokens=4, savedTokens=2, avoidedTokens=9,
                  requestCount=1, latencyMs=None, outcome=None, source="recent_usage"))
    write(root, base + "/2026-12-28/evt-0003.json",
          ev_json("evt-0003", "2026-12-28T09:30:00-02:00",
                  kind="failure", label="échec 失敗 🚀", confidence="inferred",
                  inputTokens=0, outputTokens=0, savedTokens=0, avoidedTokens=0,
                  requestCount=0, latencyMs=0, outcome="error, \"x\"", source="a,b"))
    write(root, base + "/2026-12-27/evt-z.json",
          ev_json("evt-z", "2026-12-27T23:59:59.5Z", kind="anomaly",
                  label="", confidence="unavailable", latencyMs=None, outcome="weird"))
    write(root, base + "/2026-12-28/evt-a.json",
          ev_json("evt-a", "2026-12-28T10:00:00Z", kind="usage", label="same instant"))
    # ignored entries
    write(root, base + "/2026-12-28/evt-bad1.json",
          ev_json("evt-bad1", "2026-12-28T11:00:00Z", schemaVersion=2))
    write(root, base + "/2026-12-28/evt-bad2.json",
          ev_json("UPPER", "2026-12-28T11:00:00Z"))
    write(root, base + "/2026-12-29/evt-bad3.json",
          ev_json("evt-bad3", "2026-12-28T11:00:00Z"))
    write(root, base + "/2026-12-28/evt-bad4.json", "{ not json")
    write(root, base + "/2026-12-28/evt-bad5.json", '{"schemaVersion":1}')
    write(root, base + "/2026-12-28/evt-bad6.json",
          ev_json("evt-bad6", "2026-12-28T11:00:00Z", inputTokens="12"))
    write(root, base + "/2026-12-28/evt-bad7.json",
          ev_json("evt-bad7", "2026-12-28T11:00:00Z", kind="mystery"))
    write(root, base + "/2026-12-28/evt-bad8.txt",
          ev_json("evt-bad8", "2026-12-28T11:00:00Z"))
    write(root, base + "/2026-12-28/notes.md", "hello")
    write(root, base + "/not-a-day/evt.json",
          ev_json("evt-x", "2026-12-28T11:00:00Z"))
    write(root, base + "/2025-13-40/evt.json",
          ev_json("evt-y", "2025-13-40T11:00:00Z"))

def fx_usage_active(root):
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    def iso(dt):
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    base = ".local/share/ai-switchboard/analytics/events"
    def put(id_, when, **kw):
        day = when.strftime("%Y-%m-%d")
        write(root, f"{base}/{day}/{id_}.json", ev_json(id_, iso(when), **kw))
    start = now - datetime.timedelta(minutes=30)
    put("evt-u1", start, kind="usage", inputTokens=800, outputTokens=100, savedTokens=20,
        requestCount=2, latencyMs=None, outcome=None, confidence="estimated")
    put("evt-u2", start + datetime.timedelta(minutes=10), kind="usage", inputTokens=50,
        outputTokens=50, savedTokens=0, requestCount=0, latencyMs=None, outcome=None,
        confidence="estimated")
    write(root, ".local/share/ai-switchboard/config/usage-alerts.json",
          '{"planLimitTokens": 1000, "thresholdPercent": 80, "extra": true}')

def fx_usage_many_blocks(root):
    base = ".local/share/ai-switchboard/analytics/events"
    for i in range(9):
        day = f"2026-01-{i + 1:02d}"
        write(root, f"{base}/{day}/evt-b{i:02d}.json",
              ev_json(f"evt-b{i:02d}", f"2026-01-{i + 1:02d}T00:00:00Z",
                      kind="usage", label=f"block {i}", inputTokens=10 * (i + 1),
                      outputTokens=5, savedTokens=0, requestCount=1, latencyMs=None,
                      outcome=None, confidence="estimated"))

def fx_usage_settings_under_active(root):
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    base = ".local/share/ai-switchboard/analytics/events"
    day = now.strftime("%Y-%m-%d")
    write(root, f"{base}/{day}/evt-u.json",
          ev_json("evt-u", now.strftime("%Y-%m-%dT%H:%M:%SZ"), kind="usage",
                  inputTokens=500, outputTokens=500, savedTokens=1, requestCount=1,
                  latencyMs=None, outcome=None, confidence="estimated"))
    write(root, ".local/share/ai-switchboard/config/usage-alerts.json",
          '{"planLimitTokens": 10000, "thresholdPercent": 80}')

def fx_usage_invalid_settings(root):
    write(root, ".local/share/ai-switchboard/config/usage-alerts.json",
          '{"planLimitTokens": 0, "thresholdPercent": 0}')

def fx_mcp_full(root):
    write(root, ".claude.json", '''{
  "mcpServers": {
    "repo-memory": { "command": "/usr/local/bin/node", "args": ["server.js", "--token", "secret"] },
    "remote-docs": { "type": "sse", "url": "https://user:pass@Docs.Example.com/sse?key=secret" },
    "http1": { "type": "streamable-http", "url": "http://localhost:3000/mcp" },
    "weird": { "type": "banana", "url": "https://Weird.Example/path" },
    "empty": {},
    "camelCase": { "command": "  npx   -y some-mcp" },
    "ai-switchboard-extra": { "command": "node", "url": "https://ignored.example.com" }
  },
  "projects": {
    "/work/z": { "mcpServers": { "z-tool": { "command": "/opt/bin/python3 script.py" } } },
    "/work/app": { "mcpServers": { "project-tool": { "command": "npx", "args": ["-y", "some-mcp"] } } },
    "/no/mcp": { "other": true }
  }
}''')
    write(root, ".claude/settings.json", '''{"mcpServers": {
  "dup": {"command": "node"},
  "repo-memory": {"command": "/different/node"},
  "settings-tool": {"type": "http", "url": "https://svc.example.org:8443/x"}
}}''')
    write(root, ".codex/config.toml", '''model = "gpt-5-codex"

[mcp_servers.repo-memory]
command = "/opt/homebrew/bin/node"
args = ["server.js"]
url = "https://ignored.example.com"

[mcp_servers.repo-memory.env]
TOKEN = "super-secret"

[mcp_servers.docs_remote]
url = "https://mcp.example.org/v1"

[mcp_servers."quoted-name"]
command = "uvx thing"

[mcp_servers.blank]
# nothing here

[profiles.fast]
model = "gpt-5-mini"
''')
    write(root, ".config/opencode/opencode.json", '''{
  "mcp": {
    "ai-switchboard-repo-memory": { "type": "local", "command": ["node", "/x/server.js"] },
    "remote": { "type": "remote", "url": "https://mcp.example.net/api" },
    "strcmd": { "command": "/usr/bin/env node server.js" },
    "arrayempty": { "command": [] },
    "unknown": { "foo": 1 },
    "weird": { "type": "custom", "command": "deno run", "url": "https://a.example.com" }
  }
}''')

def fx_mcp_malformed(root):
    write(root, ".claude.json", "{ broken")
    write(root, ".claude/settings.json", '{"mcpServers": {"dup": {"command": "node"}}}')
    write(root, ".config/opencode/opencode.json", "[]")

def fx_skills_full(root):
    write(root, ".claude/skills/my-skill/SKILL.md", "# skill\n")
    write(root, ".claude/skills/not-a-skill/readme.txt", "ignored")
    write(root, ".claude/skills/技能/SKILL.md", "中文\n")
    write(root, ".claude/commands/review.md", "review prompt")
    write(root, ".claude/commands/notes.txt", "ignored")
    write(root, ".claude/commands/.hidden.md", "hidden")
    write(root, ".claude/commands/UPPER.MD", "upper")
    write(root, ".claude/commands/a.b.md", "ab")
    write(root, ".claude/agents/tester.md", "agent prompt")
    write(root, ".codex/prompts/refactor.md", "codex prompt")
    write(root, ".config/opencode/command/deploy.md", "opencode command")
    write(root, ".config/opencode/skill/ctx/SKILL.md", "opencode skill")
    write(root, ".config/opencode/skill/empty-dir/other.txt", "x")

def fx_skills_truncate(root):
    for i in range(505):
        write(root, f".claude/commands/cmd-{i:04d}.md", "x")

def fx_footprint_full(root):
    mkdir(root, ".local/share/ai-switchboard/config")
    write(root, ".local/share/ai-switchboard/memory.db", "db")
    write(root, ".local/share/ai-switchboard/config/runtime.json", "{}")
    write(root, ".local/share/Headroom/legacy.txt", "legacy")
    write(root, ".headroom/runtime.txt", "rt")
    write(root, ".claude/settings.json", "{}")
    write(root, ".claude/settings.local.json", "{}")
    write(root, ".claude/hooks/headroom-rtk-rewrite.sh", "#!/bin/sh\n")
    write(root, ".codex/config.toml", "model = \"x\"\n")
    write(root, ".codex/AGENTS.md", "rules")
    write(root, ".grok/config.toml", "x")
    write(root, ".zprofile", "export X=1")
    write(root, ".bashrc", "export Y=2")
    write(root, ".config/Code/User/settings.json", "{}")
    write(root, ".config/Cursor/ai-switchboard-routing.md", "cursor")
    write(root, ".config/zed/ai-switchboard-routing.md", "zed")
    write(root, ".continue/ai-switchboard-routing.md", "continue")
    write(root, ".gemini/ai-switchboard-routing.md", "gemini")
    write(root, ".config/autostart/ai-switchboard.desktop", "[Desktop Entry]")
    write(root, ".local/share/com.tarunagarwal.mac-ai-switchboard/state", "x")
    write(root, ".cache/com.tarunagarwal.mac-ai-switchboard/cache", "x")
    write(root, ".claude/settings.json.headroom-backup-123", "{}")

def fx_no_xdg(root):
    # only HOME-based state under default XDG paths
    write(root, ".local/share/ai-switchboard/config/provider-failover.json", '{"maxAttempts": 2}')
    write(root, ".claude.json", '{"mcpServers": {"a": {"command": "node"}}}')
    write(root, ".claude/commands/one.md", "x")


def fx_mcp_urls(root):
    import json as _j
    urls = ["https://example.com", "HTTPS://EXAMPLE.COM:443/path", "https://[::1]:8080/x",
            "http://127.0.0.1:11434/v1", "https://exa mple.com", "not a url",
            "mailto:user@example.com", "file:///tmp/x", "https://user:pass@host.example:8443/path?q=1",
            "http://host:99999/", "http://host:abc/", "https://example.com/a b", "//example.com/x",
            "localhost:3000", "ws://sock.example/ws", "https://xn--mnchen-3ya.example/",
            "https://example.com:0/", "https://:443/", "http:///x", "https://a..b/",
            "https://-bad-.example/", "https://EXAMPLE.com../x", "https://[2001:db8::1]/x",
            "http://[::1", "https://example.com#frag", "https://example.com?x=1",
            "https:///example.org", "http:////a.b/c", "file:/tmp/x", "file://host/x",
            "custom://host/path", "custom:opaque/x"]
    cmds = ["/usr/bin/env node server.js", "  npx   -y x", "node", "", "   ", "/",
            "/usr/bin/", "..", "a/../b", "/opt/my tool/bin/tool --x",
            "/usr/bin/node\u00a0server.js", "\u3000node\u3000x", "\t\nnode\r\n"]
    srv = {}
    for i, u in enumerate(urls):
        srv[f"u{i:02d}"] = {"type": "http", "url": u}
    for i, c in enumerate(cmds):
        srv[f"c{i:02d}"] = {"command": c}
    write(root, ".claude.json", _j.dumps({"mcpServers": srv}))

def fx_analytics_cross_day(root):
    base = ".local/share/ai-switchboard/analytics/events"
    write(root, base + "/2026-12-29/evt-cross.json",
          ev_json("evt-cross", "2026-12-28T23:30:00-02:00", kind="usage", label="cross"))
    write(root, base + "/2026-12-28/evt-cross.json",
          ev_json("evt-cross", "2026-12-28T23:30:00-02:00", kind="usage", label="cross-wrong-day"))
    write(root, base + "/2026-12-28/evt-frac.json",
          ev_json("evt-frac", "2026-12-28T10:00:00.120+02:00", kind="failure",
                  label="frac", latencyMs=None, outcome=None))
    write(root, base + "/2026-12-28/evt-list.json",
          ev_json("evt-list", "2026-12-28T10:00:00Z", kind="usage", label="x"))

def fx_failover_limits(root):
    import json as _j
    chain = []
    for i in range(9):
        chain.append({"provider": f"p{i}", "model": f"m{i}"})
    chain[0]["provider"] = "x" * 129
    write(root, ".local/share/ai-switchboard/config/provider-failover.json",
          _j.dumps({"chain": chain, "maxAttempts": 8}))

CASES = [
    ("empty", fx_empty),
    ("failover_valid", fx_failover_valid),
    ("failover_disabled", fx_failover_disabled),
    ("failover_invalid", fx_failover_invalid),
    ("failover_missing_field", fx_failover_missing_field),
    ("failover_bad_json", fx_failover_bad_json),
    ("analytics_multi", fx_analytics_multi),
    ("usage_active", fx_usage_active),
    ("usage_many_blocks", fx_usage_many_blocks),
    ("usage_settings_under", fx_usage_settings_under_active),
    ("usage_invalid_settings", fx_usage_invalid_settings),
    ("mcp_full", fx_mcp_full),
    ("mcp_malformed", fx_mcp_malformed),
    ("skills_full", fx_skills_full),
    ("skills_truncate", fx_skills_truncate),
    ("footprint_full", fx_footprint_full),
    ("no_xdg", fx_no_xdg),
    ("mcp_urls", fx_mcp_urls),
    ("analytics_cross_day", fx_analytics_cross_day),
    ("failover_limits", fx_failover_limits),
]

FLAGS = [
    ("--print-provider-presets",),
    ("--print-provider-failover",),
    ("--print-request-log-summary",),
    ("--export-request-log", "json"),
    ("--export-request-log", "jsonl"),
    ("--export-request-log", "csv"),
    ("--export-request-log", "JSON"),
    ("--export-savings-ledger", "json"),
    ("--export-savings-ledger", "csv"),
    ("--export-savings-ledger", "Csv"),
    ("--export-savings-ledger", "xml"),
    ("--print-usage-blocks",),
    ("--print-mcp-registry",),
    ("--print-skills-inventory",),
    ("--print-managed-footprint",),
    ("--uninstall-dry-run",),
    # error/arg edge cases
    ("--export-savings-ledger",),
    ("--export-request-log",),
    ("--export-request-log", "ndjson"),
    ("--print-provider-presets", "--print-provider-failover"),
    ("--no-such-flag",),
]

def restore(pristine, home):
    if os.path.exists(home):
        shutil.rmtree(home)
    shutil.copytree(pristine, home, symlinks=True)

def main():
    work = tempfile.mkdtemp(prefix="aisb-diff-")
    per_flag = {}
    failures = []
    total = 0
    matched = 0
    stderr_match = 0
    for cname, setup in CASES:
        pristine = os.path.join(work, cname + ".pristine")
        home = os.path.join(work, cname)
        os.makedirs(pristine)
        setup(pristine)
        for args in FLAGS:
            label = " ".join(args)
            total += 1
            restore(pristine, home)
            ra = run_oracle(home, list(args))
            restore(pristine, home)
            rb = run_blood(home, list(args))
            ok = (ra.returncode == rb.returncode and mask_ts(ra.stdout) == mask_ts(rb.stdout))
            em = ra.stderr == rb.stderr
            if em:
                stderr_match += 1
            st = per_flag.setdefault(label, [0, 0])
            st[1] += 1
            if ok:
                st[0] += 1
                matched += 1
            else:
                failures.append((cname, label, ra.returncode, rb.returncode,
                                 ra.stdout[:400], rb.stdout[:400], ra.stderr[:200], rb.stderr[:200]))
    print(f"TOTAL={total} MATCH={matched} STDERR_MATCH={stderr_match}")
    for label in sorted(per_flag):
        m, n = per_flag[label]
        print(f"  {m}/{n}  {label}")
    for f in failures[:25]:
        print("FAIL", f[0], "|", f[1], "rc", f[2], f[3])
        print("  oracle out:", f[4])
        print("  blood  out:", f[5])
        print("  oracle err:", f[6])
        print("  blood  err:", f[7])
    shutil.rmtree(work, ignore_errors=True)
    return 0 if matched == total else 1

if __name__ == "__main__":
    sys.exit(main())

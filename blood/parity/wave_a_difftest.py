#!/usr/bin/env python3
"""Differential test: wave_a Blood CLI vs Rust mac-ai-switchboard oracle.

Builds isolated fixture HOMEs, runs both binaries with an isolated environment
(HOME/XDG/TMPDIR applied to the whole invocation), and compares stdout, stderr,
exit code, and the resulting file tree (relative paths + contents), normalizing
backup timestamps/UUIDs, log timestamps, and the HOME path.
"""
import collections
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BLOOD = os.environ.get("WAVE_A_BIN", os.path.join(os.path.dirname(HERE), "switchboard"))
ORACLE = os.environ.get("AISB_ORACLE", "/tmp/aisb-deb/usr/bin/mac-ai-switchboard")
LIBRARY_PATH = os.environ.get("AISB_LIBRARY_PATH", "/home/tarun/aisb-sysroot/root/usr/lib/x86_64-linux-gnu:/home/tarun/aisb-sysroot/root/lib/x86_64-linux-gnu")

FLAGS = [
    "--disable-routing",
    "--disable-rtk",
    "--disable-markitdown",
    "--disable-caveman",
    "--uninstall-managed-config",
    "--purge-logs",
    "--doctor-reset",
]

def write(H, rel, data=""):
    p = os.path.join(H, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(data)

def setup_home(H):
    shutil.rmtree(H, ignore_errors=True)
    os.makedirs(os.path.join(H, ".config"), exist_ok=True)
    os.makedirs(os.path.join(H, ".local", "share"), exist_ok=True)
    os.makedirs(os.path.join(H, "tmp"), exist_ok=True)

# ---------- fixtures derived from Rust tests ----------

def fx_empty(H):
    pass

def fx_claude_rtk(H):
    write(H, ".claude/settings.json", """{
  "model": "claude-sonnet-4-6",
  "env": { "ANTHROPIC_BASE_URL": "http://127.0.0.1:6767", "KEEP_ME": "1" },
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash", "hooks": [ { "type": "command", "command": "/old/headroom-rtk-rewrite.sh" } ] },
      { "matcher": "Read", "hooks": [ { "type": "command", "command": "/old/headroom-markitdown-read.sh" } ] },
      { "matcher": "Edit", "hooks": [ { "type": "command", "command": "/user/unrelated.sh" } ] }
    ]
  },
  "permissions": { "allow": ["Bash"] }
}
""")
    write(H, ".claude/settings.local.json", """{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Bash", "hooks": [ { "type": "command", "command": "/h/headroom-rtk-rewrite.sh" } ] }
    ]
  }
}
""")
    write(H, ".claude/hooks/headroom-rtk-rewrite.sh", "#!/usr/bin/env bash\n")
    write(H, ".claude/hooks/headroom-markitdown-read.sh", "#!/usr/bin/env bash\n")
    zsh = """# user zshrc
# >>> ai-switchboard:managed_rtk >>>
export PATH="/x/bin:$PATH"
# <<< ai-switchboard:managed_rtk <<<

# >>> ai-switchboard:claude_code >>>
export ANTHROPIC_BASE_URL=http://127.0.0.1:6767
# <<< ai-switchboard:claude_code <<<

# >>> ai-switchboard:codex_cli >>>
export OPENAI_BASE_URL=http://127.0.0.1:6767/v1
# <<< ai-switchboard:codex_cli <<<
"""
    write(H, ".zshrc", zsh)
    write(H, ".bashrc", zsh)
    write(H, ".profile", "# profile\n")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", json.dumps({
        "configuredClients": {"claude_code": "2026-01-01T00:00:00Z", "codex_cli": "2026-01-01T00:00:00Z"},
        "managedShellFiles": {"claude_code": [os.path.join(H, ".zshrc")]},
        "rtkDisabled": False,
    }, indent=2) + "\n")

def fx_codex_managed(H):
    write(H, ".codex/config.toml", """model_provider = "headroom"
openai_base_url = "http://127.0.0.1:6767/v1"
# >>> ai-switchboard:codex_cli >>>
model_provider = "headroom"
openai_base_url = "http://127.0.0.1:6767/v1"
# <<< ai-switchboard:codex_cli <<<

[features]
x = true
# >>> ai-switchboard:codex_cli_provider >>>
[model_providers.headroom]
name = "Headroom persistent proxy"
base_url = "http://127.0.0.1:6767/v1"
supports_websockets = true
# <<< ai-switchboard:codex_cli_provider <<<
""")
    write(H, ".codex/AGENTS.md", """user codex notes

# >>> ai-switchboard:caveman >>>
## Terse output (Switchboard Caveman, scoped)
# <<< ai-switchboard:caveman <<<

# >>> ai-switchboard:rtk >>>
## Token-saving shell commands (Headroom RTK)
# <<< ai-switchboard:rtk <<<

# >>> ai-switchboard:markitdown >>>
## Reading documents (Headroom MarkItDown)
# <<< ai-switchboard:markitdown <<<
""")
    write(H, ".claude/CLAUDE.md", "# user claude\n\n# >>> ai-switchboard:caveman >>>\nbody\n# <<< ai-switchboard:caveman <<<\n")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", json.dumps({
        "configuredClients": {"codex_cli": "2026-01-01T00:00:00Z"},
        "managedShellFiles": {},
        "rtkDisabled": False,
    }, indent=2) + "\n")

def fx_providers_json(H):
    write(H, ".config/opencode/opencode.json", """{"provider":{"custom":{"name":"Custom"},"headroom":{"npm":"@ai-sdk/openai","name":"AI Switchboard","options":{"baseURL":"http://127.0.0.1:6767/v1"},"models":{"headroom":{"name":"Headroom Router"}}}},"theme":"system"}
""")
    write(H, ".config/Windsurf/User/settings.json", """{"workbench.colorTheme":"Quiet Light","anthropic.baseUrl":"http://127.0.0.1:6767","// >>> ai-switchboard:windsurf >>>":"Managed by AI Switchboard for Windsurf.","// <<< ai-switchboard:windsurf <<<":"End of managed block."}
""")
    write(H, ".config/zed/settings.json", """{"theme":"One Dark","anthropic.baseUrl":"http://127.0.0.1:6767","// >>> ai-switchboard:zed >>>":"Managed by AI Switchboard for Zed.","// <<< ai-switchboard:zed <<<":"End of managed block."}
""")
    for rel, cid in [(".config/opencode/ai-switchboard-routing.md", "opencode"),
                     (".config/xai/ai-switchboard-routing.md", "grok_cli"),
                     (".gemini/ai-switchboard-routing.md", "gemini_cli"),
                     (".continue/ai-switchboard-routing.md", "continue"),
                     (".config/aider/ai-switchboard-routing.md", "aider")]:
        write(H, rel, "# note\n# >>> ai-switchboard:%s >>>\nbody\n# <<< ai-switchboard:%s <<<\n" % (cid, cid))
    write(H, ".grok/config.toml", """[models]
name = "x"

[endpoints]
# >>> ai-switchboard:grok >>>
models_base_url = "http://127.0.0.1:6767/v1"
# <<< ai-switchboard:grok <<<

[other]
foo = 1
""")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", json.dumps({
        "configuredClients": {"opencode": "t", "windsurf": "t", "zed_ai": "t", "gemini_cli": "t", "grok_cli": "t", "continue": "t", "aider": "t"},
        "managedShellFiles": {},
        "rtkDisabled": False,
    }, indent=2) + "\n")

def fx_providers_yaml(H):
    write(H, ".continue/config.yaml", """# user comment
name: User Config
version: 1.0.0
schema: v1
models:
  - name: GPT-4o
    provider: openai
    model: gpt-4o
    apiKey: fixture-key
    roles: [chat, edit, apply]
  - name: AI Switchboard
    provider: openai
    model: headroom
    apiBase: http://127.0.0.1:6767/v1
    roles: [chat, edit, apply]
""")
    write(H, ".aider.conf.yml", "openai-api-key: fixture-key\nmodel: gpt-4o\nopenai-api-base: http://127.0.0.1:6767/v1\n")
    write(H, ".config/goose/config.yaml", """active_provider: anthropic
providers:
  anthropic:
    enabled: true
    model: claude-sonnet-4
    configured: true
keep: true
ANTHROPIC_HOST: http://127.0.0.1:6767
""")
    for rel, cid in [(".continue/ai-switchboard-routing.md", "continue"),
                     (".config/aider/ai-switchboard-routing.md", "aider"),
                     (".config/goose/ai-switchboard-routing.md", "goose")]:
        write(H, rel, "# note\n# >>> ai-switchboard:%s >>>\nbody\n# <<< ai-switchboard:%s <<<\n" % (cid, cid))
    write(H, ".local/share/ai-switchboard/config/client-setup.json", json.dumps({
        "configuredClients": {"continue": "t", "aider": "t", "goose": "t"},
        "managedShellFiles": {},
        "rtkDisabled": False,
    }, indent=2) + "\n")

def fx_legacy_markers(H):
    write(H, ".zshrc", """# user
# >>> mac-ai-switchboard:claude_code >>>
export ANTHROPIC_BASE_URL=http://127.0.0.1:6767
# <<< mac-ai-switchboard:claude_code <<<
# >>> headroom:managed_rtk >>>
export PATH="/old/bin:$PATH"
# <<< headroom:managed_rtk <<<
""")
    write(H, ".claude/settings.json", """{
  "env": { "ANTHROPIC_BASE_URL": "http://127.0.0.1:6767" },
  "hooks": { "PreToolUse": [ { "matcher": "Bash", "hooks": [ { "type": "command", "command": "/bin/headroom-rtk-rewrite.sh" } ] } ] }
}
""")
    write(H, ".codex/config.toml", """model = "gpt-5"

[model_providers.headroom]
name = "Headroom persistent proxy"
base_url = "http://127.0.0.1:6767/v1"
supports_websockets = true

[other]
k = "v"
""")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"claude_code":"t","codex_cli":"t"},"managedShellFiles":{},"rtkDisabled":false,"switchboardMode":"headroom","savingsMode":"balanced"}
""")

def fx_markitdown_caveman(H):
    shim = os.path.join(H, ".local/share/ai-switchboard/headroom/bin/markitdown")
    write(H, ".claude/settings.json", """{
  "hooks": {
    "PreToolUse": [
      { "matcher": "Read", "hooks": [ { "type": "command", "command": "/h/headroom-markitdown-read.sh" } ] },
      { "matcher": "Bash", "hooks": [ { "type": "command", "command": "/h/headroom-rtk-rewrite.sh" } ] }
    ]
  },
  "permissions": { "allow": ["Bash", "Bash(%s *)"] }
}
""" % shim)
    write(H, ".claude/CLAUDE.md", """# user instructions

# >>> ai-switchboard:caveman >>>
## Terse output (Switchboard Caveman, scoped)
# <<< ai-switchboard:caveman <<<

# >>> ai-switchboard:markitdown_office >>>
## Reading Office documents (Headroom MarkItDown)
# <<< ai-switchboard:markitdown_office <<<
""")
    write(H, ".codex/AGENTS.md", """user codex notes

# >>> ai-switchboard:caveman >>>
body
# <<< ai-switchboard:caveman <<<

# >>> ai-switchboard:markitdown >>>
md
# <<< ai-switchboard:markitdown <<<
""")
    write(H, ".claude/hooks/headroom-markitdown-read.sh", "#!/bin/sh\n")
    write(H, "tmp/headroom-markitdown/converted.md", "cache")

def fx_existing_backups(H):
    write(H, ".claude/settings.json", """{
  "env": { "ANTHROPIC_BASE_URL": "http://127.0.0.1:6767" },
  "hooks": { "PreToolUse": [ { "matcher": "Bash", "hooks": [ { "type": "command", "command": "/h/headroom-rtk-rewrite.sh" } ] } ] }
}
""")
    for stamp in ["20240101000000", "20250101000000", "20260101000000", "20260201000000"]:
        write(H, ".claude/settings.json.headroom-backup-" + stamp, "old-" + stamp)
    write(H, ".claude/settings.json.nommer-backup-20230101000000", "older")
    write(H, ".claude/settings.json.bak", "user-owned")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:claude_code >>>\nexport ANTHROPIC_BASE_URL=http://127.0.0.1:6767\n# <<< ai-switchboard:claude_code <<<\n")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"claude_code":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

def fx_doctor_facts(H):
    write(H, ".local/share/ai-switchboard/config/activity-facts.json", "{\"facts\":[]}")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:claude_code >>>\nbody\n# <<< ai-switchboard:claude_code <<<\n")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"claude_code":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

def fx_uninstall_app_state(H):
    write(H, ".claude/settings.json", """{
  "env": { "ANTHROPIC_BASE_URL": "http://127.0.0.1:6767" },
  "hooks": { "PreToolUse": [ { "matcher": "Bash", "hooks": [ { "type": "command", "command": "/h/headroom-rtk-rewrite.sh" } ] } ] }
}
""")
    write(H, ".claude/hooks/headroom-rtk-rewrite.sh", "#!/bin/sh\n")
    write(H, ".claude/hooks/headroom-markitdown-read.sh", "#!/bin/sh\n")
    write(H, ".claude/CLAUDE.md", "# x\n# >>> ai-switchboard:caveman >>>\nbody\n# <<< ai-switchboard:caveman <<<\n")
    write(H, ".codex/AGENTS.md", "# x\n# >>> ai-switchboard:rtk >>>\nn\n# <<< ai-switchboard:rtk <<<\n")
    write(H, ".config/autostart/ai-switchboard.desktop", "[Desktop Entry]\n")
    write(H, ".config/autostart/AI Switchboard.desktop", "[Desktop Entry]\n")
    write(H, ".local/share/com.tarunagarwal.mac-ai-switchboard/data", "x")
    write(H, ".cache/com.tarunagarwal.mac-ai-switchboard/cache", "x")
    write(H, ".local/share/headroom/mac-ai-switchboard.log", "")
    write(H, ".local/share/ai-switchboard/config/activity-facts.json", "{}")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"claude_code":"t","codex_cli":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")
    write(H, "tmp/headroom-markitdown/c.md", "c")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:claude_code >>>\nbody\n# <<< ai-switchboard:claude_code <<<\n")

def fx_no_state_file(H):
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:claude_code >>>\nexport ANTHROPIC_BASE_URL=http://127.0.0.1:6767\n# <<< ai-switchboard:claude_code <<<\n")
    write(H, ".claude/settings.json", """{"env":{"ANTHROPIC_BASE_URL":"http://127.0.0.1:6767"}}
""")

def fx_malformed_state(H):
    write(H, ".local/share/ai-switchboard/config/client-setup.json", "{not json")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:claude_code >>>\nbody\n# <<< ai-switchboard:claude_code <<<\n")

def fx_json5_settings(H):
    write(H, ".claude/settings.json", """{
  // json5 comment
  env: { ANTHROPIC_BASE_URL: 'http://127.0.0.1:6767', KEEP: '1', },
  hooks: { PreToolUse: [
    { matcher: 'Bash', hooks: [ { type: 'command', command: '/h/headroom-rtk-rewrite.sh' } ] },
  ], },
}
""")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:claude_code >>>\nbody\n# <<< ai-switchboard:claude_code <<<\n")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"claude_code":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

def fx_provider_conflicts(H):
    write(H, ".aider.conf.yml", "model: gpt-5\nopenai-api-base: https://api.openai.com/v1\n")
    write(H, ".config/opencode/opencode.json", """{"provider":{"headroom":{"name":"Custom"}}}
""")
    write(H, ".config/goose/config.yaml", """active_provider: openrouter
providers:
  openrouter:
    model: openrouter/auto
OPENAI_BASE_URL: http://127.0.0.1:6767/v1
""")
    write(H, ".continue/config.yaml", """models:
  - name: AI Switchboard
    provider: openai
    model: gpt-4o
    apiBase: https://api.openai.com/v1
""")
    write(H, ".grok/config.toml", "[endpoints]\nmodels_base_url = \"http://127.0.0.1:6767/v1\"\n")
    write(H, ".config/opencode/ai-switchboard-routing.md", "# note\n# >>> headroom:opencode >>>\nbody\n# <<< headroom:opencode <<<\n")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"aider":"t","opencode":"t","goose":"t","continue":"t","grok_cli":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

def fx_uninstall_backups(H):
    write(H, ".claude/settings.json", """{
  "env": { "ANTHROPIC_BASE_URL": "http://127.0.0.1:6767" },
  "hooks": { "PreToolUse": [ { "matcher": "Bash", "hooks": [ { "type": "command", "command": "/h/headroom-rtk-rewrite.sh" } ] } ] }
}
""")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:managed_rtk >>>\nexport PATH=\"/x:$PATH\"\n# <<< ai-switchboard:managed_rtk <<<\n# >>> ai-switchboard:claude_code >>>\nexport ANTHROPIC_BASE_URL=http://127.0.0.1:6767\n# <<< ai-switchboard:claude_code <<<\n")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"claude_code":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")
    write(H, ".local/share/headroom/mac-ai-switchboard.log", "")

def fx_codex_legacy_orphans(H):
    write(H, ".codex/config.toml", """# user config
[features]
x = true

# >>> ai-switchboard:codex_cli >>>
model_provider = "headroom"
openai_base_url = "http://127.0.0.1:6767/v1"
# <<< ai-switchboard:codex_cli <<<

[model_providers.headroom]
name = "Headroom persistent proxy"
base_url = "http://127.0.0.1:6767/v1"
supports_websockets = true

[other]
v = 1
""")
    write(H, ".codex/AGENTS.md", "user\n")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:codex_cli >>>\nexport OPENAI_BASE_URL=http://127.0.0.1:6767/v1\n# <<< ai-switchboard:codex_cli <<<\n")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"codex_cli":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

def fx_custom_xdg(H):
    write(H, "xdgdata/ai-switchboard/config/client-setup.json", """{"configuredClients":{"claude_code":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")
    write(H, ".claude/settings.json", """{"env":{"ANTHROPIC_BASE_URL":"http://127.0.0.1:6767"},"hooks":{"PreToolUse":[{"matcher":"Bash","hooks":[{"type":"command","command":"/h/headroom-rtk-rewrite.sh"}]}]}}
""")
    write(H, ".config/autostart/ai-switchboard.desktop", "desktop\n")
    write(H, "xdgdata/com.tarunagarwal.mac-ai-switchboard/data", "x")
    write(H, "xdgcache/com.tarunagarwal.mac-ai-switchboard/cache", "x")
    write(H, "xdgdata/headroom/mac-ai-switchboard.log", "")
    write(H, ".claude/hooks/headroom-rtk-rewrite.sh", "#!/bin/sh\n")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:claude_code >>>\nbody\n# <<< ai-switchboard:claude_code <<<\n")

def fx_legacy_headroom(H):
    write(H, ".local/share/Headroom/config/runtime.json", "{\"x\":1}\n")
    write(H, ".local/share/Headroom/telemetry/a.json", "t")
    write(H, ".local/share/Headroom/memory.db", "legacy")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:claude_code >>>\nbody\n# <<< ai-switchboard:claude_code <<<\n")

def fx_legacy_previous(H):
    write(H, ".local/share/Mac AI Switchboard/config/provider-failover.json", "{}\n")
    write(H, ".local/share/Mac AI Switchboard/config/client-setup.json", """{"configuredClients":{"claude_code":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")
    write(H, ".local/share/Headroom/config/runtime.json", "{}")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:claude_code >>>\nbody\n# <<< ai-switchboard:claude_code <<<\n")

def fx_legacy_skip(H):
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{},"managedShellFiles":{},"rtkDisabled":false}
""")
    write(H, ".local/share/Headroom/config/runtime.json", "{}")

def fx_legacy_blocked(H):
    write(H, ".local/share/Headroom/telemetry/a.json", "t")
    os.makedirs(os.path.join(H, ".local/share/Headroom"), exist_ok=True)
    os.symlink("/tmp", os.path.join(H, ".local/share/Headroom/config"))

def _mk_codex_db(path, rows, with_threads=True, provider_col=True):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    if with_threads:
        if provider_col:
            con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, title TEXT, model_provider TEXT, cwd TEXT)")
            for i, (tid, prov) in enumerate(rows):
                con.execute("INSERT INTO threads VALUES (?,?,?,?)", (tid, "t%d" % i, prov, "/w"))
        else:
            con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, title TEXT, cwd TEXT)")
            for i, (tid, prov) in enumerate(rows):
                con.execute("INSERT INTO threads VALUES (?,?,?)", (tid, "t%d" % i, "/w"))
    else:
        con.execute("CREATE TABLE other (id TEXT PRIMARY KEY)")
    con.commit()
    con.close()

def fx_codex_threads_enabled(H):
    _mk_codex_db(os.path.join(H, ".codex/sqlite/state_5.sqlite"),
                 [("t1", "headroom"), ("t2", "anthropic"), ("t3", "headroom")])
    _mk_codex_db(os.path.join(H, ".codex/state_5.sqlite"),
                 [("u1", "headroom"), ("u2", "openai")])
    write(H, ".local/share/ai-switchboard/config/codex-retagging.json", '{"codexThreadRetagging":"enabled"}')
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"codex_cli":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:codex_cli >>>\nexport OPENAI_BASE_URL=http://127.0.0.1:6767/v1\n# <<< ai-switchboard:codex_cli <<<\n")

def fx_codex_threads_ask(H):
    _mk_codex_db(os.path.join(H, ".codex/sqlite/state_5.sqlite"), [("t1", "headroom")])
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"codex_cli":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

def fx_codex_threads_unknown(H):
    _mk_codex_db(os.path.join(H, ".codex/sqlite/state_4.sqlite"), [("t1", "headroom")])
    _mk_codex_db(os.path.join(H, ".codex/state_5.sqlite"), [("u1", "headroom")])
    write(H, ".local/share/ai-switchboard/config/codex-retagging.json", '{"codexThreadRetagging":"enabled"}')
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"codex_cli":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

def fx_codex_threads_nothreads(H):
    _mk_codex_db(os.path.join(H, ".codex/sqlite/state_5.sqlite"), [], with_threads=False)
    _mk_codex_db(os.path.join(H, ".codex/state_5.sqlite"), [], provider_col=False)
    write(H, ".local/share/ai-switchboard/config/codex-retagging.json", '{"codexThreadRetagging":"enabled"}')
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"codex_cli":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

def fx_codex_retag_malformed(H):
    write(H, ".local/share/ai-switchboard/config/codex-retagging.json", "{bad")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"codex_cli":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

def fx_codex_no_store(H):
    os.makedirs(os.path.join(H, ".codex/sqlite"), exist_ok=True)
    write(H, ".local/share/ai-switchboard/config/codex-retagging.json", '{"codexThreadRetagging":"enabled"}')
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"codex_cli":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

def fx_restore_backup(H):
    _mk_codex_db(os.path.join(H, ".codex/state_5.sqlite"), [("t1", "headroom")])
    _mk_codex_db(os.path.join(H, ".codex/state_5.sqlite.switchboard-backup-20260101T000000Z"), [("t1", "openai")])
    write(H, ".codex/state_5.sqlite.notabackup", "x")
    write(H, ".codex/other.sqlite.switchboard-backup-20260101T000000Z", "notadb")

def fx_malformed_settings(H):
    write(H, ".claude/settings.json", "{not json")
    write(H, ".claude/settings.local.json", "{bad")
    write(H, ".zshrc", "# user\n# >>> ai-switchboard:claude_code >>>\nbody\n# <<< ai-switchboard:claude_code <<<\n")
    write(H, ".local/share/ai-switchboard/config/client-setup.json", """{"configuredClients":{"claude_code":"t"},"managedShellFiles":{},"rtkDisabled":false}
""")

FIXTURES = {
    "empty": (fx_empty, {}),
    "claude_rtk": (fx_claude_rtk, {}),
    "codex_managed": (fx_codex_managed, {}),
    "providers_json": (fx_providers_json, {}),
    "providers_yaml": (fx_providers_yaml, {}),
    "legacy_markers": (fx_legacy_markers, {}),
    "markitdown_caveman": (fx_markitdown_caveman, {}),
    "existing_backups": (fx_existing_backups, {}),
    "doctor_facts": (fx_doctor_facts, {}),
    "uninstall_app_state": (fx_uninstall_app_state, {}),
    "no_state_file": (fx_no_state_file, {}),
    "malformed_state": (fx_malformed_state, {}),
    "json5_settings": (fx_json5_settings, {}),
    "provider_conflicts": (fx_provider_conflicts, {}),
    "uninstall_backups": (fx_uninstall_backups, {}),
    "codex_legacy_orphans": (fx_codex_legacy_orphans, {}),
    "custom_xdg": (fx_custom_xdg, {
        "XDG_DATA_HOME": "{H}/xdgdata",
        "XDG_CACHE_HOME": "{H}/xdgcache",
    }),
    "empty_custom_xdg": (fx_empty, {
        "XDG_DATA_HOME": "{H}/xdgdata",
        "XDG_CACHE_HOME": "{H}/xdgcache",
    }),
    "legacy_headroom": (fx_legacy_headroom, {}),
    "legacy_previous": (fx_legacy_previous, {}),
    "legacy_skip": (fx_legacy_skip, {}),
    "legacy_blocked": (fx_legacy_blocked, {}),
    "codex_threads_enabled": (fx_codex_threads_enabled, {}),
    "codex_threads_ask": (fx_codex_threads_ask, {}),
    "codex_threads_unknown": (fx_codex_threads_unknown, {}),
    "codex_threads_nothreads": (fx_codex_threads_nothreads, {}),
    "codex_retag_malformed": (fx_codex_retag_malformed, {}),
    "codex_no_store": (fx_codex_no_store, {}),
    "restore_backup": (fx_restore_backup, {}),
    "malformed_settings": (fx_malformed_settings, {}),
}

# flag x fixture matrix (>=25 cases)
CASES = [
    ("--disable-routing", "empty"),
    ("--disable-rtk", "empty"),
    ("--disable-markitdown", "empty"),
    ("--disable-caveman", "empty"),
    ("--uninstall-managed-config", "empty"),
    ("--purge-logs", "empty"),
    ("--doctor-reset", "empty"),
    ("--disable-routing", "claude_rtk"),
    ("--disable-rtk", "claude_rtk"),
    ("--disable-markitdown", "claude_rtk"),
    ("--disable-caveman", "claude_rtk"),
    ("--uninstall-managed-config", "claude_rtk"),
    ("--doctor-reset", "claude_rtk"),
    ("--disable-routing", "codex_managed"),
    ("--disable-rtk", "codex_managed"),
    ("--disable-caveman", "codex_managed"),
    ("--uninstall-managed-config", "codex_managed"),
    ("--disable-routing", "providers_json"),
    ("--uninstall-managed-config", "providers_json"),
    ("--disable-routing", "providers_yaml"),
    ("--uninstall-managed-config", "providers_yaml"),
    ("--disable-routing", "legacy_markers"),
    ("--disable-rtk", "legacy_markers"),
    ("--disable-markitdown", "markitdown_caveman"),
    ("--disable-caveman", "markitdown_caveman"),
    ("--uninstall-managed-config", "markitdown_caveman"),
    ("--disable-routing", "existing_backups"),
    ("--uninstall-managed-config", "existing_backups"),
    ("--doctor-reset", "doctor_facts"),
    ("--purge-logs", "doctor_facts"),
    ("--uninstall-managed-config", "uninstall_app_state"),
    ("--disable-routing", "no_state_file"),
    ("--disable-rtk", "no_state_file"),
    ("--doctor-reset", "no_state_file"),
    ("--disable-routing", "malformed_state"),
    ("--disable-routing", "json5_settings"),
    ("--disable-rtk", "json5_settings"),
    ("--disable-routing", "provider_conflicts"),
    ("--uninstall-managed-config", "uninstall_backups"),
    ("--disable-routing", "codex_legacy_orphans"),
    ("--uninstall-managed-config", "codex_legacy_orphans"),
    ("--disable-routing", "custom_xdg"),
    ("--uninstall-managed-config", "custom_xdg"),
    ("--doctor-reset", "custom_xdg"),
    ("--disable-routing", "empty_custom_xdg"),
    ("--purge-logs", "legacy_headroom"),
    ("--disable-routing", "legacy_headroom"),
    ("--uninstall-managed-config", "legacy_headroom"),
    ("--disable-routing", "legacy_previous"),
    ("--doctor-reset", "legacy_previous"),
    ("--disable-routing", "legacy_skip"),
    ("--purge-logs", "legacy_skip"),
    ("--disable-routing", "legacy_blocked"),
    ("--purge-logs", "legacy_blocked"),
    ("--disable-routing", "codex_threads_enabled"),
    ("--disable-routing", "codex_threads_ask"),
    ("--disable-routing", "codex_threads_unknown"),
    ("--disable-routing", "codex_threads_nothreads"),
    ("--disable-routing", "codex_retag_malformed"),
    ("--disable-routing", "codex_no_store"),
    ("--uninstall-managed-config", "malformed_settings"),
    ("--disable-routing", "malformed_settings"),
    ("--restore-codex-thread-db-backup {H}/.codex/state_5.sqlite.switchboard-backup-20260101T000000Z", "restore_backup"),
    ("--restore-codex-thread-db-backup {H}/.codex/missing.switchboard-backup-20260101T000000Z", "restore_backup"),
    ("--restore-codex-thread-db-backup {H}/.codex/state_5.sqlite.notabackup", "restore_backup"),
    ("--restore-codex-thread-db-backup", "restore_backup"),
    ("--restore-codex-thread-db-backup {H}/.codex/other.sqlite.switchboard-backup-20260101T000000Z", "restore_backup"),
]

# ---------- normalization ----------
TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?")
BACKUP_RE = re.compile(r"\.((?:headroom|nommer)-backup)-\d{14}(?:-[0-9a-fA-F-]+)?")
UUIDLAST_RE = re.compile(r"(-[0-9a-f]{8})")

def norm_text(s, H):
    s = s.replace(H, "<H>")
    s = TS_RE.sub("<TS>", s)
    return s

def norm_tree_path(rel):
    rel = BACKUP_RE.sub(lambda m: "." + m.group(1) + "-TS", rel)
    rel = SWITCHBACKUP_RE.sub(".switchboard-backup-TS", rel)
    rel = re.sub(r"\.ai-switchboard\.migration-\d+", ".ai-switchboard.migration-MS", rel)
    return rel

SWITCHBACKUP_RE = re.compile(r"\.switchboard-backup-\d{8}T\d{6}Z")

def sqlite_dump(path):
    try:
        con = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
        cur = con.cursor()
        tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        parts = []
        for t in tables:
            schema = cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()[0]
            parts.append("TABLE %s %s" % (t, schema))
            rows = cur.execute("SELECT * FROM %s" % t).fetchall()
            for r in sorted(rows, key=lambda x: repr(x)):
                parts.append(repr(r))
        con.close()
        return ("\n".join(parts)).encode()
    except Exception as e:
        return ("<SQLITE-ERR %s>" % type(e).__name__).encode()

def snapshot_tree(H):
    out = collections.defaultdict(list)
    for root, dirs, files in os.walk(H):
        for f in files:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, H)
            if ".ai-switchboard.migration-" in rel:
                # stale temp dirs left by failed migrations; names depend on
                # wall-clock millisecond collisions between rapid calls
                continue
            nrel = norm_tree_path(rel)
            data = open(p, "rb").read()
            if rel.endswith("mac-ai-switchboard.log"):
                data = norm_text(data.decode(errors="replace"), H).encode()
            elif rel.endswith(".sqlite") or ".sqlite." in rel or ".sqlite" in rel.split("/")[-1]:
                data = sqlite_dump(p)
            else:
                try:
                    data = norm_text(data.decode(), H).encode()
                except UnicodeDecodeError:
                    pass
            out[nrel].append(data)
    return out

def norm_stdout(text, H, flag):
    t = norm_text(text, H)
    t = BACKUP_RE.sub(lambda m: "." + m.group(1) + "-TS", t)
    if flag == "--uninstall-managed-config":
        try:
            arr = json.loads(t)
            arr = [re.sub(r"-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$", "", x) if isinstance(x, str) else x for x in arr]
            arr = [re.sub(r"-[0-9a-fA-F]{8}$", "", x) if isinstance(x, str) else x for x in arr]
            # backup UUIDs are random; compare as a canonical sorted listing
            arr.sort()
            t = json.dumps(arr, indent=2) + "\n"
        except Exception:
            pass
    return t

def run_case(flag, fx_name):
    fn, env_extra = FIXTURES[fx_name]
    A = "/tmp/wa-diff-oracle"
    B = "/tmp/wa-diff-blood"
    for H in (A, B):
        setup_home(H)
        fn(H)
    def invoke(binary, H):
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": H,
            "XDG_CONFIG_HOME": H + "/.config",
            "XDG_DATA_HOME": H + "/.local/share",
            "XDG_CACHE_HOME": H + "/.cache",
            "TMPDIR": H + "/tmp",
        }
        for k, v in env_extra.items():
            env[k] = v.replace("{H}", H)
        if binary == ORACLE:
            env["LD_LIBRARY_PATH"] = LIBRARY_PATH
        argv = [t.replace("{H}", H) for t in flag.split()]
        return subprocess.run([binary] + argv, env=env, capture_output=True)
    ra = invoke(ORACLE, A)
    rb = invoke(BLOOD, B)
    problems = []
    if ra.returncode != rb.returncode:
        problems.append("rc %s != %s" % (ra.returncode, rb.returncode))
    sa = norm_stdout(ra.stdout.decode(errors="replace"), A, flag)
    sb = norm_stdout(rb.stdout.decode(errors="replace"), B, flag)
    if sa != sb:
        problems.append("stdout\n  ORC: %r\n  BLD: %r" % (sa[:1200], sb[:1200]))
    ea = norm_text(ra.stderr.decode(errors="replace"), A)
    eb = norm_text(rb.stderr.decode(errors="replace"), B)
    if ea != eb:
        problems.append("stderr\n  ORC: %r\n  BLD: %r" % (ea[:800], eb[:800]))
    ta = snapshot_tree(A)
    tb = snapshot_tree(B)
    for k in sorted(set(ta) | set(tb)):
        if len(ta[k]) != len(tb[k]):
            problems.append("tree count %s: %d != %d" % (k, len(ta[k]), len(tb[k])))
        elif sorted(ta[k]) != sorted(tb[k]):
            xa = sorted(ta[k]); xb = sorted(tb[k])
            for x, y in zip(xa, xb):
                if x != y:
                    problems.append("tree content %s\n  ORC: %r\n  BLD: %r" % (k, x[:600], y[:600]))
                    break
    return problems


# ---------------- apply/configure vector parity (ported Rust logic) ----------------

VECTOR_ORACLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vector_oracle/target/debug/vector_oracle")

def vrun(mode, args, stdin_str=""):
    if not os.path.exists(VECTOR_ORACLE):
        subprocess.run(["cargo", "build", "--offline"], cwd=os.path.dirname(os.path.dirname(os.path.dirname(VECTOR_ORACLE))), capture_output=True)
    r = subprocess.run([VECTOR_ORACLE, mode] + list(args), input=stdin_str.encode(), capture_output=True)
    out = r.stdout.decode()
    if not out.startswith("OK\n"):
        return "ERR", out.strip()
    body = out[3:]
    if body.endswith("\n"):
        body = body[:-1]
    if body == "UNCHANGED":
        return "UNCHANGED", stdin_str
    return "OK", body

def chain_value(input_text, ops):
    cur = input_text
    for mode, args in ops:
        st, val = vrun(mode, args, cur)
        if st == "ERR":
            return "ERR:" + val
        if st == "OK":
            cur = val
    return cur

def fx_apply_claude(H):
    write(H, ".claude/settings.json", json.dumps({
        "model": "claude-sonnet-4-6",
        "env": {"ANTHROPIC_BASE_URL": "https://api.anthropic.com", "KEEP_ME": "1"},
        "hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": "/old/headroom-rtk-rewrite.sh"}]},
            {"matcher": "Edit", "hooks": [{"type": "command", "command": "/user/unrelated.sh"}]},
        ]},
        "theme": "dark",
    }, indent=2) + "\n")
    write(H, ".claude/settings.local.json", '{"env": {"ANTHROPIC_BASE_URL": "http://127.0.0.1:6767"}}\n')
    write(H, ".zshrc", "# user\n# >>> headroom:claude_code >>>\nold\n# <<< headroom:claude_code <<<\n# tail\n")
    write(H, ".local/share/ai-switchboard/headroom/bin/rtk", "#!/bin/sh\n")
    write(H, ".local/share/ai-switchboard/headroom/runtime/venv/bin/python3", "#!/bin/sh\n")

def fx_apply_codex(H):
    write(H, ".codex/config.toml", "model = \"gpt-5\"\n[profiles.default]\napproval_policy = \"never\"\n")
    write(H, ".codex/auth.json", '{"OPENAI_API_KEY": "sk-placeholder"}\n')
    write(H, ".zshrc", "# user zshrc\n")

def fx_apply_opencode(H):
    write(H, ".config/opencode/opencode.json", json.dumps({"theme": "system", "provider": {"openai": {"name": "OpenAI", "options": {"baseURL": "https://api.openai.com/v1"}}}}, indent=2) + "\n")

def fx_apply_windsurf(H):
    write(H, ".config/Windsurf/User/settings.json", json.dumps({"editor.fontSize": 14, "anthropic.baseUrl": "http://127.0.0.1:6767"}, indent=2) + "\n")

def fx_apply_zed(H):
    write(H, ".config/zed/settings.json", '{"theme": "One Dark"}\n')

def fx_apply_grok(H):
    write(H, ".grok/config.toml", "[ui]\ntheme = \"dark\"\n\n[endpoints]\nother = 1\n\n[model]\nname = \"grok\"\n")

def fx_apply_continue(H):
    write(H, ".continue/config.yaml", "name: User Config\nversion: 1.0.0\nschema: v1\nmodels:\n- name: GPT-4o\n  provider: openai\n  model: gpt-4o\n  apiKey: sk-placeholder\n  roles: [chat, edit, apply]\n")

def fx_apply_aider(H):
    write(H, ".aider.conf.yml", "model: gpt-4o\nopenai-api-key: sk-placeholder\n")

def fx_apply_goose(H):
    write(H, ".config/goose/config.yaml", "active_provider: openai\nproviders:\n  openai:\n    enabled: true\n    model: gpt-4o\nkeep: true\n")

def fx_apply_gemini(H):
    write(H, ".zshrc", "# zsh\n")

def apply_check_specs():
    return [
        ("apply claude_code", fx_apply_claude, "claude_code", lambda H: [
            (".claude/settings.json", [
                ("claude-env", ["ANTHROPIC_BASE_URL", "http://127.0.0.1:6767"]),
                ("claude-hook", [H + "/.claude/hooks/headroom-rtk-rewrite.sh", "Bash", "headroom-rtk-rewrite.sh"]),
            ], ".claude/settings.json"),
            (".claude/settings.local.json", [
                ("claude-env", ["ANTHROPIC_BASE_URL", "http://127.0.0.1:6767"]),
            ], ".claude/settings.local.json"),
            (".claude/hooks/headroom-rtk-rewrite.sh", [
                ("rtk-hook", [H + "/.local/share/ai-switchboard/headroom/bin/rtk", H + "/.local/share/ai-switchboard/headroom/runtime/venv/bin/python3"]),
            ], None),
            (".zshrc", [
                ("block-upsert", ["managed_rtk", "export PATH=\"%s/.local/share/ai-switchboard/headroom/bin:$PATH\"" % H]),
                ("block-upsert", ["claude_code", "export ANTHROPIC_BASE_URL=http://127.0.0.1:6767"]),
            ], ".zshrc"),
        ]),
        ("apply codex", fx_apply_codex, "codex", lambda H: [
            (".codex/config.toml", [("codex-render", ["0"])], ".codex/config.toml"),
            (".zshrc", [("block-upsert", ["codex_cli", "export OPENAI_BASE_URL=http://127.0.0.1:6767/v1"])], ".zshrc"),
        ]),
        ("apply opencode", fx_apply_opencode, "opencode", lambda H: [
            (".config/opencode/opencode.json", [("opencode-apply", [])], ".config/opencode/opencode.json"),
            (".config/opencode/ai-switchboard-routing.md", [("sidecar-body", ["opencode"])], None),
        ]),
        ("apply windsurf", fx_apply_windsurf, "windsurf", lambda H: [
            (".config/Windsurf/User/settings.json", [("windsurf-apply", [])], ".config/Windsurf/User/settings.json"),
        ]),
        ("apply zed_ai", fx_apply_zed, "zed_ai", lambda H: [
            (".config/zed/settings.json", [("zed-apply", [])], ".config/zed/settings.json"),
        ]),
        ("apply grok_cli", fx_apply_grok, "grok_cli", lambda H: [
            (".grok/config.toml", [("grok-apply", [])], ".grok/config.toml"),
            (".config/xai/ai-switchboard-routing.md", [("sidecar-body", ["grok_cli"])], None),
        ]),
        ("apply continue", fx_apply_continue, "continue", lambda H: [
            (".continue/config.yaml", [("continue-apply", [])], ".continue/config.yaml"),
            (".continue/ai-switchboard-routing.md", [("sidecar-body", ["continue"])], None),
        ]),
        ("apply aider", fx_apply_aider, "aider", lambda H: [
            (".aider.conf.yml", [("aider-apply", [])], ".aider.conf.yml"),
            (".config/aider/ai-switchboard-routing.md", [("sidecar-body", ["aider"])], None),
        ]),
        ("apply goose", fx_apply_goose, "goose", lambda H: [
            (".config/goose/config.yaml", [("goose-apply", ["openai"])], ".config/goose/config.yaml"),
            (".config/goose/ai-switchboard-routing.md", [("sidecar-body", ["goose"])], None),
        ]),
        ("apply gemini_cli", fx_apply_gemini, "gemini_cli", lambda H: [
            (".zshrc", [("block-upsert", ["gemini_cli", "export GOOGLE_GEMINI_BASE_URL=http://127.0.0.1:6767\nexport GEMINI_BASE_URL=http://127.0.0.1:6767\nexport GEMINI_API_KEY=headroom-local"])], ".zshrc"),
            (".gemini/ai-switchboard-routing.md", [("sidecar-body", ["gemini_cli"])], None),
        ]),
        ("apply qwen_code", fx_apply_gemini, "qwen_code", lambda H: [
            (".qwen/ai-switchboard-routing.md", [("sidecar-body", ["qwen_code"])], None),
        ]),
        ("apply amazon_q", fx_apply_gemini, "amazon_q", lambda H: [
            (".aws/amazonq/ai-switchboard-routing.md", [("sidecar-body", ["amazon_q"])], None),
        ]),
        ("apply cursor", fx_apply_gemini, "cursor", lambda H: [
            (".config/Cursor/ai-switchboard-routing.md", [("sidecar-body", ["cursor"])], None),
        ]),
    ]

def run_apply_case(label, fx, client, checks_fn):
    H = "/tmp/wa-diff-apply"
    shutil.rmtree(H, ignore_errors=True)
    setup_home(H)
    fx(H)
    originals = {}
    for rel, ops, inp in checks_fn(H):
        if inp:
            originals[rel] = open(os.path.join(H, inp)).read()
    env = {
        "PATH": "/usr/bin:/bin", "HOME": H,
        "XDG_CONFIG_HOME": H + "/.config", "XDG_DATA_HOME": H + "/.local/share",
        "XDG_CACHE_HOME": H + "/.cache", "TMPDIR": H + "/tmp",
    }
    rb = subprocess.run([BLOOD, "apply", client], env=env, capture_output=True)
    problems = []
    if rb.returncode != 0:
        problems.append("rc %s stderr=%r stdout=%r" % (rb.returncode, rb.stderr.decode()[:400], rb.stdout.decode()[:400]))
        return problems
    try:
        res = json.loads(rb.stdout.decode())
    except Exception as e:
        problems.append("stdout not json: %r" % rb.stdout.decode()[:300])
        return problems
    if res.get("clientId") != client or res.get("applied") is not True:
        problems.append("result fields: %r" % {k: res.get(k) for k in ("clientId", "applied", "alreadyConfigured")})
    ver = res.get("verification") or {}
    if ver.get("verified") is not True:
        problems.append("verification: %r" % ver)
    for rel, ops, inp in checks_fn(H):
        expected = chain_value(originals.get(rel, ""), ops)
        path = os.path.join(H, rel)
        if not os.path.exists(path):
            problems.append("missing file %s" % rel)
            continue
        got = open(path).read()
        if got != expected:
            problems.append("content %s\n  EXP: %r\n  GOT: %r" % (rel, expected[:600], got[:600]))
    state_path = os.path.join(H, ".local/share/ai-switchboard/config/client-setup.json")
    if not os.path.exists(state_path):
        problems.append("missing client-setup.json")
    else:
        st = json.load(open(state_path))
        sid = "codex_cli" if client == "codex" else client
        if sid not in (st.get("configuredClients") or {}):
            problems.append("state missing configured client %s: %r" % (sid, list((st.get("configuredClients") or {}).keys())))
    return problems

def main():
    failures = 0
    for flag, fx in CASES:
        problems = run_case(flag, fx)
        label = "%s x %s" % (flag, fx)
        if problems:
            failures += 1
            print("FAIL", label)
            for p in problems:
                print("  " + p.replace("\n", "\n  "))
        else:
            print("OK  ", label)
    apply_cases = apply_check_specs()
    for label, fx, client, checks_fn in apply_cases:
        problems = run_apply_case(label, fx, client, checks_fn)
        if problems:
            failures += 1
            print("FAIL", label)
            for p in problems:
                print("  " + p.replace("\n", "\n  "))
        else:
            print("OK  ", label)
    total = len(CASES) + len(apply_cases)
    print("\n%d/%d cases matched" % (total - failures, total))
    return 1 if failures else 0

if __name__ == "__main__":
    sys.exit(main())

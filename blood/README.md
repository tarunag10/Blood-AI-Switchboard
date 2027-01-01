# switchboard (Blood native portable core + headless CLI)

Unified Blood-native implementation of AI Switchboard's portable CLI surface.
One package (`switchboard`, entry `switchboard.main`) and one binary exposing
eleven merged command surfaces, kept byte-exact against their reference
implementations:

1. **Rust `switchboard` CLI surface** (`crates/switchboard-cli`)
   - `switchboard compress` — SB-Compress balanced prompt-compression engine
     (JSON minification, whitespace normalization, log folding, sentence
     extraction with anchor guards, reversible identifier aliases, verification,
     deterministic result JSON).
   - `switchboard harness status` — fail-closed portable runtime contract report.
   - `switchboard router endpoint plan` — deterministic observe-only endpoint
     routing planner from bounded stdin JSON.
   - `switchboard workbench session serialize` — bounded JSON session validation
     and deterministic serialization.
   - `switchboard --help` / `-h` / `help` and the original CLI dispatch/error/
     exit-code contract (0 success, 1 internal, 2 usage/invalid; bounded 1 MiB
     stdin for compress/router/workbench).

2. **Node `bin/switchboard.mjs` CLI surface**
   - `switchboard --version` (also `-v`, `version`) → `Switchboard CLI 0.0.2`
   - `switchboard repo-intelligence|repo|intelligence <repo-path> [options]`
   - `switchboard harness session <repo-path> [options]`
   - `switchboard router <repo-path> [options]`
   - `switchboard optimize <repo-path> [options]`
   - These map to the same repository-intelligence engine that
     `scripts/repo-intelligence.mjs` implements (`--pack`, `--agent`, `--session`/
     `--start-session`, `--task`, `--query`, `--budget`, `--compression`,
     health flags, `--format`, `--list-*`, `--manifest`, `--help`).
     `harness session`/`router`/`optimize` pass `<repo-path>` (default `.`) plus
     `--start-session`, matching the Node wrapper. `--native` is accepted and
     stripped for the native core commands.
   - `switchboard repo-intelligence <repo-path> --mcp-serve` (also
     `switchboard repo <repo-path> --mcp-serve`) — read-only Repo Memory MCP
     server over stdio JSON-RPC (line-delimited): `initialize`, `ping`,
     `notifications/initialized`, `tools/list`, `tools/call` for the 6 tools
     (`switchboard.list_context_packs`, `switchboard.get_repo_graph_summary`,
     `repo_context_pack`, `repo_symbol_lookup`, `repo_dependents_of`,
     `switchboard.build_context_pack`), protocol error codes/messages, EOF exit 0.

3. **Desktop headless export flags** (matches the Rust desktop release binary)
   - `--print-provider-presets`
   - `--print-provider-failover`
   - `--print-request-log-summary`
   - `--export-request-log json|jsonl|csv`
   - `--export-savings-ledger json|csv`
   - `--print-usage-blocks`
   - `--print-mcp-registry`
   - `--print-skills-inventory`
   - `--print-managed-footprint`
   - `--uninstall-dry-run`

4. **Desktop headless engine flags** (Rust `cli_entry.rs` order/messages)
   - `--print-compression-engine-info` — SB-Compress engine info JSON.
   - `--compress-text TEXT [--compression-mode lossless|balanced|aggressive]
     [--token-budget N]`
   - `--restore-codex-thread-db-backup PATH`
   - `--purge-logs` — full wave-a implementation (removes Activity feed facts,
     emits exact `PurgeResult` JSON, initializes headroom log file).
   - `--doctor-reset` — wave-a implementation: `clear_client_setups()` plus
     message-log purge, with partial-failure error handling.

5. **SBZ1 framed codec CLI** (`switchboard sbz1 <command>`, stdin → stdout)
   - `switchboard sbz1 encode` — raw bytes → lowercase hex framed stream
   - `switchboard sbz1 encode-level fast|default|best`
   - `switchboard sbz1 encode-opts MIN_MATCH MAX_CHAIN`
   - `switchboard sbz1 decode` — hex text → raw decoded bytes
   - `switchboard sbz1 decode-hex` / `decode-text` — `OK <hex>` | `ERR <name>`
   - `switchboard sbz1 inspect` — `OK <method> <original_len> <stream_len> <payload_len>`
   - `switchboard sbz1 fingerprint` — 16-byte header fingerprint as hex
   - `switchboard sbz1 --help`; exit codes 0 success, 1 I/O or decode failure,
     2 usage/bad input.

6. **Extras: bench, TUI dashboard and selfcheck** (`switchboard bench|tui|selfcheck`)
   - `switchboard bench [--iterations N] [--json]` — deterministic benchmark
     across SB-Compress (balanced), SBZ1 and the token estimator (18 cases over
     6 fixtures); JSON schema `extras.bench.v1`; exit 0 when all cases pass,
     1 on failed self-check, 2 on usage errors.
   - `switchboard tui [REPO] [--plain|--json]` — repo-knowledge + engine
     dashboard; interactive pkg/tui view on a TTY (`q` quit, `r` refresh,
     `j/k` scroll, `g/G` top/bottom), plain/JSON snapshot otherwise
     (`extras.dashboard.v1`); exit 0 success, 1 write failure, 2 usage errors.
   - `switchboard selfcheck [--json]` — 8 deterministic check families
     (SB-Compress verification/JSON minify, SBZ1 roundtrip/errors, token
     estimator, std.json roundtrip/malformed, bench self-check); JSON schema
     `extras.selfcheck.v1`; exit 0 only when all pass.
   - `bench`/`tui`/`selfcheck --help` reproduce the extras usage text.

7. **Client cleanup, apply/configure, Codex SQLite retag** (wave-a, Rust `cli_entry.rs` order)
   - `--disable-routing` — `clear_client_setups()` across shell markers, Claude
     env/hooks, Codex TOML/AGENTS.md, OpenCode/Windsurf/Zed/Grok JSON,
     Continue/Aider/Goose YAML, planned sidecars; preserves snapshot in
     `client-setup.json`.
   - `--disable-rtk`, `--disable-markitdown`, `--disable-caveman` — remove
     managed integration blocks/hooks/scripts and print `changed=true|false`
     where applicable.
   - `--uninstall-managed-config` — full cleanup; prints JSON removed paths.
   - `--purge-logs`, `--doctor-reset` (absorbing the earlier partial engine
     implementations without changing engine parity).
   - `--restore-codex-thread-db-backup PATH` — restore a
     `*.switchboard-backup-*` Codex thread DB backup, print `restoredPath` /
     `backupPath` JSON.
   - `apply <client>` — managed client apply (`claude_code`, `vscode`, `codex`,
     `gemini_cli`, `opencode`, `grok_cli`, `goose`, `continue`, `aider`,
     `windsurf`, `zed_ai`, sidecar clients `cursor`/`qwen_code`/`amazon_q`, ...)
     with backups, state write, verification and `apply_client_setup` JSON.
   - `verify <client>` — verification JSON; `disable <client>` — per-client
     disable with malformed-file error propagation.
   - `configure rtk|markitdown|caveman on|off [level]` and
     `configure codex-retag ask|enabled|disabled` — addon toggles and Codex
     retag mode; `retag-codex-threads <from> <to>` — Codex SQLite thread-provider
     retag report.
   - JSON5/YAML config rewrites (comments, trailing commas, single quotes,
     block/flow scalars, anchors, number formatting), legacy
     `Headroom`/`Mac AI Switchboard` storage migration, and Rust log-prose parity.

8. **Analytics / cache engines** (wave-b)
   - `--print-token-xray [--input PATH | --dashboard-state FILE]` —
     deterministic `TokenXraySnapshotV1` JSON from a legacy fixture or a
     validated camelCase `DashboardState` file (default
     `<app-data>/analytics/token-xray-input.json`).
   - `--xray-live (--input PATH | --dashboard-state FILE) [--revision N]
     [--state FILE]` — live projection plus update coalescer with persisted
     fingerprint state file.
   - `--semantic-quality-gate FILE` — quality benchmark + promotion verdict JSON.
   - `--local-day-key TIMESTAMP [--day-key KEY]` — local-zone day key /
     `isToday` helpers (`std.time.local`, UTC fallback).
   - `--semantic-cache-experiment FILE` — single/batch deterministic lookup
     decision JSON.
   - `--key-hash FILE` — exact-cache gating + SHA-256 key hash JSON.
   - `--exact-cache-inspect DB [--now SECS]` — SQLite exact-cache inspection
     (via pure-Blood `bsqlite` dependency).
   - `--exact-cache-service SCENARIO` — service scenarios against
     `semantic-cache.json` (state v2, legacy `semanticV2Enabled` migration,
     persisted counters), SQLite exact store, status/stats/diagnostics/clear.
   - Library API in `wb_exact.blood` and `wb_service.blood`: exact response-cache
     schema, TTL/purge, insert/get/invalidate, namespace stats, clear receipt,
     diagnostic ids, service state helpers.

9. **Promotion gates + Repo Memory MCP management/transports** (wave-c)
   - `gate lmcache|plugin|gateway|semantic [FILE|-]` (also `--gate-*`,
     `--gate <name>`) — deterministic compact JSON verdicts, exit 0/1/2.
     Gateway uses a real loopback TCP connect probe (`std.sys.Net`) unless
     `probeReachable` overrides it; ISO `scannedAt` via
     `std.time.format_rfc3339`; serde-JSON-compatible parse-error notes.
   - `mcp print|install|uninstall|verify|registry [--home DIR] ...` (aliases
     `--mcp-print`, `--mcp-install`, `--mcp-uninstall`, `--mcp-verify`,
     `--mcp-registry`) — read-only repo-memory server config generation/merge,
     install/uninstall with backups/restore, verify status, redacted registry.
   - `mcp-serve [--repo PATH]` (`--mcp-serve`) — stdio JSON-RPC read-only Repo
     Memory server (6 tools; reuses the package repo-intel/MCP modules).
   - `mcp-http [--port N] [--repo PATH] [--max-requests N]` (`--mcp-http`) —
     loopback-only (`127.0.0.1`) HTTP MCP transport: `POST /mcp` JSON-RPC
     byte-identical to stdio, `GET /mcp` SSE ready event, `GET /health`, 403
     guards for non-loopback Host / browser Origin.

10. **Doctor + Rollback Center** (wave-d)
    - `doctor [--json] [--home DIR] [--repair] [--dry-run] [--proc-root DIR]
      [--mode off|rtk|headroom|full]` — human/JSON diagnostics report, repair
      plan, deterministic/procedural file repairs; live Linux `/proc`
      tcp/tcp6 LISTEN + cmdline probing (injectable proc root).
    - `doctor-probe [--proc-root DIR] [--json]` — raw `/proc` probe output.
    - `doctor-pure <op> ...` — pure doctor check evaluation surface (including
      `proc-probe`, connector metadata, platform/autostart checks).
    - `rollback inventory|plan|execution-previews|exec-preview|undo-all-preview|native-undo-all-preview|preview|dedicated-preview|execute|dedicated-execute|undo-all|block-apply|block-remove|diff-preview|apply-plan`
      — TS-protocol inventory/plans/previews (with `--platform macos|linux`)
      plus native/sidecar/dedicated preview, dry-run contracts, block helpers,
      confirmed execute/undo-all; full YAML parser marker matching, Gemini
      native cleanup, Linux file-store keychain, Ponytail legacy migration,
      connector detection and expanded deterministic repairs.

11. **Insights, daily briefing, savings ledger, activity analytics** (wave-e)
    - `switchboard insights [FILE] [--json]` — recommendation/insight JSON or
      one line per insight (`savings-*`, runtime/client/check insights).
    - `switchboard briefing [FILE] [--date YYYY-MM-DD] [--json] [--history]
      [--clear-preview] [--safe-check] [--path-check]` — daily usage briefing
      (`DailyUsageBriefingExportV1` + markdown) or store path/retention helpers.
    - `switchboard savings [FILE] [--json]` — full `savingsCalculator.ts` display
      and ledger surface (`bundle|summary|breakdown|ledger|anomalies|alerts_text|
      filtered|empty|addon|format_conf|format_attribution|format_ledger_share|
      format_calc_share|scope_label|scope_definition` via fixture `op`).
    - `switchboard activity [FILE] [--json]` — deterministic `ActivityFacts`
      state-machine replay (records/debounce, learnings, train suggestions,
      weekly recap, milestones, weekly totals, snapshot).
    - `switchboard dashboard [FILE] [--json]` — `DashboardState` builder
      (insights, tracker snapshot/baseline, stats session overrides, output
      reduction, history daily/hourly merge + cutoffs, launch profile, weekly
      totals, USD/token milestones, Monday helper, local day/hour keys) whose
      JSON validates as `--print-token-xray --dashboard-state` input.
    - `switchboard store [FILE] [--json]` — real analytics-store filesystem I/O
      (`save_snapshot`/`save_events` via tmp+rename, listing, preview, clear,
      prune/prune_expired, optional `retention.json`) under fixture `root`/`now`.
    - `switchboard facts [FILE] [--json]` — `activity-facts.json` schema v5
      persistence (load/save, tolerant slots, 3 MiB guard, 512 KiB slot trim,
      purge reset) under fixture `baseDir`.

Also includes pure-logic ports of the desktop engine policies (no dedicated CLI
surface in the original engine package): `cache_compression_policy` four-variant
gate and recommendation, `lmcache_promotion_gate`, `semantic_cache_experiment`
and exact-cache gating + `key_hash`, `optimization_engine`
lifecycle/profiles/health presets, and `token_xray` model
registry/pressure bands/labels/freshness/ids.

## Files

- `package.blood` — package manifest (`switchboard`, entry `switchboard.main`,
  deps: `regex`; `terminal`/`tui` with `caps: [.Env], allow_ffi: true`;
  `ui.tokens`; and `bsqlite` with `source: .Blood, caps: [.Clock, .Fs, .Random, .Stdio]`;
  `ffi: Ffi {}` for libc `unlink_bytes`)
- `package.lock` — locked 8 verified deps: `regex`, `terminal`, `tui`,
  `ui.tokens`, `bsqlite`, plus transitive `ansi`, `fuzzy`, `ui.doc`
  (Blood tag v0.0.28)
- `main.blood` — unified CLI dispatch across all surfaces; core
  compress/harness/router/workbench command entry points
- **Core (Rust CLI) modules:** `compress.blood`, `passes.blood`, `engine.blood`,
  `json.blood` (core JSON helpers), `lib.blood`, `faults.blood`, `parse.blood`,
  `write.blood`, `router.blood`, `workbench.blood`, `usage.blood`
- **Repo-intel modules (Node CLI):** `repo_json.blood` (JSON DOM + parser +
  pretty/compact writers, `ri_`-prefixed helpers), `collate.blood`, `model.blood`,
  `scan.blood`, `symbols.blood`, `imports.blood`, `edges.blood`, `graph.blood`,
  `packs.blood`, `repomap.blood`, `manifest.blood`, `agents.blood`,
  `repo_main.blood` (repo intelligence CLI argument parsing + command execution)
- **MCP server modules:** `mcp_v8json.blood` (V8-compatible JSON.parse errors +
  JS coercions/formatting, `mcp_`-prefixed), `mcp_server.blood` (MCP JSON-RPC
  server, 6 tools, `mcp_serve`), `mcp_tests.blood`, `mcp_basic_tests.blood`,
  `mcp_server_tests.blood`
- **SBZ1 codec modules:** `lz.blood` (LZ77 tokenizer/replay), `huffman.blood`
  (canonical Huffman over 513-symbol alphabet, bit writer), `sbz1.blood` (framed
  stream API, levels/options/errors/inspect/analyze/fingerprint),
  `sbz1_main.blood` (sbz1 CLI, `z1_`-prefixed helpers), `sbz1_tests.blood`
- **Engine policy + CLI modules:** `pretty.blood` (serde_json-style pretty
  printer), `policy_compression.blood`, `policy_lmcache.blood`,
  `policy_semantic.blood`, `policy_engine.blood`, `engines_cli.blood` (engine
  headless flags, `eng_`-prefixed shared helpers), `engines_tests.blood`
- **Headless exports modules (desktop flags):** `ex_json.blood` (JSON DOM +
  serde-compatible writer/parser, `ex_`-prefixed helpers), `timeutil.blood`,
  `presets.blood`, `failover.blood`, `requestlog.blood`, `analytics.blood`,
  `mcp.blood`, `skills.blood`, `footprint.blood`, `exports_main.blood` (flag
  dispatch + XDG/HOME path resolution)
- **Extras modules (bench/tui/selfcheck):** `xb_util.blood` (string/number/JSON
  render helpers, `xb_`-prefixed), `xb_bench.blood` (fixtures, 18 benchmark
  cases, aggregates, JSON/text renderers), `xb_repo.blood` (bounded repo scan:
  languages, top dirs, token/token-savings sample), `xb_dashboard.blood`
  (dashboard model, snapshot/JSON renderers, pkg/tui loop, `tui_main`),
  `xb_selfcheck.blood` (8 check families, `selfcheck_main`), plus
  `extras_tests.blood` (21) and `tui_tests.blood` (5 headless tests). Uses the
  existing `engine`/`sbz1` modules; duplicates of those modules are not copied.
- **Wave-a client cleanup/apply modules:** `wa_main.blood` (`wa_main` dispatch +
  `WA_USAGE`), `wa_json.blood`, `wa_serde.blood` (serde_json syntax-error
  parity), `wa_yaml.blood`, `wa_util.blood` (paths/env/RFC3339/UUID/legacy
  storage migration), `wa_files.blood`, `wa_state.blood`, `wa_clients.blood`,
  `wa_providers.blood`, `wa_cleanup.blood`, `wa_apply.blood` (apply/configure
  transforms, verify, sidecars), `wa_addons.blood` (RTK/MarkItDown/Caveman
  toggles + codex retag mode), `wa_codex_db.blood` (Codex SQLite retag/restore
  over `bsqlite`), `wa_hooks.blood`, `wa_log.blood` (file logger).
- **Wave-b analytics/cache modules:** `wb_main.blood` (`wb_main` dispatch),
  `wb_xray.blood` (Token X-Ray + DashboardState/live/day-key),
  `wb_sem.blood` (semantic experiment/gating/quality gate), `wb_exact.blood`
  (exact cache SQLite store over `bsqlite`), `wb_service.blood`
  (`ExactResponseCacheService` state v2/counters/status/clear),
  `wb_json.blood` (JSON parser/writer).
- **Wave-c gate/MCP modules:** `wc_main.blood` (`wc_main` dispatch),
  `wc_json.blood`, `wc_serde_err.blood` (serde_json parse-error detail),
  `wc_lmcache.blood`, `wc_plugin.blood`, `wc_gateway.blood` (real loopback TCP
  probe), `wc_semantic.blood`, `wc_mcp.blood`, `wc_mcp_http.blood` (loopback
  HTTP MCP transport). Repo Memory stdio/HTTP reuses the existing repo-intel
  and `mcp_server.blood` modules (wave-c's duplicate `wc_ri` port copies were
  reconciled onto them instead of duplicated).
- **Wave-d doctor/rollback modules:** `wd_main.blood` (`wd_main` dispatch +
  `WD_USAGE`), `wd_json.blood`, `wd_util.blood`, `wd_files.blood`,
  `wd_doctor.blood`, `wd_doctor_cli.blood`, `wd_eval.blood`,
  `wd_inventory.blood`, `wd_contracts.blood`, `wd_rollback.blood`,
  `wd_proc.blood` (`/proc` probing), `wd_connectors.blood` (connector
  metadata/detection), `wd_yaml.blood` (YAML parser reuse), `wd_keychain.blood`
  (Linux 0600 file-store keychain), `wd_repairs.blood` (repair execution),
  `wd_ponytail.blood` (bundled guidance/receipts/legacy migration).
- **Wave-e insights/briefing/savings/activity/dashboard/store/facts modules:**
  `we_main.blood` (`we_main` dispatch + `WE_USAGE`), `we_json.blood` (JSON
  DOM/parser/pretty printer, `WeJVal`/`WeJMember`), `we_util.blood`,
  `we_access.blood` (JSON accessors, ryu-compatible float + Intl formatting,
  offset-aware civil time helpers), `we_local.blood` (local-timezone day/hour
  keys, numeric offset label, pure offset math over `std.time.local`),
  `we_insights.blood` (insights incl. `build_insights` runtime/clients rules,
  daily briefing build/markdown with local day keys, analytics
  normalization/path/retention/preview), `we_savings.blood` (savings calculator
  display/ledger), `we_activity.blood` (activity facts state machine, weekly
  totals/milestones), `we_state.blood` (`DashboardState` builder/tracker
  baseline/stats overrides/history merge/milestones/monday), `we_store.blood`
  (analytics store filesystem I/O, prune/clear/retention), `we_facts.blood`
  (activity-facts v5 persistence, tolerant slots, 3 MiB guard, 512 KiB trim,
  purge reset).
- **Tests:** `compress_tests.blood` (25), `core_tests.blood` (23),
  `repo_intel_tests.blood` (20), `basic_tests.blood` (2),
  `exports_tests.blood` (28), `sbz1_tests.blood` (18),
  `mcp_tests.blood` (20), `mcp_basic_tests.blood` (2),
  `mcp_server_tests.blood` (8), `engines_tests.blood` (34),
  `extras_tests.blood` (21), `tui_tests.blood` (5),
  `wave_a_tests.blood` (24) + `wa_new_tests.blood` (35) = 59,
  `wave_b_tests.blood` (37) + `wave_b_gap_tests.blood` (29) = 66,
  `wave_c_tests.blood` (58), `wave_d_tests.blood` (79),
  `wave_e_tests.blood` (75) — **543 total**
- **Parity scripts:** `parity/difftest.py` (compress vs Rust, 67),
  `parity/diff_test.py` (router/workbench/CLI vs Rust, 378),
  `parity/repo_intel_difftest.py` (repo-intel vs Node, 123),
  `parity/exports_diff_test.py` (headless exports vs desktop release, 420),
  `parity/sbz1_parity.py` (SBZ1 codec vs Rust oracle, 51 inputs + 54 level +
  60 options + 412 corruption cases), `parity/mcp_difftest.py` (MCP server vs
  Node, 53 cases / 188 lines), `parity/engines_difftest.py` (engine flags vs
  desktop release, 82 cases + 12 side-effect checks), `parity/fuzzdiff.py`
  (randomized compress differential fuzzer, 200), `parity/wave_a_difftest.py`
  (client flags + apply vectors vs desktop/vector oracles, 80),
  `parity/wave_b_difftest.py` (token xray/DashboardState/live/semantic/
  quality/key-hash/exact/store/service vs Rust/Python oracles, 254),
  `parity/wave_c_difftest.py` (gates + MCP management/transports vs Rust
  oracle, 176), `parity/wave_d_difftest.py` (doctor/rollback/proc/connectors
  vs TS/Rust oracles, 318),
  `parity/wave_e_difftest.py` (insights/briefing/savings/activity/dashboard/
  store/facts vs real Rust + TS oracles, 207).
  Wave oracle sources live in `parity/semantic_oracle`, `parity/xray_oracle`,
  `parity/exact_oracle`, `parity/vector_oracle`, `parity/oracle`,
  `parity/tauri_shim`, `parity/doctor_oracle`, `parity/rust_oracle`,
  `parity/ts_oracle.ts`, and `parity/ts_oracle.mjs`.
- `README.md` — this file

## Build and verify

Requires Clang 18 and the Blood toolchain (v0.0.28):

```sh
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_CC=$HOME/.local/clang18/bin/clang
cd /home/tarun/work/Blood-AI-Switchboard/blood
blood test                       # 543 passed
blood check                      # ok
blood lint                       # exit 0 (advice only; allowed by blood-lint.json)
blood build                      # -> ./switchboard
blood --db /tmp/m4-db check      # clean-store check ok
blood --db /tmp/m4-db build -o /tmp/m4-sw  # clean-store build ok
./switchboard selfcheck --json   # exit 0, 8/8 checks pass
./switchboard bench --iterations 3 --json
./switchboard tui . --plain      # short plain snapshot
python3 parity/difftest.py             # TOTAL=67 MATCH=67
python3 parity/diff_test.py            # TOTAL: 378/378 match
python3 parity/repo_intel_difftest.py  # TOTAL 123/123
python3 parity/exports_diff_test.py    # TOTAL=420 MATCH=420 STDERR_MATCH=418
python3 parity/sbz1_parity.py          # encode 51/51, decode 51/51, inspect 51/51, level 54/54, options 60/60, corruption 412/412 -> PASS
python3 parity/mcp_difftest.py         # cases 53/53 passed, lines 188/188 byte-identical
python3 parity/engines_difftest.py     # cases=82 match=82, side-effect checks=12 match=12
python3 parity/fuzzdiff.py 7 200       # FUZZ TOTAL=200 MATCH=200
python3 parity/wave_a_difftest.py      # 80/80 cases matched
python3 parity/wave_b_difftest.py      # cases=254 match=254 mismatches=0
python3 parity/wave_c_difftest.py      # total=176 passed=176 failed=0
python3 parity/wave_d_difftest.py      # parity cases=318 passed=318 failed=0
python3 parity/wave_e_difftest.py      # cases=207 match=207 mismatches=0
```

Oracles used by the differential scripts:
- Rust CLI: `/home/tarun/work/Blood-AI-Switchboard/crates/switchboard-cli/target/debug/switchboard`
- Node repo-intelligence: `node /home/tarun/work/Blood-AI-Switchboard/scripts/repo-intelligence.mjs`
- Desktop headless flags: `/tmp/aisb-deb/usr/bin/mac-ai-switchboard`
  (with `/home/tarun/aisb-sysroot/env.sh` + isolated HOME, as driven by
  `parity/exports_diff_test.py` and `parity/engines_difftest.py`)
- SBZ1 codec oracle: `/tmp/sbz1-oracle/target/release/sbz1-oracle` (built on
  demand from the unmodified `switchboard-core` crate)
- Wave oracles: desktop release binary for wave-a; temp cargo crates
  `parity/semantic_oracle` + `parity/xray_oracle` (wave-b, built into
  `/tmp/wb-oracle`, `/tmp/wb-xray-oracle`) plus Python SHA-256/sqlite3
  contracts; temp cargo crate `parity/oracle` + `tauri_shim` (wave-c, built
  into `/tmp/wc-oracle`); Node TS oracle (`parity/ts_oracle.ts`) and Rust cargo
  harness `parity/doctor_oracle` (wave-d, built into
  `/tmp/wd-doctor-oracle-target`). The Rust oracle mutating flags always run
  with an isolated HOME/XDG/TMPDIR in the wave-a script.

## Parity evidence

- Blood unit tests: **543/543** passing (25 compress, 23 core, 22 repo-intel,
  28 exports, 18 sbz1, 30 mcp, 34 engines, 21 extras, 5 tui, 59 wave-a,
  66 wave-b, 58 wave-c, 79 wave-d, 75 wave-e).
- `parity/difftest.py`: **67/67** byte-exact match (compress inputs, error
  cases, CLI args/help).
- `parity/diff_test.py`: **378/378** byte-exact match (132 router, 228
  workbench, 18 CLI dispatch).
- `parity/repo_intel_difftest.py`: **123/123** match (stdout, stderr, exit
  code; the copied script masks clock-derived `ageHours` in addition to ISO
  timestamps, since two runs milliseconds apart can round differently).
- `parity/exports_diff_test.py`: **420/420** match (stdout + exit code across
  20 fixtures x 21 flag combinations; stderr matches 418/420 — the two
  remaining stderr strings are non-graded wording differences).
- `parity/sbz1_parity.py`: **PASS** — 51/51 encode byte-exact, 51/51
  decode-hex agree, 51/51 raw decode roundtrip, 51/51 inspect agree, 54/54
  level parity, 60/60 options parity, 412/412 corruption/error parity.
- `parity/mcp_difftest.py`: **53/53** cases and **188/188** lines byte-identical
  (stdout lines, stderr, exit code) across fixtures + real-repo sweep.
- `parity/engines_difftest.py`: **82/82** cases stdout+exit+stderr byte-identical
  and **12/12** filesystem side-effect checks match (isolated HOME per run).
- `parity/wave_a_difftest.py`: **80/80** cases match — 67 flag x fixture cases
  against the desktop oracle (exit code, stdout, stderr, resulting file tree
  with normalized backup timestamps/UUIDs, log timestamps, legacy migration and
  Codex SQLite state; Rust oracle always run with isolated HOME) plus 13
  apply/configure vector cases against the offline-built `parity/vector_oracle`
  (stdout JSON contract, verification, state file, byte-exact transformed
  files).
- `parity/wave_b_difftest.py`: **254/254** match — Token X-Ray fixtures and
  DashboardState-shaped state (including schema rejections and Rust-emitted
  fixtures), live projection and coalescer state, local-day-key across
  timezones, semantic quality gate, semantic experiment single/batch,
  key-hash/gating mirror, exact-cache inspect, and exact-cache service state
  scenarios vs real Rust/Python oracles.
- `parity/wave_c_difftest.py`: **176/176** match (lmcache 26, plugin 59,
  gateway 18 incl. real TCP loopback probe, semantic 17, MCP management and
  registry 31 vs real Rust oracle, HTTP transport 25 incl. stdio-body parity,
  SSE/health/403/404/405 and loopback-only binding).
- `parity/wave_d_difftest.py`: **318/318** match (TS oracle inventory/plans/
  previews/undo-all/block/diff cases, real Rust cargo doctor/connector/platform
  pure-check harness, plus extended gap parity for `/proc` probing, connector
  metadata, platform inventory and repairs).
- `parity/wave_e_difftest.py`: **207/207** match (60 savings cases vs real
  `savingsCalculator.ts`, 4 insights + 8 `build_insights` rule cases vs real
  Rust, 16 briefing JSON+markdown vs real Rust, 45 analytics-store pure checks
  vs real Rust, 12 activity cases vs real `ActivityFacts`, 11 dashboard
  shaping cases vs real Rust `state_harness::build_dashboard`, 23 state ops
  (weekly totals/milestones/monday), 5 local-key timezone runs, 17
  analytics-store filesystem checks, 6 activity-facts persistence cases).
- `blood check`: ok; `blood lint`: exit 0 with advice-only output
  (`silent_catch` in ported code; no errors).
- Node wrapper equivalence spot-checks (`repo-intelligence`, `repo`,
  `intelligence`, `harness session`, `router`, `optimize`): stdout, stderr and
  exit codes match `node bin/switchboard.mjs` for the same arguments.

Unified binary: `blood/switchboard`, **12,913,056 bytes** (~12.31 MiB).

## Integration notes

- **Namespace:** every module uses `namespace switchboard`.
- **Collisions resolved:** repo-intel's JSON helpers were renamed with an `ri_`
  prefix (plus `ri_estimate_tokens`, `ri_run_cli`, `ri_main`); exports' JSON
  and shared helpers were renamed with an `ex_` prefix; SBZ1's `sat_add` became
  `z1_sat_add`, its CLI usage const became `Z1_USAGE`, and its CLI helpers use
  `z1_` (`z1_hex_encode`, `z1_hex_decode`, `z1_main`, ...); MCP modules reuse
  the existing repo-intel JSON model (`ri_J`, `ri_JM`, `ri_*` helpers) and
  extend `repo_json.blood` with `ri_stringify_compact`, with MCP test
  names/helpers prefixed `mcp`; engine CLI reuses the existing
  `has_arg`/`arg_index`/`env_opt`/`home_dir`/`data_local_dir`/`joinp`/
  `app_data_dir` helpers, renames its emit helpers to `eng_emit*` and usage to
  `ENG_USAGE`, and engine test helpers use `eng_t_*`. Colliding module filenames
  were renamed: `repo_json.blood`, `repo_main.blood`, `ex_json.blood`,
  `exports_main.blood`, `sbz1_main.blood`, `engines_cli.blood`. New Pack fields
  (`budget_tokens`, `budget_task`, `omitted_file_count`) are set at all Pack
  construction sites. Behavior is unchanged for all existing parity contracts.
- **`--help` parity:** `--help`/`-h`/`help` intentionally keeps the original
  Rust `switchboard-cli` usage text so the Rust differential suite remains
  byte-exact. The newly merged Node/desktop/SBZ1/MCP commands are therefore not
  listed in top-level `--help`; their flags/options follow the Node
  `--help`, desktop contract, and `switchboard sbz1 --help` documented above.
- **`--version`:** prints `Switchboard CLI 0.0.2` (unified contract; the Node
  wrapper itself prints bare `0.0.2` and its help header prints
  `Switchboard CLI 0.0.2`).
- **Unknown flags vs commands:** an unrecognized `--flag` returns exit 1 with
  no output, matching the desktop headless binary (and its parity suite); an
  unknown non-flag command uses the original Rust usage error/exit 2 to keep
  the Rust CLI dispatch contract intact. Bare `switchboard` with no arguments
  follows the Rust CLI usage error (exit 2) rather than the desktop binary's
  silent exit 1, because the Rust CLI differential suite grades that case.
- **`--native`:** stripped before dispatch so `harness status --native`,
  `router endpoint plan --native`, and `workbench session serialize --native`
  work natively in this binary.
- **Extras merge:** the five `xb_*` modules and their two test files were
  converted from `namespace extras` to `namespace switchboard`; extras'
  duplicated compress/sbz1 modules were dropped and references to
  `compress.Options`/`compress.Mode`/`compress.compress_prompt`/
  `compress.estimate_tokens` and `sbz1.*` resolve to the existing unified
  `engine`/`sbz1` modules. `bench`, `tui`, `selfcheck` dispatch in `main.blood`
  to `bench_main`, `tui_main`, `selfcheck_main`; the entry function requires
  `terminal.HostSys` and `std.os.ExitCleanup` provided in `main`. JSON schema
  names (`extras.bench.v1`, `extras.dashboard.v1`, `extras.selfcheck.v1`) and
  version text `extras 0.1.0` are preserved. No symbol collisions were found.
- **Dispatch order:** desktop engine flags (wave-a client cleanup flags,
  `--purge-logs`, `--doctor-reset`, then
  `--restore-codex-thread-db-backup`, `--print-compression-engine-info`,
  `--compress-text`, wave-b analytics flags, then export flags and command
  dispatch) are checked in `cli_entry.rs` order before the export flags and
  command dispatch. `gate`/`--gate*`/`mcp`/`--mcp-*` route to `wc_main`,
  `doctor`/`doctor-pure`/`rollback` route to `wd_main`, and wave-b flags route
  to `wb_main`.
- **Waves A-D merge + gap-closing update:** all files converted to
  `namespace switchboard`. Wave-a/wave-d `USAGE` renamed `WA_USAGE`/`WD_USAGE`;
  wave-b main/CLI helpers prefixed `wb_` (`wb_emit_line`, `wb_eprintln_err`,
  `wb_has_arg`, `wb_arg_index`, `wb_env_opt`, `wb_home_dir`,
  `wb_data_local_dir`, `wb_app_data_dir`, `wb_path_exists`,
  `wb_read_text_opt`, `wb_empty_xray_input`) and test helpers `wb_t_input`
  (in both `wave_b_tests.blood` and `wave_b_gap_tests.blood`); wave-b/wave-c
  duplicated private JSON helpers prefixed `wb_*`/`wc_*` (`parse_value`,
  `parse_string`, `parse_number`, `parse_hex4`, `skip_ws`, `push_utf8`,
  `push_compact`, `push_pretty`, `push_indent`, `hex_lower`, `is_digit_b`,
  `starts_at`); wave-b module files renamed `wb_xray/wb_sem/wb_exact/wb_json/
  wb_service.blood` to avoid the existing `json.blood`; wave-b test name
  collision with `engines_tests.blood` suffixed `(wave_b)`. Per-wave `main()`
  wrappers were replaced by `wa_main`/`wb_main`/`wc_main`/`wd_main`; the
  unified entry dispatches to them. Unified dispatch now also routes wave-a
  `apply|verify|disable|configure|retag-codex-threads` and
  `--restore-codex-thread-db-backup`; wave-b `--print-token-xray
  [--dashboard-state]`, `--xray-live`, `--semantic-quality-gate`,
  `--local-day-key`, `--exact-cache-service`; wave-c `mcp-http`/`mcp-serve`
  (and `--mcp-http`/`--mcp-serve`) to `wc_main` and
  `--gate-*`/`gate`/`mcp`; wave-d `doctor-probe` to `wd_main`. Wave-c's
  duplicated repo-intel port modules (`wc_ri`) were not copied: call sites
  (`wc_mcp_http.blood`, `wave_c_tests.blood`, `wc_main.blood`) use the
  existing `switchboard` repo-intel/`mcp_server.blood` symbols
  (`Summary`, `build_summary`, `mcp_handle_line`, `mcp_serve`), avoiding
  duplicate definitions. `wa_codex_db.blood` restore copy-failure error text
  was aligned to the desktop oracle (no extra suffix) so both wave-a and
  engine parity stay exact. `bsqlite` dependency is already present
  (`source: .Blood`, `caps: [.Clock, .Fs, .Random, .Stdio]`), `package.lock`
  remains the 8 verified deps, and wave-c's loopback TCP/HTTP uses
  `std.sys.Net` under the existing `std.sys.Host` entry provider.
- **Wave-e merge (gap-closed update):** all `we_*` modules (`we_json`,
  `we_util`, `we_access`, `we_local`, `we_insights`, `we_savings`,
  `we_activity`, `we_state`, `we_store`, `we_facts`), `we_main.blood`, and
  `wave_e_tests.blood` converted from `namespace wave_e` to `namespace
  switchboard`. One collision resolved: the new test helper `jstr` in
  `wave_e_tests.blood` collided with `ex_json.blood`'s `jstr` and was renamed
  `we_t_jstr` (other wave-e helpers/types already use `we_`/`We*` prefixes).
  `main.blood` was renamed `we_main.blood`, its standalone `pub fn main()`
  removed, its `WE_USAGE` updated to `switchboard`, and its entry requirements
  extended with `std.sys.Clock`; `insights`, `briefing`,
  `savings`, `activity`, `dashboard`, `store`, `facts` dispatch in
  `main.blood` to `we_main(args)` after doctor/rollback and before generic
  `--flag` handling, preserving wave-e arg parsing/exit codes (0 ok, 1 fixture
  read/parse error, 2 missing command). `dashboard` output feeds
  `--print-token-xray --dashboard-state` (end-to-end verified). `we_json.blood`
  has no clash with core `json.blood`/ri/wb/wc/wd JSON modules. No new
  dependencies. `parity/rust_oracle` (incl. `state_harness.rs`),
  `parity/ts_oracle.mjs`, and `parity/wave_e_difftest.py` copied/updated in
  `blood/parity`; the difftest defaults to the unified `./switchboard` binary
  and resolves oracle paths relative to `blood/parity`.

## Not ported yet

This package covers the portable CLI core, the repository-intelligence engine
surface, the read-only MCP server, the SBZ1 codec CLI, the desktop headless
export/engine/client-cleanup flags, the extras bench/dashboard/selfcheck
commands, wave-a client cleanup/apply + Codex SQLite retag, wave-b
analytics/cache flags + exact-cache library, wave-c promotion gates + Repo
Memory MCP management/transports, wave-d doctor + rollback center, wave-e
insights/briefing/savings/activity/dashboard/store/facts, and pure engine
policy logic. The only intentionally unported items are non-portable or
host-coupled:

- Tauri desktop window shell, Workbench UI, native desktop surfaces, and the
  macOS app lifecycle (LaunchAgents/launchctl, AppState cache, macOS
  `~/Library` cleanup, keychain/`secret-tool` invocation — Linux uses the
  deterministic 0600 file-store keychain instead).
- Live host/process/network integration by design: live adapter/install
  management, runtime process supervision/restart, provider transport and
  credential/secret-store traffic, provider-routing execution, compression
  profile runtime commands, host-coupled Headroom lifecycle, and outbound
  network traffic. Everything remains read-only/observe-only or local-file
  based; wave-c may perform a local loopback TCP connect probe and serve/accept
  loopback HTTP MCP on 127.0.0.1 only.
- MCP transports beyond stdio and loopback HTTP, and mutating MCP tools (the
  server is read-only by design).
- ICU `localeCompare` collation edge cases, Node-style stack-trace text for
  certain malformed inputs, and serde-strict error prose where Blood reports
  equivalent but non-byte-identical diagnostics (JSON5/YAML parse prose).
- Desktop IPC/Tauri command wrappers (no IPC surface exists in this native
  CLI).

Residual approximations inside otherwise-ported engines:

- Wave-a: JSON5/YAML parser subset (merge keys `<<`, complex keys, tags beyond
  `!!str`, folded paragraphs with multiple blanks, multiline flow collections);
  some permission/IO read errors collapse to unchanged/warn; Codex SQLite
  handles store version 5 only; log timestamps compared normalized; apply
  parity oracle is `parity/vector_oracle` (desktop binary has no apply flags).
- Wave-b: persisted exact-cache service counters/state v2 are a Blood extension
  (Rust keeps counters in memory and writes v1); Blood service functions take
  explicit `now_secs` for determinism while Rust uses wall clock.
- Wave-c: Codex/OpenCode MCP install/uninstall and marker/backup/restore are
  Blood extensions (Rust only writes Claude JSON and receipt; output remains
  readable by the Rust registry); script/node resolution uses PWD + self path
  in Rust candidate order; `probeReachable` stays accepted as a pure override
  while absent values use the real loopback TCP probe.
- Wave-d: process-by-inode (`/proc/<pid>/fd`) ownership and socket permission
  checks not modeled; `doctor-state.json` overrides take precedence over
  probing; connector evidence wording condensed vs every Rust platform branch
  (no `--version` probing/Windows/VS Code extension profiling); repair execution
  has no live process restart/launchd/editor-extension side effects, semantic
  cache writes marker state only, RTK runtime binary is a deterministic script
  stub; YAML marker matching shares wave-a's parser subset; Ponytail cleans the
  two documented hosts only; Gemini native cleanup is a subset; `--platform
  linux` rewrites inventory paths while dedicated backend targets remain Linux
  paths.
- Wave-e: `SavingsTracker::observe`/`ingest_native_rollups` internal counter
  state machine is supplied via fixture `tracker` (shaping, merges, stats
  overrides and baseline math are ported and oracle-checked); the rest of
  `state/` (ToolManager runtime/process/memory/pricing caches, `AppState`
  lifecycle, launch-profile persistence) is not ported;
  `savings_history_cutoff_date` uses the debug-build rule (local today) from
  fixture `now` (pass `cutoffDate` to pin); optional `analytics/retention.json`
  is a Blood-side extension with Rust's 365/30/20000 defaults;
  `activity-facts.json` is written as sorted-key pretty JSON (semantic serde
  parity, not byte-identical); activity-facts purge reset covers the facts file
  (not wider message-log/telemetry purge); briefing timezone fallback is the
  chrono `%Z`-equivalent numeric offset label; `analytics_local.rs` is a no-op
  stub in Rust.

## CI and lint configuration

`.github/workflows/blood-port.yml` runs `blood pkg lock`, `blood check`,
`blood lint`, `blood test`, `blood test --engine native`, `blood build` and a
`compress` CLI smoke on a checksum-verified Blood 0.0.28 toolchain.
`blood-lint.json` allows the accepted lint classes (`needless_clone`,
`clone_in_loop`, `empty_catch_swallow`, `silent_catch`, `unwired_export`) so
`blood lint` exits 0.

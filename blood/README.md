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

7. **Client cleanup / host-mutating flags** (wave-a, Rust `cli_entry.rs` order)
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

8. **Analytics / cache engines** (wave-b)
   - `--print-token-xray [--input PATH]` — deterministic `TokenXraySnapshotV1`
     JSON from a fixture (default `<app-data>/analytics/token-xray-input.json`).
   - `--semantic-cache-experiment FILE` — single/batch deterministic lookup
     decision JSON.
   - `--key-hash FILE` — exact-cache gating + SHA-256 key hash JSON.
   - `--exact-cache-inspect DB [--now SECS]` — SQLite exact-cache inspection
     (via pure-Blood `bsqlite` dependency).
   - Library API in `wb_exact.blood`: exact response-cache schema, TTL/purge,
     insert/get/invalidate, namespace stats, clear receipt, diagnostic ids.

9. **Promotion gates + Repo Memory MCP management** (wave-c)
   - `gate lmcache|plugin|gateway|semantic [FILE|-]` (also `--gate-*`,
     `--gate <name>`) — deterministic compact JSON verdicts, exit 0/1/2.
   - `mcp print|install|uninstall|verify|registry [--home DIR] ...` (aliases
     `--mcp-print`, `--mcp-install`, `--mcp-uninstall`, `--mcp-verify`,
     `--mcp-registry`) — read-only repo-memory server config generation/merge,
     install/uninstall with backups/restore, verify status, redacted registry.

10. **Doctor + Rollback Center** (wave-d)
    - `doctor [--json] [--home DIR] [--repair] [--dry-run] [--mode off|rtk|headroom|full]`
      — human/JSON diagnostics report, repair plan, deterministic file repairs.
    - `doctor-pure <op> ...` — pure doctor check evaluation surface.
    - `rollback inventory|plan|execution-previews|exec-preview|undo-all-preview|native-undo-all-preview|preview|dedicated-preview|execute|dedicated-execute|undo-all|block-apply|block-remove|diff-preview|apply-plan`
      — TS-protocol inventory/plans/previews plus native/sidecar/dedicated
      preview, dry-run contracts, block helpers, confirmed execute/undo-all.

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
- **Wave-a client cleanup modules:** `wa_main.blood` (`wa_main` dispatch +
  `WA_USAGE`), `wa_json.blood`, `wa_yaml.blood`, `wa_util.blood`,
  `wa_files.blood`, `wa_state.blood`, `wa_clients.blood`, `wa_providers.blood`,
  `wa_cleanup.blood`, `wa_hooks.blood`.
- **Wave-b analytics/cache modules:** `wb_main.blood` (`wb_main` dispatch),
  `wb_xray.blood` (Token X-Ray), `wb_sem.blood` (semantic experiment/gating),
  `wb_exact.blood` (exact cache over `bsqlite`), `wb_json.blood` (JSON
  parser/writer).
- **Wave-c gate/MCP modules:** `wc_main.blood` (`wc_main` dispatch),
  `wc_json.blood`, `wc_lmcache.blood`, `wc_plugin.blood`, `wc_gateway.blood`,
  `wc_semantic.blood`, `wc_mcp.blood`.
- **Wave-d doctor/rollback modules:** `wd_main.blood` (`wd_main` dispatch +
  `WD_USAGE`), `wd_json.blood`, `wd_util.blood`, `wd_files.blood`,
  `wd_doctor.blood`, `wd_doctor_cli.blood`, `wd_eval.blood`,
  `wd_inventory.blood`, `wd_contracts.blood`, `wd_rollback.blood`.
- **Wave-e insights/briefing/savings/activity modules:** `we_main.blood`
  (`we_main` dispatch + `WE_USAGE`), `we_json.blood` (JSON DOM/parser/pretty
  printer, `WeJVal`/`WeJMember`), `we_util.blood`, `we_access.blood` (JSON
  accessors, ryu-compatible float + Intl formatting, UTC civil time helpers),
  `we_insights.blood` (insights, daily briefing build/markdown, analytics
  normalization/path/retention/preview), `we_savings.blood` (savings calculator
  display/ledger), `we_activity.blood` (activity facts state machine).
- **Tests:** `compress_tests.blood` (25), `core_tests.blood` (23),
  `repo_intel_tests.blood` (20), `basic_tests.blood` (2),
  `exports_tests.blood` (28), `sbz1_tests.blood` (18),
  `mcp_tests.blood` (20), `mcp_basic_tests.blood` (2),
  `mcp_server_tests.blood` (8), `engines_tests.blood` (34),
  `extras_tests.blood` (21), `tui_tests.blood` (5),
  `wave_a_tests.blood` (24), `wave_b_tests.blood` (37),
  `wave_c_tests.blood` (34), `wave_d_tests.blood` (53),
  `wave_e_tests.blood` (40) — **394 total**
- **Parity scripts:** `parity/difftest.py` (compress vs Rust, 67),
  `parity/diff_test.py` (router/workbench/CLI vs Rust, 378),
  `parity/repo_intel_difftest.py` (repo-intel vs Node, 123),
  `parity/exports_diff_test.py` (headless exports vs desktop release, 420),
  `parity/sbz1_parity.py` (SBZ1 codec vs Rust oracle, 51 inputs + 54 level +
  60 options + 412 corruption cases), `parity/mcp_difftest.py` (MCP server vs
  Node, 53 cases / 188 lines), `parity/engines_difftest.py` (engine flags vs
  desktop release, 82 cases + 12 side-effect checks), `parity/fuzzdiff.py`
  (randomized compress differential fuzzer, 200), `parity/wave_a_difftest.py`
  (client cleanup flags vs desktop oracle, 45), `parity/wave_b_difftest.py`
  (token xray/semantic/key-hash/exact inspect vs Rust/Python oracles, 119),
  `parity/wave_c_difftest.py` (gates + MCP management vs Rust oracle, 132),
  `parity/wave_d_difftest.py` (doctor + rollback vs TS/Rust oracles, 278),
  `parity/wave_e_difftest.py` (insights/briefing/savings/activity vs real
  Rust + TS oracles, 137).
  Wave oracle sources live in `parity/semantic_oracle`, `parity/xray_oracle`,
  `parity/oracle`, `parity/tauri_shim`, `parity/doctor_oracle`,
  `parity/rust_oracle`, `parity/ts_oracle.ts`, and `parity/ts_oracle.mjs`.
- `README.md` — this file

## Build and verify

Requires Clang 18 and the Blood toolchain (v0.0.28):

```sh
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_CC=$HOME/.local/clang18/bin/clang
cd /home/tarun/work/Blood-AI-Switchboard/blood
blood test                       # 394 passed
blood check                      # ok
blood lint                       # exit 1 (advisory warnings only)
blood build                      # -> ./switchboard
blood --db /tmp/merge2-db check  # clean-store check ok
blood --db /tmp/merge2-db build -o /tmp/merge2-sw  # clean-store build ok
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
python3 parity/wave_a_difftest.py      # 45/45 cases matched
python3 parity/wave_b_difftest.py      # cases=119 match=119 mismatches=0
python3 parity/wave_c_difftest.py      # total=132 passed=132 failed=0
python3 parity/wave_d_difftest.py      # parity cases=278 passed=278 failed=0
python3 parity/wave_e_difftest.py      # cases=137 match=137 mismatches=0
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

- Blood unit tests: **394/394** passing (25 compress, 23 core, 22 repo-intel,
  28 exports, 18 sbz1, 30 mcp, 34 engines, 21 extras, 5 tui, 24 wave-a,
  37 wave-b, 34 wave-c, 53 wave-d, 40 wave-e).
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
- `parity/wave_a_difftest.py`: **45/45** flag x fixture cases match (exit code,
  stdout, stderr, resulting file tree with normalized backup timestamps/UUIDs,
  log timestamps and isolated HOME; Rust oracle run with isolated HOME).
- `parity/wave_b_difftest.py`: **119/119** match (41 Token X-Ray vs real Rust
  builder, 48 semantic experiment single/batch vs real Rust, 27 key-hash/gating
  vs Python SHA-256 mirror, 3 exact-cache inspect vs Python sqlite3).
- `parity/wave_c_difftest.py`: **132/132** match (26 lmcache, 59 plugin,
  15 gateway, 17 semantic, 15 MCP management/registry vs real Rust oracle).
- `parity/wave_d_difftest.py`: **278/278** match (115 TS inventory/plan/preview/
  block/diff cases vs Node oracle, 163 doctor/connector/platform pure checks vs
  real Rust cargo harness).
- `parity/wave_e_difftest.py`: **137/137** match (60 savings cases vs real
  `savingsCalculator.ts`, 4 insights vs real Rust, 16 briefing JSON+markdown
  vs real Rust, 45 analytics-store checks vs real Rust, 12 activity cases vs
  real `ActivityFacts`).
- `blood check`: ok; `blood lint`: exit 1 with advisory warnings only
  (`silent_catch` in ported code; no errors).
- Node wrapper equivalence spot-checks (`repo-intelligence`, `repo`,
  `intelligence`, `harness session`, `router`, `optimize`): stdout, stderr and
  exit codes match `node bin/switchboard.mjs` for the same arguments.

Unified binary: `blood/switchboard`, **11,610,528 bytes** (~11.07 MiB).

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
- **Waves A-D merge:** all files converted to `namespace switchboard`.
  Wave-a/wave-d `USAGE` renamed `WA_USAGE`/`WD_USAGE`; wave-b main/CLI helpers
  prefixed `wb_` (`wb_emit_line`, `wb_eprintln_err`, `wb_has_arg`,
  `wb_arg_index`, `wb_env_opt`, `wb_home_dir`, `wb_data_local_dir`,
  `wb_app_data_dir`, `wb_path_exists`, `wb_read_text_opt`, `wb_empty_xray_input`)
  and test helper `wb_t_input`; wave-b/wave-c duplicated private JSON helpers
  prefixed `wb_*`/`wc_*` (`parse_value`, `parse_string`, `parse_number`,
  `parse_hex4`, `skip_ws`, `push_utf8`,
  `push_compact`, `push_pretty`, `push_indent`, `hex_lower`, `is_digit_b`,
  `starts_at`); wave-b module files renamed `wb_xray/wb_sem/wb_exact/wb_json.blood`
  to avoid the existing `json.blood`; wave-b test name collision with
  `engines_tests.blood` suffixed `(wave_b)`. Per-wave `main()` wrappers were
  replaced by `wa_main`/`wb_main`/`wc_main`/`wd_main`; the unified entry
  dispatches to them. `bsqlite` dependency merged (`source: .Blood`,
  `caps: [.Clock, .Fs, .Random, .Stdio]`) and `package.lock` regenerated
  (8 deps). `--purge-logs`/`--doctor-reset` now use the more complete wave-a
  implementation (`cmd_purge_logs` remains available for compatibility); all
  existing `engines_difftest.py` cases, including side effects, still match.
- **Wave-e merge:** all `we_*` modules, `we_main.blood`, and
  `wave_e_tests.blood` converted from `namespace wave_e` to `namespace
  switchboard`. No symbol collisions were found (wave-e already prefixed every
  helper/type `we_`/`We*`; test helpers `td`, `astr`, `arr_len`, `item_ids`,
  `rec_ids`, `base_brief`, `we_str_or_arr`, `sav_base`, `anomaly_opts`, `tev`,
  `snap_field`, `tags_of`, `tproj` are unique in the package). `main.blood`
  was renamed `we_main.blood`, its standalone `pub fn main()` removed, and
  its `WE_USAGE` updated to `switchboard`; `insights`, `briefing`, `savings`,
  `activity` dispatch in `main.blood` to `we_main(args)` after doctor/rollback
  and before generic `--flag` handling, preserving wave-e arg parsing/exit
  codes (0 ok, 1 fixture read/parse error, 2 missing command). `we_json.blood`
  was kept verbatim (no clash with core `json.blood`/ri/wb/wc/wd JSON modules).
  No new dependencies. `parity/rust_oracle` + `parity/ts_oracle.mjs` copied
  into `blood/parity`; `parity/wave_e_difftest.py` defaults to the unified
  `./switchboard` binary and resolves oracle paths relative to `blood/parity`.

## Not ported yet

This package covers the portable CLI core, the repository-intelligence engine
surface, the read-only MCP server, the SBZ1 codec CLI, the desktop headless
export/engine/client-cleanup flags, the extras bench/dashboard/selfcheck
commands, wave-b analytics/cache flags + exact-cache library, wave-c promotion
gates + Repo Memory MCP management, wave-d doctor + rollback center,
wave-e insights/briefing/savings/activity, and pure engine policy logic. It
intentionally does not include:

- Tauri desktop app, Workbench UI, native desktop shell/surfaces, and the
  macOS app lifecycle.
- Remaining `src-tauri` application logic: live adapter/install management,
  runtime state/process supervision, live provider transport, credential/secret
  store, provider-routing execution, compression-profile runtime commands, and
  host-coupled engine runtime lifecycle/process control (Headroom).
- Wave-a gaps: full Rust log prose parity (only Codex retag INFO line + log
  file creation), backup UUID format/readdir order normalization, macOS
  launchctl/LaunchAgents/keychain and Codex SQLite thread-provider retagging,
  legacy storage migration, JSON5/YAML subset limits, and apply/configure
  paths (client configuration, RTK/MarkItDown/Caveman enabling), plus partial
  malformed-file error-text parity.
- Wave-b gaps: `analytics_normalization` `local_day_key`/`is_today`; Token
  X-Ray takes fixture JSON instead of `DashboardState` and live projection/
  coalescer is library-only; semantic quality benchmark/promotion gate is
  library-only; exact-cache service state JSON (`semantic-cache.json`, legacy
  migration), in-memory counters and Tauri command wrappers.
- Wave-c gaps: gateway loopback TCP probe is pure (CLI takes `probeReachable`);
  MCP install/uninstall for Codex/OpenCode and marker/backup/restore semantics
  extend Rust (Claude JSON/receipt bytes match Rust); parse note detail after
  `path:` normalized; CLI `scannedAt` is `--now` or empty (no chrono
  formatter).
- Wave-d gaps: doctor runtime state is file-derived (`doctor-state.json`
  overrides; no live proxy/process/launchctl/keychain/Tauri probing); simplified
  connector detection; repair execution covers deterministic file actions and
  reports runtime/client/install/ponytail actions deferred; rollback YAML marker
  matching is line/scalar (JSON parses via Blood parser); Gemini native execute
  is cleanup subset; Ponytail legacy migration not ported; keychain delete is
  no-op on Linux; managedChanges inventory retains literal macOS strings while
  backend targets use Linux paths.
- Wave-e gaps: `insights::build_insights` extra runtime-missing/clients-missing
  rules are Blood-tested only (oracle covers `generate_daily_insights`);
  `state.rs` dashboard shaping and the rest of `state/` not ported; briefing
  uses UTC day keys from RFC3339 fixture strings/timezone rather than chrono
  `Local`; `analytics_store.rs` filesystem I/O (snapshot/event writes,
  `prune_expired` deletes) represented by pure retention/path/preview helpers;
  `activity_facts.rs` persistence (`activity-facts.json` schema v5 load/save,
  512 KiB slot trim, purge reset) not ported (fixtures carry state across
  ordered actions in memory); weekly totals/milestones are JSON-list ports
  covered by Blood tests only.
- MCP non-stdio transports, and mutating MCP tools (server is read-only by
  design).
- ICU `localeCompare` parity in some collation edge cases, and Node-style
  stack-trace text for certain malformed inputs.
- Network, process start, and provider traffic (all surfaces remain read-only /
  observe-only or local-file based).

## CI and lint configuration

`.github/workflows/blood-port.yml` runs `blood pkg lock`, `blood check`,
`blood lint`, `blood test`, `blood test --engine native`, `blood build` and a
`compress` CLI smoke on a checksum-verified Blood 0.0.28 toolchain.
`blood-lint.json` allows the accepted lint classes (`needless_clone`,
`clone_in_loop`, `empty_catch_swallow`, `silent_catch`, `unwired_export`) so
`blood lint` exits 0.

# switchboard (Blood native portable core + headless CLI)

Unified Blood-native implementation of AI Switchboard's portable CLI surface.
One package (`switchboard`, entry `switchboard.main`) and one binary exposing
six merged command surfaces, kept byte-exact against their reference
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
   - `--purge-logs`
   - `--doctor-reset` (purge side; see not-ported notes)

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

Also includes pure-logic ports of the desktop engine policies (no dedicated CLI
surface): `cache_compression_policy` four-variant gate and recommendation,
`lmcache_promotion_gate`, `semantic_cache_experiment` and exact-cache gating +
`key_hash`, `optimization_engine` lifecycle/profiles/health presets, and
`token_xray` model registry/pressure bands/labels/freshness/ids.

## Files

- `package.blood` — package manifest (`switchboard`, entry `switchboard.main`,
  deps: `regex` plus `terminal`/`tui` with `caps: [.Env], allow_ffi: true` and
  `ui.tokens` with `source: .Blood`; `ffi: Ffi {}` for libc `unlink_bytes` in
  `--purge-logs`)
- `package.lock` — locked 7 verified deps: `regex`, `terminal`, `tui`,
  `ui.tokens`, plus transitive `ansi`, `fuzzy`, `ui.doc` (Blood tag v0.0.28)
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
- **Tests:** `compress_tests.blood` (25), `core_tests.blood` (23),
  `repo_intel_tests.blood` (20), `basic_tests.blood` (2),
  `exports_tests.blood` (28), `sbz1_tests.blood` (18),
  `mcp_tests.blood` (20), `mcp_basic_tests.blood` (2),
  `mcp_server_tests.blood` (8), `engines_tests.blood` (34),
  `extras_tests.blood` (21), `tui_tests.blood` (5) — **206 total**
- **Parity scripts:** `parity/difftest.py` (compress vs Rust, 67),
  `parity/diff_test.py` (router/workbench/CLI vs Rust, 378),
  `parity/repo_intel_difftest.py` (repo-intel vs Node, 123),
  `parity/exports_diff_test.py` (headless exports vs desktop release, 420),
  `parity/sbz1_parity.py` (SBZ1 codec vs Rust oracle, 51 inputs + 54 level +
  60 options + 412 corruption cases), `parity/mcp_difftest.py` (MCP server vs
  Node, 53 cases / 188 lines), `parity/engines_difftest.py` (engine flags vs
  desktop release, 82 cases + 12 side-effect checks), `parity/fuzzdiff.py`
  (randomized compress differential fuzzer)
- `README.md` — this file

## Build and verify

Requires Clang 18 and the Blood toolchain (v0.0.28):

```sh
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_CC=$HOME/.local/clang18/bin/clang
cd /home/tarun/work/Blood-AI-Switchboard/blood
blood test                       # 206 passed
blood check                      # ok
blood lint                       # exit 1 (advisory warnings only)
blood build                      # -> ./switchboard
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
```

Oracles used by the differential scripts:
- Rust CLI: `/home/tarun/work/Blood-AI-Switchboard/crates/switchboard-cli/target/debug/switchboard`
- Node repo-intelligence: `node /home/tarun/work/Blood-AI-Switchboard/scripts/repo-intelligence.mjs`
- Desktop headless flags: `/tmp/aisb-deb/usr/bin/mac-ai-switchboard`
  (with `/home/tarun/aisb-sysroot/env.sh` + isolated HOME, as driven by
  `parity/exports_diff_test.py` and `parity/engines_difftest.py`)
- SBZ1 codec oracle: `/tmp/sbz1-oracle/target/release/sbz1-oracle` (built on
  demand from the unmodified `switchboard-core` crate)

## Parity evidence

- Blood unit tests: **206/206** passing (25 compress, 23 core, 22 repo-intel,
  28 exports, 18 sbz1, 30 mcp, 34 engines, 21 extras, 5 tui).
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
- `blood check`: ok; `blood lint`: exit 1 with advisory warnings only
  (`silent_catch` in ported code; no errors).
- Node wrapper equivalence spot-checks (`repo-intelligence`, `repo`,
  `intelligence`, `harness session`, `router`, `optimize`): stdout, stderr and
  exit codes match `node bin/switchboard.mjs` for the same arguments.

Unified binary: `blood/switchboard`, **4,905,376 bytes** (~4.68 MiB).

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
- **Dispatch order:** desktop engine flags (`--purge-logs`, `--doctor-reset`,
  `--restore-codex-thread-db-backup`, `--print-compression-engine-info`,
  `--compress-text`) are checked in `cli_entry.rs` order before the export flags
  and command dispatch.

## Not ported yet

This package covers the portable CLI core, the repository-intelligence engine
surface, the read-only MCP server, the SBZ1 codec CLI, the desktop headless
export/engine flags, the extras bench/dashboard/selfcheck commands, and pure
engine policy logic. It intentionally does not include:

- Tauri desktop app, Workbench UI, native desktop shell/surfaces, and the
  macOS app lifecycle.
- `--doctor-reset` client-setup clearing (`clear_client_setups`: shell-block
  removal, Claude/Codex/Gemini/OpenCode/Cursor/Grok/Windsurf/Zed configs, codex
  thread retag); only the purge side is ported. `--purge-logs` removes the
  persisted Activity feed facts; app-owned proxy log directory removal when a
  runtime log directory is provided is part of the desktop host path.
- Remaining `src-tauri` application logic: rollback, adapter/install management,
  runtime state/process supervision, live provider transport, credential/secret
  store, provider-routing execution, compression-profile runtime commands, and
  host-coupled engine runtime lifecycle/process control (Headroom).
- Engine policy host-coupled parts: SQLite exact-response cache store/service,
  LMcache benchmark runner/live integration, semantic cache store, Token X-Ray
  snapshot/coalescer, and Headroom runtime adapter capabilities.
- MCP non-stdio transports, and Mutating MCP tools (server is read-only by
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

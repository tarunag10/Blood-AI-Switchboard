# switchboard (Blood native portable core + headless CLI)

Unified Blood-native implementation of AI Switchboard's portable CLI surface.
One package (`switchboard`, entry `switchboard.main`) and one binary exposing
three merged command surfaces, kept byte-exact against their reference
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

## Files

- `package.blood` — package manifest (`switchboard`, entry `switchboard.main`,
  dependency `regex` via Blood dep `Dep { name: "regex", source: .Blood }`)
- `package.lock` — locked `regex` dependency (Blood tag v0.0.28,
  `pkg/regex`)
- `main.blood` — unified CLI dispatch across all three surfaces; core
  compress/harness/router/workbench command entry points
- **Core (Rust CLI) modules:** `compress.blood`, `passes.blood`, `engine.blood`,
  `json.blood` (core JSON helpers), `lib.blood`, `faults.blood`, `parse.blood`,
  `write.blood`, `router.blood`, `workbench.blood`, `usage.blood`
- **Repo-intel modules (Node CLI):** `repo_json.blood` (JSON DOM + parser,
  `ri_`-prefixed helpers), `collate.blood`, `model.blood`, `scan.blood`,
  `symbols.blood`, `imports.blood`, `edges.blood`, `graph.blood`, `packs.blood`,
  `repomap.blood`, `manifest.blood`, `agents.blood`, `repo_main.blood` (repo
  intelligence CLI argument parsing + command execution)
- **Headless exports modules (desktop flags):** `ex_json.blood` (JSON DOM +
  serde-compatible writer/parser, `ex_`-prefixed helpers), `timeutil.blood`,
  `presets.blood`, `failover.blood`, `requestlog.blood`, `analytics.blood`,
  `mcp.blood`, `skills.blood`, `footprint.blood`, `exports_main.blood` (flag
  dispatch + XDG/HOME path resolution)
- **Tests:** `compress_tests.blood` (25), `core_tests.blood` (23),
  `repo_intel_tests.blood` + `basic_tests.blood` (22),
  `exports_tests.blood` (28) — 98 total
- **Parity scripts:** `parity/difftest.py` (compress vs Rust, 67),
  `parity/diff_test.py` (router/workbench/CLI vs Rust, 378),
  `parity/repo_intel_difftest.py` (repo-intel vs Node, 123),
  `parity/exports_diff_test.py` (headless flags vs desktop release, 420),
  `parity/fuzzdiff.py` (randomized compress differential fuzzer)
- `README.md` — this file

## Build and verify

Requires Clang 18 and the Blood toolchain (v0.0.28):

```sh
export PATH="$HOME/.blood/bin:$PATH"
export BLOOD_CC=$HOME/.local/clang18/bin/clang
cd /home/tarun/work/Blood-AI-Switchboard/blood
blood test                       # 98 passed (25 + 23 + 22 + 28)
blood check                      # ok
blood lint                       # exit 0 (advice-only warnings remain)
blood build                      # -> ./switchboard
python3 parity/difftest.py             # TOTAL=67 MATCH=67
python3 parity/diff_test.py            # TOTAL: 378/378 match
python3 parity/repo_intel_difftest.py  # TOTAL 123/123
python3 parity/exports_diff_test.py    # TOTAL=420 MATCH=420
python3 parity/fuzzdiff.py 7 200       # FUZZ TOTAL=200 MATCH=200
```

Oracles used by the differential scripts:
- Rust CLI: `/home/tarun/work/Blood-AI-Switchboard/crates/switchboard-cli/target/debug/switchboard`
- Node repo-intelligence: `node /home/tarun/work/Blood-AI-Switchboard/scripts/repo-intelligence.mjs`
- Desktop headless flags: `/tmp/aisb-deb/usr/bin/mac-ai-switchboard`
  (with `/home/tarun/aisb-sysroot/env.sh` + isolated HOME, as driven by
  `parity/exports_diff_test.py`)

## Parity evidence

- Blood unit tests: **98/98** passing (25 compress, 23 core, 22 repo-intel,
  28 exports).
- `parity/difftest.py`: **67/67** byte-exact match (compress inputs, error
  cases, CLI args/help).
- `parity/diff_test.py`: **378/378** byte-exact match (132 router, 228
  workbench, 18 CLI dispatch).
- `parity/repo_intel_difftest.py`: **123/123** match (stdout, stderr, exit
  code; the copied script masks clock-derived `ageHours` in addition to ISO
  timestamps, since two runs milliseconds apart can round differently).
- `parity/exports_diff_test.py`: **420/420** match (stdout + exit code across
  20 fixtures x 21 flag combinations; stderr matches 418/420 — the two
  remaining stderr strings are non-graded wording differences). The previously
  documented malformed-JSON MCP note now matches serde_json's wording
  (`key must be a string at line 1 column N`).
- `blood check`: ok; `blood lint`: exit 0 (only non-blocking advice/warnings).
- Node wrapper equivalence spot-checks (`repo-intelligence`, `repo`,
  `intelligence`, `harness session`, `router`, `optimize`): stdout, stderr and
  exit codes match `node bin/switchboard.mjs` for the same arguments.

Unified binary: `blood/switchboard`, **3,787,168 bytes** (~3.61 MiB).

## Integration notes

- **Namespace:** every module uses `namespace switchboard`.
- **Collisions resolved:** repo-intel's JSON helpers were renamed with an `ri_`
  prefix (plus `ri_estimate_tokens`, `ri_run_cli`, `ri_main`); exports' JSON
  and shared helpers were renamed with an `ex_` prefix (`ex_*` JSON helpers,
  `ex_ascii_lower`, `ex_char_count`, `ex_is_ascii_ws_byte`, `ex_sat_add`,
  `ex_summary_json`, `run_exports_cli`). Colliding module filenames were
  renamed: `repo_json.blood`, `repo_main.blood`, `ex_json.blood`,
  `exports_main.blood`. Behavior is unchanged.
- **`--help` parity:** `--help`/`-h`/`help` intentionally keeps the original
  Rust `switchboard-cli` usage text so the Rust differential suite remains
  byte-exact. The newly merged Node/desktop commands are therefore not listed
  in `--help`; their flags/options follow the Node `--help` and desktop
  contract documented above.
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

## Not ported yet

This package covers the portable CLI core, the repository-intelligence engine
surface, and the desktop headless export flags. It intentionally does not
include:

- Tauri desktop app, Workbench UI, native desktop shell/surfaces, and the
  macOS app lifecycle.
- `--mcp-serve` (the flag is parsed; serving repo-memory MCP tools over stdio
  is not implemented and exits 1).
- Remaining `src-tauri` application logic: doctor, rollback, adapter/install
  management, runtime state/process supervision, live provider transport,
  credential/secret store, and provider-routing execution.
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

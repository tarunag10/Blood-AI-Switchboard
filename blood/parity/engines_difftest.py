#!/usr/bin/env python3
"""Differential test: Rust AI Switchboard oracle vs Blood engines port.

Compares stdout bytes, stderr bytes and exit codes for the headless flags
ported in the `engines` package, plus filesystem side effects for the
mutating flags (--purge-logs, --doctor-reset, --restore-codex-thread-db-backup).
Each run gets an isolated HOME; home paths are masked to <HOME> before diffing.
"""
import os, re, shutil, subprocess, sys, tempfile

ORACLE = "/tmp/aisb-deb/usr/bin/mac-ai-switchboard"
BLOOD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switchboard")
SYSROOT_ENV = "/home/tarun/aisb-sysroot/env.sh"


def sysroot_library_path():
    if "LIBRARY_PATH" in os.environ:
        return os.environ["LIBRARY_PATH"]
    out = subprocess.check_output(
        ["bash", "-lc", f"source {SYSROOT_ENV}; printf %s \"$LIBRARY_PATH\""]
    ).decode()
    return out


LIBPATH = sysroot_library_path()


def env_for(home):
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": home,
        "XDG_CONFIG_HOME": home + "/.config",
        "XDG_DATA_HOME": home + "/.local/share",
        "XDG_CACHE_HOME": home + "/.cache",
        "LD_LIBRARY_PATH": LIBPATH,
    }


def run(binary, home, args):
    p = subprocess.run([binary] + args, env=env_for(home), cwd="/tmp",
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout, p.stderr


def write(root, rel, content):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(content)


# ---------------- fixtures ----------------

def fx_empty(root):
    pass


def fx_activity_facts(root):
    write(root, ".local/share/ai-switchboard/config/activity-facts.json",
          '{"schemaVersion":1,"facts":[{"id":"f1","kind":"usage"}]}')


def fx_backup_tree(root):
    write(root, "bk/threads.sqlite.switchboard-backup-20260101", "threads-db-bytes\n")
    write(root, "bk/notabackup", "y\n")
    write(root, "bk/a.b.switchboard-backup-1.switchboard-backup-2", "multi-marker\n")
    os.makedirs(os.path.join(root, "bk/dir.switchboard-backup-1"), exist_ok=True)


# ---------------- compression inputs ----------------

def big_text():
    parts = []
    for i in range(400):
        parts.append(
            f"Entry {i}: service worker_alpha_{i % 7} handled request_id={i * 13} "
            f"in {i * 3 + 1}ms at https://example.com/items/{i}?page={i % 5}. "
            f"The scheduler must ensure retry_count stays below {10 + (i % 4)} "
            f"so downstream consumers remain healthy.")
        if i % 50 == 0:
            parts.append("```rust\nfn worker_alpha(x: i64) -> i64 {\n    x * 2 + 1\n}\n```")
        if i % 17 == 0:
            parts.append("warning: repeated line for log folding")
            parts.append("warning: repeated line for log folding")
            parts.append("warning: repeated line for log folding")
    text = "\n".join(parts)
    while len(text.encode()) < 60000:
        text += "\n" + "filler paragraph with words and numbers 12345 and identifiers camelCaseValue."
    return text[:60000]


TEXTS = [
    ("empty", ""),
    ("whitespace_only", "   \n\t  \n"),
    ("hello", "Hello world.  Hello   world!\nThe quick brown fox. The quick brown fox. The quick brown fox. Must never fail."),
    ("json_obj", '{"b":1,"a":2, "c": 1.50, "d":1e3, "e":"x\\u00e9\\n"}'),
    ("json_nested", '{\n  "z": [1, 2, {"y": true, "x": null}],\n  "a": -0.0,\n  "b": 1e-7\n}\n'),
    ("logs_repeated", "x\nx\nx\nx\nitem 123\nitem 123\nitem 123\nkeep\nkeep"),
    ("logs_timestamps", "\n".join(["2026-01-01 INFO worker started id=42"] * 5 + ["2026-01-01 WARN retry"])),
    ("unicode_cjk", "压缩引擎應該保留所有數字 12345 和標識符 worker_id。它必須快速運作。"),
    ("unicode_emoji", "Deploy 🚀 complete ✅ for team_alpha_01 (100% done). Next: 🎉 celebrate 🎉 celebrate 🎉 celebrate!"),
    ("fenced_code", "Intro prose about stuff here.\n```rust\nlet x = 1;\nlet y = 2;\n```\nAfter code prose with https://example.com/a.b and number 7.\n"),
    ("anchors_mix", 'See https://example.com/path?x=1. Also http://foo.bar/baz, and "quoted literal here". Numbers: 42, 3.14, 50%, 0xFF, 1,000. Identifiers: camelCaseName, snake_case_name, value12345. Must never fail.'),
    ("heading", "# Title\nBody sentence one. Body sentence two. Body sentence three."),
    ("plain_prose", " ".join([f"Sentence number {i} discusses topic_{i % 5} with detail {i * 7}." for i in range(40)])),
    ("long_identifiers", " ".join([f"processOrderPipelineItem_{i} handles orderId_{i} and customerAccountIdentifier_{i}." for i in range(30)])),
    ("constraints", "The config must never be modified. You should use the helper. Always validate input carefully. Do not skip checks."),
    ("tabs_indent", "def f():\n\treturn 1\n\n\n\ndef g():\n\t\treturn 2\n"),
    ("big_60kb", big_text()),
]

MODES = ["lossless", "balanced", "aggressive"]
BUDGETS = [None, "0", "1", "5", "40", "200", "1000000"]


def compress_cases():
    cases = []
    for idx, (name, text) in enumerate(TEXTS):
        for mi, mode in enumerate(MODES):
            # Cycle budgets so every mode sees defaults and tight/loose budgets.
            budget = BUDGETS[(idx + mi) % len(BUDGETS)]
            args = ["--compress-text", text, "--compression-mode", mode]
            if budget is not None:
                args += ["--token-budget", budget]
            cases.append((f"compress/{name}/{mode}/b{budget}", args))
    # Default mode/budget (no mode flag).
    cases.append(("compress/default_mode", ["--compress-text", "Hello world.  Hello world. Must never fail."]))
    # Explicit budget 0 with default mode.
    cases.append(("compress/budget0_default", ["--compress-text", "Alpha beta. Gamma delta.", "--token-budget", "0"]))
    # Option order variations.
    cases.append(("compress/order_budget_first", ["--token-budget", "25", "--compress-text", "One. Two. Three. Four. Five.", "--compression-mode", "AGGRESSIVE"]))
    cases.append(("compress/case_mode", ["--compress-text", "Capital Mode Test. Another sentence here.", "--compression-mode", "Lossless"]))
    # Argparse errors from cli_entry.rs.
    cases.append(("compress_err/missing_text", ["--compress-text"]))
    cases.append(("compress_err/missing_mode", ["--compress-text", "hi", "--compression-mode"]))
    cases.append(("compress_err/unknown_mode", ["--compress-text", "hi", "--compression-mode", "turbo"]))
    cases.append(("compress_err/unknown_mode_case", ["--compress-text", "hi", "--compression-mode", "TURBO"]))
    cases.append(("compress_err/missing_budget", ["--compress-text", "hi", "--token-budget"]))
    cases.append(("compress_err/bad_budget_neg", ["--compress-text", "hi", "--token-budget", "-1"]))
    cases.append(("compress_err/bad_budget_text", ["--compress-text", "hi", "--token-budget", "abc"]))
    cases.append(("compress_err/bad_budget_space", ["--compress-text", "hi", "--token-budget", " 5"]))
    cases.append(("compress_err/bad_budget_empty", ["--compress-text", "hi", "--token-budget", ""]))
    cases.append(("compress_err/bad_budget_overflow", ["--compress-text", "hi", "--token-budget", "18446744073709551616"]))
    cases.append(("compress/plus_budget", ["--compress-text", "hi there. more words.", "--token-budget", "+7"]))
    cases.append(("compress/max_budget", ["--compress-text", "hi there. more words.", "--token-budget", "18446744073709551615"]))
    cases.append(("compress_err/missing_mode_beats_budget", ["--compress-text", "hi", "--compression-mode", "--token-budget", "5"]))
    return cases


def all_cases():
    cases = []
    cases.append(("engine_info", ["--print-compression-engine-info"], fx_empty))
    cases.append(("engine_info_with_activity", ["--print-compression-engine-info"], fx_activity_facts))
    for name, args in compress_cases():
        cases.append((name, args, fx_empty))
    # --restore-codex-thread-db-backup
    cases.append(("restore/missing_path", ["--restore-codex-thread-db-backup"], fx_empty))
    cases.append(("restore/missing_path_with_other",
                  ["--restore-codex-thread-db-backup", "--print-compression-engine-info"], fx_backup_tree))
    cases.append(("restore/nonexistent",
                  ["--restore-codex-thread-db-backup", "{HOME}/bk/missing.sqlite.switchboard-backup-1"], fx_empty))
    cases.append(("restore/not_a_backup",
                  ["--restore-codex-thread-db-backup", "{HOME}/bk/notabackup"], fx_backup_tree))
    cases.append(("restore/ok",
                  ["--restore-codex-thread-db-backup", "{HOME}/bk/threads.sqlite.switchboard-backup-20260101"], fx_backup_tree))
    cases.append(("restore/ok_multi_marker",
                  ["--restore-codex-thread-db-backup", "{HOME}/bk/a.b.switchboard-backup-1.switchboard-backup-2"], fx_backup_tree))
    cases.append(("restore/dir_backup",
                  ["--restore-codex-thread-db-backup", "{HOME}/bk/dir.switchboard-backup-1"], fx_backup_tree))
    cases.append(("restore/relative_path_not_a_backup",
                  ["--restore-codex-thread-db-backup", "notabackup"], fx_empty))
    # --purge-logs / --doctor-reset (fixtures without managed client setups)
    cases.append(("purge/empty_home", ["--purge-logs"], fx_empty))
    cases.append(("purge/activity_facts", ["--purge-logs"], fx_activity_facts))
    cases.append(("doctor_reset/empty_home", ["--doctor-reset"], fx_empty))
    cases.append(("doctor_reset/activity_facts", ["--doctor-reset"], fx_activity_facts))
    return cases


def side_effect_snapshot(home, flag):
    """Relevant post-state for mutating flags: the activity-facts file and the
    bk directory contents (path relative + bytes)."""
    out = {}
    af = os.path.join(home, ".local/share/ai-switchboard/config/activity-facts.json")
    out["activity_facts_exists"] = os.path.exists(af)
    bk = os.path.join(home, "bk")
    if os.path.isdir(bk):
        for dirpath, dirnames, filenames in os.walk(bk):
            for fn in sorted(filenames):
                p = os.path.join(dirpath, fn)
                rel = os.path.relpath(p, bk)
                with open(p, "rb") as f:
                    out["bk/" + rel] = f.read()
    return out


def main():
    cases = all_cases()
    total = 0
    matched = 0
    failures = []
    side_checks = 0
    side_ok = 0
    base = tempfile.mkdtemp(prefix="engines-diff-")
    try:
        for name, arg_tmpl, fixture in cases:
            total += 1
            ho = os.path.join(base, "o")
            hb = os.path.join(base, "b")
            shutil.rmtree(ho, ignore_errors=True)
            shutil.rmtree(hb, ignore_errors=True)
            os.makedirs(ho)
            os.makedirs(hb)
            fixture(ho)
            fixture(hb)
            args_o = [a.replace("{HOME}", ho) for a in arg_tmpl]
            args_b = [a.replace("{HOME}", hb) for a in arg_tmpl]
            ro = run(ORACLE, ho, args_o)
            rb = run(BLOOD, hb, args_b)
            so = ro[1].replace(ho.encode(), b"<HOME>")
            sb = rb[1].replace(hb.encode(), b"<HOME>")
            eo = ro[2].replace(ho.encode(), b"<HOME>")
            eb = rb[2].replace(hb.encode(), b"<HOME>")
            ok = ro[0] == rb[0] and so == sb and eo == eb
            if not ok:
                failures.append((name, ro[0], rb[0], so, sb, eo, eb))
            else:
                matched += 1
            # Side-effect comparison for mutating flags.
            if any(f in args_b for f in ("--purge-logs", "--doctor-reset", "--restore-codex-thread-db-backup")):
                side_checks += 1
                s_o = side_effect_snapshot(ho, name)
                s_b = side_effect_snapshot(hb, name)
                if s_o == s_b:
                    side_ok += 1
                else:
                    failures.append((name + " [side-effect]", None, None, repr(s_o).encode(), repr(s_b).encode(), b"", b""))
    finally:
        shutil.rmtree(base, ignore_errors=True)

    for name, rc_o, rc_b, so, sb, eo, eb in failures[:20]:
        print(f"FAIL {name}: rc oracle={rc_o} blood={rc_b}")
        if so != sb:
            print("  oracle stdout:", so[:400])
            print("  blood  stdout:", sb[:400])
        if eo != eb:
            print("  oracle stderr:", eo[:400])
            print("  blood  stderr:", eb[:400])
    print(f"cases={total} stdout+exit+stderr match={matched} mismatches={len(failures)}")
    print(f"side-effect checks={side_checks} match={side_ok}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())

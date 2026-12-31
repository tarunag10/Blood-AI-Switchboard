#!/usr/bin/env python3
"""Differential test: Rust switchboard compress vs Blood port compress."""
import subprocess, sys, os, json

RUST = "/home/tarun/work/Blood-AI-Switchboard/crates/switchboard-cli/target/debug/switchboard"
BLOOD = "/home/tarun/work/Blood-AI-Switchboard/blood/switchboard"

def big_text():
    parts = []
    for i in range(600):
        parts.append(
            f"Entry {i}: service worker_alpha_{i % 7} handled request_id={i * 13} "
            f"in {i * 3 + 1}ms at https://example.com/items/{i}?page={i % 5}. "
            f"The scheduler must ensure retry_count stays below {10 + (i % 4)} (see \"config_{i}\") "
            f"so downstream consumers remain healthy."
        )
        if i % 50 == 0:
            parts.append("```rust\nfn worker_alpha(x: i64) -> i64 {\n    x * 2 + 1\n}\n```")
        if i % 17 == 0:
            parts.append("warning: repeated line for log folding")
            parts.append("warning: repeated line for log folding")
            parts.append("warning: repeated line for log folding")
    text = "\n".join(parts)
    # pad to ~100KB
    while len(text.encode()) < 100000:
        text += "\n" + "filler paragraph with words and numbers 12345 and identifiers camelCaseValue."
    return text[:100000]

CASES = []

def add(name, data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    CASES.append((name, data))

add("empty", b"")
add("whitespace_only", "   \n\t  \n")
add("tiny_a", "a")
add("tiny_punct", ".")
add("hello", "Hello world.  Hello   world!\n")
add("json_obj_keys", '{"b":1,"a":2, "c": 1.50, "d":1e3, "e":"x\\u00e9\\n"}')
add("json_nested", '{\n  "z": [1, 2, {"y": true, "x": null}],\n  "a": -0.0,\n  "b": 1e-7\n}\n')
add("json_unicode_esc", '["\\u0001\\u001f\\u000b\\/\\"\\\\", "\\ud83d\\ude00", "é"]')
add("json_empty_containers", '{"a":{},"b":[],"c":[[],{}]}')
add("json_dup_keys", '{"a":1,"b":2,"a":3}')
add("json_numbers", '[1e15,1e16,1e17,1e-4,1e-5,1e-6,1234567890123456.0,1.5e16,18446744073709551615,-9223372036854775808,18446744073709551616,1.234e-5]')
add("json_neg_zero", '[-0, -0.0, 0, 0.0]')
add("json_float_rounding", '[81.488899e-17, 0.1, 1.2345678901234567890123, 9007199254740993.0, 1e308, 1e-320, 123456789012345678901234567890]')
add("json_exp_overflow", '[1e400, 1e-400, 0e999, 0.0e999999999999]')
add("json_int_edge", '[-18446744073709551615, -9223372036854775809, 9223372036854775808]')
add("json_invalid_trailing_comma", '{"a":1,}')
add("json_invalid_trailing_text", '[1,2] xyz')
add("json_lone_surrogate", '["\\ud800"]')
add("json_out_of_range", '1e999')
add("json_deep", "[" * 140 + "]" * 140)
add("json_deep_ok", "[" * 100 + "1" + "]" * 100)
add("json_leading_zero", '[01]')
add("json_top_string", '"hello world"')
add("json_bom", b"\xef\xbb\xbf{\"a\":1}")
add("json_string_escape_del", '{"k":"a\x7fb"}')
add("logs_repeated", "x\nx\nx\nx\nitem 123\nitem 123\nitem 123\nkeep\nkeep")
add("logs_timestamps", "\n".join(["2026-01-01 INFO worker started id=42"] * 5 + ["2026-01-01 WARN retry"]))
add("whitespace_heavy", "a  b   \r\n\r\n\r\n\r\nc   \n\t\tindented\t\tline\t\n   trailing   \n\n\n")
add("cr_only", "line one\rline two\rline three\r")
add("repeated_sentences", "The system starts. The system starts. The system starts. It processes jobs. It processes jobs. It stops. " * 3)
add("unicode_cjk", "压缩引擎應該保留所有數字 12345 和標識符 worker_id。它必須快速運作。")
add("unicode_emoji", "Deploy 🚀 complete ✅ for team_alpha_01 (100% done). Next: 🎉 celebrate 🎉 celebrate 🎉 celebrate!")
add("unicode_ws", " \u00a0a\u3000\t\u2003 \nnext\u00a0line  \n\n\n\nend")
add("fenced_code", "Intro prose about stuff here.\n```rust\nlet x = 1;\nlet y = 2;\n```\nAfter code prose with https://example.com/a.b and number 7.\n")
add("fenced_tilde", "Start\n~~~\nraw ~ block\n~~~\nEnd text.\n")
add("unclosed_fence", "a\n```\ncode line one\ncode line two\n")
add("anchors_mix", 'See https://example.com/path?x=1. Also http://foo.bar/baz, and "quoted literal here". Numbers: 42, 3.14, 50%, 0xFF, 1,000. Identifiers: camelCaseName, snake_case_name, value12345. Must never fail.')
add("heading_mandatory", "# Title\nBody sentence one. Body sentence two. Body sentence three.")
add("long_line_repeat", "\n".join(["A long repeated line that exceeds one hundred sixty characters " + "x" * 100] * 4))
add("plain_prose", " ".join([f"Sentence number {i} discusses topic_{i % 5} with detail {i * 7}." for i in range(40)]))
add("single_long_sentence", "This is a long sentence, " * 80 + "and it ends here.")
add("numbers_hex_pct", "val 0x1F and 0Xabc plus 12.5% and 1_000_000 and 3:14 ratio")
add("tabs_indent", "def f():\n\treturn 1\n\n\n\ndef g():\n\t\treturn 2\n")
add("brackets_invalid_json", "[not json] then some prose follows. More prose here.")
add("quote_unmatched", 'He said "hello there without closing. And another "pair" here.')
add("long_quote", 'Start "' + "x" * 400 + '" end. Another sentence follows.')
add("constraint_text", "The config must never be modified. You should use the helper. Always validate input carefully. Do not skip checks.")
add("big_100kb", big_text())
add("invalid_utf8", b"hello \xff\xfe world")
add("invalid_utf8_2", b"\x80\x81abc")
add("oversized", b"a" * (1024 * 1024 + 1))
add("exact_1mib", b"a" * (1024 * 1024))
add("json_with_code_fence", '{"a":"```\\ncode\\n```","b":"http://x.y/z"}')
add("many_sentences_dup", "Same sentence. " * 50)
add("one_sentence_dropped", "Alpha beta gamma. Delta epsilon zeta. Eta theta iota. Kappa lambda mu.")
add("code_only", "```\ncode\n```")
add("empty_code_fence", "```\n```")
add("newlines_only", "\n\n\n")
add("spaces_long_line", "   " + "word " * 200 + "end")

ARGCASES = [
    ("args_help", ["--help"], b""),
    ("args_h", ["-h"], b""),
    ("args_helpword", ["help"], b""),
    ("args_none", [], b""),
    ("args_unknown", ["frobnicate"], b""),
    ("args_compress_extra", ["compress", "extra"], b"hi"),
    ("args_harness", ["harness"], b""),
    ("args_router", ["router"], b""),
]

def run(binary, args, stdin):
    p = subprocess.run([binary] + args, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout, p.stderr

def main():
    total = 0
    match = 0
    fails = []
    for name, data in CASES:
        total += 1
        ra = run(RUST, ["compress"], data)
        rb = run(BLOOD, ["compress"], data)
        if ra == rb:
            match += 1
        else:
            fails.append((name, len(data), ra[0], rb[0], ra[1][:80], rb[1][:80], ra[2][:80], rb[2][:80]))
    for name, args, data in ARGCASES:
        total += 1
        ra = run(RUST, args, data)
        rb = run(BLOOD, args, data)
        if ra == rb:
            match += 1
        else:
            fails.append((name, len(data), ra[0], rb[0], ra[1][:80], rb[1][:80], ra[2][:80], rb[2][:80]))
    print(f"TOTAL={total} MATCH={match}")
    for f in fails[:8]:
        print("FAIL", f[0], "len", f[1], "rc", f[2], f[3])
        print("  rust out", f[4])
        print("  blood out", f[5])
        print("  rust err", f[6], "blood err", f[7])
    return 0 if match == total else 1

if __name__ == "__main__":
    sys.exit(main())

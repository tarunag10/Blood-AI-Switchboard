#!/usr/bin/env python3
"""Byte-exact parity check: Rust SBZ1 oracle vs Blood sbz1 CLI.

The Rust oracle is a tiny binary in /tmp/sbz1-oracle that links the real
switchboard-core crate (never modified). This script builds it on demand and
then compares encode output hex byte-for-byte, decode roundtrips, error
classification on corrupted streams, inspect output, and option/level parity.

Usage: python3 parity.py            (from the sbz1 package dir)
Env:   ORACLE=/path/to/sbz1-oracle  BLOOD_BIN=/path/to/sbz1
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ORACLE_DIR = "/tmp/sbz1-oracle"
ORACLE_BIN = os.environ.get("ORACLE", os.path.join(ORACLE_DIR, "target/release/sbz1-oracle"))
BLOOD_BIN = os.environ.get("BLOOD_BIN", os.path.join(os.path.dirname(HERE), "switchboard"))
CRATE = "/home/tarun/work/Blood-AI-Switchboard/crates/switchboard-core"

ORACLE_MAIN = r'''
use std::io::{Read, Write};
use switchboard_core::compression as c;

fn hex(b: &[u8]) -> String { b.iter().map(|x| format!("{:02x}", x)).collect() }
fn unhex(s: &str) -> Vec<u8> {
    let s: String = s.chars().filter(|c| !c.is_whitespace()).collect();
    (0..s.len()/2).map(|i| u8::from_str_radix(&s[i*2..i*2+2], 16).unwrap()).collect()
}
fn err_name(e: c::CompressionError) -> &'static str {
    match e {
        c::CompressionError::BadMagic => "bad_magic",
        c::CompressionError::TruncatedHeader => "truncated_header",
        c::CompressionError::UnknownMethod => "unknown_method",
        c::CompressionError::LengthMismatch => "length_mismatch",
        c::CompressionError::UnexpectedEof => "unexpected_eof",
        c::CompressionError::InvalidDistance => "invalid_distance",
        c::CompressionError::InvalidMatchLength => "invalid_match_length",
        c::CompressionError::InvalidCodeTable => "invalid_code_table",
        c::CompressionError::Malformed => "malformed",
    }
}
fn main() {
    let args: Vec<String> = std::env::args().collect();
    let mode = args.get(1).map(|s| s.as_str()).unwrap_or("encode");
    let mut input = Vec::new();
    std::io::stdin().read_to_end(&mut input).unwrap();
    let stdout = std::io::stdout();
    let mut out = stdout.lock();
    match mode {
        "encode" => { writeln!(out, "{}", hex(&c::compress(&input))).unwrap(); }
        "encode-level" => {
            let lvl = match args.get(2).map(|s| s.as_str()).unwrap_or("default") {
                "fast" => c::CompressionLevel::Fast,
                "best" => c::CompressionLevel::Best,
                _ => c::CompressionLevel::Default,
            };
            writeln!(out, "{}", hex(&c::compress_level(&input, lvl))).unwrap();
        }
        "encode-opts" => {
            let minm: usize = args.get(2).unwrap().parse().unwrap();
            let chain: usize = args.get(3).unwrap().parse().unwrap();
            let opts = c::CompressionOptions { min_match_len: minm, max_chain: chain };
            writeln!(out, "{}", hex(&c::compress_with(&input, opts).bytes)).unwrap();
        }
        "decode" => {
            let bytes = unhex(&String::from_utf8_lossy(&input));
            match c::decompress(&bytes) {
                Ok(v) => writeln!(out, "OK {}", hex(&v)).unwrap(),
                Err(e) => writeln!(out, "ERR {}", err_name(e)).unwrap(),
            }
        }
        "decode-text" => {
            let bytes = unhex(&String::from_utf8_lossy(&input));
            match c::decompress_text(&bytes) {
                Ok(v) => writeln!(out, "OK {}", hex(v.as_bytes())).unwrap(),
                Err(e) => writeln!(out, "ERR {}", err_name(e)).unwrap(),
            }
        }
        "inspect" => {
            let bytes = unhex(&String::from_utf8_lossy(&input));
            match c::inspect(&bytes) {
                Ok(i) => writeln!(out, "OK {} {} {} {}", match i.method { c::CompressionMethod::Stored => 0, _ => 1 }, i.original_len, i.stream_len, i.payload_len).unwrap(),
                Err(e) => writeln!(out, "ERR {}", err_name(e)).unwrap(),
            }
        }
        _ => panic!("unknown mode"),
    }
}
'''

CARGO_TOML = '''[package]
name = "sbz1-oracle"
version = "0.1.0"
edition = "2021"

[dependencies]
switchboard-core = { path = "%s" }
''' % CRATE


def ensure_oracle():
    if os.path.exists(ORACLE_BIN):
        return
    os.makedirs(os.path.join(ORACLE_DIR, "src"), exist_ok=True)
    with open(os.path.join(ORACLE_DIR, "Cargo.toml"), "w") as f:
        f.write(CARGO_TOML)
    with open(os.path.join(ORACLE_DIR, "src/main.rs"), "w") as f:
        f.write(ORACLE_MAIN)
    env = dict(os.environ)
    env["PATH"] = os.path.expanduser("~/.cargo/bin") + ":" + env.get("PATH", "")
    r = subprocess.run(["cargo", "build", "--release", "--offline"], cwd=ORACLE_DIR, env=env,
                       capture_output=True, text=True)
    if r.returncode != 0:
        r = subprocess.run(["cargo", "build", "--release"], cwd=ORACLE_DIR, env=env,
                           capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write("failed to build oracle:\n" + r.stderr[-2000:] + "\n")
        sys.exit(2)


def ensure_blood():
    if os.path.exists(BLOOD_BIN):
        return
    env = dict(os.environ)
    env["PATH"] = os.path.expanduser("~/.blood/bin") + ":" + env.get("PATH", "")
    env.setdefault("BLOOD_CC", os.path.expanduser("~/.local/clang18/bin/clang"))
    r = subprocess.run(["blood", "build"], cwd=os.path.dirname(HERE), env=env, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(BLOOD_BIN):
        sys.stderr.write("failed to build blood sbz1 CLI:\n" + r.stdout[-1000:] + r.stderr[-1000:] + "\n")
        sys.exit(2)


def run(binp, args, data):
    if binp == BLOOD_BIN:
        args = ["sbz1"] + args
    r = subprocess.run([binp] + args, input=data, capture_output=True)
    return r.returncode, r.stdout, r.stderr


def lcg_bytes(n, seed):
    st = (seed * 6364136223846793005 + 1) & 0xFFFFFFFFFFFFFFFF
    out = bytearray()
    for _ in range(n):
        st = (st * 6364136223846793005 + 1442695040888963407) & 0xFFFFFFFFFFFFFFFF
        out.append((st >> 33) & 0xFF)
    return bytes(out)


def build_inputs():
    inputs = []
    add = lambda name, data: inputs.append((name, data))
    add("empty", b"")
    add("one byte a", b"a")
    add("one byte zero", b"\x00")
    add("one byte ff", b"\xff")
    add("two bytes", b"ab")
    add("abc", b"abcdefghij")
    add("all same a x1000", b"a" * 1000)
    add("all same zero x4096", b"\x00" * 4096)
    add("abc repeat small (stored)", b"abcabcabcabc")
    add("abc repeat compressed", b"abc" * 400)
    add("switchboard x500", b"switchboard " * 500)
    json_line = (b'{"provider":"openai","endpoint":"https://api.example.com/v1",'
                 b'"headers":{"authorization":"redacted"},"retries":3}\n')
    add("json doc x80", json_line * 80)
    pretty = b'{\n  "agents": [\n'
    for i in range(60):
        pretty += ('    {"id": "agent-%02d", "model": "gpt-4o-mini", "temperature": 0.25, "tools": ["search", "calc"]},\n' % i).encode()
    pretty += b'  ],\n  "budget": 12000\n}\n'
    add("json pretty agents", pretty)
    add("lbyl lorem", (b"Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. " * 30))
    add("random 1KB", lcg_bytes(1024, 1))
    add("random 64KB", lcg_bytes(65536, 2))
    add("random 256B", lcg_bytes(256, 3))
    add("random 5B stored", bytes([7, 1, 9, 4, 200]))
    add("random 4KB", lcg_bytes(4096, 11))
    add("random 70000B", lcg_bytes(70000, 13))
    add("unicode accents", "héllo wörld — naïve café".encode())
    add("unicode cjk mixed", "日本語のテキストと中文混合".encode())
    add("unicode emoji combining", "emoji: 🚀🧪📦 and combining e\u0301".encode())
    add("unicode heavy repeat", ("日本語テキスト repeated 日本語テキスト repeated " * 50).encode())
    add("invalid utf8", b"\xff\xfe\xfd")
    add("invalid utf8 longer", b"\x80\x81\x82 hello \xc3\x28 \xed\xa0\x80" * 20)
    add("all bytes", bytes(range(256)))
    add("all bytes x16", bytes(range(256)) * 16)
    add("all bytes x300", bytes(range(256)) * 300)
    add("quick brown fox x40", b"the quick brown fox jumps over the lazy dog " * 40)
    add("quick brown fox x1200", b"the quick brown fox jumps over the lazy dog " * 1200)
    logs = b"".join(("2026-01-01T00:00:%02dZ INFO request id=%d status=ok\n" % (i % 60, i % 17)).encode() for i in range(400))
    add("switchboard logs", logs)
    add("crlf tabs", b"line1\nline2\r\nline3\ttabbed\r\n\r\n" * 100)
    add("whitespace only", b" \t\n\r\x0b\x0c" * 333)
    add("long single char 70000", b"x" * 70000)
    add("deadbeef x100", b"\xde\xad\xbe\xef" * 100)
    add("ab x50000", b"ab" * 50000)
    add("zeros with random spikes", b"".join(bytes(30) + bytes([i % 256]) for i in range(2000)))
    add("base64 ascii random", bytes(65 + (c % 26) for c in lcg_bytes(3000, 17)))
    add("Q x600 match len boundary", b"Q" * 600)
    pref = lcg_bytes(32768, 5)
    add("near window copy", pref + pref[:200])
    pref2 = lcg_bytes(40000, 6)
    add("beyond window copy", pref2 + pref2[30000:30200])
    add("structured png-ish", b"\x89PNG\r\n\x1a\n" + b"\x00" * 100 + lcg_bytes(500, 21) + b"\x00\x00\x00\x0dIHDR" + bytes(900))
    add("repeating words varying", b"".join(("token%d " % (i % 13)).encode() * (1 + i % 5) for i in range(400)))
    sentence = b"Switchboard routes requests to providers with deterministic plans. "
    add("repeat sentence with tail", (sentence * 200) + bytes(range(200)))
    add("16 bytes all 7f", b"\x7f" * 16)
    add("single char each 0..31", bytes(range(32)))
    add("utf8 json", '{"city":"東京","note":"héllo 🚀","repeat":"ab"}\n'.encode() * 60)
    add("mixed binary text", b"BEGIN" + lcg_bytes(777, 33) + b"END" + b"middle " * 300 + lcg_bytes(333, 34))
    add("two halves same", lcg_bytes(8192, 41) * 2)
    add("random 12345", lcg_bytes(12345, 43))
    return inputs


def main():
    ensure_oracle()
    ensure_blood()
    inputs = build_inputs()
    fails = []
    enc_ok = 0
    dec_hex_ok = 0
    dec_raw_ok = 0
    insp_ok = 0
    for name, data in inputs:
        rc_o, out_o, _ = run(ORACLE_BIN, ["encode"], data)
        rc_b, out_b, _ = run(BLOOD_BIN, ["encode"], data)
        hex_o = out_o.strip()
        if rc_o != 0 or rc_b != 0 or hex_o != out_b.strip():
            fails.append("encode mismatch: %s (rc %d/%d, len %d/%d)" % (name, rc_o, rc_b, len(hex_o), len(out_b.strip())))
            continue
        enc_ok += 1
        orig_hex = data.hex()
        # decode path: blood decode-hex must equal oracle decode text exactly
        rc_o, out_o, _ = run(ORACLE_BIN, ["decode"], hex_o)
        rc_b, out_b, _ = run(BLOOD_BIN, ["decode-hex"], hex_o)
        if out_o.strip() != ("OK " + orig_hex).encode().strip() or out_b.strip() != out_o.strip():
            fails.append("decode-hex mismatch: %s: oracle=%r blood=%r" % (name, out_o[:80], out_b[:80]))
            continue
        dec_hex_ok += 1
        # raw decode must reproduce the input bytes exactly
        rc_b, out_b, _ = run(BLOOD_BIN, ["decode"], hex_o)
        if rc_b != 0 or out_b != data:
            fails.append("raw decode mismatch: %s (rc %d, got %d bytes want %d)" % (name, rc_b, len(out_b), len(data)))
            continue
        rc_o, out_o, _ = run(ORACLE_BIN, ["decode"], hex_o)
        if out_o.strip() != ("OK " + orig_hex).encode().strip():
            fails.append("oracle decode mismatch: %s" % name)
            continue
        dec_raw_ok += 1
        rc_o, out_o, _ = run(ORACLE_BIN, ["inspect"], hex_o)
        rc_b, out_b, _ = run(BLOOD_BIN, ["inspect"], hex_o)
        if out_o.strip() != out_b.strip():
            fails.append("inspect mismatch: %s: oracle=%r blood=%r" % (name, out_o.strip(), out_b.strip()))
            continue
        insp_ok += 1

    # level + option parity on a subset of inputs
    subset = inputs[:14] + inputs[20:24]
    lvl_total = 0
    lvl_ok = 0
    lvl_fails = []
    for name, data in subset:
        for lvl in ["fast", "default", "best"]:
            lvl_total += 1
            rc_o, out_o, _ = run(ORACLE_BIN, ["encode-level", lvl], data)
            rc_b, out_b, _ = run(BLOOD_BIN, ["encode-level", lvl], data)
            if out_o.strip() == out_b.strip():
                lvl_ok += 1
            else:
                lvl_fails.append("%s/%s" % (name, lvl))
    opt_total = 0
    opt_ok = 0
    opt_fails = []
    opt_configs = [("3", "256"), ("5", "8"), ("4", "64"), ("2", "0"), ("9", "10000000000"), ("300", "7")]
    for name, data in subset[:10]:
        for mm, mc in opt_configs:
            opt_total += 1
            rc_o, out_o, _ = run(ORACLE_BIN, ["encode-opts", mm, mc], data)
            rc_b, out_b, _ = run(BLOOD_BIN, ["encode-opts", mm, mc], data)
            if out_o.strip() == out_b.strip():
                opt_ok += 1
            else:
                opt_fails.append("%s/%s,%s" % (name, mm, mc))

    # corruption parity: truncations, bit flips, header mutations, garbage
    corrupt_total = 0
    corrupt_ok = 0
    corrupt_fails = []
    bases = []
    for name, data in inputs:
        if name in ("json doc x80", "switchboard x500", "unicode accents", "invalid utf8", "all bytes", "empty", "one byte a"):
            rc_o, out_o, _ = run(ORACLE_BIN, ["encode"], data)
            bases.append((name, bytes.fromhex(out_o.strip().decode())))
    corrupt = []
    for name, stream in bases:
        for cut in [0, 1, 2, 3, 4, 5, 8, 9, 10, max(0, len(stream) // 2), max(0, len(stream) - 1)]:
            corrupt.append(("%s cut %d" % (name, cut), stream[:cut]))
        for idx in range(0, len(stream), max(1, len(stream) // 17)):
            copy = bytearray(stream)
            copy[idx] ^= 0x5A
            corrupt.append(("%s flip %d" % (name, idx), bytes(copy)))
        for idx in [4, 5, 6, 7, 8]:
            if idx < len(stream):
                copy = bytearray(stream)
                copy[idx] = (copy[idx] + 77) & 0xFF
                corrupt.append(("%s head %d" % (name, idx), bytes(copy)))
    for seed in range(24):
        for ln in [0, 1, 2, 5, 9, 10, 64, 257]:
            corrupt.append(("garbage s%d l%d" % (seed, ln), lcg_bytes(ln, seed * 31 + 7)))
    # decode-hex with deliberately malformed hex text too
    for chunk in corrupt:
        name = chunk[0]
        hx = chunk[1].hex().encode()
        corrupt_total += 1
        rc_o, out_o, _ = run(ORACLE_BIN, ["decode"], hx)
        rc_b, out_b, _ = run(BLOOD_BIN, ["decode-hex"], hx)
        if out_o.strip() == out_b.strip():
            corrupt_ok += 1
        else:
            corrupt_fails.append("%s oracle=%r blood=%r" % (name, out_o.strip()[:60], out_b.strip()[:60]))

    total_ok = (enc_ok == len(inputs) and dec_hex_ok == len(inputs)
                and dec_raw_ok == len(inputs) and insp_ok == len(inputs)
                and lvl_ok == lvl_total and opt_ok == opt_total
                and corrupt_ok == corrupt_total and not fails)

    print("inputs: %d" % len(inputs))
    print("encode byte-exact: %d/%d" % (enc_ok, len(inputs)))
    print("decode-hex agrees with oracle: %d/%d" % (dec_hex_ok, len(inputs)))
    print("raw decode roundtrip exact: %d/%d" % (dec_raw_ok, len(inputs)))
    print("inspect agrees with oracle: %d/%d" % (insp_ok, len(inputs)))
    print("level parity (fast/default/best): %d/%d" % (lvl_ok, lvl_total))
    print("options parity (min_match,max_chain): %d/%d" % (opt_ok, opt_total))
    print("corruption/error parity: %d/%d" % (corrupt_ok, corrupt_total))
    print("TOTAL: %s" % ("PASS" if total_ok else "FAIL"))
    for f in fails[:20]:
        print("  FAIL " + f)
    for f in lvl_fails[:10]:
        print("  FAIL level " + f)
    for f in opt_fails[:10]:
        print("  FAIL opts " + f)
    for f in corrupt_fails[:10]:
        print("  FAIL corrupt " + f)
    sys.exit(0 if total_ok else 1)


if __name__ == "__main__":
    main()

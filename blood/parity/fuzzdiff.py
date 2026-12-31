#!/usr/bin/env python3
import subprocess, random, sys

RUST = "/home/tarun/work/Blood-AI-Switchboard/crates/switchboard-cli/target/debug/switchboard"
BLOOD = "/home/tarun/work/Blood-AI-Switchboard/blood/switchboard"

WORDS = ["alpha", "BetaValue", "worker_alpha", "the", "and", "must", "never", "ensure", "error",
         "https://example.com/a/b", "http://x.io?q=1.", "42", "3.14", "50%", "0xFF", "1,000",
         "\"quoted literal\"", "`inline`", "```rust\nfn f() {}\n```", "snake_case_id", "camelCaseName",
         "值", "🚀", "  ", "\t", "\\", "(", ")", "#heading", "- item", "warning:", "do not", "fail",
         "compression", "compression", "system", "system", "data_123", "token", "token", "token"]

def gen(rng):
    pieces = []
    n = rng.randint(1, 60)
    for _ in range(n):
        r = rng.random()
        w = rng.choice(WORDS)
        pieces.append(w)
        if r < 0.12:
            pieces.append(rng.choice([". ", "! ", "? ", "\n", "\n\n", "\r\n", "   ", " | "]))
        elif r < 0.18:
            pieces.append("\n```\ncode line 1\ncode line 2\n```\n")
        else:
            pieces.append(" ")
    return "".join(pieces)

def gen_jsonish(rng):
    s = gen(rng)
    if rng.random() < 0.5:
        return s
    return rng.choice(["{", "[", "{\"a\":1,", "[\"x\", 1e5, -0.0]"]) + s

def run(binary, data):
    p = subprocess.run([binary, "compress"], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout, p.stderr

def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    rng = random.Random(seed)
    ok = 0
    fails = []
    for i in range(count):
        text = gen_jsonish(rng)
        data = text.encode("utf-8")
        a = run(RUST, data)
        b = run(BLOOD, data)
        if a == b:
            ok += 1
        else:
            fails.append((i, text[:120], a[0], b[0], a[1][:120], b[1][:120]))
    print(f"FUZZ TOTAL={count} MATCH={ok}")
    for f in fails[:4]:
        print("FAIL", f[0], repr(f[1]))
        print(" rc", f[2], f[3])
        print(" rust", f[4])
        print(" blood", f[5])
    return 0 if ok == count else 1

if __name__ == "__main__":
    sys.exit(main())

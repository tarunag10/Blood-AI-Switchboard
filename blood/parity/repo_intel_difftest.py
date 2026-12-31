#!/usr/bin/env python3
"""Differential test: Node oracle vs Blood repo_intel on synthetic and real repos.

Usage: python3 difftest.py [--workdir DIR] [--real-repo PATH] [--quick]

Creates fixtures (if missing) under WORKDIR (default: scratch next to this run),
compares stdout bytes and exit codes for every documented CLI mode, and prints
pass/fail counts by mode. Timestamps embedded in JSON are normalized before
comparison (both sides emit the current time).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

ORACLE = ["node", "/home/tarun/work/Blood-AI-Switchboard/scripts/repo-intelligence.mjs"]
OURS = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "switchboard"), "repo-intelligence"]


def write(base, path, content):
    p = os.path.join(base, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    mode = "wb" if isinstance(content, bytes) else "w"
    with open(p, mode) as f:
        f.write(content)


def make_fixtures(workdir):
    fx = os.path.join(workdir, "fx")
    os.makedirs(fx, exist_ok=True)
    # r1: minimal repo as described in the port task
    r1 = os.path.join(fx, "r1")
    if not os.path.isdir(r1):
        write(r1, "src/add.js", "export function add(a, b) {\n  return a + b;\n}\nexport const X = 1;\n")
        write(r1, "README.md", "# Title\n\nSome text.\n")
        write(r1, "tests/add.test.js", 'fn main() { println!("hi"); }\n')
        write(r1, "package.json", '{"name":"r1","scripts":{"test":"node tests/add.test.js","build":"echo build"},"dependencies":{"left-pad":"1.0.0"}}\n')
        write(r1, ".env", "SECRET=abc\n")
        write(r1, "node_modules/pkg/index.js", "node_modules stuff\n")
        write(r1, "docs/data.bin", "hello")
        write(r1, "unicode.txt", "héllo wörld\n")
    # r2: multi-language repo with tests, config, imports, symbols, ignored dirs
    r2 = os.path.join(fx, "r2")
    if not os.path.isdir(r2):
        files = {
            "package.json": '{\n  "name": "r2",\n  "scripts": {\n    "test": "node tests/math.test.js",\n    "build": "node scripts/build.js",\n    "verify": "npm run test && npm run build && bash scripts/check.sh",\n    "lint": "node scripts/lint.js",\n    "desktop": "cargo build"\n  },\n  "dependencies": {"left-pad": "1.0.0", "@scope/pkg": "2.0.0"},\n  "devDependencies": {"jest": "29.0.0"}\n}\n',
            "src/main.js": 'import { add, mul } from "./utils/math.js";\nimport pad from "left-pad";\nimport * as tools from "./tools";\n\n// entry\nexport function main() {\n  const result = add(1, 2);\n  const v = tools.helper(3);\n  return pad(result) + v + mul(2, 3);\n}\nconst arrow = (x) => x * 2;\nclass App {\n  method() {\n    return main();\n  }\n}\n',
            "src/utils/math.js": "export function add(a, b) {\n  return a + b;\n}\nexport const mul = (a, b) => a * b;\nconst PI = 3.14;\n",
            "src/tools/index.js": 'export { helper } from "./helper";\nexport { default as thing } from "./thing";\nexport * from "./more";\n',
            "src/tools/helper.js": "export function helper(x) { return x + 1; }\nexport const defaultThing = 42;\n",
            "src/tools/thing.js": "export default function thing() { return 7; }\n",
            "src/tools/more.js": "export const moreVal = 9;\n",
            "src/api.ts": 'interface User { id: number }\ntype Alias = string;\nexport async function fetchUser(id: number): Promise<User> {\n  return { id };\n}\nexport const baseUrl = "https://example.com";\n',
            "src/ui/App.tsx": 'import React from "react";\nimport { baseUrl } from "../api";\nexport function App() {\n  return <div>{baseUrl}</div>;\n}\n',
            "tests/math.test.js": 'import { add } from "../src/utils/math.js";\nimport { main } from "../src/main.js";\ntest("add", () => { expect(add(1,2)).toBe(3); main(); });\n',
            "tests/spec/api.spec.ts": 'import { fetchUser } from "../../src/api";\n',
            "README.md": "# R2 Project\n\nIntro text.\n\n## Usage\n\nRun it.\n\n### Details\n\nMore.\n",
            "docs/guide.md": "# Guide\n\n## Install\n\nnpm install\n\n## Run\n\nnpm test\n",
            "docs/.hidden/notes.md": "# Hidden Notes\n",
            ".env": "SECRET=abc\n",
            ".env.local": "LOCAL=1\n",
            ".env.example": "EXAMPLE=1\n",
            ".envrc": "export FOO=1\n",
            "secrets/key.txt": "top secret\n",
            ".aws/credentials": "[default]\n",
            "authkey_ABC123.p8": "key\n",
            "data/app.db": "sqlite\n",
            "logs/app.log": "log line\n",
            "config.yaml": "name: r2\nitems:\n  - a\n",
            "settings.toml": '[app]\nname = "r2"\n',
            "Cargo.toml": '[package]\nname = "r2"\n',
            "Cargo.lock": "# lock\n",
            "src/lib.rs": "mod helper;\nuse crate::helper::run;\n\npub struct Widget {\n    id: u32,\n}\n\npub enum Mode {\n    Fast,\n    Slow,\n}\n\npub trait Runner {\n    fn run(&self);\n}\n\npub fn start() -> u32 {\n    let x = run();\n    x\n}\n\npub const LIMIT: u32 = 5;\n",
            "src/helper.rs": "pub fn run() -> u32 { 1 }\n",
            "python/app.py": 'import os\nfrom utils.helper import greet\n\nclass Service:\n    def handle(self):\n        return greet("x")\n\ndef main():\n    return Service().handle()\n',
            "python/utils/helper.py": 'def greet(name):\n    return "hi " + name\n',
            "server/worker.py": "from jobs.queue import run_job\nimport json\n\nasync def main():\n    run_job()\n",
            "jobs/queue.py": "def run_job():\n    return None\n",
            "scripts/check.sh": "#!/bin/sh\nset -e\n./scripts/build.sh\nbash scripts/deploy.sh\n",
            "scripts/build.js": 'console.log("build");\n',
            "scripts/lint.js": 'console.log("lint");\n',
            "styles/main.css": '.root { color: red; }\n#header { margin: 0; }\n@import "./base.css";\nbody { background: url("/img/bg.png"); }\n',
            "public/index.html": '<html><head><link rel="stylesheet" href="/styles/main.css"></head><body><img src="img/logo.png"><script src="scripts/app.js"></script><div id="app"></div></body></html>\n',
            "empty.txt": "",
            "notes/unicode.txt": "héllo wörld — 你好\n",
            "assets/logo.png": b"\x89PNG\r\n\x1a\n\x00\x00\x00binary",
            "badutf/file.md": b"# Bad \xff\xfe bytes\n\ntext\n",
            "node_modules/pkg/index.js": "export const nm = 1;\n",
            "dist/out.js": "export const out = 1;\n",
            "build/z.js": "export const z = 1;\n",
            "coverage/c.js": "export const c = 1;\n",
            "target/t.js": "export const t = 1;\n",
            ".git/HEAD": "ref: refs/heads/main\n",
            "vendored/README.txt": "vendor\n",
            "empty-dir/.keep": "",
            "deep/a/b/c/file.ts": "export function deepFn() { return 1; }\n",
        }
        for path, content in files.items():
            write(r2, path, content)
        os.makedirs(os.path.join(r2, "truly-empty"), exist_ok=True)
    # r3: ignored dirs only plus one doc
    r3 = os.path.join(fx, "r3")
    if not os.path.isdir(r3):
        write(r3, "node_modules/x/index.js", "x\n")
        write(r3, "dist/a.js", "a\n")
        write(r3, "docs/readme.md", "# Only Doc\n")
    # r4: empty repo
    os.makedirs(os.path.join(fx, "r4"), exist_ok=True)
    # r5: unicode filenames
    r5 = os.path.join(fx, "r5")
    if not os.path.isdir(r5):
        write(r5, "café.txt", "café\n")
        write(r5, "文档.md", "# 文档\n\n## 标题\n\ntext\n")
        write(r5, "src/ünïcode.js", "export function unicodé() { return 1; }\nconst π = 3.14;\n")
        write(r5, "ä.js", "export const a = 1;\n")
        write(r5, "Zebra.js", "export const z = 1;\n")
        write(r5, "apple.js", "export const a = 2;\n")
    # r6: > MAX_SCAN_FILES and a >1MB source file
    r6 = os.path.join(fx, "r6")
    if not os.path.isdir(r6):
        for i in range(2600):
            write(r6, "src/f%04d.txt" % i, "x\n")
        write(r6, "big.js", "export const big = 1;\n" + "// pad\n" * 200000)
        write(r6, "src/main.js", "export function main() { return 1; }\n")
    return fx


def norm(b):
    s = b.decode("utf-8", "replace")
    s = re.sub(r'"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z"', '"TS"', s)
    # ageHours is derived from the current clock; two runs a few ms apart can
    # round differently, so mask it just like the timestamps.
    return re.sub(r'"ageHours":\s*-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?', '"ageHours": AGE', s)


def run(cmd, cwd):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True)
    return p.stdout, p.stderr, p.returncode


def mode_of(args):
    joined = " ".join(args)
    if "--help" in args or "-h" in args:
        return "help"
    if "--session" in args or "--start-session" in args:
        return "session"
    if "--agent" in args or any(a.startswith("--agent=") for a in args):
        return "agent"
    if "--manifest" in args:
        return "manifest"
    if "--list-packs" in args or "--list-agents" in args or "--list-api" in args:
        return "list"
    if "--compression" in args or any(a.startswith("--compression=") for a in args):
        return "compression"
    for path in args:
        if not path.startswith("--") and path.startswith("/nope"):
            return "errors"
    if "/nope" in joined or "--pack bogus" in joined or "--format xml" in joined:
        return "errors"
    if "--pack" in args or any(a.startswith("--pack=") for a in args):
        return "pack"
    if "--format" in args and "markdown" in args:
        return "markdown"
    if any(a == "--format=markdown" for a in args):
        return "markdown"
    if "--format" in args and "json" in args:
        return "json"
    return "json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="/home/tarun/.hermes/cache/scratch/repo-intel-diff")
    ap.add_argument("--real-repo", default="")
    ap.add_argument("--quick", action="store_true")
    opts = ap.parse_args()
    workdir = opts.workdir
    os.makedirs(workdir, exist_ok=True)
    fx = make_fixtures(workdir)
    real = opts.real_repo
    if not real:
        snap = "/home/tarun/.hermes/cache/scratch/snap"
        real = snap if os.path.isdir(snap) else "/home/tarun/work/Blood-AI-Switchboard"
    cwd = "/home/tarun/work/Blood-AI-Switchboard"
    cases = []
    for name in ["r1", "r2", "r3", "r4", "r5"]:
        repo = os.path.join(fx, name)
        cases += [
            ([repo], "json"),
            ([repo, "--format", "markdown"], "markdown"),
            ([repo, "--format", "json"], "json"),
            ([repo, "--manifest"], "manifest"),
            ([repo, "--list-packs"], "list"),
            ([repo, "--list-agents"], "list"),
            ([repo, "--list-api"], "list"),
            ([repo, "--pack", "implementation", "--format", "markdown"], "pack"),
            ([repo, "--pack", "verification", "--format", "json"], "pack"),
            ([repo, "--pack", "bogus"], "errors"),
            ([repo, "--format", "xml"], "errors"),
            ([repo, "--agent", "codex"], "agent"),
            ([repo, "--agent", "gemini", "--format", "markdown"], "agent"),
            ([repo, "--agent", "claude", "--format", "json"], "agent"),
            ([repo, "--agent", "unknown"], "errors"),
            ([repo, "--session", "--agent", "codex", "--task", "verification", "--headroom-healthy", "--rtk-healthy", "--format", "markdown"], "session"),
            ([repo, "--session", "--agent", "zed", "--task", "risk_review"], "session"),
            ([repo, "--session", "--agent", "goose", "--task", "handoff", "--format", "json"], "session"),
            ([repo, "--session", "--agent", "codex", "--task", "bogus"], "errors"),
            ([repo, "--session", "--agent", "codex", "--query", "app feature", "--budget", "100", "--format", "markdown"], "session"),
            ([repo, "--pack", "implementation", "--format", "markdown", "--compression", "switchboard-pack-compaction"], "compression"),
            ([repo, "--pack", "risk_review", "--format", "json", "--compression", "chonkify"], "compression"),
        ]
    cases += [
        ([os.path.join(fx, "r6"), "--format", "markdown"], "markdown"),
        ([os.path.join(fx, "r6")], "json"),
        (["--help"], "help"),
        ([os.path.join(fx, "r2"), "-h"], "help"),
        (["/nope", "--format", "markdown"], "errors"),
        ([os.path.join(fx, "r2"), "--pack"], "json"),
        ([os.path.join(fx, "r2"), "--format"], "json"),
    ]
    if not opts.quick:
        cases += [
            ([real, "--format", "markdown"], "markdown"),
            ([real], "json"),
            ([real, "--manifest"], "manifest"),
            ([real, "--list-api"], "list"),
            ([real, "--agent", "codex"], "agent"),
            ([real, "--session", "--agent", "codex", "--task", "verification", "--headroom-healthy", "--rtk-healthy", "--format", "markdown"], "session"),
        ]
    counts = {}
    fails = 0
    for args, mode in cases:
        o = run(ORACLE + args, cwd)
        u = run(OURS + args, cwd)
        same_out = norm(o[0]) == norm(u[0])
        same_rc = o[2] == u[2]
        same_err = o[1] == u[1]
        ok = same_out and same_rc and same_err
        c = counts.setdefault(mode, [0, 0])
        c[1] += 1
        if ok:
            c[0] += 1
        else:
            fails += 1
            print("DIFF", mode, " ".join(args[-6:]), "rc", o[2], u[2], "out", len(o[0]), len(u[0]), "err", len(o[1]), len(u[1]))
            if not same_out:
                a, b = norm(o[0]).splitlines(), norm(u[0]).splitlines()
                for i in range(max(len(a), len(b))):
                    x = a[i] if i < len(a) else "<none>"
                    y = b[i] if i < len(b) else "<none>"
                    if x != y:
                        print("  OR:", x[:160])
                        print("  US:", y[:160])
                        break
            if not same_err:
                print("  ERR OR:", o[1][:160])
                print("  ERR US:", u[1][:160])
    print("\n== differential summary ==")
    total_p = total_n = 0
    for mode in sorted(counts):
        p, n = counts[mode]
        total_p += p
        total_n += n
        print(f"{mode:12s} {p}/{n}")
    print(f"TOTAL        {total_p}/{total_n}  failures={fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

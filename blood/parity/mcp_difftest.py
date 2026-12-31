#!/usr/bin/env python3
"""Differential test: Node oracle vs Blood MCP server (--mcp-serve).

Usage: python3 difftest.py [--workdir DIR] [--real-repo PATH] [--quick]

Drives both `node scripts/repo-intelligence.mjs <repo> --mcp-serve` and the
Blood `mcp` binary with the same sequence of JSON-RPC stdin transcripts on
fixture repos and compares stdout lines byte-for-byte, stderr, and exit code.
"""
import argparse
import json
import os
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
            "secrets/key.txt": "top secret\n",
            "data/app.db": "sqlite\n",
            "config.yaml": "name: r2\nitems:\n  - a\n",
            "Cargo.toml": '[package]\nname = "r2"\n',
            "src/lib.rs": "mod helper;\nuse crate::helper::run;\n\npub struct Widget {\n    id: u32,\n}\n\npub enum Mode {\n    Fast,\n    Slow,\n}\n\npub trait Runner {\n    fn run(&self);\n}\n\npub fn start() -> u32 {\n    let x = run();\n    x\n}\n\npub const LIMIT: u32 = 5;\n",
            "src/helper.rs": "pub fn run() -> u32 { 1 }\n",
            "python/app.py": 'import os\nfrom utils.helper import greet\n\nclass Service:\n    def handle(self):\n        return greet("x")\n\ndef main():\n    return Service().handle()\n',
            "python/utils/helper.py": 'def greet(name):\n    return "hi " + name\n',
            "scripts/check.sh": "#!/bin/sh\nset -e\n./scripts/build.sh\nbash scripts/deploy.sh\n",
            "scripts/build.js": 'console.log("build");\n',
            "styles/main.css": '.root { color: red; }\n#header { margin: 0; }\n@import "./base.css";\nbody { background: url("/img/bg.png"); }\n',
            "public/index.html": '<html><head><link rel="stylesheet" href="/styles/main.css"></head><body><img src="img/logo.png"><script src="scripts/app.js"></script><div id="app"></div></body></html>\n',
            "notes/unicode.txt": "héllo wörld — 你好\n",
            "assets/logo.png": b"\x89PNG\r\n\x1a\n\x00\x00\x00binary",
            "badutf/file.md": b"# Bad \xff\xfe bytes\n\ntext\n",
            "node_modules/pkg/index.js": "export const nm = 1;\n",
            "dist/out.js": "export const out = 1;\n",
            "deep/a/b/c/file.ts": "export function deepFn() { return 1; }\n",
        }
        for path, content in files.items():
            write(r2, path, content)
    r3 = os.path.join(fx, "r3")
    if not os.path.isdir(r3):
        write(r3, "node_modules/x/index.js", "x\n")
        write(r3, "docs/readme.md", "# Only Doc\n")
    r4 = os.path.join(fx, "r4")
    os.makedirs(r4, exist_ok=True)
    return fx


def reqs_to_bytes(reqs):
    out = []
    for r in reqs:
        if isinstance(r, str):
            out.append(r)
        else:
            out.append(json.dumps(r))
    return ("\n".join(out) + "\n").encode()


def call(i, name, args=None):
    params = {"name": name}
    if args is not None:
        params["arguments"] = args
    return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": params}


def build_cases(fx):
    r1 = os.path.join(fx, "r1")
    r2 = os.path.join(fx, "r2")
    r3 = os.path.join(fx, "r3")
    r4 = os.path.join(fx, "r4")
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "difftest", "version": "1"}}}
    cases = [
        ("initialize", r1, reqs_to_bytes([init])),
        ("notifications/initialized", r1, reqs_to_bytes([
            init,
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        ])),
        ("tools/list", r1, reqs_to_bytes([{"jsonrpc": "2.0", "id": 2, "method": "tools/list"}])),
        ("tool:switchboard.list_context_packs", r1, reqs_to_bytes([call(3, "switchboard.list_context_packs")])),
        ("tool:switchboard.get_repo_graph_summary", r1, reqs_to_bytes([call(4, "switchboard.get_repo_graph_summary")])),
        ("tool:repo_context_pack default", r1, reqs_to_bytes([call(5, "repo_context_pack")])),
        ("tool:repo_context_pack packId=verification", r1, reqs_to_bytes([call(6, "repo_context_pack", {"packId": "verification"})])),
        ("tool:repo_context_pack pack_id=handoff", r1, reqs_to_bytes([call(7, "repo_context_pack", {"pack_id": "handoff"})])),
        ("tool:repo_context_pack unknown pack", r1, reqs_to_bytes([call(8, "repo_context_pack", {"packId": "nope"})])),
        ("tool:repo_symbol_lookup add", r1, reqs_to_bytes([call(9, "repo_symbol_lookup", {"query": "add"})])),
        ("tool:repo_symbol_lookup case+depth", r1, reqs_to_bytes([call(10, "repo_symbol_lookup", {"query": "ADD", "depth": 1})])),
        ("tool:repo_symbol_lookup empty+limits", r1, reqs_to_bytes([call(11, "repo_symbol_lookup", {"query": "", "depth": 3, "max_tokens": 100})])),
        ("tool:repo_symbol_lookup invalid max_tokens", r1, reqs_to_bytes([call(12, "repo_symbol_lookup", {"max_tokens": 13000})])),
        ("tool:repo_symbol_lookup invalid depth", r1, reqs_to_bytes([call(13, "repo_symbol_lookup", {"depth": 4})])),
        ("tool:repo_symbol_lookup numeric strings", r1, reqs_to_bytes([call(14, "repo_symbol_lookup", {"depth": "2", "maxTokens": "100"})])),
        ("tool:repo_symbol_lookup fractional", r1, reqs_to_bytes([call(15, "repo_symbol_lookup", {"depth": 1.5, "max_tokens": 100.5})])),
        ("tool:repo_dependents_of add", r1, reqs_to_bytes([call(16, "repo_dependents_of", {"target": "add"})])),
        ("tool:repo_dependents_of src/ depth", r1, reqs_to_bytes([call(17, "repo_dependents_of", {"target": "src/", "depth": 2})])),
        ("tool:repo_dependents_of empty target", r1, reqs_to_bytes([call(18, "repo_dependents_of", {"target": "", "depth": 1})])),
        ("tool:build_context_pack default", r1, reqs_to_bytes([call(19, "switchboard.build_context_pack", {"packId": "implementation"})])),
        ("tool:build_context_pack task+budget", r1, reqs_to_bytes([call(20, "switchboard.build_context_pack", {"packId": "implementation", "task": "verification", "budget_tokens": 200})])),
        ("tool:build_context_pack tiny budget", r1, reqs_to_bytes([call(21, "switchboard.build_context_pack", {"packId": "implementation", "task": "zzzz", "budget_tokens": 10})])),
        ("tool:build_context_pack budget 0", r1, reqs_to_bytes([call(22, "switchboard.build_context_pack", {"packId": "implementation", "budget_tokens": 0})])),
        ("tool:build_context_pack task only", r1, reqs_to_bytes([call(23, "switchboard.build_context_pack", {"packId": "verification", "task": "test build smoke release validation"})])),
        ("tool:build_context_pack invalid max_tokens", r1, reqs_to_bytes([call(24, "switchboard.build_context_pack", {"max_tokens": 99999, "task": "x"})])),
        ("unknown tool", r1, reqs_to_bytes([call(25, "bogus", {})])),
        ("unknown tool without id", r1, reqs_to_bytes([{"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "bogus"}}])),
        ("unknown method", r1, reqs_to_bytes([{"jsonrpc": "2.0", "id": 26, "method": "bogus/method"}])),
        ("notification unknown method", r1, reqs_to_bytes([
            {"jsonrpc": "2.0", "method": "bogus/notif"},
            {"jsonrpc": "2.0", "id": 27, "method": "ping"},
        ])),
        ("notification initialized with id", r1, reqs_to_bytes([{"jsonrpc": "2.0", "id": 28, "method": "notifications/initialized"}])),
        ("malformed json: property name", r1, reqs_to_bytes(["{bad json"])),
        ("malformed json: unexpected token", r1, reqs_to_bytes(['{"a":}'])),
        ("malformed json: truncated object", r1, reqs_to_bytes(['{"a":1'])),
        ("malformed json: truncated array", r1, reqs_to_bytes(['[1,', '['])),
        ("malformed json: number forms", r1, reqs_to_bytes(['{"a":01}', '{"a":-}', '{"a":1.}', '{"a":1e}', '{"a":1e+}', '123abc'])),
        ("malformed json: strings", r1, reqs_to_bytes(['{"a":"x\\q"}', '{"a":"x\\u12"}', '{"a":"x'])),
        ("malformed json: trailing garbage", r1, reqs_to_bytes(['{}x', '{"a":1 "b":2}', '{"a":truex}'])),
        ("malformed json: literals", r1, reqs_to_bytes(['trux', 'tru1', 'tru"', '{"a":tru}', 'NaN', 'Infinity', 'undefined'])),
        ("malformed json: context window", r1, reqs_to_bytes(['{"a":"hello world this is long","b":"more text here to exceed snippet","c":bad}', '[' + '1,' * 10 + '@]'])),
        ("null request body", r1, reqs_to_bytes(['null'])),
        ("primitive request bodies", r1, reqs_to_bytes(['5', 'true', '"str"', '[]', '{}'])),
        ("id types", r1, reqs_to_bytes([
            {"jsonrpc": "2.0", "id": "str-id", "method": "ping"},
            {"jsonrpc": "2.0", "id": 0, "method": "ping"},
            {"jsonrpc": "2.0", "id": False, "method": "ping"},
            {"jsonrpc": "2.0", "id": None, "method": "ping"},
            {"jsonrpc": "2.0", "id": [1, 2], "method": "ping"},
            {"jsonrpc": "2.0", "id": {"a": 1}, "method": "ping"},
            '{"jsonrpc":"2.0","id":1.50,"method":"ping"}',
            '{"jsonrpc":"2.0","id":1e2,"method":"ping"}',
            '{"jsonrpc":"2.0","id":-0,"method":"ping"}',
            '{"jsonrpc":"2.0","id":1e400,"method":"ping"}',
        ])),
        ("method value types", r1, reqs_to_bytes([
            {"jsonrpc": "2.0", "id": 40, "method": 5},
            {"jsonrpc": "2.0", "id": 41, "method": ["a", "b"]},
            {"jsonrpc": "2.0", "id": 42, "method": {"x": 1}},
            {"jsonrpc": "2.0", "id": 43, "method": None},
            {"jsonrpc": "2.0", "id": 44},
        ])),
        ("tools/call missing params", r1, reqs_to_bytes([
            {"jsonrpc": "2.0", "id": 45, "method": "tools/call"},
            {"jsonrpc": "2.0", "id": 46, "method": "tools/call", "params": {}},
            {"jsonrpc": "2.0", "id": 47, "method": "tools/call", "params": "x"},
            {"jsonrpc": "2.0", "id": 48, "method": "tools/call", "params": []},
            {"jsonrpc": "2.0", "id": 49, "method": "tools/call", "params": {"name": "repo_symbol_lookup", "arguments": None}},
            {"jsonrpc": "2.0", "id": 50, "method": "tools/call", "params": {"name": "repo_symbol_lookup", "arguments": 5}},
            {"jsonrpc": "2.0", "id": 51, "method": "tools/call", "params": {"name": None}},
        ])),
        ("argument value coercion", r1, reqs_to_bytes([
            call(52, "repo_symbol_lookup", {"query": 5}),
            call(53, "repo_symbol_lookup", {"max_tokens": True, "depth": False}),
            call(54, "repo_symbol_lookup", {"max_tokens": "abc", "depth": "x"}),
            call(55, "repo_symbol_lookup", {"max_tokens": 0, "depth": -1}),
            call(56, "repo_symbol_lookup", {"max_tokens": 12000, "depth": 3}),
            call(57, "repo_symbol_lookup", {"max_tokens": 12000.5}),
            call(58, "repo_dependents_of", {"target": 5}),
            call(59, "repo_dependents_of", {"target": ["a", "b"]}),
            call(60, "repo_dependents_of", {"target": {"x": 1}}),
            call(61, "switchboard.build_context_pack", {"packId": "implementation", "task": 5, "budget_tokens": 500}),
            call(62, "switchboard.build_context_pack", {"packId": "implementation", "task": None, "budget_tokens": 500}),
            call(63, "switchboard.build_context_pack", {"packId": "implementation", "task": "", "budget_tokens": 300}),
            call(64, "switchboard.build_context_pack", {"packId": "implementation", "task": "app feature UI state", "budget_tokens": 50.7}),
            call(65, "switchboard.build_context_pack", {"packId": "implementation", "task": "app feature UI state", "budget_tokens": -5}),
            call(66, "switchboard.build_context_pack", {"packId": "implementation", "task": "app feature UI state", "max_tokens": 100, "budget_tokens": 300}),
            call(67, "repo_context_pack", {"packId": None, "id": "handoff"}),
            call(68, "repo_context_pack", {"packId": True}),
            call(69, "repo_context_pack", {"packId": ["handoff"]}),
        ])),
        ("multi-line transcript with blank lines", r1, reqs_to_bytes([
            init,
            "",
            "   ",
            "\t" + json.dumps({"jsonrpc": "2.0", "id": 70, "method": "ping"}) + "  ",
            json.dumps(call(71, "repo_symbol_lookup", {"query": "add"})),
            json.dumps(call(72, "repo_dependents_of", {"target": "add"})),
            json.dumps({"jsonrpc": "2.0", "id": 73, "method": "tools/list"}),
        ])),
        ("crlf line endings", r1, ("\r\n".join([
            json.dumps(init),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps(call(74, "repo_symbol_lookup", {"query": "add"})),
        ]) + "\r\n").encode()),
        ("eof without trailing newline", r1, b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n{"jsonrpc":"2.0","id":2,"method":"ping"}'),
        ("empty input", r1, b""),
        ("r2 all tools", r2, reqs_to_bytes([
            init,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            call(3, "switchboard.list_context_packs"),
            call(4, "switchboard.get_repo_graph_summary"),
            call(5, "repo_context_pack", {"packId": "implementation"}),
            call(6, "repo_context_pack", {"packId": "risk_review"}),
            call(7, "repo_symbol_lookup", {"query": "add", "depth": 3}),
            call(8, "repo_symbol_lookup", {"depth": 2, "max_tokens": 1000}),
            call(9, "repo_dependents_of", {"target": "utils", "depth": 3}),
            call(10, "repo_dependents_of", {"target": "src/api.ts", "depth": 2}),
            call(11, "switchboard.build_context_pack", {"packId": "implementation", "task": "verification", "budget_tokens": 100}),
            call(12, "switchboard.build_context_pack", {"packId": "risk_review", "task": "app feature UI state", "budget_tokens": 300}),
            call(13, "switchboard.build_context_pack", {"packId": "risk_review", "task": "desktop tauri rust", "budget_tokens": 400}),
        ])),
        ("r3 ignored dirs repo", r3, reqs_to_bytes([
            call(1, "repo_context_pack"),
            call(2, "repo_symbol_lookup", {"query": "doc"}),
            call(3, "repo_dependents_of", {}),
            call(4, "switchboard.build_context_pack", {"packId": "handoff", "task": "doc", "budget_tokens": 50}),
        ])),
        ("r4 empty repo", r4, reqs_to_bytes([
            init,
            call(1, "repo_context_pack"),
            call(2, "repo_symbol_lookup", {}),
            call(3, "repo_dependents_of", {}),
            call(4, "switchboard.list_context_packs"),
            call(5, "switchboard.get_repo_graph_summary"),
            call(6, "switchboard.build_context_pack", {"packId": "implementation", "task": "anything", "budget_tokens": 50}),
        ])),
    ]
    return cases


def run(cmd, repo, transcript):
    p = subprocess.run(cmd + [repo, "--mcp-serve"], input=transcript, capture_output=True)
    return p.stdout, p.stderr, p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="/home/tarun/.hermes/cache/scratch/mcp-diff")
    ap.add_argument("--real-repo", default="")
    ap.add_argument("--quick", action="store_true")
    opts = ap.parse_args()
    os.makedirs(opts.workdir, exist_ok=True)
    fx = make_fixtures(opts.workdir)
    cases = build_cases(fx)
    if not opts.quick:
        real = opts.real_repo or "/home/tarun/work/Blood-AI-Switchboard"
        if os.path.isdir(real):
            cases.append(("real repo sweep", real, reqs_to_bytes([
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                call(3, "switchboard.list_context_packs"),
                call(4, "repo_context_pack", {"packId": "implementation"}),
                call(5, "repo_symbol_lookup", {"query": "summary", "depth": 2}),
                call(6, "repo_dependents_of", {"target": "src", "depth": 1}),
            ])))
    total_lines = 0
    matched_lines = 0
    case_pass = 0
    case_fail = 0
    for name, repo, transcript in cases:
        o_out, o_err, o_rc = run(ORACLE, repo, transcript)
        u_out, u_err, u_rc = run(OURS, repo, transcript)
        o_lines = o_out.split(b"\n")
        u_lines = u_out.split(b"\n")
        lines_n = max(len(o_lines), len(u_lines))
        lines_ok = 0
        first_diff = None
        for i in range(lines_n):
            a = o_lines[i] if i < len(o_lines) else b"<missing>"
            b = u_lines[i] if i < len(u_lines) else b"<missing>"
            total_lines += 1
            if a == b:
                lines_ok += 1
                matched_lines += 1
            elif first_diff is None:
                first_diff = (i, a, b)
        rc_ok = o_rc == u_rc
        err_ok = o_err == u_err
        ok = (lines_ok == lines_n) and rc_ok and err_ok
        if ok:
            case_pass += 1
            print(f"PASS {name:48s} lines={lines_n} rc={o_rc}")
        else:
            case_fail += 1
            print(f"DIFF {name:48s} lines={lines_n} matched={lines_ok} rc {o_rc}/{u_rc} err_ok={err_ok}")
            if first_diff is not None:
                i, a, b = first_diff
                print(f"  line {i}")
                print(f"  OR: {a[:260]!r}")
                print(f"  US: {b[:260]!r}")
            if not err_ok:
                print(f"  ERR OR: {o_err[:200]!r}")
                print(f"  ERR US: {u_err[:200]!r}")
    print("\n== differential summary ==")
    print(f"cases  {case_pass}/{case_pass + case_fail} passed")
    print(f"lines  {matched_lines}/{total_lines} byte-identical")
    return 1 if case_fail else 0


if __name__ == "__main__":
    sys.exit(main())

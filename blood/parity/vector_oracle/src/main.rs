use serde_json::{Map, Value};
use std::io::Read;

const PREFIXES: [&str; 3] = ["ai-switchboard", "mac-ai-switchboard", "headroom"];
const ANTHROPIC: &str = "http://127.0.0.1:6767";
const OPENAI: &str = "http://127.0.0.1:6767/v1";

fn parse_json_object(raw: &str) -> Result<Map<String, Value>, String> {
    let value: Value = match serde_json::from_str(raw) {
        Ok(v) => v,
        Err(_) => json5::from_str(raw)
            .map_err(|_| "parsing {P} failed (JSON/JSON5); refusing to overwrite potentially valid user settings".to_string())?,
    };
    value
        .as_object()
        .cloned()
        .ok_or_else(|| "{P} must contain a top-level JSON object".to_string())
}

fn marker_start(prefix: &str, id: &str) -> String {
    format!("# >>> {prefix}:{id} >>>")
}
fn marker_end(prefix: &str, id: &str) -> String {
    format!("# <<< {prefix}:{id} <<<")
}

fn strip_marker_with_prefix(content: &str, id: &str, prefix: &str) -> String {
    let start = marker_start(prefix, id);
    let end = marker_end(prefix, id);
    let (Some(si), Some(ei)) = (content.find(&start), content.find(&end)) else {
        return content.to_string();
    };
    let tail = content[ei + end.len()..].trim_start_matches('\n');
    let head = content[..si].trim_end();
    let mut rebuilt = String::new();
    rebuilt.push_str(head);
    if !rebuilt.is_empty() && !tail.is_empty() {
        rebuilt.push('\n');
    }
    rebuilt.push_str(tail);
    rebuilt
}

fn strip_marker(content: &str, id: &str) -> String {
    let mut cur = content.to_string();
    for p in PREFIXES {
        cur = strip_marker_with_prefix(&cur, id, p);
    }
    cur
}

fn strip_legacy_table(content: &str) -> String {
    let mut out: Vec<&str> = Vec::new();
    let mut dropping = false;
    for line in content.lines() {
        let t = line.trim();
        if t == "[model_providers.headroom]" {
            dropping = true;
            continue;
        }
        if dropping && t.starts_with('[') && t.ends_with(']') {
            dropping = false;
        }
        if !dropping {
            out.push(line);
        }
    }
    out.join("\n")
}

fn strip_codex_managed(content: &str) -> String {
    let without = strip_marker(&strip_marker(content, "codex_cli"), "codex_cli_provider");
    let orphan = "openai_base_url = \"http://127.0.0.1:";
    strip_legacy_table(&without)
        .lines()
        .filter(|line| {
            let t = line.trim();
            !(t == "model_provider = \"headroom\"" || (t.starts_with(orphan) && t.ends_with("/v1\"")))
        })
        .collect::<Vec<_>>()
        .join("\n")
}

fn codex_marker_block(id: &str, body: &str) -> String {
    format!("{}\n{}\n{}\n", marker_start("ai-switchboard", id), body, marker_end("ai-switchboard", id))
}

fn codex_render(existing: &str, requires_auth: bool) -> String {
    let mid = strip_codex_managed(existing);
    let mid = mid.trim();
    let root = "model_provider = \"headroom\"\nopenai_base_url = \"http://127.0.0.1:6767/v1\"";
    let mut table = format!(
        "[model_providers.headroom]\nname = \"Headroom persistent proxy\"\nbase_url = \"{OPENAI}\"\nsupports_websockets = true"
    );
    if requires_auth {
        table.push_str("\nrequires_openai_auth = true");
    }
    let mut out = codex_marker_block("codex_cli", root);
    if !mid.is_empty() {
        out.push('\n');
        out.push_str(mid);
        out.push('\n');
    }
    out.push('\n');
    out.push_str(&codex_marker_block("codex_cli_provider", &table));
    out
}

fn json_pretty(v: &Value) -> String {
    serde_json::to_string_pretty(v).unwrap()
}

fn claude_env(raw: &str, key: &str, value: &str) -> Result<String, String> {
    let mut root = if raw.is_empty() { Map::new() } else { parse_json_object(raw)? };
    if !root.get("env").map(|v| v.is_object()).unwrap_or(false) {
        root.insert("env".into(), Value::Object(Map::new()));
    }
    let env_obj = root.get_mut("env").and_then(|v| v.as_object_mut()).unwrap();
    let next = Value::String(value.to_string());
    let changed = match env_obj.get(key) {
        Some(existing) if existing == &next => false,
        _ => {
            env_obj.insert(key.to_string(), next);
            true
        }
    };
    if !changed {
        return Ok("UNCHANGED".to_string());
    }
    Ok(json_pretty(&Value::Object(root)))
}

fn entry_contains_hook(entry: &Value, fragment: &str) -> bool {
    entry
        .get("hooks")
        .and_then(|h| h.as_array())
        .map(|hooks| {
            hooks.iter().any(|hook| {
                hook.get("command")
                    .and_then(|c| c.as_str())
                    .map(|c| c.contains(fragment))
                    .unwrap_or(false)
            })
        })
        .unwrap_or(false)
}

fn claude_hook(raw: &str, hook_path: &str, matcher: &str, marker: &str) -> Result<String, String> {
    let mut content = if raw.is_empty() { Value::Object(Map::new()) } else { Value::Object(parse_json_object(raw)?) };
    let present = content
        .get("hooks")
        .and_then(|v| v.get("PreToolUse"))
        .and_then(|v| v.as_array())
        .map(|entries| {
            entries.iter().any(|entry| {
                entry
                    .get("hooks")
                    .and_then(|h| h.as_array())
                    .map(|hooks| {
                        hooks.iter().any(|hook| hook.get("command").and_then(|c| c.as_str()) == Some(hook_path))
                    })
                    .unwrap_or(false)
            })
        })
        .unwrap_or(false);
    if present {
        return Ok("UNCHANGED".to_string());
    }
    let root = content.as_object_mut().unwrap();
    if !root.get("hooks").map(|v| v.is_object()).unwrap_or(false) {
        root.insert("hooks".into(), Value::Object(Map::new()));
    }
    let hooks_obj = root.get_mut("hooks").and_then(|v| v.as_object_mut()).unwrap();
    if !hooks_obj.get("PreToolUse").map(|v| v.is_array()).unwrap_or(false) {
        hooks_obj.insert("PreToolUse".into(), Value::Array(Vec::new()));
    }
    let arr = hooks_obj.get_mut("PreToolUse").and_then(|v| v.as_array_mut()).unwrap();
    arr.retain(|e| !entry_contains_hook(e, marker));
    arr.push(serde_json::json!({"matcher": matcher, "hooks": [{"type": "command", "command": hook_path}]}));
    Ok(json_pretty(&content))
}

fn vscode_legacy(raw: &str) -> Result<String, String> {
    let mut obj = parse_json_object(raw)?;
    let mut changed = false;
    for key in ["openai.baseUrl", "anthropic.baseUrl"] {
        if let Some(Value::String(v)) = obj.get(key) {
            if v == "http://127.0.0.1:6767" {
                changed |= obj.remove(key).is_some();
            }
        }
    }
    if !changed {
        return Ok("UNCHANGED".to_string());
    }
    Ok(json_pretty(&Value::Object(obj)))
}

fn opencode_apply(raw: &str) -> Result<String, String> {
    let mut root = if raw.is_empty() { Map::new() } else { parse_json_object(raw)? };
    let provider_value = root.entry("provider".to_string()).or_insert_with(|| Value::Object(Map::new()));
    if !provider_value.is_object() {
        return Err("{P} provider key must be an object before Switchboard can manage OpenCode.".to_string());
    }
    let provider = provider_value.as_object_mut().unwrap();
    let next = serde_json::json!({
        "npm": "@ai-sdk/openai",
        "name": "AI Switchboard",
        "options": { "baseURL": OPENAI },
        "models": { "headroom": { "name": "Headroom Router" } }
    });
    let changed = match provider.get("headroom") {
        Some(existing) if existing == &next => false,
        _ => {
            provider.insert("headroom".to_string(), next);
            true
        }
    };
    if !changed {
        return Ok("UNCHANGED".to_string());
    }
    Ok(json_pretty(&Value::Object(root)))
}

fn marker_settings(raw: &str, suffix: &str, desc: &str) -> Result<String, String> {
    let mut root = if raw.is_empty() { Map::new() } else { parse_json_object(raw)? };
    let marker = format!("ai-switchboard:{suffix}");
    let mut changed = false;
    let mut set = |key: &str, value: &str| -> bool {
        let next = Value::String(value.to_string());
        match root.get(key) {
            Some(existing) if existing == &next => false,
            _ => {
                root.insert(key.to_string(), next);
                true
            }
        }
    };
    changed |= set(&format!("// >>> {marker} >>>"), &format!("Managed by AI Switchboard for {desc}."));
    changed |= set("anthropic.baseUrl", ANTHROPIC);
    changed |= set(&format!("// <<< {marker} <<<"), "End of managed block.");
    if !changed {
        return Ok("UNCHANGED".to_string());
    }
    Ok(json_pretty(&Value::Object(root)))
}

fn grok_section_bounds(lines: &[&str]) -> Option<(usize, usize)> {
    let start = lines.iter().position(|l| l.trim() == "[endpoints]")?;
    let end = lines
        .iter()
        .enumerate()
        .skip(start + 1)
        .find(|(_, l)| {
            let t = l.trim();
            t.starts_with('[') && !t.starts_with('#')
        })
        .map(|(i, _)| i)
        .unwrap_or(lines.len());
    Some((start, end))
}

fn grok_apply(raw: &str) -> Result<String, String> {
    let start_marker = "# >>> ai-switchboard:grok >>>";
    let end_marker = "# <<< ai-switchboard:grok <<<";
    let endpoint_line = format!("models_base_url = \"{OPENAI}\"");
    let present = raw.contains(start_marker) && raw.contains(end_marker);
    if present {
        let s = raw.find(start_marker).unwrap();
        let e = raw[s..].find(end_marker).unwrap();
        if raw[s..s + e].contains(&endpoint_line) {
            return Ok("UNCHANGED".to_string());
        }
        return Err("drifted".to_string());
    }
    let lines: Vec<&str> = raw.lines().collect();
    let had_trailing = raw.ends_with('\n');
    if let Some((ss, se)) = grok_section_bounds(&lines) {
        let endpoint = lines
            .iter()
            .enumerate()
            .skip(ss + 1)
            .take(se.saturating_sub(ss + 1))
            .find(|(_, l)| {
                let t = l.trim_start();
                t.starts_with("models_base_url")
                    && t.get("models_base_url".len()..)
                        .is_some_and(|r| r.trim_start().starts_with('='))
            })
            .map(|(i, _)| i);
        if endpoint.is_some() {
            return Err("unmanaged endpoint".to_string());
        }
        let mut new_lines: Vec<&str> = Vec::new();
        for (i, l) in lines.iter().enumerate() {
            if i == se {
                new_lines.push(start_marker);
                new_lines.push(endpoint_line.as_str());
                new_lines.push(end_marker);
            }
            new_lines.push(l);
        }
        if se == lines.len() {
            new_lines.push(start_marker);
            new_lines.push(endpoint_line.as_str());
            new_lines.push(end_marker);
        }
        let mut next = new_lines.join("\n");
        if had_trailing || !next.ends_with('\n') {
            next.push('\n');
        }
        return Ok(next);
    }
    let mut next = raw.to_string();
    if !next.is_empty() && !next.ends_with('\n') {
        next.push('\n');
    }
    if !next.is_empty() {
        next.push('\n');
    }
    next.push_str("[endpoints]\n");
    next.push_str(start_marker);
    next.push('\n');
    next.push_str(&endpoint_line);
    next.push('\n');
    next.push_str(end_marker);
    next.push('\n');
    Ok(next)
}

fn yaml_read(raw: &str) -> Result<serde_yaml::Mapping, String> {
    if raw.is_empty() {
        return Ok(serde_yaml::Mapping::new());
    }
    let value: serde_yaml::Value = serde_yaml::from_str(raw).map_err(|_| "parsing YAML config".to_string())?;
    value.as_mapping().cloned().ok_or_else(|| "must contain a YAML mapping".to_string())
}

fn continue_apply(raw: &str) -> Result<String, String> {
    let mut root = yaml_read(raw)?;
    let skey = |k: &str| serde_yaml::Value::String(k.to_string());
    if !root.contains_key(&skey("name")) {
        root.insert(skey("name"), serde_yaml::Value::String("AI Switchboard Continue Routing".into()));
    }
    if !root.contains_key(&skey("version")) {
        root.insert(skey("version"), serde_yaml::Value::String("0.0.1".into()));
    }
    if !root.contains_key(&skey("schema")) {
        root.insert(skey("schema"), serde_yaml::Value::String("v1".into()));
    }
    let models = root.entry(skey("models")).or_insert_with(|| serde_yaml::Value::Sequence(Vec::new()));
    let seq = models.as_sequence_mut().ok_or_else(|| "models key must be an array".to_string())?;
    let matches = |entry: &serde_yaml::Value| -> bool {
        let Some(m) = entry.as_mapping() else { return false };
        let s = |k: &str| m.get(serde_yaml::Value::String(k.to_string())).and_then(|v| v.as_str()).map(|x| x.to_string());
        s("name").as_deref() == Some("AI Switchboard")
            && s("provider").as_deref() == Some("openai")
            && s("model").as_deref() == Some("headroom")
            && s("apiBase").as_deref() == Some(OPENAI)
    };
    if seq.iter().any(|e| matches(e)) {
        return Ok("UNCHANGED".to_string());
    }
    let mut model = serde_yaml::Mapping::new();
    model.insert(skey("name"), serde_yaml::Value::String("AI Switchboard".into()));
    model.insert(skey("provider"), serde_yaml::Value::String("openai".into()));
    model.insert(skey("model"), serde_yaml::Value::String("headroom".into()));
    model.insert(skey("apiBase"), serde_yaml::Value::String(OPENAI.into()));
    model.insert(
        skey("roles"),
        serde_yaml::Value::Sequence(vec![
            serde_yaml::Value::String("chat".into()),
            serde_yaml::Value::String("edit".into()),
            serde_yaml::Value::String("apply".into()),
        ]),
    );
    seq.push(serde_yaml::Value::Mapping(model));
    serde_yaml::to_string(&serde_yaml::Value::Mapping(root)).map_err(|e| e.to_string())
}

fn aider_apply(raw: &str) -> Result<String, String> {
    let mut root = yaml_read(raw)?;
    let key = serde_yaml::Value::String("openai-api-base".into());
    match root.get(&key).and_then(|v| v.as_str()) {
        Some(cur) if cur == OPENAI => return Ok("UNCHANGED".to_string()),
        Some(_) => return Err("already defines openai-api-base".to_string()),
        None => {}
    }
    root.insert(key, serde_yaml::Value::String(OPENAI.into()));
    serde_yaml::to_string(&serde_yaml::Value::Mapping(root)).map_err(|e| e.to_string())
}

fn goose_apply(raw: &str, kind: &str) -> Result<String, String> {
    let mut root = yaml_read(raw)?;
    let skey = |k: &str| serde_yaml::Value::String(k.to_string());
    let active = root.get(skey("active_provider")).and_then(|v| v.as_str()).map(|s| s.to_lowercase());
    let kind_actual = match active.as_deref() {
        Some("openai") => "openai",
        Some("anthropic") => "anthropic",
        _ => return Err("blocked".to_string()),
    };
    if kind_actual != kind {
        return Err("kind mismatch".to_string());
    }
    let matches = |root: &serde_yaml::Mapping| -> bool {
        if kind_actual == "openai" {
            root.get(skey("OPENAI_BASE_URL")).and_then(|v| v.as_str()) == Some(OPENAI)
                && root.get(skey("OPENAI_BASE_PATH")).and_then(|v| v.as_str()) == Some("v1/chat/completions")
        } else {
            root.get(skey("ANTHROPIC_HOST")).and_then(|v| v.as_str()) == Some(ANTHROPIC)
        }
    };
    if matches(&root) {
        return Ok("UNCHANGED".to_string());
    }
    if kind_actual == "openai" {
        root.insert(skey("OPENAI_BASE_URL"), serde_yaml::Value::String(OPENAI.into()));
        root.insert(skey("OPENAI_BASE_PATH"), serde_yaml::Value::String("v1/chat/completions".into()));
    } else {
        root.insert(skey("ANTHROPIC_HOST"), serde_yaml::Value::String(ANTHROPIC.into()));
    }
    serde_yaml::to_string(&serde_yaml::Value::Mapping(root)).map_err(|e| e.to_string())
}

fn sidecar_body(client: &str) -> String {
    let name = match client {
        "gemini_cli" => "Gemini CLI",
        "opencode" => "OpenCode",
        "cursor" => "Cursor",
        "grok_cli" => "Grok / xAI CLI",
        "aider" => "Aider",
        "continue" => "Continue",
        "goose" => "Goose",
        "qwen_code" => "Qwen Code",
        "amazon_q" => "Amazon Q Developer CLI",
        "windsurf" => "Windsurf",
        "zed_ai" => "Zed AI",
        _ => "Unknown",
    };
    if client == "goose" {
        return format!(
            "Managed by AI Switchboard.\nPurpose: reversible Goose Repo Memory MCP bridge marker alongside allowlisted native endpoint routing.\nReference proxy base: {OPENAI}\nBoundary: native setup writes only documented non-secret OpenAI/Anthropic endpoint fields; account state, secrets, provider credentials, and model selection remain manual.\nAdditional Goose provider fields remain gated until their documented schema and reversible lifecycle are proven."
        );
    }
    format!(
        "Managed by AI Switchboard.\nPurpose: reversible {name} routing-intent sidecar while active provider config support remains gated.\nProxy base: {OPENAI}\nBoundary: this file does not mutate account state, secrets, or undocumented provider config.\nNext promotion gate: replace this sidecar with a documented {name} config edit after dry-run, backup, verify, rollback, and Off cleanup pass."
    )
}


fn shell_double_quote(value: &str) -> String {
    value.replace('\\', "\\\\").replace('"', "\\\"").replace('$', "\\$").replace('`', "\\`")
}

fn managed_updated(existing: &str, block_id: &str, body: &str) -> String {
    let start = marker_start("ai-switchboard", block_id);
    let end = marker_end("ai-switchboard", block_id);
    let block = format!("{start}\n{body}\n{end}\n");
    for slug in PREFIXES {
        let ls = marker_start(slug, block_id);
        let le = marker_end(slug, block_id);
        if let (Some(a), Some(b)) = (existing.find(&ls), existing.find(&le)) {
            let end_with = b + le.len();
            let mut out = String::new();
            out.push_str(&existing[..a]);
            out.push_str(&block);
            if end_with < existing.len() {
                out.push_str(existing[end_with..].trim_start_matches('\n'));
            }
            return out;
        }
    }
    if existing.trim().is_empty() {
        block
    } else {
        format!("{}\n{}", existing.trim_end(), block)
    }
}

fn block_upsert(existing: &str, block_id: &str, body: &str) -> String {
    managed_updated(existing, block_id, body)
}

fn block_remove(existing: &str, block_id: &str) -> String {
    for slug in PREFIXES {
        let start = marker_start(slug, block_id);
        let end = marker_end(slug, block_id);
        if let (Some(a), Some(b)) = (existing.find(&start), existing.find(&end)) {
            if a >= b { continue; }
            let end_with = b + end.len();
            let tail = existing[end_with..].trim_start_matches('\n');
            let mut rebuilt = String::new();
            rebuilt.push_str(existing[..a].trim_end());
            if !rebuilt.is_empty() && !tail.is_empty() { rebuilt.push('\n'); }
            rebuilt.push_str(tail);
            if !rebuilt.is_empty() && !rebuilt.ends_with('\n') { rebuilt.push('\n'); }
            return rebuilt;
        }
    }
    existing.to_string()
}

fn build_rtk_hook(rtk: &str, python: &str) -> String {
    let rtk = shell_double_quote(rtk);
    let python = shell_double_quote(python);
    format!(
        r#"#!/usr/bin/env bash
set -euo pipefail

HEADROOM_RTK="{rtk}"
HEADROOM_PYTHON="{python}"

if [ ! -x "$HEADROOM_RTK" ] || [ ! -x "$HEADROOM_PYTHON" ]; then
  exit 0
fi

INPUT="$(cat)"
if [ -z "$INPUT" ]; then
  exit 0
fi

CMD="$("$HEADROOM_PYTHON" -c 'import json, sys; data = json.load(sys.stdin); cmd = data.get("tool_input", {{}}).get("command", ""); print(cmd if isinstance(cmd, str) else "")' <<<"$INPUT" 2>/dev/null || true)"
if [ -z "$CMD" ]; then
  exit 0
fi

REWRITTEN="$("$HEADROOM_RTK" rewrite "$CMD" 2>/dev/null || true)"
if [ -z "$REWRITTEN" ] || [ "$CMD" = "$REWRITTEN" ]; then
  exit 0
fi

if [ "${{REWRITTEN%% *}}" = "rtk" ]; then
  REWRITTEN="$HEADROOM_RTK${{REWRITTEN#rtk}}"
fi

FIRST_TOKEN="${{REWRITTEN%% *}}"
case "$FIRST_TOKEN" in
  /*)
    [ -x "$FIRST_TOKEN" ] || exit 0
    ;;
  *)
    command -v "$FIRST_TOKEN" >/dev/null 2>&1 || exit 0
    ;;
esac

HEADROOM_RTK_REWRITTEN="$REWRITTEN" "$HEADROOM_PYTHON" -c 'import json, os, sys; data = json.load(sys.stdin); tool_input = data.get("tool_input"); 
if not isinstance(tool_input, dict):
    sys.exit(0)
updated = dict(tool_input)
updated["command"] = os.environ["HEADROOM_RTK_REWRITTEN"]
json.dump({{"hookSpecificOutput": {{"hookEventName": "PreToolUse", "permissionDecision": "allow", "permissionDecisionReason": "Headroom RTK auto-rewrite", "updatedInput": updated}}}}, sys.stdout)' <<<"$INPUT" 2>/dev/null || exit 0
"#
    )
}

fn build_markitdown_hook(markitdown: &str, python: &str) -> String {
    let markitdown = shell_double_quote(markitdown);
    let python = shell_double_quote(python);
    format!(
        r#"#!/usr/bin/env bash
set -euo pipefail

HEADROOM_MARKITDOWN="{markitdown}"
HEADROOM_PYTHON="{python}"

if [ ! -x "$HEADROOM_MARKITDOWN" ] || [ ! -x "$HEADROOM_PYTHON" ]; then
  exit 0
fi

INPUT="$(cat)"
if [ -z "$INPUT" ]; then
  exit 0
fi

HEADROOM_MD_CACHE="${{TMPDIR:-/tmp}}/headroom-markitdown"
mkdir -p "$HEADROOM_MD_CACHE" 2>/dev/null || exit 0

HEADROOM_MARKITDOWN_BIN="$HEADROOM_MARKITDOWN" HEADROOM_MD_CACHE="$HEADROOM_MD_CACHE" "$HEADROOM_PYTHON" -c 'import json, os, sys, subprocess, hashlib
ALLOWED = {{".pdf"}}
MAX_BYTES = 25 * 1024 * 1024
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
tool_input = data.get("tool_input")
if not isinstance(tool_input, dict):
    sys.exit(0)
fp = tool_input.get("file_path")
if not isinstance(fp, str) or not fp:
    sys.exit(0)
if os.path.splitext(fp)[1].lower() not in ALLOWED:
    sys.exit(0)
try:
    st = os.stat(fp)
except OSError:
    sys.exit(0)
if st.st_size > MAX_BYTES:
    sys.exit(0)
binpath = os.environ["HEADROOM_MARKITDOWN_BIN"]
cache = os.environ["HEADROOM_MD_CACHE"]
key = hashlib.sha256((os.path.abspath(fp) + ":" + str(st.st_mtime_ns)).encode()).hexdigest()[:16]
out = os.path.join(cache, key + ".md")
if not (os.path.exists(out) and os.path.getsize(out) > 0):
    try:
        subprocess.run([binpath, fp, "-o", out], check=True, capture_output=True, timeout=120)
    except Exception:
        sys.exit(0)
if not (os.path.exists(out) and os.path.getsize(out) > 0):
    sys.exit(0)
updated = dict(tool_input)
updated["file_path"] = out
json.dump({{"hookSpecificOutput": {{"hookEventName": "PreToolUse", "permissionDecision": "allow", "permissionDecisionReason": "Headroom MarkItDown conversion", "updatedInput": updated}}}}, sys.stdout)' <<<"$INPUT" 2>/dev/null || exit 0
"#
    )
}

fn rtk_nudge(bin: &str) -> String {
    format!(
        "## Token-saving shell commands (Headroom RTK)\nRun shell commands through RTK to get compact, token-optimized output:\nprefix the command with `{bin} ` (for example `{bin} git status`,\n`{bin} ls -la`, `{bin} cargo build`). RTK passes through anything it\ndoes not optimize, so it is safe to use as a prefix for any command."
    )
}

fn office_nudge(bin: &str) -> String {
    format!(
        "## Reading Office documents (Headroom MarkItDown)\nThe Read tool cannot open .docx, .doc, .pptx, .ppt, .xlsx, or .xls files.\nTo read one, run `{bin} <path>` via Bash and use the Markdown it prints.\n(PDFs are handled automatically and need no special step.)"
    )
}

fn codex_md_nudge(bin: &str) -> String {
    format!(
        "## Reading documents (Headroom MarkItDown)\nTo read a .pdf, .docx, .doc, .pptx, .ppt, .xlsx, or .xls file, run\n`{bin} <path>` in the shell and use the Markdown it prints, rather than\nopening the raw file. This keeps large documents cheap to read."
    )
}

fn caveman_nudge(level: &str) -> String {
    match level {
        "aggressive" => "## Terse output (Switchboard Caveman, aggressive)\nDefault to terse output everywhere. Lead with the answer or result; cut\npreamble, restated questions, and summaries of what you just did. Prefer\nfragments and short synonyms. Still include any legal, safety, or\ndebugging detail the task actually requires -- brevity never overrides\ncorrectness or required disclosure.".to_string(),
        "compact_chinese" => "## Terse output (Switchboard Caveman, compact Chinese experimental)\nUse compact Chinese only for private internal planning notes, scratch\nhandoffs, and hidden working prompts when that reduces tokens. Keep all\nuser-visible replies, commit messages, PR notes, legal, safety,\ndebugging, and release-readiness content in the user's requested\nlanguage with complete required detail. Never translate code, commands,\nfile paths, identifiers, error text, secrets, citations, or quoted\nsource material. If compact Chinese could make verification ambiguous,\nuse terse English instead.".to_string(),
        _ => "## Terse output (Switchboard Caveman, scoped)\nFor command summaries, PR notes, and handoffs, keep output terse: lead\nwith the result and drop preamble and self-summaries. Do NOT shorten\nlegal, safety, or debugging content -- keep those complete even when the\nsurrounding prose is terse.".to_string(),
    }
}

fn markitdown_permission(raw: &str, shim: &str) -> Result<String, String> {
    let entry = format!("Bash({shim} *)");
    let mut content = if raw.trim().is_empty() {
        Value::Object(Map::new())
    } else {
        Value::Object(parse_json_object(raw)?)
    };
    let root = content.as_object_mut().unwrap();
    let perm = root
        .entry("permissions")
        .or_insert_with(|| Value::Object(Map::new()))
        .as_object_mut()
        .ok_or_else(|| "permissions is not an object".to_string())?;
    let allow = perm
        .entry("allow")
        .or_insert_with(|| Value::Array(Vec::new()))
        .as_array_mut()
        .ok_or_else(|| "permissions.allow is not an array".to_string())?;
    let already = allow.iter().any(|v| v.as_str() == Some(entry.as_str()));
    if already {
        return Ok("UNCHANGED".to_string());
    }
    allow.push(Value::String(entry));
    Ok(json_pretty(&content))
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let mode = args.get(1).map(|s| s.as_str()).unwrap_or("");
    let mut raw = String::new();
    let _ = std::io::stdin().read_to_string(&mut raw);
    let arg = |i: usize| args.get(i).cloned().unwrap_or_default();
    let out: Result<String, String> = match mode {
        "claude-env" => claude_env(&raw, &arg(2), &arg(3)),
        "claude-hook" => claude_hook(&raw, &arg(2), &arg(3), &arg(4)),
        "vscode-legacy" => vscode_legacy(&raw),
        "codex-render" => Ok(codex_render(&raw, arg(2) == "1")),
        "opencode-apply" => opencode_apply(&raw),
        "windsurf-apply" => marker_settings(&raw, "windsurf", "Windsurf"),
        "zed-apply" => marker_settings(&raw, "zed", "Zed"),
        "grok-apply" => grok_apply(&raw),
        "continue-apply" => continue_apply(&raw),
        "aider-apply" => aider_apply(&raw),
        "goose-apply" => goose_apply(&raw, &arg(2)),
        "sidecar-body" => {
            let id = arg(2);
            let body = sidecar_body(&id);
            let wrapped = format!("{start}\n{body}\n{end}\n", start = marker_start("ai-switchboard", &id), end = marker_end("ai-switchboard", &id));
            Ok(wrapped)
        }
        "block-upsert" => Ok(block_upsert(&raw, &arg(2), &arg(3))),
        "block-remove" => Ok(block_remove(&raw, &arg(2))),
        "rtk-hook" => Ok(build_rtk_hook(&arg(2), &arg(3))),
        "markitdown-hook" => Ok(build_markitdown_hook(&arg(2), &arg(3))),
        "rtk-nudge" => Ok(rtk_nudge(&arg(2))),
        "office-nudge" => Ok(office_nudge(&arg(2))),
        "codex-md-nudge" => Ok(codex_md_nudge(&arg(2))),
        "caveman" => Ok(caveman_nudge(&arg(2))),
        "markitdown-perm" => markitdown_permission(&raw, &arg(2)),

        _ => Err("unknown mode".to_string()),
    };
    match out {
        Ok(v) => println!("OK\n{v}"),
        Err(e) => println!("ERR: {e}"),
    }
}

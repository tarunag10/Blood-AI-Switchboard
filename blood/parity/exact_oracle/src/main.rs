mod state {
    pub struct AppState {
        pub semantic_cache: crate::semantic_cache::ExactResponseCacheService,
    }
}

mod client_adapters {
    pub fn load_switchboard_mode() -> Option<crate::models::SwitchboardMode> { None }
}

mod models {
    #[derive(Clone, Copy)]
    pub enum SwitchboardMode { Off, Rtk, Full, Headroom }
}

#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/semantic_cache.rs"]
mod semantic_cache;

use semantic_cache::{
    CacheNamespace, CacheRequest, CacheResponse, ExactResponseCacheService,
    ResponseCacheClearResult,
};
use serde_json::Value;

fn sfield(v: &Value, key: &str) -> String {
    v.get(key).and_then(|x| x.as_str()).unwrap_or("").to_string()
}

fn bfield(v: &Value, key: &str) -> bool {
    v.get(key).and_then(|x| x.as_bool()).unwrap_or(false)
}

fn ufield(v: &Value, key: &str) -> u64 {
    v.get(key).and_then(|x| x.as_u64()).unwrap_or(0)
}

fn ffield(v: &Value, key: &str) -> f32 {
    v.get(key).and_then(|x| x.as_f64()).unwrap_or(0.0) as f32
}

fn parse_ns(v: &Value) -> CacheNamespace {
    CacheNamespace {
        provider: sfield(v, "provider"),
        model: sfield(v, "model"),
        account: sfield(v, "account"),
        workspace: sfield(v, "workspace"),
        policy: sfield(v, "policy"),
        request_variant: sfield(v, "request_variant"),
    }
}

fn parse_request(v: &Value, prompt: &str) -> CacheRequest<'static> {
    let ns = v.get("namespace").map(parse_ns).unwrap_or_default();
    // Safety-free lifetime extension is not needed: the prompt lives in the
    // caller-owned String for the whole step; we pass it via raw borrow below.
    let _ = prompt;
    CacheRequest {
        namespace: ns,
        prompt: "",
        streaming: bfield(v, "streaming"),
        has_tools_or_mcp: bfield(v, "has_tools_or_mcp"),
        sensitive_data: bfield(v, "sensitive_data"),
        temperature: ffield(v, "temperature"),
        repo_state_changed_rapidly: bfield(v, "repo_state_changed_rapidly"),
        open_tool_calls: bfield(v, "open_tool_calls"),
        no_cache: bfield(v, "no_cache"),
    }
}

fn parse_response(v: &Value) -> CacheResponse {
    CacheResponse {
        body: sfield(v, "body"),
        metadata: v.get("metadata").cloned().unwrap_or(Value::Null),
        ttl_seconds: ufield(v, "ttlSeconds"),
        no_cache: bfield(v, "noCache"),
        status_code: ufield(v, "statusCode") as u16,
    }
}

fn error_json(msg: &str) -> String {
    format!("{{\"ok\":false,\"error\":{}}}", serde_json::to_string(msg).unwrap())
}

fn run_step(svc: &mut ExactResponseCacheService, step: &Value, now: i64) -> String {
    let _ = now;
    let op = sfield(step, "op");
    match op.as_str() {
        "status" => serde_json::to_string(&svc.status()).unwrap(),
        "stats" => serde_json::to_string(&svc.stats()).unwrap(),
        "diagnostics" => serde_json::to_string(&svc.diagnostics()).unwrap(),
        "setEnabled" => {
            let enabled = bfield(step, "enabled");
            match svc.set_enabled(enabled) {
                Ok(()) => "{\"ok\":true}".to_string(),
                Err(e) => error_json(&e.to_string()),
            }
        }
        "setSemanticV2Enabled" => {
            let enabled = bfield(step, "enabled");
            match svc.set_semantic_v2_enabled(enabled) {
                Ok(()) => "{\"ok\":true}".to_string(),
                Err(e) => error_json(&e.to_string()),
            }
        }
        "put" => {
            let rv = match step.get("request") {
                Some(v) => v,
                None => return error_json("missing request"),
            };
            let prompt = sfield(rv, "prompt");
            let mut req = parse_request(rv, &prompt);
            // Bind prompt to the request for the call duration.
            req.prompt = Box::leak(prompt.into_boxed_str());
            let respv = match step.get("response") {
                Some(v) => v,
                None => return error_json("missing response"),
            };
            let resp = parse_response(respv);
            svc.put(&req, &resp);
            "{\"ok\":true}".to_string()
        }
        "get" => {
            let rv = match step.get("request") {
                Some(v) => v,
                None => return error_json("missing request"),
            };
            let prompt = sfield(rv, "prompt");
            let mut req = parse_request(rv, &prompt);
            req.prompt = Box::leak(prompt.into_boxed_str());
            match svc.get(&req) {
                None => "{\"hit\":false}".to_string(),
                Some(hit) => format!(
                    "{{\"hit\":true,\"body\":{},\"metadataJson\":{},\"keyHash\":{},\"statusCode\":{}}}",
                    serde_json::to_string(&hit.body).unwrap(),
                    serde_json::to_string(&hit.metadata_json).unwrap(),
                    serde_json::to_string(&hit.key_hash).unwrap(),
                    hit.status_code,
                ),
            }
        }
        "clear" => match svc.clear() {
            Ok(n) => format!("{{\"entriesCleared\":{}}}", n),
            Err(e) => error_json(&e.to_string()),
        },
        "clearWithReceipt" => match svc.clear_with_receipt() {
            Ok(r) => serde_json::to_string(&r).unwrap(),
            Err(e) => error_json(&e.to_string()),
        },
        "clearConfirmed" => {
            let phrase = sfield(step, "confirmationPhrase");
            if phrase != "clear exact response cache" {
                return error_json("Type \"clear exact response cache\" to clear the Exact Response Cache.");
            }
            match svc.clear_with_receipt() {
                Ok(receipt) => {
                    let diagnostics = svc.diagnostics();
                    let result = ResponseCacheClearResult { receipt, diagnostics };
                    format!("{{\"ok\":true,\"result\":{}}}", serde_json::to_string(&result).unwrap())
                }
                Err(e) => error_json(&e.to_string()),
            }
        }
        "clearNamespace" => {
            let nv = match step.get("namespace") {
                Some(v) => v,
                None => return error_json("missing namespace"),
            };
            let ns = parse_ns(nv);
            match svc.clear_namespace(&ns) {
                Ok(n) => format!("{{\"cleared\":{}}}", n),
                Err(e) => error_json(&e.to_string()),
            }
        }
        "clearNamespaceConfirmed" => {
            let rv = match step.get("request") {
                Some(v) => v,
                None => return error_json("missing request"),
            };
            let phrase = sfield(rv, "confirmationPhrase");
            if phrase != "clear cache namespace" {
                return error_json("Type \"clear cache namespace\" to clear this namespace.");
            }
            let ns = CacheNamespace {
                provider: sfield(rv, "provider"),
                model: sfield(rv, "model"),
                account: sfield(rv, "account"),
                workspace: sfield(rv, "workspace"),
                policy: sfield(rv, "policy"),
                request_variant: String::new(),
            };
            match svc.clear_namespace(&ns) {
                Ok(_) => {
                    let stats = svc.stats();
                    format!("{{\"ok\":true,\"stats\":{}}}", serde_json::to_string(&stats).unwrap())
                }
                Err(e) => error_json(&e.to_string()),
            }
        }
        "reopen" => {
            // Handled by the caller (needs paths).
            "__REOPEN__".to_string()
        }
        "stateSummary" => {
            let path = step.get("statePath").and_then(|x| x.as_str()).unwrap_or("");
            let raw = std::fs::read_to_string(path).unwrap_or_default();
            let v: Value = serde_json::from_str(&raw).unwrap_or(Value::Null);
            let enabled = bfield(&v, "enabled");
            let v2 = v.get("semantic_v2_enabled").and_then(|x| x.as_bool())
                .unwrap_or_else(|| bfield(&v, "semanticV2Enabled"));
            format!("{{\"enabled\":{},\"semanticV2Enabled\":{}}}", enabled, v2)
        }
        "stateRead" => {
            let path = step.get("statePath").and_then(|x| x.as_str()).unwrap_or("");
            let raw = std::fs::read_to_string(path).unwrap_or_default();
            serde_json::to_string(&raw).unwrap()
        }
        other => error_json(&format!("unknown op: {}", other)),
    }
}

fn main() {
    let path = std::env::args().nth(1).expect("scenario path");
    let raw = std::fs::read_to_string(&path).expect("read scenario");
    let root: Value = serde_json::from_str(&raw).expect("parse scenario");
    let db_path = sfield(&root, "databasePath");
    let state_path = sfield(&root, "statePath");
    let mut now: i64 = root.get("now").and_then(|x| x.as_i64()).unwrap_or(0);
    let mut svc = ExactResponseCacheService::open(&db_path, &state_path).expect("open service");
    let steps = root.get("steps").and_then(|x| x.as_array()).cloned().unwrap_or_default();
    let mut results: Vec<String> = Vec::new();
    for step in steps {
        if let Some(n) = step.get("now").and_then(|x| x.as_i64()) {
            now = n;
        }
        let mut step2 = step.clone();
        if matches!(sfield(&step2, "op").as_str(), "stateSummary" | "stateRead")
            && step2.get("statePath").is_none() {
            step2["statePath"] = Value::String(state_path.clone());
        }
        let mut out = run_step(&mut svc, &step2, now);
        if out == "__REOPEN__" {
            svc = ExactResponseCacheService::open(&db_path, &state_path).expect("reopen service");
            out = "{\"ok\":true}".to_string();
        }
        results.push(out);
    }
    println!("{{\"results\":[{}]}}", results.join(","));
}

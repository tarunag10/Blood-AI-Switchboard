#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/semantic_cache_experiment.rs"]
mod sem;

#[derive(serde::Serialize)]
struct Batch { decisions: Vec<sem::SemanticCacheDecision> }

fn main() {
    let path = std::env::args().nth(1).expect("fixture path");
    let raw = std::fs::read_to_string(&path).expect("read");
    let root: serde_json::Value = serde_json::from_str(&raw).expect("parse");
    if let Some(cases) = root.get("cases").and_then(|v| v.as_array()) {
        let mut decisions = Vec::new();
        for c in cases {
            let lv = c.get("lookup").expect("lookup").clone();
            let ev = c.get("entries").cloned().unwrap_or(serde_json::Value::Array(vec![]));
            let lookup: sem::SemanticCacheLookup = serde_json::from_value(lv).expect("lookup decode");
            let entries: Vec<sem::SemanticCacheEntry> = serde_json::from_value(ev).expect("entries decode");
            let d = sem::evaluate_semantic_cache_lookup(&lookup, &entries);
            decisions.push(d);
        }
        let out = Batch { decisions };
        println!("{}", serde_json::to_string(&out).unwrap());
    } else {
        let lookup: sem::SemanticCacheLookup = serde_json::from_value(root.get("lookup").expect("lookup").clone()).expect("lookup decode");
        let entries: Vec<sem::SemanticCacheEntry> = serde_json::from_value(root.get("entries").cloned().unwrap_or(serde_json::Value::Array(vec![]))).expect("entries decode");
        let d = sem::evaluate_semantic_cache_lookup(&lookup, &entries);
        println!("{}", serde_json::to_string(&d).unwrap());
    }
}

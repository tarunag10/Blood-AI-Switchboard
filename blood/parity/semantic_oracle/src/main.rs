#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/semantic_cache_experiment.rs"]
mod sem;

#[derive(serde::Serialize)]
struct Batch { decisions: Vec<sem::SemanticCacheDecision> }

fn quality_reasons(b: &sem::SemanticCacheQualityBenchmark, has_rep: bool, rep_valid: bool) -> Vec<&'static str> {
    let mut reasons: Vec<&'static str> = Vec::new();
    if !b.measured { reasons.push("not_measured"); }
    if b.sample_count < 100 { reasons.push("insufficient_samples"); }
    if b.unsafe_hits != 0 { reasons.push("unsafe_hits"); }
    let total_hits = b.true_positive_hits + b.false_positive_hits;
    if total_hits == 0 {
        reasons.push("no_hits");
    } else {
        if (b.true_positive_hits as u128) * 10_000u128 < (total_hits as u128) * 9_800u128 {
            reasons.push("hit_precision_below_98_percent");
        }
        if (b.successful_cached_tasks as u128) * 10_000u128 < (b.true_positive_hits as u128) * 9_800u128 {
            reasons.push("successful_cached_tasks_below_98_percent");
        }
    }
    if !has_rep {
        reasons.push("representation_missing");
    } else if !rep_valid {
        reasons.push("invalid_representation");
    }
    reasons
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() >= 2 && args[1] == "--quality-gate" {
        let path = args.get(2).expect("fixture path");
        let raw = std::fs::read_to_string(path).expect("read");
        let root: serde_json::Value = serde_json::from_str(&raw).expect("parse");
        let bench_v = root.get("benchmark").cloned().unwrap_or_else(|| root.clone());
        let benchmark: sem::SemanticCacheQualityBenchmark =
            serde_json::from_value(bench_v).expect("benchmark decode");
        let representation: Option<sem::SemanticRepresentation> = match root.get("representation") {
            Some(v) if !v.is_null() => Some(serde_json::from_value(v.clone()).expect("representation decode")),
            _ => None,
        };
        let has_rep = representation.is_some();
        let rep_valid = match &representation {
            Some(rep) => {
                let passing = sem::SemanticCacheQualityBenchmark {
                    measured: true, sample_count: 100, true_positive_hits: 100,
                    false_positive_hits: 0, successful_cached_tasks: 100, unsafe_hits: 0,
                };
                sem::semantic_experiment_promotion_ready(rep, &passing)
            }
            None => false,
        };
        let benchmark_passes = sem::quality_benchmark_passes(&benchmark);
        let promotion_ready = match &representation {
            Some(rep) => sem::semantic_experiment_promotion_ready(rep, &benchmark),
            None => false,
        };
        let reasons = quality_reasons(&benchmark, has_rep, rep_valid);
        println!("{}", serde_json::json!({
            "benchmarkPasses": benchmark_passes,
            "promotionReady": promotion_ready,
            "representationVerified": rep_valid,
            "reasons": reasons,
        }));
        return;
    }
    let path = args.get(1).expect("fixture path");
    let raw = std::fs::read_to_string(path).expect("read");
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

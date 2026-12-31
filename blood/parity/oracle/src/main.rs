#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/lmcache_promotion_gate.rs"]
mod lmcache;
#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/plugin_promotion_gate.rs"]
mod plugin;
#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/gateway_readiness.rs"]
mod gateway;
#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/semantic_cache_experiment.rs"]
mod sem;
#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/mcp_registry.rs"]
mod mcp_registry;
#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/tool_manager/repo_memory.rs"]
mod repo_memory;

use serde_json::{json, Value};
use std::net::TcpListener;

fn read_json(path: &str) -> Value {
    let raw = std::fs::read_to_string(path).expect("read fixture");
    serde_json::from_str(&raw).expect("parse fixture")
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let cmd = args.get(1).map(String::as_str).unwrap_or("");
    match cmd {
        "lmcache" => {
            let root = read_json(&args[2]);
            let evidence: lmcache::LmCacheBenchmarkEvidence =
                serde_json::from_value(root.clone()).expect("evidence decode");
            let mut policy = lmcache::LmCachePromotionPolicy::default();
            if let Some(v) = root.get("policy") {
                if let Some(n) = v.get("minimumSamplesPerArm").and_then(|x| x.as_u64()) {
                    policy.minimum_samples_per_arm = n;
                }
                if let Some(n) = v.get("minimumTtftGainBasisPoints").and_then(|x| x.as_u64()) {
                    policy.minimum_ttft_gain_basis_points = n as u16;
                }
                if let Some(n) = v.get("minimumGpuPrefillGainBasisPoints").and_then(|x| x.as_u64()) {
                    policy.minimum_gpu_prefill_gain_basis_points = n as u16;
                }
                if let Some(n) = v.get("minimumSuccessfulTaskCostGainBasisPoints").and_then(|x| x.as_u64()) {
                    policy.minimum_successful_task_cost_gain_basis_points = n as u16;
                }
                if let Some(n) = v.get("maximumTaskSuccessRegressionBasisPoints").and_then(|x| x.as_u64()) {
                    policy.maximum_task_success_regression_basis_points = n as u16;
                }
                if let Some(n) = v.get("maximumOperationalComplexityScore").and_then(|x| x.as_u64()) {
                    policy.maximum_operational_complexity_score = n as u8;
                }
                if let Some(n) = v.get("maximumOperationalComplexityIncrease").and_then(|x| x.as_u64()) {
                    policy.maximum_operational_complexity_increase = n as u8;
                }
            }
            let d = lmcache::evaluate_lmcache_promotion(&evidence, policy);
            println!("{}", serde_json::to_string(&d).unwrap());
        }
        "plugin" => {
            let root = read_json(&args[2]);
            let candidate: plugin::PluginCandidate =
                serde_json::from_value(root.clone()).expect("candidate decode");
            let mut policy = plugin::PluginPromotionPolicy::default();
            if let Some(v) = root.get("policy") {
                if let Some(arr) = v.get("allowedSpdxLicenses").and_then(|x| x.as_array()) {
                    policy.allowed_spdx_licenses = arr
                        .iter()
                        .filter_map(|x| x.as_str())
                        .map(String::from)
                        .collect();
                }
                if let Some(n) = v.get("minimumQualitySamples").and_then(|x| x.as_u64()) {
                    policy.minimum_quality_samples = n;
                }
                if let Some(n) = v.get("minimumSuccessfulTaskRateBasisPoints").and_then(|x| x.as_u64()) {
                    policy.minimum_successful_task_rate_basis_points = n as u16;
                }
                if let Some(n) = v.get("maximumWrongOmissionRateBasisPoints").and_then(|x| x.as_u64()) {
                    policy.maximum_wrong_omission_rate_basis_points = n as u16;
                }
            }
            let d = plugin::evaluate_plugin_promotion(&candidate, &policy);
            println!("{}", serde_json::to_string(&d).unwrap());
        }
        "gateway" => {
            let root = read_json(&args[2]);
            for name in [
                "LITELLM_BASE_URL",
                "LITELLM_API_KEY",
                "LANGFUSE_HOST",
                "LANGFUSE_PUBLIC_KEY",
                "LANGFUSE_SECRET_KEY",
                "CLOUDFLARE_AI_GATEWAY_BASE_URL",
                "CLOUDFLARE_AI_GATEWAY_TOKEN",
                "KONG_GATEWAY_BASE_URL",
                "KONG_GATEWAY_TOKEN",
            ] {
                std::env::remove_var(name);
            }
            let env = root.get("env").and_then(|v| v.as_object());
            if let Some(map) = env {
                for (k, v) in map {
                    let s = match v {
                        Value::String(s) => s.clone(),
                        Value::Null => String::new(),
                        other => other.to_string(),
                    };
                    std::env::set_var(k, s);
                }
            }
            let mut listener = None;
            if root.get("listen").and_then(|v| v.as_bool()).unwrap_or(false) {
                let l = TcpListener::bind("127.0.0.1:0").expect("bind");
                let port = l.local_addr().unwrap().port();
                std::env::set_var("LITELLM_BASE_URL", format!("http://127.0.0.1:{port}"));
                listener = Some(l);
            }
            let profile = root
                .get("profileId")
                .and_then(|v| v.as_str())
                .unwrap_or("")
                .to_string();
            let run_local = root.get("runLocalConnectivity").and_then(|v| v.as_bool());
            let result = gateway::get_gateway_readiness(profile, run_local);
            drop(listener);
            match result {
                Ok(report) => println!("{}", serde_json::to_string(&report).unwrap()),
                Err(e) => {
                    let out = json!({ "error": e });
                    println!("{}", serde_json::to_string(&out).unwrap());
                }
            }
        }
        "semantic" => {
            let root = read_json(&args[2]);
            let bench: sem::SemanticCacheQualityBenchmark = serde_json::from_value(
                root.get("benchmark").cloned().unwrap_or(Value::Null),
            )
            .expect("benchmark decode");
            let passes = sem::quality_benchmark_passes(&bench);
            let passing = sem::SemanticCacheQualityBenchmark {
                measured: true,
                sample_count: 200,
                true_positive_hits: 100,
                false_positive_hits: 2,
                successful_cached_tasks: 99,
                unsafe_hits: 0,
            };
            let (valid, ready) = match root.get("representation").cloned() {
                Some(rv) => {
                    let rep: sem::SemanticRepresentation =
                        serde_json::from_value(rv).expect("representation decode");
                    (
                        sem::semantic_experiment_promotion_ready(&rep, &passing),
                        sem::semantic_experiment_promotion_ready(&rep, &bench),
                    )
                }
                None => (false, false),
            };
            let out = json!({
                "qualityPasses": passes,
                "representationValid": valid,
                "promotionReady": ready,
            });
            println!("{}", serde_json::to_string(&out).unwrap());
        }
        "claude-merge" => {
            // claude-merge HOME NODE SCRIPT
            let home = &args[2];
            let node = &args[3];
            let script = &args[4];
            std::env::set_var("HOME", home);
            let entry = json!({
                "command": node,
                "args": [script, "--mcp-serve"],
                "env": { "MAC_AI_SWITCHBOARD_REPO_MEMORY_READ_ONLY": "1" },
            });
            repo_memory::write_mcp_server_to_claude_json("repo-memory", entry)
                .expect("write claude json");
            println!("{}", "ok");
        }
        "claude-configured" => {
            let home = &args[2];
            std::env::set_var("HOME", home);
            println!(
                "{}",
                repo_memory::claude_code_has_mcp_server("repo-memory")
            );
        }
        "registry" => {
            let home = &args[2];
            let snapshot = mcp_registry::build_snapshot(std::path::Path::new(home));
            println!("{}", serde_json::to_string(&snapshot).unwrap());
        }
        other => panic!("unknown command {other}"),
    }
}

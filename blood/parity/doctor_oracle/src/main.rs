use std::sync::atomic::{AtomicBool, Ordering};

#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/models.rs"]
pub mod models;

mod client_adapter_contract {
    #[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
    pub struct CodingClientAdapterStatus {
        #[serde(default)]
        pub adapter_id: String,
    }
}

mod switchboard_commands {
    use crate::models::SwitchboardMode;
    pub fn switchboard_mode_label(mode: &SwitchboardMode) -> &'static str {
        match mode {
            SwitchboardMode::Off => "Off",
            SwitchboardMode::Rtk => "RTK only",
            SwitchboardMode::Headroom => "Headroom only",
            SwitchboardMode::Full => "Full optimization",
        }
    }
    pub fn switchboard_mode_wants_headroom(mode: Option<&SwitchboardMode>) -> bool {
        matches!(mode, Some(SwitchboardMode::Headroom | SwitchboardMode::Full) | None)
    }
    pub fn switchboard_mode_wants_rtk(mode: Option<&SwitchboardMode>) -> bool {
        matches!(mode, Some(SwitchboardMode::Rtk | SwitchboardMode::Full) | None)
    }
}

mod proxy_intercept {
    pub fn latest_provider_auth_error() -> Option<String> { None }
}

mod proxy_session_auth {
    pub const PROXY_SESSION_HEADER: &str = "x-switchboard-proxy-session";
}

mod client_adapters {
    use crate::models::{ClientConnectorStatus, ClientStatus, SwitchboardMode};
    pub fn caveman_integration_matches_level(_level: &str) -> anyhow::Result<bool> { Ok(true) }
    pub fn list_client_connectors(_clients: &[ClientStatus]) -> anyhow::Result<Vec<ClientConnectorStatus>> { Ok(Vec::new()) }
    pub fn load_switchboard_mode() -> Option<SwitchboardMode> { None }
    pub fn codex_provider_block_matches() -> anyhow::Result<bool> { Ok(false) }
}

mod codex_threads {
    use crate::models::{CodexThreadRetaggingMode, CodexThreadRetaggingSettings};
    pub fn get_codex_thread_retagging_settings() -> CodexThreadRetaggingSettings {
        CodexThreadRetaggingSettings { codex_thread_retagging: CodexThreadRetaggingMode::Ask }
    }
}

mod provider_upstream_profiles {
    use crate::models::RepoIntelligenceSummary;
    pub struct ProviderUpstreamProfilesState;
    pub fn load_provider_upstream_profiles() -> ProviderUpstreamProfilesState { ProviderUpstreamProfilesState }
    pub fn doctor_upstream_issue(_s: &ProviderUpstreamProfilesState) -> Option<(String, String)> { None }
    pub fn doctor_byok_openai_compatible_issue(_s: &ProviderUpstreamProfilesState, _r: bool, _n: usize) -> Option<(String, String, String)> { None }
    pub fn _unused(_: Option<&RepoIntelligenceSummary>) {}
}

mod repo_intelligence {
    use crate::models::RepoIntelligenceSummary;
    pub struct Freshness {
        pub index_health: String,
        pub parser_health: String,
        pub indexer_version: Option<String>,
    }
    pub fn current_indexer_version() -> &'static str { "path-graph-v13" }
    pub fn build_index_freshness_response(summary: Option<&RepoIntelligenceSummary>) -> Freshness {
        let Some(summary) = summary else {
            return Freshness { index_health: "missing".into(), parser_health: "unavailable".into(), indexer_version: None };
        };
        let index_health = match summary.index_metadata.as_ref() {
            None => "metadata_missing".to_string(),
            Some(m) => m.cache_state.clone(),
        };
        let parser_health = match summary.index_metadata.as_ref() {
            Some(m) if m.parser_version == "tree-sitter-graph-v2" => "current".to_string(),
            Some(_) => "version_mismatch".to_string(),
            None => "unavailable".to_string(),
        };
        Freshness { index_health, parser_health, indexer_version: summary.indexer_version.clone() }
    }
    pub fn load_latest_summary() -> anyhow::Result<Option<RepoIntelligenceSummary>> { Ok(None) }
}

mod state {
    use crate::models::{ClientStatus, ManagedTool, RuntimeStatus, SavingsMode, SwitchboardMode};
    use std::sync::atomic::AtomicBool;
    pub struct BypassFlag(pub AtomicBool);
    impl BypassFlag {
        pub fn load(&self, _o: std::sync::atomic::Ordering) -> bool { false }
    }
    pub struct SemanticCache { pub enabled_v: bool }
    impl SemanticCache { pub fn enabled(&self) -> bool { self.enabled_v } }
    pub struct ToolManager;
    impl ToolManager {
        pub fn caveman_receipt_exists(&self) -> bool { false }
        pub fn caveman_level(&self) -> String { "scoped".into() }
        pub fn ponytail_receipt_exists(&self) -> bool { false }
        pub fn list_tools(&self) -> Vec<ManagedTool> { Vec::new() }
    }
    pub struct AppState {
        pub codex_bypass: BypassFlag,
        pub tool_manager: ToolManager,
        pub semantic_cache: SemanticCache,
    }
    impl AppState {
        pub fn runtime_status(&self) -> RuntimeStatus { default_runtime() }
        pub fn cached_clients(&self) -> Vec<ClientStatus> { Vec::new() }
    }
    pub fn default_runtime() -> RuntimeStatus {
        RuntimeStatus {
            platform: "linux".into(), support_tier: "full".into(), installed: true, running: false,
            starting: false, paused: false, auto_paused: false, proxy_reachable: false,
            proxy_bind_address: "127.0.0.1:6767".into(), proxy_auth_status: "loopback_validated_unauthenticated".into(),
            proxy_auth_detail: "test".into(), headroom_pid: None,
            launch_agent_status: crate::models::LaunchAgentRuntimeStatus {
                installed: false, path: None, label: "com.tarunagarwal.mac-ai-switchboard".into(),
                loaded: Some(false), load_detail: None, legacy_installed: false, legacy_path: None,
                legacy_label: "Headroom".into(), legacy_loaded: Some(false), legacy_load_detail: None,
            },
            backend_status: crate::models::BackendRuntimeStatus {
                reachable: false, bind_address: "127.0.0.1:6768".into(), port: 6768,
                default_port: 6768, fallback_range_start: 6769, fallback_range_end: 6790,
            },
            mcp_configured: None, mcp_error: None, repo_memory_mcp_configured: None,
            repo_memory_mcp_error: None, repo_memory_mcp_active: false,
            repo_memory_mcp_last_started_at: None, repo_memory_mcp_last_checked_at: None,
            repo_memory_mcp_supervision_status: "unknown".into(),
            repo_memory_mcp_relaunch_survival_status: "not_applicable".into(),
            repo_memory_mcp_supervision_scope: "app_session".into(), repo_memory_mcp_service: None,
            ml_installed: None, kompress_enabled: None, headroom_learn_supported: true,
            headroom_learn_disabled_reason: None, startup_error: None, startup_error_hint: None,
            runtime_upgrade_failure: None,
            rtk: crate::models::RtkRuntimeStatus {
                installed: false, enabled: false, version: None, path_configured: false,
                hook_configured: false, total_commands: None, total_input: None, total_output: None,
                total_saved: None, avg_savings_pct: None, total_time_ms: None, avg_time_ms: None,
                daily: Vec::new(), command_families: Vec::new(),
            },
        }
    }
}

pub mod doctor;

#[path = "doctor/connector_issues.rs"]
pub mod ci;

use chrono::{DateTime, Utc};
use models::*;

fn mode(s: &str) -> Option<SwitchboardMode> {
    match s {
        "off" => Some(SwitchboardMode::Off),
        "rtk" => Some(SwitchboardMode::Rtk),
        "headroom" => Some(SwitchboardMode::Headroom),
        "full" => Some(SwitchboardMode::Full),
        _ => None,
    }
}

fn runtime(running: bool, reachable: bool, rtk: bool, installed: bool) -> RuntimeStatus {
    let mut r = state::default_runtime();
    r.installed = installed;
    r.running = running;
    r.proxy_reachable = reachable;
    r.rtk.installed = rtk;
    r.rtk.enabled = rtk;
    r
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.is_empty() { std::process::exit(2); }
    match args[0].as_str() {
        "restores" => println!("{}", doctor::doctor_repair_action_restores_headroom(&args[1])),
        "blocks" => {
            let m = mode(&args[1]);
            println!("{}", doctor::switchboard_mode_blocks_doctor_repair(m.as_ref(), &args[2]));
        }
        "infer" => {
            let rt = runtime(args[1] == "1", args[2] == "1", args[3] == "1", true);
            let (m, rtk, hr) = doctor::infer_switchboard_mode(&rt, args[4].parse().unwrap());
            let label = match m { SwitchboardMode::Off => "off", SwitchboardMode::Rtk => "rtk", SwitchboardMode::Headroom => "headroom", SwitchboardMode::Full => "full" };
            println!("{label}|{rtk}|{hr}");
        }
        "repo_memory" | "repo-memory" => {
            let mut rt = runtime(true, true, true, true);
            rt.repo_memory_mcp_configured = match args[1].as_str() { "none" => None, "true" => Some(true), _ => Some(false) };
            rt.repo_memory_mcp_supervision_status = args[2].clone();
            rt.repo_memory_mcp_error = if args[3] == "-" { None } else { Some(args[3].clone()) };
            match ci::repo_memory_probe(&rt) {
                Some(i) => println!("{}", serde_json::to_string(&i).unwrap()),
                None => println!("null"),
            }
        }
        "repo_intel" | "repo-intel" => {
            let summary: RepoIntelligenceSummary = serde_json::from_str(&args[1]).expect("summary");
            let now: DateTime<Utc> = DateTime::parse_from_rfc3339(&args[2]).unwrap().with_timezone(&Utc);
            match doctor::repo_intelligence_doctor_issue(&summary, now) {
                Some(i) => println!("{}", serde_json::to_string(&i).unwrap()),
                None => println!("null"),
            }
        }
        "codex_issue" | "codex-issue" => {
            let cs: Vec<ClientConnectorStatus> = serde_json::from_str(&args[1]).expect("connectors");
            let m = mode(&args[2]).unwrap();
            match ci::codex_routing_doctor_issue(&cs, &m, args[3] == "1") {
                Some(i) => println!("{}", serde_json::to_string(&i).unwrap()),
                None => println!("null"),
            }
        }
        "unrouted" => {
            let cs: Vec<ClientConnectorStatus> = serde_json::from_str(&args[1]).expect("connectors");
            let m = mode(&args[2]).unwrap();
            println!("{}", serde_json::to_string(&ci::unrouted_managed_connector_issues(&cs, &m)).unwrap());
        }
        "unverified" => {
            let cs: Vec<ClientConnectorStatus> = serde_json::from_str(&args[1]).expect("connectors");
            println!("{}", serde_json::to_string(&ci::unverified_managed_connector_issues(&cs)).unwrap());
        }
        "planned_body" | "planned-body" => {
            let cs: Vec<ClientConnectorStatus> = serde_json::from_str(&args[1]).expect("connectors");
            println!("{}", ci::planned_connector_doctor_body(&cs));
        }
        "desktop" => {
            match doctor::parse_desktop_exec_path(&args[1]) {
                Some(p) => println!("{}", p.display()),
                None => println!("null"),
            }
        }
        "platform" => {
            let issues = doctor::linux_platform_doctor_issues();
            println!("{}", serde_json::to_string(&issues).unwrap());
        }
        "autostart_path" | "autostart-path" => {
            match doctor::linux_autostart_entry_path() {
                Some(p) => println!("{}", p.display()),
                None => println!("null"),
            }
        }
        "build_report" => {
            let st = state::AppState { codex_bypass: state::BypassFlag(AtomicBool::new(false)), tool_manager: state::ToolManager, semantic_cache: state::SemanticCache { enabled_v: false } };
            let rep = doctor::build_doctor_report(&st);
            println!("{}", serde_json::to_string(&rep).unwrap());
        }
        "connector_meta" | "connector-meta" => {
            let raw = std::fs::read_to_string("/home/tarun/work/Blood-AI-Switchboard/connectors/manifest.json").expect("manifest");
            let manifest: serde_json::Value = serde_json::from_str(&raw).expect("manifest json");
            let id = args[1].as_str();
            let e = manifest.as_array().unwrap().iter().find(|x| x["id"].as_str() == Some(id)).expect("connector");
            let mut sources: Vec<String> = Vec::new();
            if let Some(bs) = e["detection"]["binaries"].as_array() {
                for b in bs { sources.push(format!("PATH: {}", b.as_str().unwrap())); }
            }
            if let Some(ps) = e["detection"]["paths"].as_array() {
                for x in ps { sources.push(x.as_str().unwrap().to_string()); }
            }
            let steps: Vec<String> = ["Detect config surface","Show dry-run diff","Create backup","Apply with consent","Verify in Doctor","Rollback safely","Clean up in Off mode"].iter().map(|s| s.to_string()).collect();
            let out = serde_json::json!({
                "id": e["id"],
                "name": e["name"],
                "category": e["category"],
                "supportStatus": e["support_status"],
                "detectionSources": sources,
                "configLocations": e["config"]["locations"],
                "forbiddenReads": e["config"]["forbidden_reads"],
                "automationGates": e["automation_gates"],
                "manualWorkflow": e["manual_workflow"],
                "configCreationSteps": steps,
            });
            println!("{}", serde_json::to_string(&out).unwrap());
        }
        other => { eprintln!("unknown command {other}"); std::process::exit(2); }
    }
}

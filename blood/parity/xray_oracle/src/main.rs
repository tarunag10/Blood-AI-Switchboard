use chrono::{DateTime, Utc};
use serde::Deserialize;

mod models {
    use chrono::{DateTime, Utc};
    use serde::{Deserialize, Serialize};

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct PipelineStageMetric {
        #[serde(default)] pub stage_id: String,
        #[serde(default)] pub stage_name: String,
        #[serde(default)] pub applied: bool,
        #[serde(default)] pub estimated_tokens_saved: u64,
        #[serde(default)] pub added_latency_ms: u64,
        #[serde(default)] pub notes: Vec<String>,
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum UsageOutcome { Success, Bypassed, Error }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct UsageEvent {
        #[serde(default)] pub id: String,
        pub timestamp: DateTime<Utc>,
        #[serde(default)] pub client: String,
        #[serde(default)] pub workspace: String,
        #[serde(default)] pub upstream_target: String,
        #[serde(default)] pub stages: Vec<PipelineStageMetric>,
        #[serde(default)] pub estimated_input_tokens: u64,
        #[serde(default)] pub estimated_output_tokens: u64,
        #[serde(default)] pub estimated_cost_savings_usd: f64,
        #[serde(default)] pub latency_ms: u64,
        pub outcome: UsageOutcome,
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum SavingsAttributionScope { Session, Daily, Lifetime }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum SavingsAttributionSource {
        HeadroomEngine, Rtk, RepoIntelligence, Caveman, Ponytail, Markitdown,
        CompactChinese, AgentMemory,
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum SavingsAttributionConfidence { Measured, Estimated, Inferred }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct SavingsAttributionEvent {
        #[serde(default)] pub schema_version: u8,
        #[serde(default)] pub id: String,
        pub observed_at: DateTime<Utc>,
        #[serde(default = "default_scope")] pub scope: SavingsAttributionScope,
        pub source: SavingsAttributionSource,
        pub confidence: SavingsAttributionConfidence,
        #[serde(default)] pub delta_tokens_saved: u64,
        #[serde(default)] pub delta_usd: f64,
        #[serde(default)] pub total_tokens_sent: u64,
        #[serde(default)] pub request_delta: usize,
        #[serde(default)] pub evidence: Vec<String>,
        #[serde(default)] pub measurement_id: Option<String>,
    }
    fn default_scope() -> SavingsAttributionScope { SavingsAttributionScope::Session }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum InsightSeverity { Info, Warning, Critical }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum InsightCategory { Savings, Workflow, Health }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum LaunchExperience { FirstRun, Resume, Dashboard }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct DailyInsight {
        #[serde(default)] pub id: String,
        #[serde(default)] pub category: Option<InsightCategory>,
        #[serde(default = "default_sev")] pub severity: InsightSeverity,
        #[serde(default)] pub title: String,
        #[serde(default)] pub recommendation: String,
        #[serde(default)] pub evidence: String,
        #[serde(default)] pub related_workspace: Option<String>,
    }
    fn default_sev() -> InsightSeverity { InsightSeverity::Info }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct DashboardState {
        #[serde(default)] pub app_version: String,
        #[serde(default = "default_launch")] pub launch_experience: LaunchExperience,
        #[serde(default)] pub bootstrap_complete: bool,
        #[serde(default)] pub python_runtime_installed: bool,
        #[serde(default)] pub lifetime_requests: u64,
        #[serde(default)] pub lifetime_estimated_savings_usd: f64,
        #[serde(default)] pub lifetime_estimated_tokens_saved: u64,
        #[serde(default)] pub session_requests: u64,
        #[serde(default)] pub session_estimated_savings_usd: f64,
        #[serde(default)] pub session_estimated_tokens_saved: u64,
        #[serde(default)] pub session_savings_pct: f64,
        #[serde(default)] pub output_reduction: Option<serde_json::Value>,
        #[serde(default)] pub daily_savings: Vec<serde_json::Value>,
        #[serde(default)] pub hourly_savings: Vec<serde_json::Value>,
        #[serde(default)] pub savings_history_loaded: bool,
        #[serde(default)] pub tools: Vec<serde_json::Value>,
        #[serde(default)] pub clients: Vec<serde_json::Value>,
        #[serde(default)] pub recent_usage: Vec<UsageEvent>,
        #[serde(default)] pub insights: Vec<DailyInsight>,
        #[serde(default)] pub required_terms_version: u32,
        #[serde(default)] pub accepted_terms_version: u32,
        #[serde(default)] pub terms_url: String,
    }
    fn default_launch() -> LaunchExperience { LaunchExperience::Dashboard }
}

mod analytics_models {
    use chrono::{DateTime, Utc};
    use serde::{Deserialize, Serialize};

    #[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum AnalyticsEvidenceConfidence { Measured, Estimated, Inferred, Unavailable }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct TokenMetricV1 {
        pub value: Option<f64>,
        pub confidence: AnalyticsEvidenceConfidence,
        pub source: String,
        pub observed_at: Option<DateTime<Utc>>,
        pub caveat: Option<String>,
    }
    impl TokenMetricV1 {
        pub(crate) fn unavailable(source: impl Into<String>, caveat: impl Into<String>) -> Self {
            Self { value: None, confidence: AnalyticsEvidenceConfidence::Unavailable,
                source: source.into(), observed_at: None, caveat: Some(caveat.into()) }
        }
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum AnalyticsFreshness { Live, Recent, Stale, Unavailable }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum ContextPressureBandV1 { Normal, Elevated, High, Critical, Unavailable }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct ContextPressureV1 {
        pub used_tokens: Option<u64>,
        pub limit_tokens: Option<u64>,
        pub percent: Option<f64>,
        pub band: ContextPressureBandV1,
        pub limit_source: String,
        pub caveat: Option<String>,
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct OptimizationImpactV1 {
        pub source: String,
        pub confidence: AnalyticsEvidenceConfidence,
        pub tokens_saved: Option<u64>,
        pub estimated_savings_usd: Option<f64>,
        pub event_count: u64,
        #[serde(default)] pub runtime_evidence_units: u64,
        #[serde(default)] pub measured_event_count: u64,
        #[serde(default)] pub estimated_event_count: u64,
        #[serde(default)] pub inferred_event_count: u64,
        #[serde(default)] pub total_tokens_sent: u64,
        pub evidence: Vec<String>,
        pub last_observed_at: Option<DateTime<Utc>>,
    }

    #[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
    #[serde(rename_all = "snake_case")]
    pub enum TokenXrayEventKindV1 { Usage, Savings, Failure, Anomaly }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct TokenXrayEventV1 {
        pub id: String,
        pub occurred_at: DateTime<Utc>,
        pub kind: TokenXrayEventKindV1,
        pub label: String,
        pub confidence: AnalyticsEvidenceConfidence,
        pub detail: Option<String>,
    }

    #[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct NormalizedAnalyticsEventV1 {
        pub schema_version: u8,
        pub id: String,
        pub occurred_at: DateTime<Utc>,
        pub kind: TokenXrayEventKindV1,
        pub label: String,
        pub confidence: AnalyticsEvidenceConfidence,
        pub input_tokens: u64,
        pub output_tokens: u64,
        pub saved_tokens: u64,
        pub avoided_tokens: u64,
        pub request_count: u64,
        pub latency_ms: Option<u64>,
        pub outcome: Option<String>,
        pub source: String,
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct UsageAnomalyV1 {
        pub id: String,
        pub severity: String,
        pub message: String,
        pub evidence: Vec<String>,
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct TokenXrayMetricsV1 {
        pub input_tokens: TokenMetricV1,
        pub output_tokens: TokenMetricV1,
        pub cache_read_tokens: TokenMetricV1,
        pub cache_write_tokens: TokenMetricV1,
        pub saved_tokens: TokenMetricV1,
        pub avoided_tokens: TokenMetricV1,
        pub estimated_cost_usd: TokenMetricV1,
        pub estimated_savings_usd: TokenMetricV1,
        #[serde(default = "default_provider_billed_metric")] pub provider_billed_input_tokens: TokenMetricV1,
        #[serde(default = "default_provider_billed_metric")] pub provider_billed_baseline_tokens: TokenMetricV1,
        #[serde(default = "default_compression_class_metric")] pub compression_tool_result_tokens: TokenMetricV1,
        #[serde(default = "default_compression_class_metric")] pub compression_history_tokens: TokenMetricV1,
        #[serde(default = "default_compression_class_metric")] pub compression_user_message_tokens: TokenMetricV1,
    }
    fn default_compression_class_metric() -> TokenMetricV1 {
        TokenMetricV1::unavailable("headroom_content_class_stats", "Content-class compression breakdown is unavailable until Headroom /stats exposes the bucket.")
    }
    fn default_provider_billed_metric() -> TokenMetricV1 {
        TokenMetricV1::unavailable("provider_billed_usage", "Provider-billed input tokens are unavailable until a credible usage endpoint exposes them.")
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct TokenXraySnapshotV1 {
        pub schema_version: u8,
        pub generated_at: DateTime<Utc>,
        pub session_id: String,
        pub agent: Option<String>,
        pub provider: Option<String>,
        pub model: Option<String>,
        pub freshness: AnalyticsFreshness,
        pub metrics: TokenXrayMetricsV1,
        pub context_pressure: ContextPressureV1,
        pub sources: Vec<OptimizationImpactV1>,
        pub timeline: Vec<TokenXrayEventV1>,
        pub anomalies: Vec<UsageAnomalyV1>,
    }

    #[derive(Debug, Clone, Serialize, Deserialize)]
    #[serde(rename_all = "camelCase")]
    pub struct TokenXrayLiveUpdateV1 {
        pub schema_version: u8,
        pub revision: u64,
        pub generated_at: DateTime<Utc>,
        pub agent: Option<String>,
        pub provider: Option<String>,
        pub model: Option<String>,
        pub freshness: AnalyticsFreshness,
        pub metrics: TokenXrayMetricsV1,
        pub context_pressure: ContextPressureV1,
        pub timeline: Vec<TokenXrayEventV1>,
    }
}

mod optimization {
    pub mod cache_metrics {
        use chrono::{DateTime, Utc};
        #[derive(Debug, Clone, Copy, PartialEq, Eq)]
        pub(crate) struct CacheTokenMetrics {
            pub(crate) prompt_tokens: u64,
            pub(crate) completion_tokens: u64,
            pub(crate) cache_creation_tokens: u64,
            pub(crate) cache_read_tokens: u64,
        }
        #[derive(Debug, Clone, Copy, PartialEq, Eq)]
        pub(crate) struct CacheTokenMetricsEvidence {
            pub(crate) metrics: CacheTokenMetrics,
            pub(crate) observed_at: DateTime<Utc>,
        }
    }
}

mod provider_billed_counterfactual {
    pub fn extract_headroom_billed_input_tokens(session_total_tokens_sent: Option<u64>) -> Option<u64> {
        session_total_tokens_sent.filter(|value| *value > 0)
    }
    pub fn extract_headroom_baseline_tokens(session_total_tokens_sent: Option<u64>, session_estimated_tokens_saved: Option<u64>) -> Option<u64> {
        let optimized = extract_headroom_billed_input_tokens(session_total_tokens_sent)?;
        let saved = session_estimated_tokens_saved.filter(|value| *value > 0)?;
        Some(optimized.saturating_add(saved))
    }
}

mod state {
    #[derive(Debug, Clone, Copy)]
    pub struct ContentClassCompressionStats {
        pub tool_result_tokens: Option<u64>,
        pub history_tokens: Option<u64>,
        pub user_message_tokens: Option<u64>,
    }
}

#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/analytics_normalization.rs"]
mod analytics_normalization;
#[path = "/home/tarun/work/Blood-AI-Switchboard/src-tauri/src/token_xray.rs"]
mod token_xray;

use optimization::cache_metrics::{CacheTokenMetrics, CacheTokenMetricsEvidence};
use state::ContentClassCompressionStats;

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct CacheFixture {
    #[serde(default)] prompt_tokens: u64,
    #[serde(default)] completion_tokens: u64,
    #[serde(default)] cache_creation_tokens: u64,
    #[serde(default)] cache_read_tokens: u64,
    observed_at: DateTime<Utc>,
}

#[derive(Deserialize)]
struct BilledFixture { #[serde(default)] sent: Option<u64>, #[serde(default)] saved: Option<u64> }

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct ContentFixture {
    #[serde(default)] tool_result_tokens: Option<u64>,
    #[serde(default)] history_tokens: Option<u64>,
    #[serde(default)] user_message_tokens: Option<u64>,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Fixture {
    #[serde(default)] usage: Vec<models::UsageEvent>,
    #[serde(default)] attribution: Vec<models::SavingsAttributionEvent>,
    #[serde(default)] insights: Vec<models::DailyInsight>,
    #[serde(default)] cache_metrics: Option<CacheFixture>,
    #[serde(default)] headroom_provider_billed: Option<BilledFixture>,
    #[serde(default)] content_class: Option<ContentFixture>,
}

fn cache_from_value(v: Option<&serde_json::Value>) -> Option<CacheTokenMetricsEvidence> {
    let v = v?;
    if v.is_null() { return None; }
    let c: CacheFixture = serde_json::from_value(v.clone()).expect("cache fixture decode");
    Some(CacheTokenMetricsEvidence {
        metrics: CacheTokenMetrics {
            prompt_tokens: c.prompt_tokens, completion_tokens: c.completion_tokens,
            cache_creation_tokens: c.cache_creation_tokens, cache_read_tokens: c.cache_read_tokens,
        },
        observed_at: c.observed_at,
    })
}

fn billed_from_value(v: Option<&serde_json::Value>) -> Option<(Option<u64>, Option<u64>)> {
    let v = v?;
    if v.is_null() { return None; }
    let b: BilledFixture = serde_json::from_value(v.clone()).expect("billed fixture decode");
    Some((b.sent, b.saved))
}

fn content_from_value(v: Option<&serde_json::Value>) -> Option<ContentClassCompressionStats> {
    let v = v?;
    if v.is_null() { return None; }
    let c: ContentFixture = serde_json::from_value(v.clone()).expect("content fixture decode");
    Some(ContentClassCompressionStats {
        tool_result_tokens: c.tool_result_tokens,
        history_tokens: c.history_tokens,
        user_message_tokens: c.user_message_tokens,
    })
}

fn attribution_from_value(root: &serde_json::Value) -> Vec<models::SavingsAttributionEvent> {
    match root.get("attribution") {
        Some(v) => serde_json::from_value(v.clone()).expect("attribution decode"),
        None => Vec::new(),
    }
}

fn build_fixture_snapshot(root: serde_json::Value) -> analytics_models::TokenXraySnapshotV1 {
    let fx: Fixture = serde_json::from_value(root.clone()).expect("fixture decode");
    let dashboard = models::DashboardState {
        recent_usage: fx.usage,
        insights: fx.insights,
        app_version: String::new(),
        launch_experience: models::LaunchExperience::Dashboard,
        bootstrap_complete: false,
        python_runtime_installed: false,
        lifetime_requests: 0,
        lifetime_estimated_savings_usd: 0.0,
        lifetime_estimated_tokens_saved: 0,
        session_requests: 0,
        session_estimated_savings_usd: 0.0,
        session_estimated_tokens_saved: 0,
        session_savings_pct: 0.0,
        output_reduction: None,
        daily_savings: Vec::new(),
        hourly_savings: Vec::new(),
        savings_history_loaded: false,
        tools: Vec::new(),
        clients: Vec::new(),
        required_terms_version: 0,
        accepted_terms_version: 0,
        terms_url: String::new(),
    };
    let cache = cache_from_value(root.get("cacheMetrics"));
    let billed = billed_from_value(root.get("headroomProviderBilled"));
    let content = content_from_value(root.get("contentClass"));
    token_xray::build_snapshot_with_cache_metrics(
        &dashboard, attribution_from_value(&root), cache, billed, content,
    )
}

fn build_dashboard_state_snapshot(root: serde_json::Value) -> analytics_models::TokenXraySnapshotV1 {
    let dashboard: models::DashboardState = serde_json::from_value(root.clone()).expect("dashboard state decode");
    let cache = cache_from_value(root.get("cacheMetrics"));
    let billed = billed_from_value(root.get("headroomProviderBilled"));
    let content = content_from_value(root.get("contentClass"));
    token_xray::build_snapshot_with_cache_metrics(
        &dashboard, attribution_from_value(&root), cache, billed, content,
    )
}

fn demo_dashboard_state(fx: Fixture) -> models::DashboardState {
    let insights: Vec<models::DailyInsight> = fx.insights.into_iter().map(|mut ins| {
        if ins.category.is_none() { ins.category = Some(models::InsightCategory::Savings); }
        ins
    }).collect();
    models::DashboardState {
        app_version: "1.2.3".into(),
        launch_experience: models::LaunchExperience::Dashboard,
        bootstrap_complete: true,
        python_runtime_installed: false,
        lifetime_requests: 3,
        lifetime_estimated_savings_usd: 1.25,
        lifetime_estimated_tokens_saved: 125,
        session_requests: 1,
        session_estimated_savings_usd: 0.5,
        session_estimated_tokens_saved: 25,
        session_savings_pct: 20.0,
        output_reduction: None,
        daily_savings: Vec::new(),
        hourly_savings: Vec::new(),
        savings_history_loaded: true,
        tools: Vec::new(),
        clients: Vec::new(),
        recent_usage: fx.usage,
        insights: insights,
        required_terms_version: 1,
        accepted_terms_version: 1,
        terms_url: "https://example.test/terms".into(),
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() >= 2 && args[1] == "--coalesce" {
        let mut coalescer = token_xray::TokenXrayUpdateCoalescer::default();
        let mut i = 2usize;
        while i + 1 < args.len() {
            let raw = std::fs::read_to_string(&args[i]).expect("read");
            let root: serde_json::Value = serde_json::from_str(&raw).expect("parse");
            let rev: u64 = args[i + 1].parse().expect("revision");
            let snapshot = build_fixture_snapshot(root);
            match coalescer.project(snapshot, rev) {
                Some(u) => println!("{}", serde_json::to_string(&u).unwrap()),
                None => println!("null"),
            }
            i += 2;
        }
        return;
    }
    if args.len() >= 3 && args[1] == "--day-key" {
        let ts = chrono::DateTime::parse_from_rfc3339(&args[2]).expect("timestamp").with_timezone(&Utc);
        let key = analytics_normalization::local_day_key(ts);
        if args.len() >= 4 {
            let today = analytics_normalization::is_today(ts, &args[3]);
            println!("{}", serde_json::json!({"dayKey": key, "isToday": today}));
        } else {
            println!("{}", serde_json::json!({"dayKey": key}));
        }
        return;
    }
    let path = args.get(1).expect("fixture path");
    let raw = std::fs::read_to_string(path).expect("read");
    let root: serde_json::Value = serde_json::from_str(&raw).expect("parse");
    let mode = args.get(2).map(|s| s.as_str()).unwrap_or("");
    if mode == "--emit-dashboard-state" {
        let out_path = args.get(3).expect("output path");
        let fx: Fixture = serde_json::from_value(root).expect("fixture decode");
        let ds = demo_dashboard_state(fx);
        std::fs::write(out_path, serde_json::to_string(&ds).unwrap()).expect("write");
        return;
    }
    if mode == "--dashboard-state" {
        let snapshot = build_dashboard_state_snapshot(root);
        println!("{}", serde_json::to_string(&snapshot).unwrap());
        return;
    }
    if mode == "--live" {
        let rev: u64 = args.get(3).expect("revision").parse().expect("revision");
        let snapshot = build_fixture_snapshot(root);
        let update = token_xray::live_update_projection(snapshot, rev);
        println!("{}", serde_json::to_string(&update).unwrap());
        return;
    }
    let snapshot = build_fixture_snapshot(root);
    println!("{}", serde_json::to_string(&snapshot).unwrap());
}

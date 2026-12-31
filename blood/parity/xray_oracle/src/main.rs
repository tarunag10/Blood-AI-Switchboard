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
    #[serde(rename_all = "camelCase")]
    pub struct DailyInsight {
        #[serde(default)] pub id: String,
        #[serde(default = "default_sev")] pub severity: InsightSeverity,
        #[serde(default)] pub title: String,
        #[serde(default)] pub evidence: String,
    }
    fn default_sev() -> InsightSeverity { InsightSeverity::Info }

    #[derive(Debug, Clone)]
    pub struct DashboardState {
        pub recent_usage: Vec<UsageEvent>,
        pub insights: Vec<DailyInsight>,
    }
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

fn main() {
    let path = std::env::args().nth(1).expect("fixture path");
    let raw = std::fs::read_to_string(&path).expect("read");
    let fx: Fixture = serde_json::from_str(&raw).expect("fixture decode");
    let dashboard = models::DashboardState { recent_usage: fx.usage, insights: fx.insights };
    let cache = fx.cache_metrics.map(|c| CacheTokenMetricsEvidence {
        metrics: CacheTokenMetrics {
            prompt_tokens: c.prompt_tokens, completion_tokens: c.completion_tokens,
            cache_creation_tokens: c.cache_creation_tokens, cache_read_tokens: c.cache_read_tokens,
        },
        observed_at: c.observed_at,
    });
    let billed = fx.headroom_provider_billed.map(|b| (b.sent, b.saved));
    let content = fx.content_class.map(|c| ContentClassCompressionStats {
        tool_result_tokens: c.tool_result_tokens,
        history_tokens: c.history_tokens,
        user_message_tokens: c.user_message_tokens,
    });
    let snapshot = token_xray::build_snapshot_with_cache_metrics(&dashboard, fx.attribution, cache, billed, content);
    println!("{}", serde_json::to_string(&snapshot).unwrap());
}

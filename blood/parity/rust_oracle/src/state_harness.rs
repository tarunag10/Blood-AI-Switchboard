// Oracle harness replicas of the pure state/savings.rs helpers and the
// DashboardState shaping in state/app_state_pricing.rs::build_dashboard.
// These functions are copied from the real Rust source (state/savings.rs,
// state/app_state_pricing.rs) because AppState itself depends on the whole
// Tauri runtime and cannot be compiled into this standalone oracle crate.

use std::collections::BTreeMap;

use chrono::{DateTime, Datelike, Local, NaiveDate, Utc};
use serde::Deserialize;
use serde_json::{json, Value};

use crate::models::{
    ClientStatus, DailyInsight, DailySavingsPoint, DashboardState, HourlySavingsPoint,
    LaunchExperience, OutputReduction, ProviderSavingsPoint, UsageEvent,
};

const FIRST_LIFETIME_TOKEN_MILESTONES: [u64; 3] = [100_000, 1_000_000, 5_000_000];
const REPEATING_LIFETIME_TOKEN_MILESTONE_STEP: u64 = 10_000_000;
const FIRST_LIFETIME_USD_MILESTONES: [u64; 3] = [10, 50, 100];
const REPEATING_LIFETIME_USD_MILESTONE_STEP: u64 = 100;

pub fn build_insights(
    recent_usage: &[UsageEvent],
    clients: &[ClientStatus],
    python_runtime_installed: bool,
) -> Vec<DailyInsight> {
    let mut insights = crate::insights::generate_daily_insights(recent_usage);

    if !python_runtime_installed {
        insights.push(DailyInsight {
            id: "runtime-missing".into(),
            category: crate::models::InsightCategory::Health,
            severity: crate::models::InsightSeverity::Warning,
            title: "Managed Python runtime not installed".into(),
            recommendation:
                "Complete bootstrap so Headroom can be installed into Headroom-managed storage."
                    .into(),
            evidence:
                "Headroom keeps the initial app download small and installs tools after first launch."
                    .into(),
            related_workspace: None,
        });
    }

    if clients.iter().all(|client| !client.installed) {
        insights.push(DailyInsight {
            id: "clients-missing".into(),
            category: crate::models::InsightCategory::Workflow,
            severity: crate::models::InsightSeverity::Info,
            title: "No supported clients detected yet".into(),
            recommendation:
                "Install a supported client to start routing requests through Headroom.".into(),
            evidence: "Client adapters look for known local executables during startup.".into(),
            related_workspace: None,
        });
    }

    insights
}

pub fn most_recent_monday(d: NaiveDate) -> NaiveDate {
    let days_past = d.weekday().num_days_from_monday() as u64;
    d.checked_sub_days(chrono::Days::new(days_past)).unwrap_or(d)
}

#[derive(Debug, Default, Clone, Copy)]
pub struct DailySavingsBucket {
    pub estimated_savings_usd: f64,
    pub estimated_tokens_saved: u64,
}

pub fn aggregate_weekly_totals(
    daily_savings: &BTreeMap<String, DailySavingsBucket>,
    start: NaiveDate,
    end: NaiveDate,
) -> (u64, f64, u32) {
    let start_key = start.format("%Y-%m-%d").to_string();
    let end_key = end.format("%Y-%m-%d").to_string();
    let mut total_tokens_saved: u64 = 0;
    let mut total_savings_usd: f64 = 0.0;
    let mut active_days: u32 = 0;
    for (day_key, bucket) in daily_savings.range(start_key..=end_key) {
        let has_activity = bucket.estimated_tokens_saved > 0 || bucket.estimated_savings_usd > 0.0;
        if has_activity {
            active_days += 1;
        }
        total_tokens_saved = total_tokens_saved.saturating_add(bucket.estimated_tokens_saved);
        total_savings_usd += bucket.estimated_savings_usd;
        let _ = day_key;
    }
    (total_tokens_saved, total_savings_usd, active_days)
}

pub fn lifetime_usd_milestones_crossed(previous_usd: f64, current_usd: f64) -> Vec<u64> {
    let previous = previous_usd.max(0.0).floor() as u64;
    let current = current_usd.max(0.0).floor() as u64;
    if current <= previous {
        return Vec::new();
    }

    let mut milestones = FIRST_LIFETIME_USD_MILESTONES
        .into_iter()
        .filter(|threshold| previous < *threshold && current >= *threshold)
        .collect::<Vec<_>>();

    let first_repeating_index = previous / REPEATING_LIFETIME_USD_MILESTONE_STEP + 1;
    let last_repeating_index = current / REPEATING_LIFETIME_USD_MILESTONE_STEP;
    for index in first_repeating_index..=last_repeating_index {
        let dollars = index.saturating_mul(REPEATING_LIFETIME_USD_MILESTONE_STEP);
        if !milestones.contains(&dollars) {
            milestones.push(dollars);
        }
    }
    milestones
}

pub fn lifetime_token_milestones_crossed(previous_total: u64, current_total: u64) -> Vec<u64> {
    if current_total <= previous_total {
        return Vec::new();
    }

    let mut milestones = FIRST_LIFETIME_TOKEN_MILESTONES
        .into_iter()
        .filter(|threshold| previous_total < *threshold && current_total >= *threshold)
        .collect::<Vec<_>>();

    let first_repeating_index = previous_total / REPEATING_LIFETIME_TOKEN_MILESTONE_STEP + 1;
    let last_repeating_index = current_total / REPEATING_LIFETIME_TOKEN_MILESTONE_STEP;
    for index in first_repeating_index..=last_repeating_index {
        milestones.push(index.saturating_mul(REPEATING_LIFETIME_TOKEN_MILESTONE_STEP));
    }
    milestones
}

pub fn savings_history_cutoff_date() -> String {
    if cfg!(debug_assertions) {
        Local::now().format("%Y-%m-%d").to_string()
    } else {
        "2026-06-02".to_string()
    }
}

pub fn local_day_key(timestamp: DateTime<Local>) -> String {
    timestamp.format("%Y-%m-%d").to_string()
}

pub fn local_hour_key(timestamp: DateTime<Local>) -> String {
    timestamp.format("%Y-%m-%dT%H:00").to_string()
}

pub fn merge_daily_savings(
    tracker: Vec<DailySavingsPoint>,
    history: Vec<DailySavingsPoint>,
    cutoff_date: &str,
) -> Vec<DailySavingsPoint> {
    let mut by_date: BTreeMap<String, DailySavingsPoint> = BTreeMap::new();
    for p in history {
        if p.date.as_str() >= cutoff_date {
            by_date.insert(p.date.clone(), p);
        }
    }
    for p in tracker {
        if p.date.as_str() < cutoff_date {
            by_date.insert(p.date.clone(), p);
        } else {
            by_date.entry(p.date.clone()).or_insert(p);
        }
    }
    by_date.into_values().collect()
}

pub fn merge_hourly_savings(
    tracker: Vec<HourlySavingsPoint>,
    history: Vec<HourlySavingsPoint>,
    cutoff_hour: &str,
) -> Vec<HourlySavingsPoint> {
    let mut by_hour: BTreeMap<String, HourlySavingsPoint> = BTreeMap::new();
    for p in history {
        if p.hour.as_str() >= cutoff_hour {
            by_hour.insert(p.hour.clone(), p);
        }
    }
    for p in tracker {
        if p.hour.as_str() < cutoff_hour {
            by_hour.insert(p.hour.clone(), p);
        } else {
            by_hour.entry(p.hour.clone()).or_insert(p);
        }
    }
    by_hour.into_values().collect()
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct ProviderRollup {
    provider: String,
    #[serde(default)]
    tokens_saved: u64,
    #[serde(default)]
    compression_savings_usd_delta: f64,
    #[serde(default)]
    total_input_tokens_delta: u64,
    #[serde(default)]
    total_input_cost_usd_delta: f64,
}

#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
struct HistoryRollup {
    timestamp: DateTime<Utc>,
    #[serde(default)]
    tokens_saved: u64,
    #[serde(default)]
    compression_savings_usd_delta: f64,
    #[serde(default)]
    total_input_tokens_delta: u64,
    #[serde(default)]
    total_input_cost_usd_delta: f64,
    #[serde(default)]
    by_provider: Vec<ProviderRollup>,
}

fn opt_u64(v: &Value, key: &str) -> Option<u64> {
    v.get(key).and_then(|x| x.as_u64())
}

fn opt_f64(v: &Value, key: &str) -> Option<f64> {
    v.get(key).and_then(|x| x.as_f64())
}

fn opt_str(v: &Value, key: &str) -> Option<String> {
    v.get(key).and_then(|x| x.as_str()).map(|s| s.to_string())
}

pub fn build_dashboard(case: &Value) -> Value {
    let tools: Vec<crate::models::ManagedTool> =
        serde_json::from_value(case.get("tools").cloned().unwrap_or(json!([]))).unwrap_or_default();
    let clients: Vec<ClientStatus> =
        serde_json::from_value(case.get("clients").cloned().unwrap_or(json!([]))).unwrap_or_default();
    let recent_usage: Vec<UsageEvent> =
        serde_json::from_value(case.get("recentUsage").cloned().unwrap_or(json!([])))
            .unwrap_or_default();
    let python_installed = case
        .get("pythonRuntimeInstalled")
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    let insights = build_insights(&recent_usage, &clients, python_installed);

    let tracker = case.get("tracker").cloned().unwrap_or(json!({}));
    let raw_req = opt_u64(&tracker, "sessionRequests").unwrap_or(0) as usize;
    let raw_usd = opt_f64(&tracker, "sessionEstimatedSavingsUsd").unwrap_or(0.0);
    let raw_tok = opt_u64(&tracker, "sessionEstimatedTokensSaved").unwrap_or(0);
    let raw_pct = opt_f64(&tracker, "sessionSavingsPct").unwrap_or(0.0);
    let mut session_requests = raw_req;
    let mut session_usd = raw_usd;
    let mut session_tokens = raw_tok;
    let mut session_pct = raw_pct;
    if let Some(b) = tracker.get("baseline") {
        if b.is_object() {
            let b_req = opt_u64(b, "sessionRequests").unwrap_or(0) as usize;
            let b_usd = opt_f64(b, "sessionEstimatedSavingsUsd").unwrap_or(0.0);
            let b_tok = opt_u64(b, "sessionEstimatedTokensSaved").unwrap_or(0);
            let b_sent = opt_u64(b, "sessionTotalTokensSent").unwrap_or(0);
            session_requests = raw_req.saturating_sub(b_req);
            session_usd = (raw_usd - b_usd).max(0.0);
            session_tokens = raw_tok.saturating_sub(b_tok);
            let last_sent = opt_u64(&tracker, "lastObservationTotalTokensSent").unwrap_or(0);
            let total_sent = last_sent.saturating_sub(b_sent);
            let total_before = session_tokens.saturating_add(total_sent);
            session_pct = if total_before > 0 {
                session_tokens as f64 / total_before as f64 * 100.0
            } else {
                0.0
            };
        }
    }
    let lifetime_requests = opt_u64(&tracker, "lifetimeRequests").unwrap_or(0) as usize;
    let mut lifetime_usd = opt_f64(&tracker, "lifetimeEstimatedSavingsUsd").unwrap_or(0.0);
    let mut lifetime_tokens = opt_u64(&tracker, "lifetimeEstimatedTokensSaved").unwrap_or(0);

    let mut daily_savings: Vec<DailySavingsPoint> = serde_json::from_value(
        tracker.get("dailySavings").cloned().unwrap_or(json!([])),
    )
    .unwrap_or_default();
    let mut hourly_savings: Vec<HourlySavingsPoint> = serde_json::from_value(
        tracker.get("hourlySavings").cloned().unwrap_or(json!([])),
    )
    .unwrap_or_default();

    let mut output_reduction: Option<OutputReduction> = None;
    if let Some(stats) = case.get("stats") {
        if stats.is_object() {
            if let Some(v) = opt_u64(stats, "sessionRequests") {
                session_requests = v as usize;
            }
            if let Some(v) = opt_f64(stats, "sessionEstimatedSavingsUsd") {
                session_usd = v;
            }
            if let Some(v) = opt_u64(stats, "sessionEstimatedTokensSaved") {
                session_tokens = v;
            }
            if let Some(v) = opt_f64(stats, "sessionSavingsPct") {
                session_pct = v;
            }
            if let Some(or) = stats.get("outputReduction") {
                if or.is_object() {
                    output_reduction = serde_json::from_value::<OutputReduction>(or.clone()).ok();
                }
            }
        }
    }

    let mut history_loaded = case
        .get("savingsHistoryLoaded")
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    if let Some(history) = case.get("history") {
        if history.is_object() {
            history_loaded = true;
            if let Some(v) = opt_f64(history, "lifetimeEstimatedSavingsUsd") {
                lifetime_usd = v;
            }
            if let Some(v) = opt_u64(history, "lifetimeEstimatedTokensSaved") {
                lifetime_tokens = v;
            }
            let cutoff_date = match case.get("cutoffDate").and_then(|v| v.as_str()) {
                Some(c) => c.to_string(),
                None => savings_history_cutoff_date(),
            };
            let cutoff_hour = format!("{cutoff_date}T00:00");
            let daily_pts: Vec<HistoryRollup> = serde_json::from_value(
                history.get("daily").cloned().unwrap_or(json!([])),
            )
            .unwrap_or_default();
            let hourly_pts: Vec<HistoryRollup> = serde_json::from_value(
                history.get("hourly").cloned().unwrap_or(json!([])),
            )
            .unwrap_or_default();
            let native_daily: Vec<DailySavingsPoint> = daily_pts
                .iter()
                .map(|p| DailySavingsPoint {
                    date: local_day_key(p.timestamp.with_timezone(&Local)),
                    estimated_savings_usd: p.compression_savings_usd_delta,
                    estimated_tokens_saved: p.tokens_saved,
                    actual_cost_usd: p.total_input_cost_usd_delta,
                    total_tokens_sent: p.total_input_tokens_delta,
                })
                .collect();
            let native_hourly: Vec<HourlySavingsPoint> = hourly_pts
                .iter()
                .map(|p| HourlySavingsPoint {
                    hour: local_hour_key(p.timestamp.with_timezone(&Local)),
                    estimated_savings_usd: p.compression_savings_usd_delta,
                    estimated_tokens_saved: p.tokens_saved,
                    actual_cost_usd: p.total_input_cost_usd_delta,
                    total_tokens_sent: p.total_input_tokens_delta,
                    by_provider: p
                        .by_provider
                        .iter()
                        .map(|q| ProviderSavingsPoint {
                            provider: q.provider.clone(),
                            estimated_savings_usd: q.compression_savings_usd_delta,
                            estimated_tokens_saved: q.tokens_saved,
                            actual_cost_usd: q.total_input_cost_usd_delta,
                            total_tokens_sent: q.total_input_tokens_delta,
                        })
                        .collect(),
                })
                .collect();
            daily_savings = merge_daily_savings(daily_savings, native_daily, &cutoff_date);
            hourly_savings = merge_hourly_savings(hourly_savings, native_hourly, &cutoff_hour);
        }
    }

    let launch_profile = case.get("launchProfile").cloned().unwrap_or(json!({}));
    let launch_raw = opt_str(&launch_profile, "launchExperience")
        .or_else(|| opt_str(case, "launchExperience"))
        .unwrap_or_else(|| "dashboard".to_string());
    let launch_experience: LaunchExperience = match launch_raw.as_str() {
        "first_run" => LaunchExperience::FirstRun,
        "resume" | "resumed" => LaunchExperience::Resume,
        "dashboard" => LaunchExperience::Dashboard,
        _ => LaunchExperience::Dashboard,
    };
    let accepted_terms_version =
        opt_u64(&launch_profile, "acceptedTermsVersion").unwrap_or(0) as u32;

    let state = DashboardState {
        app_version: "0.0.0".into(),
        launch_experience,
        bootstrap_complete: python_installed,
        python_runtime_installed: python_installed,
        lifetime_requests,
        lifetime_estimated_savings_usd: lifetime_usd,
        lifetime_estimated_tokens_saved: lifetime_tokens,
        session_requests,
        session_estimated_savings_usd: session_usd,
        session_estimated_tokens_saved: session_tokens,
        session_savings_pct: session_pct,
        output_reduction,
        daily_savings,
        hourly_savings,
        savings_history_loaded: history_loaded,
        tools,
        clients,
        recent_usage,
        insights,
        required_terms_version: 2,
        accepted_terms_version,
        terms_url: String::new(),
    };
    serde_json::to_value(state).unwrap()
}

pub fn local_keys(case: &Value) -> Value {
    let now_raw = case.get("now").and_then(|v| v.as_str()).unwrap_or("1970-01-01T00:00:00Z");
    let now = DateTime::parse_from_rfc3339(now_raw)
        .unwrap()
        .with_timezone(&Utc);
    let now_local = now.with_timezone(&Local);
    let ts_days: Vec<String> = case
        .get("timestamps")
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default()
        .iter()
        .map(|t| {
            let dt = DateTime::parse_from_rfc3339(t.as_str().unwrap())
                .unwrap()
                .with_timezone(&Utc);
            local_day_key(dt.with_timezone(&Local))
        })
        .collect();
    let ts_hours: Vec<String> = case
        .get("timestamps")
        .and_then(|v| v.as_array())
        .cloned()
        .unwrap_or_default()
        .iter()
        .map(|t| {
            let dt = DateTime::parse_from_rfc3339(t.as_str().unwrap())
                .unwrap()
                .with_timezone(&Utc);
            local_hour_key(dt.with_timezone(&Local))
        })
        .collect();
    json!({
        "dayKey": local_day_key(now_local),
        "hourKey": local_hour_key(now_local),
        "timezone": now_local.format("%Z").to_string(),
        "timestampDayKeys": ts_days,
        "timestampHourKeys": ts_hours,
    })
}

pub fn weekly_totals(case: &Value) -> Value {
    let start = NaiveDate::parse_from_str(case["start"].as_str().unwrap(), "%Y-%m-%d").unwrap();
    let end = NaiveDate::parse_from_str(case["end"].as_str().unwrap(), "%Y-%m-%d").unwrap();
    let mut map: BTreeMap<String, DailySavingsBucket> = BTreeMap::new();
    for d in case["daily"].as_array().cloned().unwrap_or_default() {
        let key = d["date"].as_str().unwrap_or("").to_string();
        map.insert(
            key,
            DailySavingsBucket {
                estimated_savings_usd: d["estimatedSavingsUsd"].as_f64().unwrap_or(0.0),
                estimated_tokens_saved: d["estimatedTokensSaved"].as_u64().unwrap_or(0),
            },
        );
    }
    let (tokens, usd, active) = aggregate_weekly_totals(&map, start, end);
    json!({
        "totalTokensSaved": tokens,
        "totalSavingsUsd": usd,
        "activeDays": active,
    })
}

pub fn monday(case: &Value) -> Value {
    let day = NaiveDate::parse_from_str(case["day"].as_str().unwrap(), "%Y-%m-%d").unwrap();
    Value::String(most_recent_monday(day).format("%Y-%m-%d").to_string())
}

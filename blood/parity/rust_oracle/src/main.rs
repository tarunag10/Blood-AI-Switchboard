use std::fs;
use std::io::{self, Read};
use std::path::PathBuf;

use chrono::{DateTime, NaiveDate, Utc};
use serde_json::{json, Value};

mod activity_facts;
mod analytics_models;
mod analytics_normalization;
mod analytics_store;
mod client_adapter_contract;
mod daily_briefing;
mod insights;
mod models;
mod state_harness;
mod storage;

use activity_facts::{ActivityFacts, LearningsProjectInput, WeeklyTotals};
use analytics_models::{
    AnalyticsEvidenceConfidence, BriefingCompletenessV1, DailyUsageBriefingV1, DailyUsageTotalsV1,
    EvidenceCoverageV1, NormalizedAnalyticsEventV1, TokenMetricV1, TokenXrayEventKindV1,
};
use models::{
    ClaudeCodeProject, DashboardState, LearningsMilestoneEvent, SavingsAttributionEvent,
    TransformationFeedEvent,
};

fn ts(s: &str) -> DateTime<Utc> {
    DateTime::parse_from_rfc3339(s).unwrap().with_timezone(&Utc)
}

fn unavailable_metric() -> TokenMetricV1 {
    TokenMetricV1::unavailable("fixture", "fixture")
}

fn briefing_fixture(day_key: &str) -> DailyUsageBriefingV1 {
    DailyUsageBriefingV1 {
        schema_version: 1,
        day_key: day_key.into(),
        timezone: "UTC".into(),
        generated_at: Utc::now(),
        completeness: BriefingCompletenessV1::InsufficientData,
        totals: DailyUsageTotalsV1 {
            requests: 0,
            active_agents: 0,
            input_tokens: unavailable_metric(),
            output_tokens: unavailable_metric(),
            saved_tokens: unavailable_metric(),
            avoided_tokens: unavailable_metric(),
            estimated_cost_usd: unavailable_metric(),
            estimated_savings_usd: unavailable_metric(),
        },
        agents: vec![],
        providers: vec![],
        attention_items: vec![],
        recommendations: vec![],
        evidence_coverage: EvidenceCoverageV1 {
            measured_sources: 0,
            estimated_sources: 0,
            inferred_sources: 0,
            unavailable_metrics: 8,
            notes: vec![],
        },
    }
}

fn apply_actions(af: &mut ActivityFacts, case: &Value) -> (Vec<Value>, Vec<Value>) {
    let mut events: Vec<Value> = vec![];
    let mut learnings: Vec<Value> = vec![];
    let actions = case["actions"].as_array().cloned().unwrap_or_default();
    for act in actions {
        let op = act["op"].as_str().unwrap_or("");
        let observed_at = ts(act["observedAt"].as_str().unwrap_or("2026-01-01T00:00:00Z"));
        if op == "transformation" {
            let event: TransformationFeedEvent =
                serde_json::from_value(act["event"].clone()).unwrap();
            let now = ts(act["now"].as_str().unwrap_or("2026-01-01T00:00:00Z"));
            let emitted = af.observe_transformation_at(&event, observed_at, now);
            for e in emitted {
                events.push(serde_json::to_value(e).unwrap());
            }
        } else if op == "learnings" {
            let patterns = act["patternsToday"].as_u64().unwrap_or(0) as u32;
            let mut inputs: Vec<LearningsProjectInput> = vec![];
            for p in act["projectInputs"].as_array().cloned().unwrap_or_default() {
                inputs.push(LearningsProjectInput {
                    project_path: p["projectPath"].as_str().unwrap_or("").into(),
                    project_display_name: p["projectDisplayName"].as_str().unwrap_or("").into(),
                    claude_md_bullets: p["claudeMdBullets"]
                        .as_array()
                        .cloned()
                        .unwrap_or_default()
                        .iter()
                        .filter_map(|x| x.as_str().map(|s| s.to_string()))
                        .collect(),
                    memory_md_bullets: p["memoryMdBullets"]
                        .as_array()
                        .cloned()
                        .unwrap_or_default()
                        .iter()
                        .filter_map(|x| x.as_str().map(|s| s.to_string()))
                        .collect(),
                });
            }
            let active = act["activeProjectPath"].as_str();
            let ev: LearningsMilestoneEvent = af.observe_learnings_today(
                patterns,
                inputs,
                active,
                observed_at,
            );
            learnings.push(serde_json::to_value(ev).unwrap());
        } else if op == "trainSuggestions" {
            let mut projects: Vec<ClaudeCodeProject> = vec![];
            for p in act["projects"].as_array().cloned().unwrap_or_default() {
                let mut clean = p.clone();
                if let Some(obj) = clean.as_object_mut() {
                    obj.remove("exists");
                }
                projects.push(serde_json::from_value(clean).unwrap());
            }
            let emitted = af.observe_train_suggestions(&projects, observed_at);
            for e in emitted {
                events.push(serde_json::to_value(e).unwrap());
            }
        } else if op == "weeklyRecap" {
            let monday = NaiveDate::parse_from_str(
                act["recapMonday"].as_str().unwrap_or("2026-01-05"),
                "%Y-%m-%d",
            )
            .unwrap();
            let totals = WeeklyTotals {
                total_tokens_saved: act["totals"]["totalTokensSaved"].as_u64().unwrap_or(0),
                total_savings_usd: act["totals"]["totalSavingsUsd"].as_f64().unwrap_or(0.0),
                active_days: act["totals"]["activeDays"].as_u64().unwrap_or(0) as u32,
            };
            if let Some(e) = af.maybe_record_weekly_recap(monday, totals, observed_at) {
                events.push(serde_json::to_value(e).unwrap());
            }
        }
    }
    (events, learnings)
}

fn activity_temp_base() -> PathBuf {
    let base = std::env::temp_dir().join(format!(
        "we-activity-oracle-{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    ));
    fs::create_dir_all(base.join("config")).unwrap();
    base
}

fn run_activity(case: &Value) -> Value {
    let base = activity_temp_base();
    let mut af = ActivityFacts::load_or_create(&base).unwrap();
    let (events, learnings) = apply_actions(&mut af, case);
    let snapshot = af.activity_feed_snapshot();
    let _ = fs::remove_dir_all(&base);
    json!({
        "events": events,
        "learnings": learnings,
        "snapshot": serde_json::to_value(snapshot).unwrap(),
    })
}

fn run_activity_persist(case: &Value) -> Value {
    let base = activity_temp_base();
    let path = base.join("config").join("activity-facts.json");
    if let Some(raw) = case["raw"].as_str() {
        fs::write(&path, raw).unwrap();
    }
    if let Some(sz) = case["rawSize"].as_u64() {
        fs::write(&path, vec![b'a'; sz as usize]).unwrap();
    }
    let mut af = match ActivityFacts::load_or_create(&base) {
        Ok(a) => a,
        Err(e) => {
            let _ = fs::remove_dir_all(&base);
            return json!({"error": format!("{e:#}")});
        }
    };
    let (events, learnings) = apply_actions(&mut af, case);
    let _ = af.save_if_dirty();
    let saved = if path.exists() {
        serde_json::from_str::<Value>(&fs::read_to_string(&path).unwrap()).unwrap_or(Value::Null)
    } else {
        Value::Null
    };
    let snapshot = af.activity_feed_snapshot();
    if case["purge"].as_bool().unwrap_or(false) || case["op"].as_str() == Some("purge") {
        af.reset_for_message_log_purge();
        let _ = fs::remove_file(&path);
    }
    let reloaded = ActivityFacts::load_or_create(&base).unwrap();
    let file_exists = path.exists();
    let _ = fs::remove_dir_all(&base);
    json!({
        "events": events,
        "learnings": learnings,
        "snapshot": serde_json::to_value(snapshot).unwrap(),
        "saved": saved,
        "reloadedSnapshot": serde_json::to_value(reloaded.activity_feed_snapshot()).unwrap(),
        "fileExists": file_exists,
    })
}

fn collect_files(root: &PathBuf, dir: &PathBuf, out: &mut Vec<String>) {
    if let Ok(entries) = fs::read_dir(dir) {
        for e in entries.flatten() {
            let p = e.path();
            if p.is_dir() {
                collect_files(root, &p, out);
            } else if p.is_file() {
                let rel = p.strip_prefix(root).unwrap().to_string_lossy().to_string();
                out.push(rel);
            }
        }
    }
}

fn run_analytics_fs(case: &Value) -> Value {
    let root = std::env::temp_dir().join(format!(
        "we-store-fs-{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    ));
    fs::create_dir_all(&root).unwrap();
    let mut results: Vec<Value> = vec![];
    for step in case["steps"].as_array().cloned().unwrap_or_default() {
        let act = step["act"].as_str().unwrap_or("");
        let out = match act {
            "save_snapshot" => {
                let briefing: DailyUsageBriefingV1 =
                    serde_json::from_value(step["briefing"].clone()).unwrap();
                json!(analytics_store::save_daily_snapshot(&root, &briefing).is_ok())
            }
            "save_events" => {
                let events: Vec<NormalizedAnalyticsEventV1> =
                    serde_json::from_value(step["events"].clone()).unwrap();
                json!(analytics_store::save_events(&root, &events).is_ok())
            }
            "list_snapshots" => {
                let snaps = analytics_store::list_daily_snapshots(&root).unwrap();
                serde_json::to_value(snaps).unwrap()
            }
            "list_snapshot_days" => {
                let snaps = analytics_store::list_daily_snapshots(&root).unwrap();
                let days: Vec<String> = snaps.into_iter().map(|s| s.day_key).collect();
                json!(days)
            }
            "list_events" => {
                let evs = analytics_store::list_events(&root).unwrap();
                serde_json::to_value(evs).unwrap()
            }
            "preview" => serde_json::to_value(analytics_store::preview_clear(&root).unwrap()).unwrap(),
            "clear" => serde_json::to_value(analytics_store::clear(&root).unwrap()).unwrap(),
            "list_files" => {
                let mut files: Vec<String> = vec![];
                collect_files(&root, &root, &mut files);
                files.sort();
                json!(files)
            }
            _ => Value::Null,
        };
        results.push(out);
    }
    let _ = fs::remove_dir_all(&root);
    Value::Array(results)
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let cases: Vec<Value> = serde_json::from_str(&input).unwrap();
    let mut results: Vec<Value> = vec![];
    for case in cases {
        let op = case["op"].as_str().unwrap_or("");
        let out = match op {
            "insights" => {
                let usage: Vec<models::UsageEvent> =
                    serde_json::from_value(case["usage"].clone()).unwrap();
                let items = insights::generate_daily_insights(&usage);
                serde_json::to_value(items).unwrap()
            }
            "briefing" => {
                let dashboard: DashboardState =
                    serde_json::from_value(case["dashboard"].clone()).unwrap();
                let attribution: Vec<SavingsAttributionEvent> =
                    serde_json::from_value(case["attribution"].clone()).unwrap();
                let briefing = daily_briefing::build_briefing(&dashboard, attribution);
                let exported = daily_briefing::export(briefing);
                serde_json::to_value(exported).unwrap()
            }
            "analytics_safe" => {
                let day = case["dayKey"].as_str().unwrap_or("");
                let ev = case["eventId"].as_str().unwrap_or("");
                json!({
                    "safeDayKey": analytics_store::oracle_safe_day_key(day),
                    "safeEventId": analytics_store::oracle_safe_event_id(ev),
                })
            }
            "analytics_preview" => {
                let root = std::env::temp_dir().join(format!(
                    "we-store-oracle-{}-{}",
                    std::process::id(),
                    std::time::SystemTime::now()
                        .duration_since(std::time::UNIX_EPOCH)
                        .unwrap()
                        .as_nanos()
                ));
                fs::create_dir_all(&root).unwrap();
                for day in case["days"].as_array().cloned().unwrap_or_default() {
                    let d = day.as_str().unwrap();
                    analytics_store::save_daily_snapshot(&root, &briefing_fixture(d)).unwrap();
                }
                let n_events = case["eventCount"].as_u64().unwrap_or(0);
                if n_events > 0 {
                    let occurred = Utc::now();
                    let mut evs = vec![];
                    for i in 0..n_events {
                        evs.push(NormalizedAnalyticsEventV1 {
                            schema_version: 1,
                            id: format!("e-{i}"),
                            occurred_at: occurred,
                            kind: TokenXrayEventKindV1::Usage,
                            label: "Agent request".into(),
                            confidence: AnalyticsEvidenceConfidence::Estimated,
                            input_tokens: 1,
                            output_tokens: 0,
                            saved_tokens: 0,
                            avoided_tokens: 0,
                            request_count: 1,
                            latency_ms: None,
                            outcome: None,
                            source: "recent_usage".into(),
                        });
                    }
                    analytics_store::save_events(&root, &evs).unwrap();
                }
                let preview = analytics_store::preview_clear(&root).unwrap();
                let snapshots = analytics_store::list_daily_snapshots(&root).unwrap();
                let hist: Vec<Value> = snapshots
                    .iter()
                    .map(|s| Value::String(s.day_key.clone()))
                    .collect();
                let _ = fs::remove_dir_all(&root);
                json!({
                    "preview": serde_json::to_value(preview).unwrap(),
                    "history": hist,
                })
            }
            "path_check" => {
                let root = PathBuf::from(case["root"].as_str().unwrap_or("/tmp/root"));
                let day = case["dayKey"].as_str().unwrap_or("");
                let ev = case["eventId"].as_str().unwrap_or("");
                let occurred = case["occurredAt"].as_str().unwrap_or("");
                json!({
                    "snapshotPath": analytics_store::oracle_snapshot_path(&root, day),
                    "eventPath": analytics_store::oracle_event_path(&root, ev, occurred),
                })
            }
            "activity" => run_activity(&case),
            "activity_persist" => run_activity_persist(&case),
            "analytics_fs" => run_analytics_fs(&case),
            "build_insights" => {
                let usage: Vec<models::UsageEvent> =
                    serde_json::from_value(case["usage"].clone()).unwrap();
                let clients: Vec<models::ClientStatus> =
                    serde_json::from_value(case["clients"].clone()).unwrap();
                let py = case["pythonRuntimeInstalled"].as_bool().unwrap_or(true);
                serde_json::to_value(state_harness::build_insights(&usage, &clients, py)).unwrap()
            }
            "dashboard_build" => state_harness::build_dashboard(&case),
            "dashboard_local_keys" => state_harness::local_keys(&case),
            "weekly_totals" => state_harness::weekly_totals(&case),
            "milestones_usd" => json!(state_harness::lifetime_usd_milestones_crossed(
                case["previous"].as_f64().unwrap_or(0.0),
                case["current"].as_f64().unwrap_or(0.0),
            )),
            "milestones_tokens" => json!(state_harness::lifetime_token_milestones_crossed(
                case["previous"].as_u64().unwrap_or(0),
                case["current"].as_u64().unwrap_or(0),
            )),
            "monday" => state_harness::monday(&case),
            _ => Value::Null,
        };
        results.push(out);
    }
    println!("{}", serde_json::to_string(&results).unwrap());
}

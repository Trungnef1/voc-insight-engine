use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

use axum::{
    extract::{Multipart, Path, Query, State},
    http::{header, HeaderMap, StatusCode},
    response::{IntoResponse, Response},
    Json,
};
use chrono::Local;
use serde_json::{json, Value};
use sqlx::Row;

use crate::auth::{log_security_event, resolve_auth, AuthContext};
use crate::models::{
    exclusions, get_role_policy, json_error, AiAnalyzeRequest, AppState, CreateActionRequest,
    ExplorerQuery, OverviewQuery, ReportTransitionRequest, ReviewDecisionRequest, ReviewQueueQuery,
    UpdateActionRequest,
};

const MIN_DISTINCT_CUSTOMERS_DISCLOSURE: usize = 5;

const VALID_REPORT_STATES: &[&str] = &["draft", "under_review", "approved", "rejected", "superseded"];
const VALID_ACTION_STATES: &[&str] = &[
    "proposed",
    "accepted",
    "deferred",
    "rejected",
    "implemented",
    "outcome_reviewed",
];

async fn auth_from_headers(
    st: &AppState,
    headers: &HeaderMap,
) -> Result<AuthContext, (StatusCode, Json<Value>)> {
    resolve_auth(&st.pool, headers).await
}

pub async fn health() -> Json<Value> {
    Json(json!({ "status": "ok", "service": "songnhat-voc-axum-sqlx" }))
}

pub async fn get_overview(
    State(st): State<AppState>,
    headers: HeaderMap,
    Query(q): Query<OverviewQuery>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    let role = auth.role;
    let policy = get_role_policy(&role);
    let channel = q.channel.unwrap_or_else(|| "all".to_string());
    let site = q.site.unwrap_or_else(|| "all".to_string());
    let product_id = q.product_id.unwrap_or_else(|| "all".to_string());
    let period = q.period.unwrap_or_else(|| "all".to_string());

    let allowed_list: Vec<String> = policy
        .allowed_channels
        .as_ref()
        .map(|v| v.iter().map(|s| s.to_string()).collect())
        .unwrap_or_default();
    let enforce_allowed = policy.allowed_channels.is_some();

    let rows = sqlx::query(
        r#"
        SELECT record_id, case_id, customer_id, channel, site, product_id, event_time,
               rating, needs_review, priority_flag, label_stage
        FROM items
        WHERE status = 'ACTIVE'
          AND ($1 = 'all' OR channel = $1)
          AND ($2 = 'all' OR site = $2)
          AND ($3 = 'all' OR product_id = $3)
          AND ($4 = 'all' OR event_time LIKE $4 || '%')
          AND ($5 = FALSE OR channel = ANY($6))
        "#,
    )
    .bind(&channel)
    .bind(&site)
    .bind(&product_id)
    .bind(&period)
    .bind(enforce_allowed)
    .bind(&allowed_list)
    .fetch_all(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let item_count = rows.len() as i64;
    let mut cases = HashSet::new();
    let mut customers = HashSet::new();
    let mut needs_review_items = 0_i64;
    let mut priority_flagged_items = 0_i64;
    let mut reviewed_items = 0_i64;
    let mut unknown_dates = 0_i64;
    let mut channel_counts: BTreeMap<String, i64> = BTreeMap::new();
    let mut channel_customers: BTreeMap<String, HashSet<String>> = BTreeMap::new();
    let mut ratings: Vec<f64> = Vec::new();
    let mut item_ids: Vec<String> = Vec::with_capacity(rows.len());
    let mut item_channel_map: HashMap<String, String> = HashMap::new();
    let mut item_day_map: HashMap<String, String> = HashMap::new();
    let mut item_case_map: HashMap<String, String> = HashMap::new();
    let mut item_customer_map: HashMap<String, String> = HashMap::new();
    let mut daily_trend: BTreeMap<String, (i64, i64, i64)> = BTreeMap::new();

    // DAT 06: New case cohorts (first known customer event), open issues
    let mut case_first_event: HashMap<String, Option<String>> = HashMap::new();
    let mut open_cases = HashSet::new();
    let mut open_needs_review_cases = HashSet::new();
    let mut open_priority_cases = HashSet::new();

    // ANL 06: Period-over-period comparability tracking
    let mut month_items: BTreeMap<String, i64> = BTreeMap::new();
    let mut month_channels: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();

    for r in &rows {
        let rid: String = r.get("record_id");
        let cid: String = r.get("case_id");
        let cust: String = r.get("customer_id");
        let ch: String = r.get("channel");
        let et: String = r.get("event_time");
        let nr: bool = r.get("needs_review");
        let pf: bool = r.get("priority_flag");
        let stage: String = r.get("label_stage");
        let rating: Option<f64> = r.get("rating");

        item_ids.push(rid.clone());
        item_channel_map.insert(rid.clone(), ch.clone());
        item_case_map.insert(rid.clone(), cid.clone());
        item_customer_map.insert(rid.clone(), cust.clone());
        if cid != "unknown" {
            cases.insert(cid.clone());
            if nr || pf {
                open_cases.insert(cid.clone());
            }
            if nr {
                open_needs_review_cases.insert(cid.clone());
            }
            if pf {
                open_priority_cases.insert(cid.clone());
            }
        }
        if cust != "unknown" {
            customers.insert(cust.clone());
            channel_customers
                .entry(ch.clone())
                .or_default()
                .insert(cust.clone());
        }
        if nr {
            needs_review_items += 1;
        }
        if pf {
            priority_flagged_items += 1;
        }
        if stage == "reviewed" {
            reviewed_items += 1;
        }
        *channel_counts.entry(ch.clone()).or_insert(0) += 1;
        if let Some(rv) = rating {
            if (0.0..=10.0).contains(&rv) {
                ratings.push(rv);
            }
        }
        if et.is_empty() || et.eq_ignore_ascii_case("unknown") || et.len() < 10 {
            unknown_dates += 1;
            if cid != "unknown" {
                case_first_event.entry(cid).or_insert(None);
            }
        } else {
            let day = et[..10].to_string();
            let month = et[..7].to_string();
            item_day_map.insert(rid, day.clone());
            let entry = daily_trend.entry(day.clone()).or_insert((0, 0, 0));
            entry.0 += 1;
            *month_items.entry(month.clone()).or_insert(0) += 1;
            month_channels.entry(month).or_default().insert(ch);
            if cid != "unknown" {
                case_first_event
                    .entry(cid)
                    .and_modify(|existing| match existing {
                        Some(prev) if day < *prev => *prev = day.clone(),
                        None => *existing = Some(day.clone()),
                        _ => {}
                    })
                    .or_insert(Some(day));
            }
        }
    }

    // Build DAT 06 new_case_cohorts by YYYY-MM of first known customer event
    let mut cohort_counts: BTreeMap<String, i64> = BTreeMap::new();
    let mut unknown_first_event_cases = 0_i64;
    for first_day in case_first_event.values() {
        if let Some(d) = first_day {
            if d.len() >= 7 {
                *cohort_counts.entry(d[..7].to_string()).or_insert(0) += 1;
            }
        } else {
            unknown_first_event_cases += 1;
        }
    }
    let new_case_cohorts: Vec<Value> = cohort_counts
        .into_iter()
        .map(|(month, count)| json!({ "cohort_month": month, "new_cases": count }))
        .collect();

    // Build ANL 06 period comparison between the two latest months
    let months_vec: Vec<String> = month_items.keys().cloned().collect();
    let period_comparison = if months_vec.len() >= 2 {
        let prev_m = &months_vec[months_vec.len() - 2];
        let curr_m = &months_vec[months_vec.len() - 1];
        let prev_n = month_items.get(prev_m).copied().unwrap_or(0);
        let curr_n = month_items.get(curr_m).copied().unwrap_or(0);
        let prev_ch = month_channels.get(prev_m).cloned().unwrap_or_default();
        let curr_ch = month_channels.get(curr_m).cloned().unwrap_or_default();
        let series_break = prev_ch != curr_ch;
        let delta_pct = if prev_n > 0 {
            Some((((curr_n - prev_n) as f64 / prev_n as f64) * 10000.0).round() / 100.0)
        } else {
            None
        };
        json!({
            "comparable": !series_break,
            "previous_period": prev_m,
            "current_period": curr_m,
            "previous_items": prev_n,
            "current_items": curr_n,
            "delta_pct": delta_pct,
            "series_break": series_break,
            "series_break_reason": if series_break {
                format!("Channel coverage changed between {} ({:?}) and {} ({:?}) — ANL 06", prev_m, prev_ch, curr_m, curr_ch)
            } else {
                String::new()
            },
            "excluded_unknown_date_items": unknown_dates
        })
    } else {
        json!({
            "comparable": false,
            "series_break": false,
            "series_break_reason": "At least two dated periods are required for period comparison (ANL 06).",
            "excluded_unknown_date_items": unknown_dates
        })
    };

    let label_rows = sqlx::query(
        r#"
        SELECT record_id, theme_id, theme_label, sentiment
        FROM labels
        WHERE record_id = ANY($1)
        "#,
    )
    .bind(&item_ids)
    .fetch_all(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let mut sent_totals: BTreeMap<String, i64> =
        [("positive", 0), ("neutral", 0), ("mixed", 0), ("negative", 0)]
            .into_iter()
            .map(|(k, v)| (k.to_string(), v))
            .collect();
    let mut ch_sent: BTreeMap<String, BTreeMap<String, i64>> = BTreeMap::new();
    let mut theme_agg: HashMap<
        String,
        (
            String,
            HashSet<String>,
            HashSet<String>,
            HashSet<String>,
            BTreeMap<String, i64>,
        ),
    > = HashMap::new();

    for lr in &label_rows {
        let rid: String = lr.get("record_id");
        let tid: String = lr.get("theme_id");
        let tlabel: String = lr.get("theme_label");
        let sent: String = lr.get("sentiment");

        *sent_totals.entry(sent.clone()).or_insert(0) += 1;
        if let Some(ch) = item_channel_map.get(&rid) {
            *ch_sent
                .entry(ch.clone())
                .or_default()
                .entry(sent.clone())
                .or_insert(0) += 1;
        }
        if let Some(day) = item_day_map.get(&rid) {
            if let Some(entry) = daily_trend.get_mut(day) {
                if sent == "positive" {
                    entry.1 += 1;
                } else if sent == "negative" {
                    entry.2 += 1;
                }
            }
        }
        let t_entry = theme_agg.entry(tid).or_insert_with(|| {
            (
                tlabel,
                Default::default(),
                Default::default(),
                Default::default(),
                Default::default(),
            )
        });
        t_entry.1.insert(rid.clone());
        if let Some(c) = item_case_map.get(&rid) {
            if c != "unknown" {
                t_entry.2.insert(c.clone());
            }
        }
        if let Some(cu) = item_customer_map.get(&rid) {
            if cu != "unknown" {
                t_entry.3.insert(cu.clone());
            }
        }
        *t_entry.4.entry(sent).or_insert(0) += 1;
    }

    // SEC 04: Disclosure control (< 5 known distinct customers per segment)
    let is_restricted_viewer = role == "viewer";
    let mut suppressed_theme_ids: Vec<String> = Vec::new();
    let mut theme_metrics: Vec<Value> = theme_agg
        .into_iter()
        .map(|(tid, (tlabel, rids, cids, custs, sb))| {
            let distinct_cust = custs.len();
            let suppressed = distinct_cust < MIN_DISTINCT_CUSTOMERS_DISCLOSURE;
            if suppressed {
                suppressed_theme_ids.push(tid.clone());
            }
            let ic = rids.len() as f64;
            let share = if item_count > 0 {
                ((ic / item_count as f64) * 10000.0).round() / 100.0
            } else {
                0.0
            };
            if suppressed && is_restricted_viewer {
                json!({
                    "theme_id": tid,
                    "theme_label": tlabel,
                    "item_count": 0,
                    "case_count": 0,
                    "distinct_customer_count": distinct_cust,
                    "item_share_pct": 0.0,
                    "sentiment_breakdown": {},
                    "suppressed": true,
                    "suppression_reason": "Suppressed: fewer than 5 known distinct customers (SEC 04)"
                })
            } else {
                json!({
                    "theme_id": tid,
                    "theme_label": tlabel,
                    "item_count": rids.len(),
                    "case_count": cids.len(),
                    "distinct_customer_count": distinct_cust,
                    "item_share_pct": share,
                    "sentiment_breakdown": sb,
                    "suppressed": suppressed
                })
            }
        })
        .collect();
    theme_metrics.sort_by(|a, b| {
        b["item_count"]
            .as_i64()
            .unwrap_or(0)
            .cmp(&a["item_count"].as_i64().unwrap_or(0))
    });

    let n_rat = ratings.len();
    let survey_nps = if n_rat == 0 {
        json!({ "available": false, "valid_responses": 0, "promoters": 0, "passives": 0, "detractors": 0, "nps_score": null })
    } else {
        let prom = ratings.iter().filter(|&&r| r >= 9.0).count();
        let det = ratings.iter().filter(|&&r| r <= 6.0).count();
        let pass = n_rat - prom - det;
        let score =
            ((100.0 * (prom as f64 / n_rat as f64) - 100.0 * (det as f64 / n_rat as f64)) * 100.0)
                .round()
                / 100.0;
        json!({ "available": true, "valid_responses": n_rat, "promoters": prom, "passives": pass, "detractors": det, "nps_score": score })
    };

    let mut suppressed_channels: Vec<String> = Vec::new();
    let regional_sentiment: Vec<Value> = ch_sent
        .into_iter()
        .map(|(ch, cnts)| {
            let distinct_cust = channel_customers.get(&ch).map(|s| s.len()).unwrap_or(0);
            let suppressed = distinct_cust < MIN_DISTINCT_CUSTOMERS_DISCLOSURE;
            if suppressed {
                suppressed_channels.push(ch.clone());
            }
            if suppressed && is_restricted_viewer {
                json!({
                    "site": ch,
                    "mode": "channel",
                    "total": 0,
                    "positive": 0,
                    "neutral": 0,
                    "mixed": 0,
                    "negative": 0,
                    "distinct_customer_count": distinct_cust,
                    "suppressed": true
                })
            } else {
                let total: i64 = cnts.values().sum();
                json!({
                    "site": ch,
                    "mode": "channel",
                    "total": total,
                    "positive": cnts.get("positive").copied().unwrap_or(0),
                    "neutral": cnts.get("neutral").copied().unwrap_or(0),
                    "mixed": cnts.get("mixed").copied().unwrap_or(0),
                    "negative": cnts.get("negative").copied().unwrap_or(0),
                    "distinct_customer_count": distinct_cust,
                    "suppressed": suppressed
                })
            }
        })
        .collect();

    let trend_series: Vec<Value> = daily_trend
        .into_iter()
        .map(|(d, (items, pos, neg))| {
            json!({ "date": d, "items": items, "positive": pos, "negative": neg })
        })
        .collect();

    let reviewed_pct = if item_count > 0 {
        ((reviewed_items as f64 / item_count as f64) * 1000.0).round() / 10.0
    } else {
        0.0
    };

    // Dynamic filter_options from PostgreSQL (filtered by allowed_channels to prevent SEC 01 leakage)
    let dyn_channels: Vec<String> = sqlx::query_scalar(
        "SELECT DISTINCT channel FROM items WHERE status = 'ACTIVE' AND ($1 = FALSE OR channel = ANY($2)) ORDER BY channel",
    )
    .bind(enforce_allowed)
    .bind(&allowed_list)
    .fetch_all(&st.pool)
    .await
    .unwrap_or_default();

    let dyn_sites: Vec<String> = sqlx::query_scalar(
        "SELECT DISTINCT site FROM items WHERE status = 'ACTIVE' AND ($1 = FALSE OR channel = ANY($2)) ORDER BY site",
    )
    .bind(enforce_allowed)
    .bind(&allowed_list)
    .fetch_all(&st.pool)
    .await
    .unwrap_or_default();

    let dyn_products: Vec<String> = sqlx::query_scalar(
        "SELECT DISTINCT product_id FROM items WHERE status = 'ACTIVE' AND product_id <> '' AND ($1 = FALSE OR channel = ANY($2)) ORDER BY product_id",
    )
    .bind(enforce_allowed)
    .bind(&allowed_list)
    .fetch_all(&st.pool)
    .await
    .unwrap_or_default();

    // Dynamic evaluation metrics from Python AI Engine instead of hardcoded values
    let evaluation = match st
        .http
        .get(format!("{}/ai/evaluation", st.ai_engine_url))
        .send()
        .await
    {
        Ok(resp) => resp
            .json::<Value>()
            .await
            .ok()
            .and_then(|v| v.get("evaluation").cloned())
            .unwrap_or_else(|| json!({})),
        Err(_) => json!({}),
    };

    Ok(Json(json!({
        "role": role,
        "role_policy": policy,
        "batch_meta": {
            "batch_id": "POSTGRES_LIVE",
            "source_version": "5_layer_core",
            "taxonomy_version": "tax-v1.1.0-b2b",
            "model_version": "hybrid-vietnamese-tax-v1.1.0-b2b"
        },
        "units": {
            "item_count": item_count,
            "known_case_count": cases.len(),
            "known_customer_count": customers.len(),
            "needs_review_items": needs_review_items,
            "priority_flagged_items": priority_flagged_items,
            "reviewed_items": reviewed_items,
            "reviewed_coverage_pct": reviewed_pct,
            "unknown_event_time_items": unknown_dates,
        },
        "disclosure_control": {
            "min_distinct_customers": MIN_DISTINCT_CUSTOMERS_DISCLOSURE,
            "suppressed_theme_ids": suppressed_theme_ids,
            "suppressed_channels": suppressed_channels,
        },
        "measurement_views": {
            "new_case_cohorts": new_case_cohorts,
            "unknown_first_event_cases": unknown_first_event_cases,
            "open_issues": {
                "open_case_count": open_cases.len(),
                "needs_review_case_count": open_needs_review_cases.len(),
                "priority_case_count": open_priority_cases.len(),
            }
        },
        "period_comparison": period_comparison,
        "survey_nps": survey_nps,
        "sentiment_overview": sent_totals,
        "channel_counts": channel_counts,
        "theme_metrics": theme_metrics,
        "regional_sentiment": regional_sentiment,
        "trend_series": trend_series,
        "evaluation": evaluation,
        "filter_options": {
            "channels": dyn_channels,
            "sites": dyn_sites,
            "products": dyn_products
        }
    })))
}

pub async fn get_explorer(
    State(st): State<AppState>,
    headers: HeaderMap,
    Query(q): Query<ExplorerQuery>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    let policy = get_role_policy(&auth.role);
    let allowed_list: Vec<String> = policy
        .allowed_channels
        .as_ref()
        .map(|v| v.iter().map(|s| s.to_string()).collect())
        .unwrap_or_default();
    let enforce_allowed = policy.allowed_channels.is_some();

    let channel = q.channel.unwrap_or_else(|| "all".to_string());
    let site = q.site.unwrap_or_else(|| "all".to_string());
    let product_id = q.product_id.unwrap_or_else(|| "all".to_string());
    let theme_id = q.theme_id.unwrap_or_else(|| "all".to_string());
    let sentiment = q.sentiment.unwrap_or_else(|| "all".to_string());
    let period = q.period.unwrap_or_else(|| "all".to_string());
    let priority_only = q.priority_only.as_deref() == Some("true");
    let search_q = q.q.unwrap_or_default().to_lowercase();
    let page = q.page.unwrap_or(1).max(1);
    let page_size = q.page_size.unwrap_or(20).clamp(1, 100);
    let offset = (page - 1) * page_size;

    let total: i64 = sqlx::query_scalar(
        r#"
        SELECT COUNT(*)
        FROM items i
        WHERE i.status = 'ACTIVE'
          AND ($1 = 'all' OR i.channel = $1)
          AND ($2 = 'all' OR i.site = $2)
          AND ($3 = 'all' OR i.product_id = $3)
          AND ($4 = 'all' OR i.event_time LIKE $4 || '%')
          AND ($5 = FALSE OR i.priority_flag = TRUE)
          AND ($6 = FALSE OR i.channel = ANY($7))
          AND ($8 = '' OR LOWER(i.record_id || ' ' || i.case_id || ' ' || i.full_text) LIKE '%' || $8 || '%')
          AND ($9 = 'all' OR EXISTS (SELECT 1 FROM labels l WHERE l.record_id = i.record_id AND l.theme_id = $9))
          AND ($10 = 'all' OR EXISTS (SELECT 1 FROM labels l WHERE l.record_id = i.record_id AND l.sentiment = $10))
        "#,
    )
    .bind(&channel)
    .bind(&site)
    .bind(&product_id)
    .bind(&period)
    .bind(priority_only)
    .bind(enforce_allowed)
    .bind(&allowed_list)
    .bind(&search_q)
    .bind(&theme_id)
    .bind(&sentiment)
    .fetch_one(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let rows = sqlx::query(
        r#"
        SELECT i.record_id, i.case_id, i.customer_id, i.channel, i.site, i.product_id,
               i.event_time, i.author_role, i.attribution_type, i.label_stage,
               i.needs_review, i.uncertainty_reason, i.priority_flag, i.priority_keywords,
               i.full_text, i.passage_anchor
        FROM items i
        WHERE i.status = 'ACTIVE'
          AND ($1 = 'all' OR i.channel = $1)
          AND ($2 = 'all' OR i.site = $2)
          AND ($3 = 'all' OR i.product_id = $3)
          AND ($4 = 'all' OR i.event_time LIKE $4 || '%')
          AND ($5 = FALSE OR i.priority_flag = TRUE)
          AND ($6 = FALSE OR i.channel = ANY($7))
          AND ($8 = '' OR LOWER(i.record_id || ' ' || i.case_id || ' ' || i.full_text) LIKE '%' || $8 || '%')
          AND ($9 = 'all' OR EXISTS (SELECT 1 FROM labels l WHERE l.record_id = i.record_id AND l.theme_id = $9))
          AND ($10 = 'all' OR EXISTS (SELECT 1 FROM labels l WHERE l.record_id = i.record_id AND l.sentiment = $10))
        ORDER BY i.priority_flag DESC, i.record_id ASC
        LIMIT $11 OFFSET $12
        "#,
    )
    .bind(&channel)
    .bind(&site)
    .bind(&product_id)
    .bind(&period)
    .bind(priority_only)
    .bind(enforce_allowed)
    .bind(&allowed_list)
    .bind(&search_q)
    .bind(&theme_id)
    .bind(&sentiment)
    .bind(page_size)
    .bind(offset)
    .fetch_all(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let mut items = Vec::with_capacity(rows.len());
    for r in rows {
        let rid: String = r.get("record_id");
        let aspects = fetch_aspects(&st, &rid).await?;
        let full_text: String = r.get("full_text");
        items.push(json!({
            "record_id": rid,
            "case_id": r.get::<String, _>("case_id"),
            "customer_id": r.get::<String, _>("customer_id"),
            "channel": r.get::<String, _>("channel"),
            "site": r.get::<String, _>("site"),
            "product_id": r.get::<String, _>("product_id"),
            "event_time": r.get::<String, _>("event_time"),
            "author_role": r.get::<String, _>("author_role"),
            "attribution_type": r.get::<String, _>("attribution_type"),
            "label_stage": r.get::<String, _>("label_stage"),
            "needs_review": r.get::<bool, _>("needs_review"),
            "uncertainty_reason": r.get::<String, _>("uncertainty_reason"),
            "priority_flag": r.get::<bool, _>("priority_flag"),
            "priority_keywords": r.get::<Value, _>("priority_keywords"),
            "aspects": aspects,
            "text_preview": full_text.chars().take(220).collect::<String>(),
            "full_text": full_text,
            "passage_anchor": r.get::<String, _>("passage_anchor"),
        }));
    }

    Ok(Json(json!({
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items
    })))
}

async fn fetch_aspects(
    st: &AppState,
    record_id: &str,
) -> Result<Vec<Value>, (StatusCode, Json<Value>)> {
    let rows = sqlx::query(
        "SELECT theme_id, theme_label, sentiment, evidence_span, span_start, span_end, confidence FROM labels WHERE record_id = $1",
    )
    .bind(record_id)
    .fetch_all(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    Ok(rows
        .into_iter()
        .map(|r| {
            json!({
                "theme_id": r.get::<String, _>("theme_id"),
                "theme_label": r.get::<String, _>("theme_label"),
                "sentiment": r.get::<String, _>("sentiment"),
                "evidence_span": r.get::<String, _>("evidence_span"),
                "span_start": r.get::<i32, _>("span_start"),
                "span_end": r.get::<i32, _>("span_end"),
                "confidence": r.get::<f64, _>("confidence"),
            })
        })
        .collect())
}

/// SEC 01 & SEC 04: Enforces channel access policy before returning exact source preview.
pub async fn get_item_detail(
    State(st): State<AppState>,
    headers: HeaderMap,
    Path(record_id): Path<String>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    let policy = get_role_policy(&auth.role);

    let row = sqlx::query("SELECT * FROM items WHERE record_id = $1 AND status = 'ACTIVE'")
        .bind(&record_id)
        .fetch_optional(&st.pool)
        .await
        .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let Some(r) = row else {
        return Err(json_error(StatusCode::NOT_FOUND, "Record not found"));
    };

    let ch: String = r.get("channel");
    if let Some(allowed) = &policy.allowed_channels {
        if !allowed.iter().any(|a| *a == ch.as_str()) {
            return Err(json_error(
                StatusCode::FORBIDDEN,
                "Source channel is not permitted for your role (SEC 01 / SEC 04).",
            ));
        }
    }

    let aspects = fetch_aspects(&st, &record_id).await?;
    let rev_rows = sqlx::query(
        "SELECT reviewer, old_theme, new_theme, old_sentiment, new_sentiment, reason, label_stage, corrected_at FROM reviewer_corrections WHERE record_id = $1 ORDER BY id DESC LIMIT 20",
    )
    .bind(&record_id)
    .fetch_all(&st.pool)
    .await
    .unwrap_or_default();
    let review_history: Vec<Value> = rev_rows
        .into_iter()
        .map(|rr| {
            json!({
                "reviewer": rr.get::<String, _>("reviewer"),
                "old_theme": rr.get::<String, _>("old_theme"),
                "new_theme": rr.get::<String, _>("new_theme"),
                "old_sentiment": rr.get::<String, _>("old_sentiment"),
                "new_sentiment": rr.get::<String, _>("new_sentiment"),
                "reason": rr.get::<String, _>("reason"),
                "label_stage": rr.get::<String, _>("label_stage"),
                "corrected_at": rr.get::<String, _>("corrected_at"),
            })
        })
        .collect();

    Ok(Json(json!({
        "record_id": r.get::<String, _>("record_id"),
        "case_id": r.get::<String, _>("case_id"),
        "customer_id": r.get::<String, _>("customer_id"),
        "channel": ch,
        "site": r.get::<String, _>("site"),
        "product_id": r.get::<String, _>("product_id"),
        "event_time": r.get::<String, _>("event_time"),
        "author_role": r.get::<String, _>("author_role"),
        "attribution_type": r.get::<String, _>("attribution_type"),
        "label_stage": r.get::<String, _>("label_stage"),
        "needs_review": r.get::<bool, _>("needs_review"),
        "priority_flag": r.get::<bool, _>("priority_flag"),
        "priority_keywords": r.get::<Value, _>("priority_keywords"),
        "aspects": aspects,
        "review_history": review_history,
        "full_text": r.get::<String, _>("full_text"),
        "passage_anchor": r.get::<String, _>("passage_anchor"),
        "exact_preview_permitted": true
    })))
}

/// DAT 08 & SEC 06: Soft-deletes item, removes derived embeddings, logs into protected deletion_ledger,
/// and supersedes affected reports immediately.
pub async fn delete_item(
    State(st): State<AppState>,
    headers: HeaderMap,
    Path(record_id): Path<String>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    if !get_role_policy(&auth.role).can_run_intake {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Only Admin/VoC Lead can delete records (SEC 01).",
        ));
    }
    let res = sqlx::query("UPDATE items SET status = 'DELETED' WHERE record_id = $1 AND status <> 'DELETED'")
        .bind(&record_id)
        .execute(&st.pool)
        .await
        .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;
    if res.rows_affected() == 0 {
        return Err(json_error(StatusCode::NOT_FOUND, "Record not found"));
    }

    sqlx::query("DELETE FROM item_embeddings WHERE record_id = $1")
        .bind(&record_id)
        .execute(&st.pool)
        .await
        .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    // SEC 06 / NFR 07: Protected deletion ledger for restore replay
    sqlx::query(
        "INSERT INTO deletion_ledger (record_id, deleted_by, reason) VALUES ($1, $2, 'erasure_request')",
    )
    .bind(&record_id)
    .bind(&auth.username)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    // DAT 08 / SEC 06: Invalidate affected current reports immediately
    let now_iso = Local::now().format("%Y-%m-%dT%H:%M:%S").to_string();
    let sup_reason = format!("Source record deleted: {} (DAT 08 / SEC 06)", record_id);
    let sup_res = sqlx::query(
        r#"
        UPDATE report_registry
        SET status = 'superseded',
            decision_reason = $1,
            updated_at = $2,
            history_json = history_json || jsonb_build_array(jsonb_build_object('status','superseded','reason',$1,'at',$2))
        WHERE status IN ('approved', 'under_review')
        "#,
    )
    .bind(&sup_reason)
    .bind(&now_iso)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let _ = st
        .http
        .delete(format!("{}/item/{}", st.ai_engine_url, record_id))
        .header("X-Voc-Role", &auth.role)
        .send()
        .await;

    log_security_event(&st.pool, &auth.username, "delete_item", &record_id, "erasure_request").await;

    Ok(Json(json!({
        "status": "deleted",
        "record_id": record_id,
        "deletion_ledger_recorded": true,
        "superseded_reports": sup_res.rows_affected()
    })))
}

/// SEC 01: Filters review queue by authenticated role's allowed_channels.
pub async fn get_review_queue(
    State(st): State<AppState>,
    headers: HeaderMap,
    Query(q): Query<ReviewQueueQuery>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    let policy = get_role_policy(&auth.role);
    let allowed_list: Vec<String> = policy
        .allowed_channels
        .as_ref()
        .map(|v| v.iter().map(|s| s.to_string()).collect())
        .unwrap_or_default();
    let enforce_allowed = policy.allowed_channels.is_some();

    let mode = q.mode.unwrap_or_else(|| "needs_review".to_string());
    let limit = q.limit.unwrap_or(50).clamp(1, 200);
    let rows = sqlx::query(
        r#"
        SELECT record_id, case_id, customer_id, channel, site, event_time, author_role,
               attribution_type, label_stage, needs_review, uncertainty_reason,
               priority_flag, priority_keywords, full_text
        FROM items
        WHERE status = 'ACTIVE'
          AND ($3 = FALSE OR channel = ANY($4))
          AND (($1 = 'needs_review' AND needs_review = TRUE)
            OR ($1 = 'priority' AND priority_flag = TRUE)
            OR ($1 = 'reviewed' AND label_stage = 'reviewed'))
        ORDER BY priority_flag DESC, record_id ASC
        LIMIT $2
        "#,
    )
    .bind(&mode)
    .bind(limit)
    .bind(enforce_allowed)
    .bind(&allowed_list)
    .fetch_all(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let mut items = Vec::with_capacity(rows.len());
    for r in rows {
        let rid: String = r.get("record_id");
        let aspects = fetch_aspects(&st, &rid).await?;
        items.push(json!({
            "record_id": rid,
            "case_id": r.get::<String, _>("case_id"),
            "channel": r.get::<String, _>("channel"),
            "site": r.get::<String, _>("site"),
            "attribution_type": r.get::<String, _>("attribution_type"),
            "label_stage": r.get::<String, _>("label_stage"),
            "needs_review": r.get::<bool, _>("needs_review"),
            "uncertainty_reason": r.get::<String, _>("uncertainty_reason"),
            "priority_flag": r.get::<bool, _>("priority_flag"),
            "priority_keywords": r.get::<Value, _>("priority_keywords"),
            "aspects": aspects,
            "full_text": r.get::<String, _>("full_text"),
        }));
    }
    Ok(Json(json!({ "total_matching": items.len(), "items": items })))
}

pub async fn submit_review_decision(
    State(st): State<AppState>,
    headers: HeaderMap,
    Json(req): Json<ReviewDecisionRequest>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    if !get_role_policy(&auth.role).can_review {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Not permitted to perform Staff Review (SEC 01).",
        ));
    }
    if !matches!(req.decision.as_str(), "approve" | "edit" | "reject") {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Decision must be one of: approve, edit, reject.",
        ));
    }
    let reason = req.reason.unwrap_or_default();
    if (req.decision == "edit" || req.decision == "reject") && reason.trim().is_empty() {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Reason is mandatory for edit or reject decisions (INS 08).",
        ));
    }

    let now_iso = Local::now().format("%Y-%m-%dT%H:%M:%S").to_string();
    let new_stage = if req.decision == "reject" {
        "rejected"
    } else {
        "reviewed"
    };

    sqlx::query("UPDATE items SET needs_review = FALSE, label_stage = $1 WHERE record_id = $2")
        .bind(new_stage)
        .bind(&req.record_id)
        .execute(&st.pool)
        .await
        .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    if req.decision == "edit" || (req.decision == "approve" && (req.new_theme_id.is_some() || req.new_sentiment.is_some())) {
        let existing = sqlx::query(
            "SELECT theme_id, theme_label, sentiment, evidence_span, span_start, span_end, confidence FROM labels WHERE record_id = $1 ORDER BY id ASC LIMIT 1",
        )
        .bind(&req.record_id)
        .fetch_optional(&st.pool)
        .await
        .ok()
        .flatten();

        let prev_tid = existing
            .as_ref()
            .map(|r| r.get::<String, _>("theme_id"))
            .unwrap_or_else(|| "product_quality".to_string());
        let prev_sent = existing
            .as_ref()
            .map(|r| r.get::<String, _>("sentiment"))
            .unwrap_or_else(|| "neutral".to_string());
        let prev_span = existing
            .as_ref()
            .map(|r| r.get::<String, _>("evidence_span"))
            .unwrap_or_default();
        let prev_start = existing
            .as_ref()
            .map(|r| r.get::<i32, _>("span_start"))
            .unwrap_or(0);
        let prev_end = existing
            .as_ref()
            .map(|r| r.get::<i32, _>("span_end"))
            .unwrap_or(0);
        let prev_conf = existing
            .as_ref()
            .map(|r| r.get::<f64, _>("confidence"))
            .unwrap_or(1.0);

        let tid = req
            .new_theme_id
            .clone()
            .filter(|s| !s.trim().is_empty())
            .unwrap_or(prev_tid);
        let sent = req
            .new_sentiment
            .clone()
            .filter(|s| !s.trim().is_empty())
            .unwrap_or(prev_sent);
        let tlabel = match tid.as_str() {
            "product_quality" => "Chất lượng & Vận hành thiết bị",
            "pricing_quotation" | "pricing_quote" => "Báo giá & Thanh toán",
            "delivery_leadtime" | "delivery_supply" => "Tiến độ giao hàng & Cung ứng",
            "technical_support" | "tech_support_warranty" => "Hỗ trợ kỹ thuật & Bảo hành",
            "safety_incident" => "An toàn & Sự cố nghiêm trọng",
            "customer_service" | "service_attitude" => "Thái độ & Quy trình CSKH",
            "documentation_compliance" => "Chứng từ & Hồ sơ kỹ thuật",
            other => other,
        };

        sqlx::query("DELETE FROM labels WHERE record_id = $1")
            .bind(&req.record_id)
            .execute(&st.pool)
            .await
            .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;
        sqlx::query(
            "INSERT INTO labels (record_id, theme_id, theme_label, sentiment, evidence_span, span_start, span_end, confidence, label_stage) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,'reviewed')",
        )
        .bind(&req.record_id)
        .bind(&tid)
        .bind(tlabel)
        .bind(&sent)
        .bind(&prev_span)
        .bind(prev_start)
        .bind(prev_end)
        .bind(prev_conf)
        .execute(&st.pool)
        .await
        .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;
    } else if req.decision == "approve" {
        let _ = sqlx::query("UPDATE labels SET label_stage = 'reviewed' WHERE record_id = $1")
            .bind(&req.record_id)
            .execute(&st.pool)
            .await;
    }

    sqlx::query(
        r#"
        INSERT INTO reviewer_corrections (record_id, reviewer, old_theme, new_theme, old_sentiment, new_sentiment, reason, label_stage, auto_retrain_blocked, corrected_at)
        VALUES ($1, $2, 'auto', $3, 'auto', $4, $5, $6, TRUE, $7)
        "#,
    )
    .bind(&req.record_id)
    .bind(&req.reviewer)
    .bind(req.new_theme_id.clone().unwrap_or_else(|| "verified".to_string()))
    .bind(req.new_sentiment.clone().unwrap_or_else(|| "verified".to_string()))
    .bind(if reason.is_empty() { "Staff approved".to_string() } else { reason.clone() })
    .bind(new_stage)
    .bind(&now_iso)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let sup_reason = format!("Label correction on {} (DAT 08 / INS 08)", req.record_id);
    sqlx::query(
        r#"
        UPDATE report_registry
        SET status = 'superseded',
            decision_reason = $1,
            updated_at = $2,
            history_json = history_json || jsonb_build_array(jsonb_build_object('status','superseded','reason',$1,'at',$2))
        WHERE status IN ('approved', 'under_review')
        "#,
    )
    .bind(&sup_reason)
    .bind(&now_iso)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let _ = st
        .http
        .post(format!("{}/review/sync", st.ai_engine_url))
        .json(&json!({
            "record_id": req.record_id,
            "decision": req.decision,
            "reviewer": req.reviewer,
            "new_theme_id": req.new_theme_id,
            "new_sentiment": req.new_sentiment,
            "reason": reason
        }))
        .send()
        .await;

    Ok(Json(
        json!({ "status": "ok", "record_id": req.record_id, "label_stage": new_stage }),
    ))
}

#[derive(serde::Deserialize)]
pub struct EnqueueReviewReq {
    pub record_id: String,
    pub reason: Option<String>,
}

pub async fn enqueue_review_item(
    State(st): State<AppState>,
    headers: HeaderMap,
    Json(req): Json<EnqueueReviewReq>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    if auth.role != "admin" && auth.role != "reviewer" {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Chỉ Quản trị viên hoặc Nhân viên kiểm duyệt mới có quyền đưa bản ghi vào hàng đợi kiểm duyệt (SEC 01).",
        ));
    }
    let rid = req.record_id.trim();
    if rid.is_empty() {
        return Err(json_error(StatusCode::BAD_REQUEST, "Thiếu record_id."));
    }
    let reason = req
        .reason
        .unwrap_or_else(|| "manual_review_requested_INS08".to_string());

    let res = sqlx::query(
        "UPDATE items SET needs_review = TRUE, uncertainty_reason = $1 WHERE record_id = $2",
    )
    .bind(&reason)
    .bind(rid)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    if res.rows_affected() == 0 {
        return Err(json_error(StatusCode::NOT_FOUND, "Không tìm thấy bản ghi."));
    }

    let _ = sqlx::query(
        "INSERT INTO security_audit_log (actor, action, target, detail) VALUES ($1, 'review_enqueue', $2, $3)",
    )
    .bind(&auth.username)
    .bind(rid)
    .bind(&reason)
    .execute(&st.pool)
    .await;

    Ok(Json(json!({
        "status": "ok",
        "record_id": rid,
        "needs_review": true,
        "uncertainty_reason": reason
    })))
}

pub async fn get_intake(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let _auth = auth_from_headers(&st, &headers).await?;
    let batch = sqlx::query("SELECT coverage_json FROM batches ORDER BY import_time DESC LIMIT 1")
        .fetch_optional(&st.pool)
        .await
        .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;
    let q_rows = sqlx::query(
        "SELECT source_file, record_id, reason, raw_preview FROM quarantine_items ORDER BY id DESC LIMIT 100",
    )
    .fetch_all(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let coverage = batch
        .map(|b| b.get::<Value, _>("coverage_json"))
        .unwrap_or_else(|| json!({}));
    let quarantine_rows: Vec<Value> = q_rows
        .into_iter()
        .map(|r| {
            json!({
                "_source_file": r.get::<String, _>("source_file"),
                "record_id": r.get::<String, _>("record_id"),
                "reason": r.get::<String, _>("reason"),
                "text": r.get::<String, _>("raw_preview"),
            })
        })
        .collect();
    Ok(Json(json!({
        "coverage": coverage,
        "quarantine_count": quarantine_rows.len(),
        "quarantine_rows": quarantine_rows
    })))
}

pub async fn proxy_intake_validate(
    State(st): State<AppState>,
    headers: HeaderMap,
    mut multipart: Multipart,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    let mut schema = "service_case_feedback".to_string();
    let mut csv_text = String::new();
    while let Ok(Some(field)) = multipart.next_field().await {
        let name = field.name().unwrap_or("").to_string();
        if name == "schema" {
            schema = field.text().await.unwrap_or(schema);
        } else if name == "file" {
            csv_text = field.text().await.unwrap_or_default();
        }
    }
    forward_post_with_role(
        &st,
        "/intake/validate",
        &auth.role,
        json!({ "schema": schema, "csv_text": csv_text }),
    )
    .await
}

pub async fn proxy_intake_ingest(
    State(st): State<AppState>,
    headers: HeaderMap,
    mut multipart: Multipart,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    if !get_role_policy(&auth.role).can_run_intake {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Only Admin/VoC Lead can ingest batches (SEC 01).",
        ));
    }
    let mut schema = "service_case_feedback".to_string();
    let mut csv_text = String::new();
    while let Ok(Some(field)) = multipart.next_field().await {
        let name = field.name().unwrap_or("").to_string();
        if name == "schema" {
            schema = field.text().await.unwrap_or(schema);
        } else if name == "file" {
            csv_text = field.text().await.unwrap_or_default();
        }
    }
    forward_post_with_role(
        &st,
        "/intake/ingest",
        &auth.role,
        json!({ "schema": schema, "csv_text": csv_text, "provider_id": "auto_llm" }),
    )
    .await
}

/// SEC 01 / DAT 08 / SEC 06: Admin-only purge of previously ingested items, batches, and quarantine
/// before loading a fresh real dataset. Logs active IDs to deletion_ledger and supersedes reports.
pub async fn clear_intake_data(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    if !get_role_policy(&auth.role).can_run_intake {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Only Admin/VoC Lead can clear ingested data (SEC 01).",
        ));
    }

    let cleared_items: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM items WHERE status = 'ACTIVE'")
        .fetch_one(&st.pool)
        .await
        .unwrap_or(0);

    // Record all active records into protected deletion_ledger before clearing (SEC 06)
    sqlx::query(
        r#"
        INSERT INTO deletion_ledger (record_id, deleted_by, reason)
        SELECT record_id, $1, 'admin_clear_ingested_data'
        FROM items
        WHERE status = 'ACTIVE'
        "#,
    )
    .bind(&auth.username)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    // Supersede affected approved/under_review reports (DAT 08)
    let now_iso = Local::now().format("%Y-%m-%dT%H:%M:%S").to_string();
    let sup_reason = format!("Admin {} cleared ingested corpus (DAT 08 / SEC 06)", auth.username);
    let sup_res = sqlx::query(
        r#"
        UPDATE report_registry
        SET status = 'superseded',
            decision_reason = $1,
            updated_at = $2,
            history_json = history_json || jsonb_build_array(jsonb_build_object('status','superseded','reason',$1,'at',$2))
        WHERE status IN ('approved', 'under_review')
        "#,
    )
    .bind(&sup_reason)
    .bind(&now_iso)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    for stmt in [
        "DELETE FROM item_embeddings",
        "DELETE FROM labels",
        "DELETE FROM items",
        "DELETE FROM batches",
        "DELETE FROM quarantine_items",
    ] {
        sqlx::query(stmt)
            .execute(&st.pool)
            .await
            .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;
    }

    log_security_event(
        &st.pool,
        &auth.username,
        "clear_intake_data",
        "all_items",
        &format!("cleared={cleared_items}"),
    )
    .await;

    Ok(Json(json!({
        "status": "cleared",
        "cleared_items": cleared_items,
        "superseded_reports": sup_res.rows_affected(),
        "deletion_ledger_recorded": true
    })))
}

pub async fn get_reports(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let _auth = auth_from_headers(&st, &headers).await?;
    let rows = sqlx::query("SELECT * FROM report_registry ORDER BY updated_at DESC")
        .fetch_all(&st.pool)
        .await
        .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let mut reports = Vec::with_capacity(rows.len());
    let mut latest_bundle = json!({});
    for (idx, r) in rows.into_iter().enumerate() {
        let b: Value = r.get("bundle_json");
        if idx == 0 && b.is_object() {
            latest_bundle = b;
        }
        reports.push(json!({
            "report_id": r.get::<String, _>("report_id"),
            "snapshot_id": r.get::<String, _>("snapshot_id"),
            "policy_version": r.get::<String, _>("policy_version"),
            "status": r.get::<String, _>("status"),
            "named_owner": r.get::<Option<String>, _>("named_owner"),
            "decision_reason": r.get::<String, _>("decision_reason"),
            "updated_at": r.get::<String, _>("updated_at"),
            "history": r.get::<Value, _>("history_json"),
        }));
    }
    Ok(Json(
        json!({ "reports": reports, "latest_bundle": latest_bundle }),
    ))
}

/// SEC 01 (RELEASE_READINESS Blocker Fix): Blocks `viewer` from generating reports.
pub async fn proxy_reports_generate(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    let policy = get_role_policy(&auth.role);
    if !policy.can_review && !policy.can_approve_reports {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Viewer role is not permitted to generate reports (SEC 01).",
        ));
    }
    forward_post_with_role(&st, "/reports/generate", &auth.role, json!({})).await
}

/// SEC 01 & INS 05: Enforces RBAC on all state transitions, validates states, and appends to history_json.
pub async fn transition_report(
    State(st): State<AppState>,
    headers: HeaderMap,
    Path(report_id): Path<String>,
    Json(req): Json<ReportTransitionRequest>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    let policy = get_role_policy(&auth.role);
    if !policy.can_review && !policy.can_approve_reports {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Viewer role cannot transition report states (SEC 01).",
        ));
    }
    if !VALID_REPORT_STATES.contains(&req.status.as_str()) {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Invalid report status. Allowed: draft, under_review, approved, rejected, superseded (INS 05).",
        ));
    }
    if req.status == "approved" && !policy.can_approve_reports {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Only Admin/VoC Lead can approve reports (SEC 01 / INS 05).",
        ));
    }
    if req.status == "approved" && req.named_owner.trim().is_empty() {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Named owner is required for approval (INS 05).",
        ));
    }
    let now_iso = Local::now().format("%Y-%m-%dT%H:%M:%S").to_string();
    let reason = req.reason.unwrap_or_default();
    let res = sqlx::query(
        r#"
        UPDATE report_registry
        SET status = $1,
            named_owner = $2,
            decision_reason = $3,
            updated_at = $4,
            history_json = history_json || jsonb_build_array(jsonb_build_object('status',$1,'owner',$2,'reason',$3,'at',$4))
        WHERE report_id = $5
        "#,
    )
    .bind(&req.status)
    .bind(&req.named_owner)
    .bind(&reason)
    .bind(&now_iso)
    .bind(&report_id)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    if res.rows_affected() == 0 {
        return Err(json_error(StatusCode::NOT_FOUND, "Report not found"));
    }

    Ok(Json(
        json!({ "report_id": report_id, "status": req.status, "named_owner": req.named_owner }),
    ))
}

pub async fn get_actions(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let _auth = auth_from_headers(&st, &headers).await?;
    let rows = sqlx::query("SELECT * FROM action_register ORDER BY updated_at DESC")
        .fetch_all(&st.pool)
        .await
        .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;
    let actions: Vec<Value> = rows
        .into_iter()
        .map(|r| {
            json!({
                "action_id": r.get::<String, _>("action_id"),
                "theme_id": r.get::<String, _>("theme_id"),
                "title": r.get::<String, _>("title"),
                "evidence_record_ids": r.get::<Value, _>("evidence_record_ids"),
                "owner": r.get::<String, _>("owner"),
                "status": r.get::<String, _>("status"),
                "outcome_evidence": r.get::<String, _>("outcome_evidence"),
                "updated_at": r.get::<String, _>("updated_at"),
            })
        })
        .collect();
    Ok(Json(json!({ "actions": actions })))
}

pub async fn create_action(
    State(st): State<AppState>,
    headers: HeaderMap,
    Json(req): Json<CreateActionRequest>,
) -> Result<(StatusCode, Json<Value>), (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    if !get_role_policy(&auth.role).can_manage_actions {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Role not permitted to create action proposals (SEC 01).",
        ));
    }
    let now = Local::now();
    let aid = format!("ACT_{}", now.format("%Y%m%d_%H%M%S"));
    let rdate = now.format("%Y-%m-%d").to_string();
    let udate = now.format("%Y-%m-%dT%H:%M:%S").to_string();
    let ev_ids = json!(req
        .evidence_record_id
        .unwrap_or_default()
        .split(',')
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .collect::<Vec<_>>());
    let owner = req.owner.unwrap_or_else(|| "Service_Lead".to_string());
    let theme_id = req.theme_id.unwrap_or_else(|| "product_quality".to_string());

    sqlx::query(
        "INSERT INTO action_register (action_id, theme_id, title, evidence_record_ids, owner, review_date, status, updated_at) VALUES ($1,$2,$3,$4,$5,$6,'proposed',$7)",
    )
    .bind(&aid)
    .bind(&theme_id)
    .bind(&req.proposal)
    .bind(&ev_ids)
    .bind(&owner)
    .bind(&rdate)
    .bind(&udate)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    Ok((
        StatusCode::CREATED,
        Json(json!({ "action_id": aid, "title": req.proposal, "owner": owner, "status": "proposed" })),
    ))
}

/// INS 07: Validates action states and enforces mandatory owner outcome_evidence for outcome_reviewed.
pub async fn update_action(
    State(st): State<AppState>,
    headers: HeaderMap,
    Path(action_id): Path<String>,
    Json(req): Json<UpdateActionRequest>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    if !get_role_policy(&auth.role).can_manage_actions {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Role not permitted to update action proposals (SEC 01).",
        ));
    }
    if !VALID_ACTION_STATES.contains(&req.decision.as_str()) {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Invalid action status. Allowed: proposed, accepted, deferred, rejected, implemented, outcome_reviewed (INS 06/07).",
        ));
    }
    let outcome = req.outcome_note.unwrap_or_default();
    if req.decision == "outcome_reviewed" && outcome.trim().is_empty() {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Owner outcome_evidence is mandatory for outcome_reviewed (INS 07).",
        ));
    }
    let udate = Local::now().format("%Y-%m-%dT%H:%M:%S").to_string();
    sqlx::query(
        "UPDATE action_register SET status = $1, outcome_evidence = $2, updated_at = $3 WHERE action_id = $4",
    )
    .bind(&req.decision)
    .bind(&outcome)
    .bind(&udate)
    .bind(&action_id)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    Ok(Json(
        json!({ "action_id": action_id, "status": req.decision }),
    ))
}

pub async fn get_governance(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let _auth = auth_from_headers(&st, &headers).await?;
    let rows = sqlx::query("SELECT * FROM reviewer_corrections ORDER BY id DESC LIMIT 100")
        .fetch_all(&st.pool)
        .await
        .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let audit_trail: Vec<Value> = rows
        .into_iter()
        .map(|r| {
            json!({
                "record_id": r.get::<String, _>("record_id"),
                "reviewer": r.get::<String, _>("reviewer"),
                "old_theme": r.get::<String, _>("old_theme"),
                "new_theme": r.get::<String, _>("new_theme"),
                "old_sentiment": r.get::<String, _>("old_sentiment"),
                "new_sentiment": r.get::<String, _>("new_sentiment"),
                "reason": r.get::<String, _>("reason"),
                "corrected_at": r.get::<String, _>("corrected_at"),
            })
        })
        .collect();

    let taxonomy = match st
        .http
        .get(format!("{}/governance/taxonomy", st.ai_engine_url))
        .send()
        .await
    {
        Ok(resp) => resp
            .json::<Value>()
            .await
            .ok()
            .and_then(|v| v.get("taxonomy").cloned())
            .unwrap_or_else(|| json!([])),
        Err(_) => json!([]),
    };

    let deletion_count: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM deletion_ledger")
        .fetch_one(&st.pool)
        .await
        .unwrap_or(0);

    let token_row = sqlx::query(
        "SELECT COUNT(*) AS calls, COALESCE(SUM(input_tokens), 0) AS in_tok, COALESCE(SUM(output_tokens), 0) AS out_tok, COALESCE(SUM(estimated_cost_vnd), 0) AS cost_vnd FROM token_usage_ledger",
    )
    .fetch_optional(&st.pool)
    .await
    .ok()
    .flatten();

    let token_usage = match token_row {
        Some(r) => json!({
            "total_calls": r.get::<i64, _>("calls"),
            "total_input_tokens": r.get::<i64, _>("in_tok"),
            "total_output_tokens": r.get::<i64, _>("out_tok"),
            "estimated_cost_vnd": r.get::<f64, _>("cost_vnd"),
            "limits": {
                "max_item_passes": 2,
                "max_item_input_tokens": 4000,
                "max_item_output_tokens": 600,
                "max_report_input_tokens": 24000,
                "max_report_output_tokens": 3500
            }
        }),
        None => json!({}),
    };

    let sec_rows = sqlx::query(
        "SELECT actor, action, target, detail, created_at::text AS created_at FROM security_audit_log ORDER BY id DESC LIMIT 50",
    )
    .fetch_all(&st.pool)
    .await
    .unwrap_or_default();
    let security_audit: Vec<Value> = sec_rows
        .into_iter()
        .map(|r| {
            json!({
                "actor": r.get::<String, _>("actor"),
                "action": r.get::<String, _>("action"),
                "target": r.get::<String, _>("target"),
                "detail": r.get::<String, _>("detail"),
                "created_at": r.get::<String, _>("created_at"),
            })
        })
        .collect();

    Ok(Json(json!({
        "exclusions": exclusions(),
        "taxonomy": taxonomy,
        "audit_trail": audit_trail,
        "security_audit": security_audit,
        "deletion_ledger_count": deletion_count,
        "token_usage": token_usage,
        "disclosure_min_customers": MIN_DISTINCT_CUSTOMERS_DISCLOSURE
    })))
}

/// DEL 06: Portable Exit package (Admin only) — exports items, labels, groupings, reports,
/// actions, reviewer corrections, and deletion ledger in portable JSON format.
pub async fn export_portable_exit(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Response, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    if !get_role_policy(&auth.role).can_run_intake {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Only Admin/VoC Lead can generate a Portable Exit export (DEL 06 / SEC 01).",
        ));
    }

    let items: Vec<Value> = sqlx::query_scalar("SELECT row_to_json(t) FROM (SELECT * FROM items WHERE status = 'ACTIVE') t")
        .fetch_all(&st.pool)
        .await
        .unwrap_or_default();
    let labels: Vec<Value> = sqlx::query_scalar("SELECT row_to_json(t) FROM (SELECT * FROM labels) t")
        .fetch_all(&st.pool)
        .await
        .unwrap_or_default();
    let groupings: Vec<Value> = sqlx::query_scalar("SELECT row_to_json(t) FROM (SELECT * FROM case_groupings) t")
        .fetch_all(&st.pool)
        .await
        .unwrap_or_default();
    let reports: Vec<Value> = sqlx::query_scalar("SELECT row_to_json(t) FROM (SELECT * FROM report_registry) t")
        .fetch_all(&st.pool)
        .await
        .unwrap_or_default();
    let actions: Vec<Value> = sqlx::query_scalar("SELECT row_to_json(t) FROM (SELECT * FROM action_register) t")
        .fetch_all(&st.pool)
        .await
        .unwrap_or_default();
    let corrections: Vec<Value> = sqlx::query_scalar("SELECT row_to_json(t) FROM (SELECT * FROM reviewer_corrections) t")
        .fetch_all(&st.pool)
        .await
        .unwrap_or_default();
    let deletion_ledger: Vec<Value> = sqlx::query_scalar("SELECT row_to_json(t) FROM (SELECT * FROM deletion_ledger) t")
        .fetch_all(&st.pool)
        .await
        .unwrap_or_default();

    let payload = json!({
        "export_type": "songnhat_voc_portable_exit_v1",
        "exported_at": Local::now().format("%Y-%m-%dT%H:%M:%S").to_string(),
        "exported_by": auth.username,
        "counts": {
            "items": items.len(),
            "labels": labels.len(),
            "groupings": groupings.len(),
            "reports": reports.len(),
            "actions": actions.len(),
            "corrections": corrections.len(),
            "deletion_ledger": deletion_ledger.len()
        },
        "items": items,
        "labels": labels,
        "case_groupings": groupings,
        "report_registry": reports,
        "action_register": actions,
        "reviewer_corrections": corrections,
        "deletion_ledger": deletion_ledger
    });

    log_security_event(
        &st.pool,
        &auth.username,
        "portable_exit_export",
        "full_corpus",
        &format!("items={}", items.len()),
    )
    .await;

    let body = serde_json::to_string_pretty(&payload).unwrap_or_else(|_| "{}".to_string());
    Ok((
        [
            (header::CONTENT_TYPE, "application/json; charset=utf-8"),
            (
                header::CONTENT_DISPOSITION,
                "attachment; filename=songnhat_voc_portable_exit.json",
            ),
        ],
        body,
    )
        .into_response())
}

pub async fn proxy_ai_evaluation(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let _auth = auth_from_headers(&st, &headers).await?;
    let url = format!("{}/ai/evaluation", st.ai_engine_url);
    let resp = st
        .http
        .get(url)
        .send()
        .await
        .map_err(|e| json_error(StatusCode::BAD_GATEWAY, &e.to_string()))?;
    let val: Value = resp
        .json()
        .await
        .map_err(|e| json_error(StatusCode::BAD_GATEWAY, &e.to_string()))?;
    Ok(Json(val))
}

#[derive(serde::Deserialize)]
pub struct ExportQuery {
    pub format: Option<String>,
}

/// DEL 03 & SEC 01/02: Exports report in PDF, Markdown, CSV, or JSON with server-side auth & revocation check.
pub async fn export_report(
    State(st): State<AppState>,
    headers: HeaderMap,
    Query(q): Query<ExportQuery>,
) -> Result<Response, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    let fmt = q.format.unwrap_or_else(|| "json".to_string()).to_lowercase();
    let row = sqlx::query(
        "SELECT report_id, snapshot_id, status, named_owner, bundle_json, updated_at FROM report_registry ORDER BY updated_at DESC LIMIT 1",
    )
    .fetch_optional(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let (rpt_id, snap_id, status, owner, bundle) = match row {
        Some(r) => (
            r.get::<String, _>("report_id"),
            r.get::<String, _>("snapshot_id"),
            r.get::<String, _>("status"),
            r.get::<Option<String>, _>("named_owner")
                .unwrap_or_else(|| "Unassigned".to_string()),
            r.get::<Value, _>("bundle_json"),
        ),
        None => (
            "NONE".to_string(),
            "NONE".to_string(),
            "draft".to_string(),
            "Unassigned".to_string(),
            json!({}),
        ),
    };

    // INS 05 & SEC 01: Viewers may only export approved reports
    if auth.role == "viewer" && status != "approved" {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Only approved reports may be exported by Viewer role (INS 05 / SEC 01).",
        ));
    }

    log_security_event(
        &st.pool,
        &auth.username,
        "export_report",
        &rpt_id,
        &format!("format={fmt},status={status}"),
    )
    .await;

    if fmt == "pdf" {
        let pdf_bytes =
            crate::pdf::build_report_pdf(&rpt_id, &snap_id, &status, &owner, &auth.role, &bundle);
        return Ok((
            [
                (header::CONTENT_TYPE, "application/pdf"),
                (
                    header::CONTENT_DISPOSITION,
                    "attachment; filename=songnhat_voc_report.pdf",
                ),
            ],
            pdf_bytes,
        )
            .into_response());
    }

    if fmt == "md" {
        let mut md = format!(
            "# SongNhat VoC Insight Report ({rpt_id})\n- Snapshot: {snap_id}\n- Status: {status}\n- Named Owner: {owner}\n- Disclosure Control: Segments with < {MIN_DISTINCT_CUSTOMERS_DISCLOSURE} known customers suppressed (SEC 04)\n\n## Claims\n"
        );
        if let Some(claims) = bundle.get("claims").and_then(|c| c.as_array()) {
            for c in claims {
                md.push_str(&format!(
                    "- **{}**: {}\n",
                    c.get("claim_id").and_then(|v| v.as_str()).unwrap_or(""),
                    c.get("statement").and_then(|v| v.as_str()).unwrap_or("")
                ));
            }
        }
        return Ok((
            [
                (header::CONTENT_TYPE, "text/markdown; charset=utf-8"),
                (
                    header::CONTENT_DISPOSITION,
                    "attachment; filename=songnhat_voc_report.md",
                ),
            ],
            md,
        )
            .into_response());
    }

    if fmt == "csv" {
        let mut out = String::from("claim_id,claim_type,statement,evidence_record_ids\n");
        if let Some(claims) = bundle.get("claims").and_then(|c| c.as_array()) {
            for c in claims {
                let cid = c.get("claim_id").and_then(|v| v.as_str()).unwrap_or("");
                let ctype = c.get("claim_type").and_then(|v| v.as_str()).unwrap_or("");
                let stmt = c
                    .get("statement")
                    .and_then(|v| v.as_str())
                    .unwrap_or("")
                    .replace('"', "\"\"");
                let evs = c
                    .get("evidence_links")
                    .and_then(|v| v.as_array())
                    .map(|arr| {
                        arr.iter()
                            .filter_map(|e| e.get("record_id").and_then(|r| r.as_str()))
                            .collect::<Vec<_>>()
                            .join(";")
                    })
                    .unwrap_or_default();
                out.push_str(&format!("\"{cid}\",\"{ctype}\",\"{stmt}\",\"{evs}\"\n"));
            }
        }
        return Ok((
            [
                (header::CONTENT_TYPE, "text/csv; charset=utf-8"),
                (
                    header::CONTENT_DISPOSITION,
                    "attachment; filename=songnhat_voc_claims.csv",
                ),
            ],
            out,
        )
            .into_response());
    }

    let body = serde_json::to_string_pretty(&bundle).unwrap_or_else(|_| "{}".to_string());
    Ok((
        [
            (header::CONTENT_TYPE, "application/json; charset=utf-8"),
            (
                header::CONTENT_DISPOSITION,
                "attachment; filename=songnhat_voc_report.json",
            ),
        ],
        body,
    )
        .into_response())
}

pub async fn proxy_ai_providers(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let _auth = auth_from_headers(&st, &headers).await?;
    let url = format!("{}/ai/providers", st.ai_engine_url);
    let resp = st
        .http
        .get(url)
        .send()
        .await
        .map_err(|e| json_error(StatusCode::BAD_GATEWAY, &e.to_string()))?;
    let val: Value = resp
        .json()
        .await
        .map_err(|e| json_error(StatusCode::BAD_GATEWAY, &e.to_string()))?;
    Ok(Json(val))
}

pub async fn proxy_ai_analyze(
    State(st): State<AppState>,
    headers: HeaderMap,
    Json(req): Json<AiAnalyzeRequest>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    forward_post_with_role(
        &st,
        "/ai/analyze",
        &auth.role,
        serde_json::to_value(req).unwrap(),
    )
    .await
}

pub async fn proxy_copilot_ask(
    State(st): State<AppState>,
    headers: HeaderMap,
    Json(body): Json<Value>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    forward_post_with_role(&st, "/copilot/ask", &auth.role, body).await
}

pub async fn proxy_intelligence_summary(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = auth_from_headers(&st, &headers).await?;
    let url = format!("{}/intelligence/summary", st.ai_engine_url);
    let resp = st
        .http
        .get(url)
        .header("X-Voc-Role", &auth.role)
        .send()
        .await
        .map_err(|e| json_error(StatusCode::BAD_GATEWAY, &e.to_string()))?;
    let val: Value = resp
        .json()
        .await
        .map_err(|e| json_error(StatusCode::BAD_GATEWAY, &e.to_string()))?;
    Ok(Json(val))
}

async fn forward_post_with_role(
    st: &AppState,
    path: &str,
    role: &str,
    body: Value,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let url = format!("{}{}", st.ai_engine_url, path);
    let resp = st
        .http
        .post(url)
        .header("X-Voc-Role", role)
        .json(&body)
        .send()
        .await
        .map_err(|e| json_error(StatusCode::BAD_GATEWAY, &e.to_string()))?;
    let status = StatusCode::from_u16(resp.status().as_u16()).unwrap_or(StatusCode::BAD_GATEWAY);
    let val: Value = resp
        .json()
        .await
        .map_err(|e| json_error(StatusCode::BAD_GATEWAY, &e.to_string()))?;
    if status.is_success() {
        Ok(Json(val))
    } else {
        Err((status, Json(val)))
    }
}

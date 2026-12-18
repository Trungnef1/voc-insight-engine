mod auth;
mod models;
mod pdf;
mod routes;

use std::env;
use std::net::SocketAddr;
use std::path::PathBuf;

use axum::{
    http::HeaderValue,
    middleware::{self, Next},
    response::Response,
    routing::{get, patch, post},
    Router,
};
use sqlx::postgres::PgPoolOptions;
use tower_http::{
    cors::CorsLayer,
    services::{ServeDir, ServeFile},
};
use tracing_subscriber::EnvFilter;

use crate::models::AppState;

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt()
        .with_env_filter(EnvFilter::from_default_env().add_directive("info".parse().unwrap()))
        .init();

    let database_url = env::var("DATABASE_URL")
        .unwrap_or_else(|_| "postgresql://voc:voc@localhost:5432/voc_insight".to_string());
    let ai_engine_url = env::var("AI_ENGINE_URL")
        .unwrap_or_else(|_| "http://127.0.0.1:8001".to_string())
        .trim_end_matches('/')
        .to_string();
    let static_dir = PathBuf::from(
        env::var("FRONTEND_DIST_DIR").unwrap_or_else(|_| "../frontend/dist".to_string()),
    );
    let port: u16 = env::var("PORT")
        .ok()
        .and_then(|p| p.parse().ok())
        .unwrap_or(8080);

    let pool = PgPoolOptions::new()
        .max_connections(10)
        .connect(&database_url)
        .await
        .expect("Failed to connect to PostgreSQL");

    sqlx::migrate!("../db/migrations")
        .run(&pool)
        .await
        .expect("Failed to run SQLx PostgreSQL migrations");

    auth::seed_default_users(&pool).await;

    if env::var("VOC_ENV").unwrap_or_default() == "production"
        && env::var("VOC_AUTH_SECRET").unwrap_or_default().len() < 24
    {
        tracing::warn!("SECURITY WARNING (SEC 07): VOC_AUTH_SECRET is missing or too short in production mode!");
    }

    let state = AppState {
        pool,
        http: reqwest::Client::new(),
        ai_engine_url,
    };

    let api_router = Router::new()
        .route("/health", get(routes::health))
        .route("/auth/login", post(auth::login))
        .route("/auth/logout", post(auth::logout))
        .route("/auth/revoke", post(auth::revoke_user))
        .route("/admin/users", get(auth::list_users).post(auth::create_user))
        .route("/admin/users/:username", patch(auth::update_user))
        .route("/overview", get(routes::get_overview))
        .route("/explorer", get(routes::get_explorer))
        .route("/item/:record_id", get(routes::get_item_detail).delete(routes::delete_item))
        .route("/review/queue", get(routes::get_review_queue))
        .route("/review/decision", post(routes::submit_review_decision))
        .route("/review/enqueue", post(routes::enqueue_review_item))
        .route("/intake", get(routes::get_intake))
        .route("/intake/validate", post(routes::proxy_intake_validate))
        .route("/intake/ingest", post(routes::proxy_intake_ingest))
        .route("/intake/clear", post(routes::clear_intake_data))
        .route("/reports", get(routes::get_reports))
        .route("/reports/generate", post(routes::proxy_reports_generate))
        .route("/reports/export", get(routes::export_report))
        .route("/reports/:report_id/transition", post(routes::transition_report))
        .route("/actions", get(routes::get_actions).post(routes::create_action))
        .route("/actions/:action_id", patch(routes::update_action))
        .route("/governance", get(routes::get_governance))
        .route("/governance/portable-exit", get(routes::export_portable_exit))
        .route("/ai/providers", get(routes::proxy_ai_providers))
        .route("/ai/evaluation", get(routes::proxy_ai_evaluation))
        .route("/ai/analyze", post(routes::proxy_ai_analyze))
        .route("/copilot/ask", post(routes::proxy_copilot_ask))
        .route("/intelligence/summary", get(routes::proxy_intelligence_summary))
        .with_state(state);

    let index_html = static_dir.join("index.html");
    let spa = ServeDir::new(&static_dir).not_found_service(ServeFile::new(index_html));

    let app = Router::new()
        .nest("/api", api_router)
        .fallback_service(spa)
        .layer(middleware::from_fn(security_headers_middleware))
        .layer(CorsLayer::permissive());

    let addr = SocketAddr::from(([0, 0, 0, 0], port));
    tracing::info!("SongNhat VoC Axum+SQLx Backend listening on http://{addr}");
    let listener = tokio::net::TcpListener::bind(addr).await.unwrap();
    axum::serve(listener, app).await.unwrap();
}

async fn security_headers_middleware(
    req: axum::extract::Request,
    next: Next,
) -> Response {
    let mut res = next.run(req).await;
    let headers = res.headers_mut();
    headers.insert("X-Content-Type-Options", HeaderValue::from_static("nosniff"));
    headers.insert("X-Frame-Options", HeaderValue::from_static("DENY"));
    headers.insert("Referrer-Policy", HeaderValue::from_static("strict-origin-when-cross-origin"));
    headers.insert(
        "Permissions-Policy",
        HeaderValue::from_static("camera=(), microphone=(), geolocation=()"),
    );
    res
}

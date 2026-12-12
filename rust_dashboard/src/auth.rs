use axum::{
    extract::{Path, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::Utc;
use hmac::{Hmac, Mac};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use sqlx::{PgPool, Row};
use std::env;

use crate::models::{get_role_policy, json_error, AppState};

type HmacSha256 = Hmac<Sha256>;

const TOKEN_TTL_SECS: i64 = 86400;
const PBKDF2_ITERATIONS: u32 = 30_000;

#[derive(Debug, Deserialize)]
pub struct LoginRequest {
    pub username: String,
    pub password: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct RevokeUserRequest {
    pub username: String,
    pub reason: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct CreateUserRequest {
    pub username: String,
    pub full_name: String,
    pub email: Option<String>,
    pub role: String,
    pub password: String,
}

#[derive(Debug, Deserialize)]
pub struct UpdateUserRequest {
    pub is_active: Option<bool>,
    pub role: Option<String>,
    pub password: Option<String>,
    pub full_name: Option<String>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct TokenClaims {
    pub sub: String,
    pub role: String,
    pub exp: i64,
}

#[derive(Debug, Clone)]
pub struct AuthContext {
    pub username: String,
    pub role: String,
}

fn auth_secret() -> Vec<u8> {
    env::var("VOC_AUTH_SECRET")
        .unwrap_or_else(|_| "songnhat-voc-ai12-hmac-secret-2026".to_string())
        .into_bytes()
}

/// Constant-time byte slice equality to prevent timing side-channels.
fn ct_eq(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        return false;
    }
    let mut diff = 0u8;
    for (x, y) in a.iter().zip(b.iter()) {
        diff |= x ^ y;
    }
    diff == 0
}

/// Pure-Rust PBKDF2-HMAC-SHA256 (RFC 2898) producing a 32-byte derived key.
fn pbkdf2_hmac_sha256(password: &[u8], salt: &[u8], iterations: u32) -> [u8; 32] {
    let mut mac = HmacSha256::new_from_slice(password).expect("HMAC key");
    mac.update(salt);
    mac.update(&1u32.to_be_bytes());
    let mut u = mac.finalize().into_bytes();
    let mut out = [0u8; 32];
    out.copy_from_slice(&u);
    for _ in 1..iterations {
        let mut m = HmacSha256::new_from_slice(password).expect("HMAC key");
        m.update(&u);
        u = m.finalize().into_bytes();
        for i in 0..32 {
            out[i] ^= u[i];
        }
    }
    out
}

pub fn hash_password(password: &str, salt_seed: &str) -> String {
    let mut hasher = Sha256::new();
    hasher.update(salt_seed.as_bytes());
    hasher.update(Utc::now().timestamp_nanos_opt().unwrap_or(0).to_le_bytes());
    hasher.update(auth_secret());
    let salt = &hasher.finalize()[..16];
    let dk = pbkdf2_hmac_sha256(password.as_bytes(), salt, PBKDF2_ITERATIONS);
    format!(
        "pbkdf2_sha256${}${}${}",
        PBKDF2_ITERATIONS,
        hex::encode(salt),
        hex::encode(dk)
    )
}

pub fn verify_password(password: &str, stored: &str) -> bool {
    let parts: Vec<&str> = stored.split('$').collect();
    if parts.len() != 4 || parts[0] != "pbkdf2_sha256" {
        return false;
    }
    let Ok(iters) = parts[1].parse::<u32>() else {
        return false;
    };
    let (Ok(salt), Ok(expected)) = (hex::decode(parts[2]), hex::decode(parts[3])) else {
        return false;
    };
    let actual = pbkdf2_hmac_sha256(password.as_bytes(), &salt, iters);
    ct_eq(&actual, &expected)
}

pub fn hash_token(token: &str) -> String {
    let mut hasher = Sha256::new();
    hasher.update(token.as_bytes());
    hex::encode(hasher.finalize())
}

pub fn sign_token(username: &str, role: &str) -> String {
    let exp = Utc::now().timestamp() + TOKEN_TTL_SECS;
    let payload = format!("{username}|{role}|{exp}");
    let mut mac = HmacSha256::new_from_slice(&auth_secret()).expect("HMAC key");
    mac.update(payload.as_bytes());
    let sig = hex::encode(mac.finalize().into_bytes());
    format!("{payload}|{sig}")
}

pub fn verify_token(token: &str) -> Option<TokenClaims> {
    let parts: Vec<&str> = token.split('|').collect();
    if parts.len() != 4 {
        return None;
    }
    let (sub, role, exp_str, sig_hex) = (parts[0], parts[1], parts[2], parts[3]);
    let exp: i64 = exp_str.parse().ok()?;
    if Utc::now().timestamp() > exp {
        return None;
    }
    let payload = format!("{sub}|{role}|{exp}");
    let mut mac = HmacSha256::new_from_slice(&auth_secret()).ok()?;
    mac.update(payload.as_bytes());
    let expected = hex::encode(mac.finalize().into_bytes());
    if ct_eq(expected.as_bytes(), sig_hex.as_bytes()) {
        Some(TokenClaims {
            sub: sub.to_string(),
            role: role.to_string(),
            exp,
        })
    } else {
        None
    }
}

pub async fn log_security_event(
    pool: &PgPool,
    actor: &str,
    action: &str,
    target: &str,
    detail: &str,
) {
    let _ = sqlx::query(
        "INSERT INTO security_audit_log (actor, action, target, detail) VALUES ($1, $2, $3, $4)",
    )
    .bind(actor)
    .bind(action)
    .bind(target)
    .bind(detail)
    .execute(pool)
    .await;
}

/// Seeds initial named accounts into `users` if missing (respecting env passwords in production).
pub async fn seed_default_users(pool: &PgPool) {
    let admin_pw = env::var("VOC_ADMIN_PASSWORD")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or_else(|| "demo123".to_string());
    let rev_pw = env::var("VOC_REVIEWER_PASSWORD")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or_else(|| "demo123".to_string());
    let view_pw = env::var("VOC_VIEWER_PASSWORD")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or_else(|| "demo123".to_string());

    let defaults = [
        ("admin", "Quản trị viên Hệ thống", "admin@songnhat.com.vn", "admin", admin_pw),
        ("reviewer", "Chuyên viên Kiểm duyệt", "reviewer@songnhat.com.vn", "reviewer", rev_pw),
        ("viewer", "Người xem Báo cáo", "viewer@songnhat.com.vn", "viewer", view_pw),
    ];

    for (uname, fname, email, role, pw) in defaults {
        let exists: Option<i32> =
            sqlx::query_scalar("SELECT 1 FROM users WHERE LOWER(username) = LOWER($1)")
                .bind(uname)
                .fetch_optional(pool)
                .await
                .ok()
                .flatten();
        if exists.is_none() {
            let pw_hash = hash_password(&pw, uname);
            let _ = sqlx::query(
                "INSERT INTO users (username, full_name, email, role, password_hash, is_active) VALUES ($1, $2, $3, $4, $5, TRUE) ON CONFLICT (username) DO NOTHING",
            )
            .bind(uname)
            .bind(fname)
            .bind(email)
            .bind(role)
            .bind(&pw_hash)
            .execute(pool)
            .await;
        }
    }
}

fn extract_bearer(headers: &HeaderMap) -> Option<&str> {
    headers
        .get("Authorization")
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.strip_prefix("Bearer "))
        .map(str::trim)
        .filter(|s| !s.is_empty())
}

/// SEC 01 & SEC 02: Server-side authentication + immediate revocation + active user check (fail-closed).
pub async fn resolve_auth(
    pool: &PgPool,
    headers: &HeaderMap,
) -> Result<AuthContext, (StatusCode, Json<Value>)> {
    if let Some(bearer) = extract_bearer(headers) {
        let Some(claims) = verify_token(bearer) else {
            return Err(json_error(
                StatusCode::UNAUTHORIZED,
                "Invalid or expired authentication token (SEC 01).",
            ));
        };

        let token_hash = hash_token(bearer);
        let token_revoked = sqlx::query("SELECT 1 FROM revoked_tokens WHERE token_hash = $1")
            .bind(&token_hash)
            .fetch_optional(pool)
            .await
            .map_err(|_| {
                json_error(
                    StatusCode::SERVICE_UNAVAILABLE,
                    "Access policy store unavailable; failing closed (SEC 02).",
                )
            })?;
        if token_revoked.is_some() {
            return Err(json_error(
                StatusCode::UNAUTHORIZED,
                "Session token has been revoked (SEC 02).",
            ));
        }

        let issued_at = claims.exp - TOKEN_TTL_SECS;
        let user_revoked = sqlx::query(
            "SELECT revoked_before FROM revoked_users WHERE LOWER(username) = LOWER($1)",
        )
        .bind(&claims.sub)
        .fetch_optional(pool)
        .await
        .map_err(|_| {
            json_error(
                StatusCode::SERVICE_UNAVAILABLE,
                "Access policy store unavailable; failing closed (SEC 02).",
            )
        })?;
        if let Some(row) = user_revoked {
            let revoked_before: i64 = row.get("revoked_before");
            if issued_at <= revoked_before {
                return Err(json_error(
                    StatusCode::UNAUTHORIZED,
                    "User access has been revoked (SEC 02).",
                ));
            }
        }

        // Verify user account is still active in `users` table
        let active_row = sqlx::query(
            "SELECT is_active, role FROM users WHERE LOWER(username) = LOWER($1)",
        )
        .bind(&claims.sub)
        .fetch_optional(pool)
        .await
        .map_err(|_| {
            json_error(
                StatusCode::SERVICE_UNAVAILABLE,
                "User directory unavailable; failing closed (SEC 02).",
            )
        })?;
        if let Some(r) = active_row {
            let is_active: bool = r.get("is_active");
            if !is_active {
                return Err(json_error(
                    StatusCode::UNAUTHORIZED,
                    "User account is disabled (SEC 01 / SEC 02).",
                ));
            }
            let live_role: String = r.get("role");
            return Ok(AuthContext {
                username: claims.sub,
                role: live_role,
            });
        }

        return Ok(AuthContext {
            username: claims.sub,
            role: claims.role,
        });
    }

    Ok(AuthContext {
        username: "anonymous".to_string(),
        role: "viewer".to_string(),
    })
}

pub async fn login(
    State(st): State<AppState>,
    Json(req): Json<LoginRequest>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let uname = req.username.trim();
    let password = req.password.as_deref().unwrap_or("");
    if uname.is_empty() || password.trim().is_empty() {
        return Err(json_error(
            StatusCode::UNAUTHORIZED,
            "Invalid or empty password (SEC 01).",
        ));
    }

    let row = sqlx::query(
        "SELECT username, full_name, role, password_hash, is_active FROM users WHERE LOWER(username) = LOWER($1)",
    )
    .bind(uname)
    .fetch_optional(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let Some(r) = row else {
        log_security_event(&st.pool, uname, "login_failed", uname, "unknown_account").await;
        return Err(json_error(
            StatusCode::UNAUTHORIZED,
            "Invalid user account or password (SEC 01).",
        ));
    };

    let db_user: String = r.get("username");
    let full_name: String = r.get("full_name");
    let role: String = r.get("role");
    let pw_hash: String = r.get("password_hash");
    let is_active: bool = r.get("is_active");

    if !is_active {
        log_security_event(&st.pool, &db_user, "login_blocked", &db_user, "account_disabled").await;
        return Err(json_error(
            StatusCode::UNAUTHORIZED,
            "Account has been disabled by Administrator (SEC 01).",
        ));
    }

    if !verify_password(password, &pw_hash) {
        log_security_event(&st.pool, &db_user, "login_failed", &db_user, "wrong_password").await;
        return Err(json_error(
            StatusCode::UNAUTHORIZED,
            "Invalid user account or password (SEC 01).",
        ));
    }

    let token = sign_token(&db_user, &role);
    log_security_event(&st.pool, &db_user, "login_success", &db_user, &format!("role={role}")).await;
    Ok(Json(json!({
        "token": token,
        "role": role,
        "username": db_user,
        "full_name": full_name,
        "auth_mode": "pbkdf2-hmac-sha256",
        "revocation_enforced": true
    })))
}

/// SEC 02: Immediate session token revocation on logout.
pub async fn logout(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let Some(bearer) = extract_bearer(&headers) else {
        return Ok(Json(json!({ "status": "ok", "revoked": false })));
    };
    let username = verify_token(bearer)
        .map(|c| c.sub)
        .unwrap_or_else(|| "unknown".to_string());
    let token_hash = hash_token(bearer);
    sqlx::query(
        "INSERT INTO revoked_tokens (token_hash, username, revoked_by, reason) VALUES ($1, $2, $2, 'user_logout') ON CONFLICT (token_hash) DO NOTHING",
    )
    .bind(&token_hash)
    .bind(&username)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    log_security_event(&st.pool, &username, "logout_revoke", &username, "self_logout").await;
    Ok(Json(json!({
        "status": "revoked",
        "revoked": true,
        "username": username
    })))
}

/// SEC 02: Admin-triggered immediate revocation of all active sessions for a user.
pub async fn revoke_user(
    State(st): State<AppState>,
    headers: HeaderMap,
    Json(req): Json<RevokeUserRequest>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = resolve_auth(&st.pool, &headers).await?;
    if !get_role_policy(&auth.role).can_run_intake {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Only Admin/VoC Lead can revoke user access (SEC 02).",
        ));
    }
    let target = req.username.trim();
    if target.is_empty() {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Target username is required.",
        ));
    }
    let now_ts = Utc::now().timestamp();
    let reason = req
        .reason
        .unwrap_or_else(|| "Admin access revocation".to_string());
    sqlx::query(
        r#"
        INSERT INTO revoked_users (username, revoked_before, revoked_by, reason, updated_at)
        VALUES ($1, $2, $3, $4, NOW())
        ON CONFLICT (username) DO UPDATE
        SET revoked_before = EXCLUDED.revoked_before,
            revoked_by = EXCLUDED.revoked_by,
            reason = EXCLUDED.reason,
            updated_at = NOW()
        "#,
    )
    .bind(target)
    .bind(now_ts)
    .bind(&auth.username)
    .bind(&reason)
    .execute(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    log_security_event(&st.pool, &auth.username, "revoke_user", target, &reason).await;
    Ok(Json(json!({
        "status": "revoked",
        "username": target,
        "revoked_before": now_ts,
        "revoked_by": auth.username
    })))
}

/// SEC 01: Admin-only list of named enterprise users.
pub async fn list_users(
    State(st): State<AppState>,
    headers: HeaderMap,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = resolve_auth(&st.pool, &headers).await?;
    if !get_role_policy(&auth.role).can_run_intake {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Only Admin/VoC Lead can manage user accounts (SEC 01).",
        ));
    }
    let rows = sqlx::query(
        "SELECT username, full_name, email, role, is_active, created_at::text AS created_at FROM users ORDER BY created_at ASC",
    )
    .fetch_all(&st.pool)
    .await
    .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;

    let users: Vec<Value> = rows
        .into_iter()
        .map(|r| {
            json!({
                "username": r.get::<String, _>("username"),
                "full_name": r.get::<String, _>("full_name"),
                "email": r.get::<String, _>("email"),
                "role": r.get::<String, _>("role"),
                "is_active": r.get::<bool, _>("is_active"),
                "created_at": r.get::<String, _>("created_at"),
            })
        })
        .collect();
    Ok(Json(json!({ "users": users })))
}

/// SEC 01: Admin-only create named staff account with salted PBKDF2-HMAC-SHA256 password hash.
pub async fn create_user(
    State(st): State<AppState>,
    headers: HeaderMap,
    Json(req): Json<CreateUserRequest>,
) -> Result<(StatusCode, Json<Value>), (StatusCode, Json<Value>)> {
    let auth = resolve_auth(&st.pool, &headers).await?;
    if !get_role_policy(&auth.role).can_run_intake {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Only Admin/VoC Lead can create user accounts (SEC 01).",
        ));
    }
    let uname = req.username.trim().to_lowercase();
    if uname.len() < 3 || !uname.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '.' || c == '-') {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Username must be >= 3 chars (a-z, 0-9, _, ., -).",
        ));
    }
    if !matches!(req.role.as_str(), "admin" | "reviewer" | "viewer") {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Role must be admin, reviewer, or viewer.",
        ));
    }
    if req.password.trim().len() < 6 {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Password must be at least 6 characters (SEC 01).",
        ));
    }
    let pw_hash = hash_password(&req.password, &uname);
    let fname = if req.full_name.trim().is_empty() {
        uname.clone()
    } else {
        req.full_name.trim().to_string()
    };
    let email = req.email.unwrap_or_default().trim().to_string();

    sqlx::query(
        "INSERT INTO users (username, full_name, email, role, password_hash, is_active) VALUES ($1, $2, $3, $4, $5, TRUE)",
    )
    .bind(&uname)
    .bind(&fname)
    .bind(&email)
    .bind(&req.role)
    .bind(&pw_hash)
    .execute(&st.pool)
    .await
    .map_err(|e| {
        if e.to_string().contains("duplicate key") {
            json_error(StatusCode::CONFLICT, "Username already exists.")
        } else {
            json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string())
        }
    })?;

    log_security_event(
        &st.pool,
        &auth.username,
        "create_user",
        &uname,
        &format!("role={}", req.role),
    )
    .await;
    Ok((
        StatusCode::CREATED,
        Json(json!({
            "username": uname,
            "full_name": fname,
            "email": email,
            "role": req.role,
            "is_active": true
        })),
    ))
}

/// SEC 01 & SEC 02: Admin-only enable/disable user, change role, or reset password.
/// Disabling a user or changing role immediately revokes all active tokens for that user.
pub async fn update_user(
    State(st): State<AppState>,
    headers: HeaderMap,
    Path(username): Path<String>,
    Json(req): Json<UpdateUserRequest>,
) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let auth = resolve_auth(&st.pool, &headers).await?;
    if !get_role_policy(&auth.role).can_run_intake {
        return Err(json_error(
            StatusCode::FORBIDDEN,
            "Only Admin/VoC Lead can update user accounts (SEC 01).",
        ));
    }
    if username.eq_ignore_ascii_case(&auth.username) && req.is_active == Some(false) {
        return Err(json_error(
            StatusCode::BAD_REQUEST,
            "Cannot disable your own active admin account.",
        ));
    }

    let mut must_revoke = false;
    if let Some(active) = req.is_active {
        sqlx::query("UPDATE users SET is_active = $1, updated_at = NOW() WHERE LOWER(username) = LOWER($2)")
            .bind(active)
            .bind(&username)
            .execute(&st.pool)
            .await
            .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;
        if !active {
            must_revoke = true;
        }
    }
    if let Some(role) = &req.role {
        if !matches!(role.as_str(), "admin" | "reviewer" | "viewer") {
            return Err(json_error(StatusCode::BAD_REQUEST, "Invalid role."));
        }
        sqlx::query("UPDATE users SET role = $1, updated_at = NOW() WHERE LOWER(username) = LOWER($2)")
            .bind(role)
            .bind(&username)
            .execute(&st.pool)
            .await
            .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;
        must_revoke = true;
    }
    if let Some(pw) = &req.password {
        if pw.trim().len() < 6 {
            return Err(json_error(StatusCode::BAD_REQUEST, "Password must be >= 6 chars."));
        }
        let pw_hash = hash_password(pw, &username);
        sqlx::query("UPDATE users SET password_hash = $1, updated_at = NOW() WHERE LOWER(username) = LOWER($2)")
            .bind(&pw_hash)
            .bind(&username)
            .execute(&st.pool)
            .await
            .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;
        must_revoke = true;
    }
    if let Some(fname) = &req.full_name {
        sqlx::query("UPDATE users SET full_name = $1, updated_at = NOW() WHERE LOWER(username) = LOWER($2)")
            .bind(fname.trim())
            .bind(&username)
            .execute(&st.pool)
            .await
            .map_err(|e| json_error(StatusCode::INTERNAL_SERVER_ERROR, &e.to_string()))?;
    }

    if must_revoke {
        let now_ts = Utc::now().timestamp();
        let _ = sqlx::query(
            r#"
            INSERT INTO revoked_users (username, revoked_before, revoked_by, reason, updated_at)
            VALUES ($1, $2, $3, 'user_updated_or_disabled', NOW())
            ON CONFLICT (username) DO UPDATE
            SET revoked_before = EXCLUDED.revoked_before,
                revoked_by = EXCLUDED.revoked_by,
                reason = EXCLUDED.reason,
                updated_at = NOW()
            "#,
        )
        .bind(&username)
        .bind(now_ts)
        .bind(&auth.username)
        .execute(&st.pool)
        .await;
    }

    log_security_event(
        &st.pool,
        &auth.username,
        "update_user",
        &username,
        &format!("active={:?},role={:?},revoked={}", req.is_active, req.role, must_revoke),
    )
    .await;

    Ok(Json(json!({
        "status": "updated",
        "username": username,
        "sessions_revoked": must_revoke
    })))
}

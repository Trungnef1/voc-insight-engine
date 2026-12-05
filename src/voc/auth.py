"""Zero-dependency server-side authentication, session revocation, and audit logging (SEC 01, SEC 02, SEC 07)."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import secrets


VALID_ROLES = {"analyst", "reviewer", "admin"}
PBKDF2_ITERATIONS = 120_000
DEFAULT_SESSION_TTL_HOURS = 8


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def demo_accounts_enabled():
    raw = os.environ.get("VOC_DEMO_ACCOUNTS_ENABLED", "true").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def default_demo_credentials():
    return [
        {
            "username": "admin",
            "display_name": "Quản trị viên (Admin)",
            "role": "admin",
            "password": os.environ.get("VOC_ADMIN_PASSWORD", "admin123"),
        },
        {
            "username": "reviewer",
            "display_name": "Kiểm duyệt viên (Reviewer)",
            "role": "reviewer",
            "password": os.environ.get("VOC_REVIEWER_PASSWORD", "reviewer123"),
        },
        {
            "username": "analyst",
            "display_name": "Chuyên viên phân tích (Analyst)",
            "role": "analyst",
            "password": os.environ.get("VOC_ANALYST_PASSWORD", "analyst123"),
        },
    ]


def hash_password(password, salt_hex=None):
    salt = salt_hex or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        (password or "").encode("utf-8"),
        bytes.fromhex(salt),
        PBKDF2_ITERATIONS,
    )
    return dk.hex(), salt


def verify_password(password, expected_hash, salt_hex):
    if not expected_hash or not salt_hex:
        return False
    actual, _ = hash_password(password, salt_hex)
    return hmac.compare_digest(actual, expected_hash)


def hash_token(raw_token):
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def ensure_auth_tables(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            role TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            revoked_at TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            revoked_at TEXT NOT NULL DEFAULT '',
            revoked_reason TEXT NOT NULL DEFAULT '',
            FOREIGN KEY (username) REFERENCES users(username)
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            actor_username TEXT NOT NULL,
            actor_role TEXT NOT NULL,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL DEFAULT '',
            target_id TEXT NOT NULL DEFAULT '',
            status_code INTEGER NOT NULL DEFAULT 200,
            detail_json TEXT NOT NULL DEFAULT '{}'
        );

        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(username);
        CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_logs(ts);
        """
    )


def seed_default_users(conn):
    if not demo_accounts_enabled():
        return
    count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    if count > 0:
        return
    now = utc_now()
    for acct in default_demo_credentials():
        pw_hash, salt = hash_password(acct["password"])
        conn.execute(
            """
            INSERT INTO users (username, display_name, role, password_hash, salt, is_active, revoked_at, created_at)
            VALUES (?, ?, ?, ?, ?, 1, '', ?)
            """,
            (acct["username"], acct["display_name"], acct["role"], pw_hash, salt, now),
        )


def create_user(conn, username, password, role, display_name=""):
    uname = (username or "").strip().lower()
    r = (role or "").strip().lower()
    if not uname:
        raise ValueError("Tên đăng nhập không được để trống.")
    if r not in VALID_ROLES:
        raise ValueError(f"Vai trò không hợp lệ: {role}")
    if len(password or "") < 4:
        raise ValueError("Mật khẩu phải có ít nhất 4 ký tự.")
    pw_hash, salt = hash_password(password)
    now = utc_now()
    conn.execute(
        """
        INSERT INTO users (username, display_name, role, password_hash, salt, is_active, revoked_at, created_at)
        VALUES (?, ?, ?, ?, ?, 1, '', ?)
        """,
        (uname, (display_name or uname).strip(), r, pw_hash, salt, now),
    )
    return {"username": uname, "display_name": (display_name or uname).strip(), "role": r, "is_active": True}


def authenticate_user(conn, username, password):
    uname = (username or "").strip().lower()
    if not uname or not password:
        return None
    row = conn.execute("SELECT * FROM users WHERE username = ?", (uname,)).fetchone()
    if not row:
        return None
    if not row["is_active"] or row["revoked_at"]:
        return None
    if not verify_password(password, row["password_hash"], row["salt"]):
        return None

    ttl_hours = int(os.environ.get("VOC_SESSION_TTL_HOURS", str(DEFAULT_SESSION_TTL_HOURS)))
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat(timespec="seconds")
    expires_iso = (now_dt + timedelta(hours=max(1, ttl_hours))).isoformat(timespec="seconds")

    raw_token = secrets.token_urlsafe(32)
    t_hash = hash_token(raw_token)
    conn.execute(
        """
        INSERT INTO sessions (token_hash, username, role, created_at, expires_at, revoked_at, revoked_reason)
        VALUES (?, ?, ?, ?, ?, '', '')
        """,
        (t_hash, row["username"], row["role"], now_iso, expires_iso),
    )
    return {
        "token": raw_token,
        "token_hash": t_hash,
        "username": row["username"],
        "display_name": row["display_name"],
        "role": row["role"],
        "expires_at": expires_iso,
    }


def resolve_session(conn, raw_token):
    """Verify session directly against SQLite (no cache) to guarantee immediate SEC 02 revocation."""
    if not raw_token or not isinstance(raw_token, str):
        return None
    t_hash = hash_token(raw_token.strip())
    row = conn.execute(
        """
        SELECT s.token_hash, s.username, s.role, s.expires_at, s.revoked_at AS s_revoked,
               u.display_name, u.is_active, u.revoked_at AS u_revoked, u.role AS u_role
        FROM sessions s
        JOIN users u ON u.username = s.username
        WHERE s.token_hash = ?
        """,
        (t_hash,),
    ).fetchone()
    if not row:
        return None
    if row["s_revoked"] or row["u_revoked"] or not row["is_active"]:
        return None
    if row["expires_at"] <= utc_now():
        return None
    if row["u_role"] not in VALID_ROLES:
        return None
    return {
        "token_hash": row["token_hash"],
        "username": row["username"],
        "display_name": row["display_name"],
        "role": row["u_role"],
        "expires_at": row["expires_at"],
    }


def revoke_session(conn, raw_token, reason="logout"):
    if not raw_token:
        return 0
    t_hash = hash_token(raw_token.strip())
    cur = conn.execute(
        "UPDATE sessions SET revoked_at = ?, revoked_reason = ? WHERE token_hash = ? AND revoked_at = ''",
        (utc_now(), (reason or "logout").strip(), t_hash),
    )
    return cur.rowcount


def revoke_user(conn, username, reason="admin_revoked", deactivate_user=False):
    uname = (username or "").strip().lower()
    now = utc_now()
    reason_clean = (reason or "admin_revoked").strip()
    cur = conn.execute(
        "UPDATE sessions SET revoked_at = ?, revoked_reason = ? WHERE username = ? AND revoked_at = ''",
        (now, reason_clean, uname),
    )
    if deactivate_user:
        conn.execute(
            "UPDATE users SET is_active = 0, revoked_at = ? WHERE username = ?",
            (now, uname),
        )
    return cur.rowcount


def reactivate_user(conn, username):
    uname = (username or "").strip().lower()
    cur = conn.execute(
        "UPDATE users SET is_active = 1, revoked_at = '' WHERE username = ?",
        (uname,),
    )
    return cur.rowcount


def list_users_with_sessions(conn):
    now = utc_now()
    rows = conn.execute(
        """
        SELECT u.username, u.display_name, u.role, u.is_active, u.revoked_at,
               (SELECT COUNT(*) FROM sessions s
                WHERE s.username = u.username AND s.revoked_at = '' AND s.expires_at > ?) AS active_sessions
        FROM users u
        ORDER BY u.username ASC
        """,
        (now,),
    ).fetchall()
    return [
        {
            "username": r["username"],
            "display_name": r["display_name"],
            "role": r["role"],
            "is_active": bool(r["is_active"]),
            "revoked_at": r["revoked_at"],
            "active_sessions": r["active_sessions"],
        }
        for r in rows
    ]


def record_audit(conn, actor_username, actor_role, action, target_type="", target_id="", status_code=200, detail=None):
    conn.execute(
        """
        INSERT INTO audit_logs (ts, actor_username, actor_role, action, target_type, target_id, status_code, detail_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            utc_now(),
            (actor_username or "anonymous").strip(),
            (actor_role or "anonymous").strip(),
            (action or "").strip(),
            (target_type or "").strip(),
            str(target_id or "").strip(),
            int(status_code),
            json.dumps(detail or {}, ensure_ascii=False),
        ),
    )


def list_audit_logs(conn, limit=100):
    rows = conn.execute(
        "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",
        (max(1, min(500, int(limit))),),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "ts": r["ts"],
            "actor_username": r["actor_username"],
            "actor_role": r["actor_role"],
            "action": r["action"],
            "target_type": r["target_type"],
            "target_id": r["target_id"],
            "status_code": r["status_code"],
            "detail": json.loads(r["detail_json"] or "{}"),
        }
        for r in rows
    ]

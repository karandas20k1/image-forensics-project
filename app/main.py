import hashlib
import html
import json
import sqlite3
import uuid
from contextvars import ContextVar
from app.auth import (
    SESSION_COOKIE, create_account, delete_session, get_account_for_token,
    new_session, verify_password,
)
from app.services.ocr_analysis import (
    OCRAnalysisError,
    compare_image_texts,
    extract_text,
)
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.services.image_comparison import (
    ImageComparisonError,
    create_comparison,
)
from app.services.duplicate_detection import (
    DuplicateDetectionError,
    find_duplicate_candidates,
    image_fingerprint,
)
from app.services.image_validation import validate_and_store
from app.services.forensic_signals import compare_file_signals
from app.services.manipulation_ml import analyze_manipulation
from app.services.object_change_detection import analyze_object_changes
from app.services.reference_library import (
    ReferenceLibraryError,
    archive_reference,
    list_references,
    status as reference_library_status,
    upload_reference,
)
from app.services.official_verification import verify_against_official_library
from app.services.official_document_verification import (
    OfficialDocumentVerificationError,
    verify_document_against_official_library,
)


PROJECT_DIR = Path(__file__).resolve().parent.parent
STORAGE_DIR = PROJECT_DIR / "storage"
THUMBNAILS_DIR = STORAGE_DIR / "thumbnails"
ORIGINALS_DIR = STORAGE_DIR / "originals"
COMPARISONS_DIR = STORAGE_DIR / "comparisons"
DATABASE_PATH = STORAGE_DIR / "forensics.sqlite3"
STATIC_DIR = PROJECT_DIR / "frontend" / "static"
REFERENCE_LIBRARY_SESSION_ID = "official-image-library"
REFERENCE_MIME_TYPES = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "TIFF": "image/tiff",
    "BMP": "image/bmp",
}

app = FastAPI(title="Image Forensics Website")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
CURRENT_ACTOR = ContextVar("current_actor", default="Local workspace")


class NewSession(BaseModel):
    name: str = "Untitled analysis"
    module_key: str = "manipulation"


class CompareImagesRequest(BaseModel):
    reference_image_id: str
    comparison_image_id: str


class CompareOCRRequest(BaseModel):
    reference_image_id: str
    comparison_image_id: str
    language: str = "eng"


class OfficialVerificationRequest(BaseModel):
    image_id: str


class OfficialDocumentVerificationRequest(BaseModel):
    image_id: str
    language: str = "eng"


class AccountRequest(BaseModel):
    username: str
    password: str


class AccountHistoryDeleteRequest(BaseModel):
    event_ids: list[str] = []
    delete_all: bool = False


@app.middleware("http")
async def require_signed_in_account(request: Request, call_next):
    path = request.url.path
    if path.startswith("/static/") or path in {"/auth", "/api/auth/register", "/api/auth/login"}:
        return await call_next(request)
    account = get_account_for_token(DATABASE_PATH, request.cookies.get(SESSION_COOKIE))
    request.state.account = account
    CURRENT_ACTOR.set(account["username"] if account else "Unauthenticated")
    if path.startswith("/api/") and not path.startswith("/api/auth/") and not account:
        return JSONResponse({"detail": "Please sign in to continue."}, status_code=401)
    if path == "/admin" and (not account or account["role"] != "admin"):
        return RedirectResponse("/auth", status_code=303)
    if path == "/account" and not account:
        return RedirectResponse("/auth", status_code=303)
    if path.startswith("/module/") and not account:
        return RedirectResponse("/auth", status_code=303)
    if path == "/" and not account:
        return RedirectResponse("/auth", status_code=303)
    if path == "/" and account and account["role"] == "admin":
        return RedirectResponse("/admin", status_code=303)
    if path == "/auth" and account:
        return RedirectResponse("/admin" if account["role"] == "admin" else "/", status_code=303)
    return await call_next(request)


@app.on_event("startup")
def create_database():
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DATABASE_PATH) as database:
        database.execute("PRAGMA foreign_keys = ON")

        database.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                module_key TEXT NOT NULL DEFAULT 'manipulation'
            )
            """
        )

        database.execute(
            """
            CREATE TABLE IF NOT EXISTS images (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                image_format TEXT NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                size_bytes INTEGER NOT NULL,
                uploaded_at TEXT NOT NULL,
                ocr_task TEXT NOT NULL DEFAULT '',
                FOREIGN KEY (session_id)
                    REFERENCES sessions (id)
                    ON DELETE CASCADE
            )
            """
        )

        database.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_events (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                session_name TEXT NOT NULL,
                image_id TEXT,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                details_json TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                event_hash TEXT NOT NULL UNIQUE
            )
            """
        )
        database.execute(
            "CREATE INDEX IF NOT EXISTS audit_events_session ON audit_events(session_id, occurred_at)"
        )
        session_columns = {
            row[1] for row in database.execute("PRAGMA table_info(sessions)").fetchall()
        }
        if "module_key" not in session_columns:
            database.execute(
                "ALTER TABLE sessions ADD COLUMN module_key TEXT NOT NULL DEFAULT 'manipulation'"
            )
        image_columns = {
            row[1] for row in database.execute("PRAGMA table_info(images)").fetchall()
        }
        if "ocr_task" not in image_columns:
            database.execute("ALTER TABLE images ADD COLUMN ocr_task TEXT NOT NULL DEFAULT ''")
        # Older OCR uploads become verification-only records rather than being
        # silently shared with Extract Text and Compare Versions.
        database.execute(
            "UPDATE images SET ocr_task = 'official' WHERE ocr_task = '' AND session_id IN (SELECT id FROM sessions WHERE module_key = 'ocr')"
        )
        database.execute("CREATE TABLE IF NOT EXISTS accounts (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('user','admin')), created_at TEXT NOT NULL)")
        database.execute("CREATE TABLE IF NOT EXISTS account_sessions (token_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES accounts(username) ON DELETE CASCADE, expires_at TEXT NOT NULL)")
        database.execute(
            """
            CREATE TABLE IF NOT EXISTS ocr_review_cases (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                image_id TEXT NOT NULL,
                submitted_name TEXT NOT NULL,
                outcome TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                details_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                reviewed_by TEXT,
                reviewed_at TEXT,
                review_note TEXT NOT NULL DEFAULT ''
            )
            """
        )
        database.execute("CREATE INDEX IF NOT EXISTS ocr_review_cases_status ON ocr_review_cases(status, created_at)")



def _record_audit_event(
    session_id: str,
    event_type: str,
    details: dict | None = None,
    image_id: str | None = None,
    session_name: str | None = None,
) -> dict:
    """Append a hash-linked local activity record for a session."""
    event_id = str(uuid.uuid4())
    occurred_at = datetime.now(timezone.utc).isoformat()
    details_json = json.dumps(details or {}, sort_keys=True, ensure_ascii=False)
    with sqlite3.connect(DATABASE_PATH) as database:
        database.execute("BEGIN IMMEDIATE")
        if session_name is None:
            row = database.execute(
                "SELECT name FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            session_name = row[0] if row else "Deleted session"
        previous = database.execute(
            "SELECT event_hash FROM audit_events WHERE session_id = ? ORDER BY rowid DESC LIMIT 1",
            (session_id,),
        ).fetchone()
        previous_hash = previous[0] if previous else "0" * 64
        event = {
            "id": event_id,
            "session_id": session_id,
            "session_name": session_name,
            "image_id": image_id,
            "event_type": event_type,
            "actor": CURRENT_ACTOR.get(),
            "occurred_at": occurred_at,
            "details": json.loads(details_json),
        }
        canonical = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        event_hash = hashlib.sha256((previous_hash + canonical).encode("utf-8")).hexdigest()
        database.execute(
            """
            INSERT INTO audit_events (
                id, session_id, session_name, image_id, event_type, actor,
                occurred_at, details_json, previous_hash, event_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_id, session_id, session_name, image_id, event_type,
                event["actor"], occurred_at, details_json, previous_hash, event_hash,
            ),
        )
    return {**event, "previous_hash": previous_hash, "event_hash": event_hash}


def _sha256_file(path: Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def _require_stored_image_integrity(
    session_id: str,
    image_id: str,
    image_name: str,
    path: Path,
    expected_hash: str,
) -> str:
    actual_hash = _sha256_file(path)
    if actual_hash != expected_hash:
        _record_audit_event(
            session_id,
            "stored_image_integrity_failure",
            {
                "name": image_name,
                "expected_sha256": expected_hash,
                "actual_sha256": actual_hash,
                "analysis_stopped": True,
            },
            image_id=image_id,
        )
        raise HTTPException(
            status_code=409,
            detail=(
                f"Stored image '{image_name}' is missing or no longer matches its upload SHA-256. "
                "Analysis was stopped to preserve evidence integrity."
            ),
        )
    return actual_hash


@app.get("/auth", response_class=HTMLResponse)
def authentication_page():
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Sign in · Image Forensics</title><link rel="stylesheet" href="/static/css/auth.css?v=1"></head><body><main class="auth-wrap"><section class="auth-card"><p class="eyebrow">IMAGE FORENSICS</p><h1>Welcome back</h1><p class="intro">Sign in to open your workspace, or create a regular user account.</p>
    <div class="auth-switch"><button type="button" data-mode="login">Sign in</button><button type="button" data-mode="register">Create account</button></div>
    <form id="account-form"><label for="username">Email or username</label><input id="username" name="username" autocomplete="username" required minlength="3" maxlength="120"><label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" required minlength="8"><p class="hint" id="password-hint">Use your account credentials.</p><button class="primary" id="submit-button">Sign in</button><p class="message" id="message" role="status"></p></form>
    <p class="hint">Admin accounts are provisioned by the system operator. Public signup always creates a regular user account.</p></section></main><script src="/static/js/auth.js?v=1" defer></script></body></html>"""


@app.post("/api/auth/register")
def register_account(request: AccountRequest, response: Response):
    username = request.username.strip().casefold()
    if len(username) < 3 or len(username) > 120:
        raise HTTPException(status_code=400, detail="Enter a username between 3 and 120 characters.")
    if len(request.password) < 8 or len(request.password) > 256:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    try:
        create_account(DATABASE_PATH, username, request.password, role="user")
    except sqlite3.IntegrityError as error:
        raise HTTPException(status_code=409, detail="That username already has an account.") from error
    token = new_session(DATABASE_PATH, username)
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", max_age=12 * 60 * 60, path="/")
    return {"redirect": "/"}


@app.post("/api/auth/login")
def login_account(request: AccountRequest, response: Response):
    username = request.username.strip().casefold()
    with sqlite3.connect(DATABASE_PATH) as database:
        database.row_factory = sqlite3.Row
        account = database.execute("SELECT username, password_hash, role FROM accounts WHERE username = ?", (username,)).fetchone()
    if not account or not verify_password(request.password, account["password_hash"]):
        raise HTTPException(status_code=401, detail="Username or password is incorrect.")
    token = new_session(DATABASE_PATH, username)
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", max_age=12 * 60 * 60, path="/")
    return {"redirect": "/admin" if account["role"] == "admin" else "/"}


@app.post("/api/auth/logout")
def logout_account(request: Request, response: Response):
    delete_session(DATABASE_PATH, request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"redirect": "/auth"}


@app.get("/admin", response_class=HTMLResponse)
def admin_portal():
    return """<!doctype html>
    <html lang="en"><head>
      <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
      <title>Admin portal · Image Forensics</title>
      <link rel="stylesheet" href="/static/css/admin.css?v=admin-accounts-20261202">
    </head><body class="admin-page"><div class="admin-layout">
      <aside class="admin-sidebar" aria-label="Administrator navigation">
        <a class="sidebar-brand" href="/admin" aria-label="Image Forensics admin overview">
          <span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 24 24"><rect x="3.5" y="4.5" width="17" height="15" rx="3"></rect><circle cx="15.5" cy="9" r="1.8"></circle><path d="m5.5 17 5-5 3.2 3.1 2.2-2.2 2.6 3.1"></path></svg></span>
          <span>Image Forensics<small>ADMIN CONSOLE</small></span>
        </a>
        <p class="sidebar-label">WORKSPACE</p>
        <nav class="admin-nav">
          <a class="is-active" href="#overview"><span aria-hidden="true">⌂</span>Overview</a>
          <a href="#library"><span aria-hidden="true">▧</span>Official image library</a>
          <a href="#administrators"><span aria-hidden="true">＋</span>Administrators</a>
          <a href="#activity-log"><span aria-hidden="true">≡</span>Activity log</a>
        </nav>
        <div class="sidebar-note"><span class="sidebar-note-dot"></span><span>Private administrator workspace</span></div>
      </aside>
      <div class="admin-content">
        <header class="admin-topbar">
          <div class="topbar-context"><span class="topbar-indicator"></span><span>SECURE ADMIN WORKSPACE</span></div>
          <div class="topbar-account"><span class="account-avatar">AD</span><span>Administrator</span><button id="logout" type="button">Sign out</button></div>
        </header>
        <main class="admin-main">
          <section id="overview" class="welcome-row">
            <div><p class="eyebrow">ADMINISTRATION</p><h1>Overview</h1><p class="sub">Manage trusted references, administrator access, and workspace activity.</p></div>
            <button id="add-reference-trigger" class="primary-button" type="button"><span aria-hidden="true">＋</span> Add references</button>
          </section>
          <section id="cloud-banner" class="cloud-banner" aria-live="polite">
            <span class="cloud-icon" aria-hidden="true">✓</span>
            <span class="cloud-copy"><strong id="cloud-banner-title">Checking cloud library…</strong><small id="cloud-banner-message">Checking private storage connection.</small></span>
            <span id="cloud-banner-state" class="cloud-state">Checking</span>
          </section>
          <section class="stats" id="stats" aria-label="Workspace summary"></section>
          <div class="admin-dashboard-grid">
            <section id="library" class="panel library-panel">
              <div class="panel-heading"><div><p class="eyebrow">TRUSTED REFERENCES</p><h2>Official image library</h2><p>Private photos and document scans used only for server-side verification.</p></div><span id="library-status" class="library-status">Checking cloud connection…</span></div>
              <form id="reference-upload-form" class="reference-upload-form">
                <label for="reference-image-files">Add official photos or document images<input id="reference-image-files" type="file" accept=".jpg,.jpeg,.png,.webp,.tif,.tiff,.bmp" multiple required></label>
                <button id="reference-upload-button" type="submit">Upload to library</button>
              </form>
              <p id="library-message" role="status"></p>
              <div class="library-toolbar"><label class="reference-search"><span aria-hidden="true">⌕</span><input id="reference-search" type="search" placeholder="Search reference images…" autocomplete="off"></label><span id="reference-count" class="reference-count">Loading…</span></div>
              <div id="reference-images" class="reference-images" aria-live="polite"><p class="library-empty">Loading official references…</p></div>
            </section>
            <section id="administrators" class="panel admin-account-panel">
              <div class="panel-heading"><div><p class="eyebrow">ACCESS MANAGEMENT</p><h2>Create administrator</h2><p>Add a separate administrator login. The password is stored as a secure hash.</p></div></div>
              <form id="admin-account-form" class="admin-account-form">
                <label for="new-admin-username">Username or email
                  <input id="new-admin-username" name="username" type="text" autocomplete="off" minlength="3" maxlength="120" required>
                </label>
                <label for="new-admin-password">Password
                  <input id="new-admin-password" name="password" type="password" autocomplete="new-password" minlength="10" maxlength="256" required>
                </label>
                <label for="confirm-admin-password">Confirm password
                  <input id="confirm-admin-password" name="confirm-password" type="password" autocomplete="new-password" minlength="10" maxlength="256" required>
                </label>
                <button id="create-admin-button" class="primary-button" type="submit">Create admin account</button>
                <p id="admin-account-message" role="status" aria-live="polite"></p>
              </form>
            </section>
            <section id="activity-log" class="panel activity-panel">
              <div class="panel-heading"><div><p class="eyebrow">AUDIT TRAIL</p><h2>Recent activity</h2><p>Latest recorded workspace actions.</p></div></div>
              <div class="table-wrap"><table><thead><tr><th>When</th><th>Action</th><th>Case</th><th>Actor</th></tr></thead><tbody id="activity"></tbody></table></div>
            </section>
          </div>
          <p id="message" role="status"></p>
        </main>
      </div>
    </div><script src="/static/js/admin.js?v=admin-accounts-20261202" defer></script></body></html>"""


@app.get("/account", response_class=HTMLResponse)
def account_page(request: Request):
    account = request.state.account
    username = html.escape(account["username"])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>My account · Image Forensics</title><link rel="stylesheet" href="/static/css/account.css?v=2"></head><body><main class="account-shell"><header><a href="/" class="back-link">← Back to workspace</a><button id="account-sign-out">Sign out</button></header><section class="account-card"><p class="eyebrow">MY ACCOUNT</p><h1>Activity history</h1><p>Signed in as <strong>{username}</strong>. Select entries to remove them from your account history.</p><div class="history-actions"><label class="select-all"><input id="select-all-history" type="checkbox"> Select all</label><span id="selected-history-count">0 selected</span><button id="delete-selected-history" class="danger-button" type="button" disabled>Delete selected</button><button id="delete-all-history" class="danger-button" type="button">Delete all history</button></div><p id="history-message" role="status"></p><div id="account-history" aria-live="polite"><p>Loading your history…</p></div></section></main><script src="/static/js/account.js?v=2" defer></script></body></html>"""


@app.get("/api/account/history")
def account_history(request: Request):
    username = request.state.account["username"]
    with sqlite3.connect(DATABASE_PATH) as database:
        database.row_factory = sqlite3.Row
        rows = database.execute(
            "SELECT id,event_type,session_name,occurred_at,details_json FROM audit_events WHERE actor=? ORDER BY occurred_at DESC LIMIT 100",
            (username,),
        ).fetchall()
    events = []
    for row in rows:
        events.append({"id": row["id"], "event_type": row["event_type"], "session_name": row["session_name"], "occurred_at": row["occurred_at"], "details": json.loads(row["details_json"])})
    return {"username": username, "events": events}


@app.post("/api/account/history/delete")
def delete_account_history(request: Request, payload: AccountHistoryDeleteRequest):
    """Remove selected local activity entries owned by the signed-in account."""
    username = request.state.account["username"]
    event_ids = list(dict.fromkeys(item for item in payload.event_ids if item.strip()))
    if not payload.delete_all and not event_ids:
        raise HTTPException(status_code=400, detail="Select one or more history entries to delete.")
    if len(event_ids) > 100:
        raise HTTPException(status_code=400, detail="Delete up to 100 history entries at a time.")

    with sqlite3.connect(DATABASE_PATH) as database:
        if payload.delete_all:
            cursor = database.execute("DELETE FROM audit_events WHERE actor = ?", (username,))
        else:
            placeholders = ",".join("?" for _ in event_ids)
            cursor = database.execute(
                f"DELETE FROM audit_events WHERE actor = ? AND id IN ({placeholders})",
                (username, *event_ids),
            )
    return {"deleted": cursor.rowcount}


@app.get("/api/admin/overview")
def admin_overview(request: Request):
    _require_admin(request)
    with sqlite3.connect(DATABASE_PATH) as database:
        sessions, images, events = (
            database.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
            database.execute("SELECT COUNT(*) FROM images").fetchone()[0],
            database.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0],
        )
        recent = database.execute("SELECT occurred_at,event_type,session_name,actor FROM audit_events ORDER BY occurred_at DESC LIMIT 12").fetchall()
    return {"stats": {"sessions": sessions, "images": images, "audit_events": events}, "activity": [dict(zip(("occurred_at", "event_type", "session_name", "actor"), row)) for row in recent]}


@app.get("/api/admin/ocr-review-queue")
def get_ocr_review_queue(request: Request):
    _require_admin(request)
    with sqlite3.connect(DATABASE_PATH) as database:
        database.row_factory = sqlite3.Row
        rows = database.execute(
            "SELECT id, submitted_name, outcome, status, details_json, created_at, reviewed_by, reviewed_at, review_note FROM ocr_review_cases ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, created_at DESC LIMIT 100"
        ).fetchall()
    return {"cases": [{**dict(row), "details": json.loads(row["details_json"])} for row in rows]}


@app.post("/api/admin/ocr-review-queue/{case_id}")
def decide_ocr_review_case(case_id: str, request: Request, payload: dict):
    _require_admin(request)
    decision = str(payload.get("decision", "")).strip().lower()
    note = str(payload.get("note", "")).strip()[:500]
    if decision not in {"approved", "rejected", "escalated"}:
        raise HTTPException(status_code=400, detail="Choose Approved, Rejected, or Escalated.")
    with sqlite3.connect(DATABASE_PATH) as database:
        cursor = database.execute(
            "UPDATE ocr_review_cases SET status=?, reviewed_by=?, reviewed_at=?, review_note=? WHERE id=?",
            (decision, request.state.account["username"], datetime.now(timezone.utc).isoformat(), note, case_id),
        )
    if not cursor.rowcount:
        raise HTTPException(status_code=404, detail="Review case not found.")
    return {"updated": True}


def _require_admin(request: Request) -> None:
    account = getattr(request.state, "account", None)
    if not account or account["role"] != "admin":
        raise HTTPException(status_code=403, detail="Administrator access is required.")


@app.post("/api/admin/accounts", status_code=201)
def create_administrator_account(payload: AccountRequest, request: Request):
    _require_admin(request)
    username = payload.username.strip().casefold()
    if not 3 <= len(username) <= 120:
        raise HTTPException(status_code=400, detail="Username must be between 3 and 120 characters.")
    if not 10 <= len(payload.password) <= 256:
        raise HTTPException(status_code=400, detail="Password must be between 10 and 256 characters.")
    try:
        create_account(DATABASE_PATH, username, payload.password, role="admin")
    except sqlite3.IntegrityError as error:
        raise HTTPException(status_code=409, detail="An account with that username already exists.") from error
    _record_audit_event(
        REFERENCE_LIBRARY_SESSION_ID,
        "administrator_account_created",
        {"username": username},
        session_name="Administrator accounts",
    )
    return {"created": True, "username": username}


@app.get("/api/admin/reference-library")
def get_reference_library(request: Request):
    _require_admin(request)
    cloud_status = reference_library_status()
    if not cloud_status["ready"]:
        return {"cloud": cloud_status, "images": []}
    try:
        images = list_references()
    except ReferenceLibraryError as error:
        return {"cloud": {**cloud_status, "ready": False, "message": str(error)}, "images": []}
    return {"cloud": cloud_status, "images": images}


@app.post("/api/admin/reference-images", status_code=201)
async def upload_reference_images(
    request: Request,
    files: list[UploadFile] = File(...),
):
    _require_admin(request)
    if not reference_library_status()["ready"]:
        raise HTTPException(
            status_code=503,
            detail="Cloud library is not configured. Complete the Supabase setup first.",
        )
    if not files:
        raise HTTPException(status_code=400, detail="Choose at least one image to upload.")
    if len(files) > 20:
        raise HTTPException(status_code=413, detail="Upload up to 20 official images at a time.")

    uploaded_records = []
    for upload in files:
        image = await validate_and_store(upload)
        created_at = datetime.now(timezone.utc).isoformat()
        record = {
            "id": image["id"],
            "original_name": image["original_name"],
            "storage_path": f"references/{created_at[:7]}/{image['stored_name']}",
            "sha256": image["sha256"],
            "perceptual_hash": image_fingerprint(ORIGINALS_DIR / image["stored_name"]),
            "image_format": image["image_format"],
            "width": image["width"],
            "height": image["height"],
            "size_bytes": image["size_bytes"],
            "uploaded_by": request.state.account["username"],
            "created_at": created_at,
            "status": "active",
            "mime_type": REFERENCE_MIME_TYPES[image["image_format"]],
        }
        try:
            upload_reference(record, ORIGINALS_DIR / image["stored_name"])
        except ReferenceLibraryError as error:
            remove_image_files([(image["id"], image["stored_name"])])
            raise HTTPException(status_code=502, detail=str(error)) from error
        uploaded_records.append({key: value for key, value in record.items() if key != "mime_type"})
        _record_audit_event(
            REFERENCE_LIBRARY_SESSION_ID,
            "official_image_uploaded",
            {
                "name": image["original_name"],
                "sha256": image["sha256"],
                "cloud_storage_path": record["storage_path"],
            },
            image_id=image["id"],
            session_name="Official image library",
        )
    return {"uploaded": uploaded_records}


@app.post("/api/admin/reference-images/{reference_id}/archive")
def archive_reference_image(reference_id: str, request: Request):
    _require_admin(request)
    try:
        reference_id = str(uuid.UUID(reference_id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Official image was not found.") from error
    archived_at = datetime.now(timezone.utc).isoformat()
    try:
        archive_reference(reference_id, archived_at)
    except ReferenceLibraryError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    _record_audit_event(
        REFERENCE_LIBRARY_SESSION_ID,
        "official_image_archived",
        {"reference_image_id": reference_id, "archived_at": archived_at},
        image_id=reference_id,
        session_name="Official image library",
    )
    return {"archived": True, "id": reference_id}


@app.get("/api/admin/reference-images/{reference_id}/thumbnail")
def get_reference_image_thumbnail(reference_id: str, request: Request):
    _require_admin(request)
    try:
        reference_id = str(uuid.UUID(reference_id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Official image thumbnail was not found.") from error
    thumbnail_path = THUMBNAILS_DIR / f"{reference_id}.jpg"
    if not thumbnail_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="This local preview is unavailable. The official original remains in the private cloud library.",
        )
    return FileResponse(thumbnail_path, media_type="image/jpeg")


def render_module_workspace(initial_module: str):
    return """
    <!doctype html>
    <html lang="en">
      <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Image Forensics</title>
        <link rel="stylesheet" href="/static/css/styles.css?v=larger-verification-result-20261203">

        
        
      </head>

      <body>
        <header class="app-header">
          <div class="app-brand">
            <h1>IMAGE FORGERY DETECTION</h1>
            <p>MULTI-IMAGE ANALYSIS AND COMPARISON</p>
          </div>
          <section class="command-session-panel header-session-controls" data-command-session-panel hidden aria-label="Session controls">
            <label class="current-session-picker" for="upload-session">Current session
              <select id="upload-session" required><option value="">Select a session</option></select>
            </label>
            <details class="new-session-menu">
              <summary>New session</summary>
              <form id="session-form" class="session-create-form">
                <label for="session-name">Session name
                  <input id="session-name" name="session-name" type="text" maxlength="120" placeholder="For example: Site inspection" required>
                </label>
                <button type="submit">Create session</button>
              </form>
            </details>
            <details class="session-actions-menu">
              <summary>Manage</summary>
              <button id="delete-active-session-button" class="delete-button" type="button" disabled>Delete current session</button>
            </details>
            <p id="message" role="status"></p>
          </section>
        </header>

        <main class="dashboard-shell">
          <div class="dashboard-content">
            <section class="module-heading">
              <span class="module-heading-icon" aria-hidden="true"><svg viewBox="0 0 48 48"><rect x="5" y="7" width="38" height="34" rx="6"></rect><circle cx="32" cy="17" r="4"></circle><path d="m9 35 11-12 8 8 5-5 6 9"></path></svg></span>
              <div><h1 id="module-title">Manipulation Detection</h1><p id="module-description">Compare selected collection images with a reference and review visible changes and file clues.</p></div><span id="module-private-badge" class="module-private-badge" hidden>▣&nbsp; Private / Secure</span>
            </section>

            <section id="workspace-panel" class="workspace-panel">
              <div class="module-workspace-layout">
                <aside class="command-rail" aria-label="Analysis workflow">
                  <p class="command-rail-kicker">WORKFLOW</p>
                  <h2>Evidence flow</h2>
                  <p class="command-rail-intro">Complete each step to prepare a focused analysis.</p>
                  <ol class="command-steps">
                    <li><span>01</span><div><strong>Upload</strong><small>Add your source images</small></div></li>
                    <li data-command-reference-step><span>02</span><div><strong>Reference</strong><small>Choose the baseline image</small></div></li>
                    <li><span>03</span><div><strong id="command-select-label">Select</strong><small id="command-select-note">Choose images to review</small></div></li>
                    <li><span>04</span><div><strong id="command-action-label">Analyse</strong><small id="command-action-note">Run the selected check</small></div></li>
                  </ol>
                  <div class="command-rail-tip"><p>Results are review guidance, not final proof.</p></div>
                </aside>
                <div class="command-canvas">
                <div class="setup-toolbar">
                <section class="dashboard-card upload-card">
                    <h2>Upload images</h2>
                    <p class="card-description">Add image files to your collection.</p>
                  <form id="upload-form">
                    <label for="image-files" class="upload-dropzone">
                      <span class="dropzone-prompt">Drag and drop image files here</span>
                      <span class="dropzone-or">or</span>
                      <span class="dropzone-choose">Browse images</span>
                      <input id="image-files" type="file" accept=".jpg,.jpeg,.png,.webp,.tif,.tiff,.bmp" multiple required>
                    </label>
                    <p id="selected-files">No images selected yet.</p>
                    <button type="submit">Upload selected images</button>
                  </form>
                  <p id="upload-message" role="status"></p>
                </section>

                <section class="dashboard-card reference-card">
                  <div class="reference-card-heading">
                    <div><h2>Reference image</h2><p class="card-description">Baseline for pairwise comparison.</p></div>
                    <span class="optional-badge">OPTIONAL</span>
                  </div>
                  <div class="reference-preview-row">
                    <img id="reference-preview" alt="Selected reference image preview" hidden>
                    <p id="reference-preview-caption">Choose a session and upload images.</p>
                  </div>
                  <label for="reference-image">
                    Choose reference
                    <select id="reference-image" required></select>
                  </label>
                  <button id="confirm-reference-button" type="button">Confirm reference</button>
                  <p id="reference-confirmation-message" role="status">Choose a reference image, then confirm it before comparing.</p>
                </section>
                </div>

                <section class="dashboard-card collection-card">
                  <div class="collection-card-header">
                    <div><h2>Image collection</h2><p class="card-description" id="collection-description">Choose images to compare with the reference.</p></div>
                    <details class="collection-actions-menu">
                      <summary aria-label="Collection actions">Actions</summary>
                      <button id="delete-collection-button" class="delete-button" type="button" disabled>Delete collection</button>
                    </details>
                  </div>
                  <div id="uploaded-images" class="collection-grid"></div>
                </section>
                <div class="workspace-start-actions">
                  <div class="workspace-action-copy">
                    <p id="selected-comparison-count" aria-live="polite">No images selected for comparison.</p>
                    <small>Review results are guidance, not proof of manipulation.</small>
                  </div>
                  <button id="compare-selected-button" class="module-start-button" data-start-module="manipulation" type="button" disabled>Run analysis</button>
                  <button id="find-duplicates-button" class="module-start-button" data-start-module="duplicates" type="button" disabled>Verify selected image</button>
                </div>
                </div>
              </div>
            </section>

            <div class="analysis-grid">
              <section class="panel" id="comparison-panel" hidden>
                <div class="comparison-panel-heading"><div><h2>Findings and results</h2></div></div>
                <p id="comparison-message" role="status"></p>
                <div id="comparison-empty-state" class="results-empty-state"><strong>Run an analysis to see findings here.</strong></div>
                <section id="comparison-summary" class="comparison-summary" hidden aria-live="polite">
                  <div><span>Review status</span><strong id="comparison-summary-title"></strong></div>
                  <div><span>Images completed</span><strong id="comparison-summary-count"></strong></div>
                  <p id="comparison-summary-note"></p>
                </section>
                <div id="batch-comparison-results"></div>
              </section>
            </div>

            <section id="module-duplicates" class="module-view" data-module-view="duplicates" hidden>
            <section class="panel" id="duplicate-panel" hidden>
              <h2>Duplicate Detection</h2>
              <p>Verify one submitted image against the institution's private official image library. Official reference images are never shown or downloaded to users.</p>
              <p id="duplicate-message" role="status"></p>
              <div id="duplicate-results"></div>
            </section>
            </section>

            <section id="module-ocr" class="module-view" data-module-view="ocr" hidden>
              <section class="ocr-evidence-desk" aria-label="OCR evidence desk">
                <div class="ocr-workbench">
                  <select id="ocr-session-select" hidden aria-hidden="true" tabindex="-1"></select>
                  <div class="ocr-tabs" role="tablist" aria-label="OCR tasks">
                    <button type="button" class="ocr-tab is-active" data-ocr-tab="official" role="tab" aria-selected="true">Verify official record</button>
                    <button type="button" class="ocr-tab" data-ocr-tab="extract" role="tab" aria-selected="false">Extract text</button>
                    <button type="button" class="ocr-tab" data-ocr-tab="compare" role="tab" aria-selected="false">Compare versions</button>
                  </div>
                  <section class="ocr-task-panel" id="ocr-official-panel" data-ocr-task="official" hidden>
                    <div class="ocr-task-heading"><h2>Verify official record</h2></div>
                    <form class="ocr-task-upload-form" data-ocr-upload-task="official"><label>Upload document<input class="ocr-task-file" type="file" accept=".jpg,.jpeg,.png,.webp,.tif,.tiff,.bmp" required></label><button type="submit">Upload document</button></form><p class="ocr-task-upload-message" role="status"></p>
                    <form id="ocr-official-form"><label for="ocr-official-image">Submitted document<select id="ocr-official-image" required></select></label><label for="ocr-official-language">Language<select id="ocr-official-language"><option value="eng">English</option><option value="hin">Hindi</option><option value="asm">Assamese</option></select></label><button id="ocr-official-button" type="submit">Verify official document</button></form><p id="ocr-official-message" role="status"></p>
                    <aside class="document-intelligence"><div><h3>Document intelligence</h3><span class="intelligence-ready">Ready</span></div><div class="intelligence-confidence"><span>OCR confidence</span><strong id="ocr-intelligence-confidence">—</strong><i><b id="ocr-intelligence-bar"></b></i></div></aside>
                  </section>
                  <section class="ocr-task-panel" id="ocr-panel" data-ocr-task="extract" hidden>
                    <div class="ocr-task-heading"><h2>Extract text</h2><p>Read text from a document image and identify words that need checking.</p></div>
                    <form class="ocr-task-upload-form" data-ocr-upload-task="extract"><label>Upload document<input class="ocr-task-file" type="file" accept=".jpg,.jpeg,.png,.webp,.tif,.tiff,.bmp" required></label><button type="submit">Upload document</button></form><p class="ocr-task-upload-message" role="status"></p>
                    <form id="ocr-form"><label for="ocr-image">Choose image<select id="ocr-image" required></select></label><label for="ocr-language">Language<select id="ocr-language"><option value="eng">English</option><option value="hin">Hindi</option><option value="asm">Assamese</option></select></label><button id="ocr-button" type="submit">Extract text</button></form><p id="ocr-message" role="status"></p>
                  </section>
                  <section class="ocr-task-panel" id="ocr-compare-panel" data-ocr-task="compare" hidden>
                    <div class="ocr-task-heading"><h2>Compare versions</h2><p>Compare recognized text word by word. Recognition errors can appear as differences.</p></div>
                    <form class="ocr-task-upload-form" data-ocr-upload-task="compare"><label>Upload document<input class="ocr-task-file" type="file" accept=".jpg,.jpeg,.png,.webp,.tif,.tiff,.bmp" multiple required></label><button type="submit">Upload document</button></form><p class="ocr-task-upload-message" role="status"></p>
                    <form id="ocr-compare-form"><label for="ocr-reference-image">Reference image<select id="ocr-reference-image" required></select></label><label for="ocr-comparison-image">Image to compare<select id="ocr-comparison-image" required></select></label><label for="ocr-compare-language">Language<select id="ocr-compare-language"><option value="eng">English</option><option value="hin">Hindi</option><option value="asm">Assamese</option></select></label><button id="ocr-compare-button" type="submit">Compare extracted text</button></form><p id="ocr-compare-message" role="status"></p>
                  </section>
                </div>
                <section class="ocr-results-drawer"><button id="ocr-results-toggle" type="button" aria-expanded="true">Results</button><div id="ocr-results-content"><p id="ocr-results-empty" class="ocr-results-empty">Run a task to view the result.</p>
                <div id="ocr-official-results" hidden></div>
                <div id="ocr-results" hidden>
                  <div class="ocr-result-confidence" role="note">
                    <div><span>Average OCR confidence</span><strong id="ocr-confidence-score">—</strong></div>
                    <p id="ocr-confidence"></p>
                  </div>
                  <section class="ocr-result-section">
                    <h3>Extracted text</h3>
                    <pre id="ocr-text" class="ocr-text"></pre>
                  </section>
                  <section class="ocr-result-section">
                    <h3>Words to review</h3>
                    <p id="ocr-uncertain-words" class="ocr-review-words"></p>
                  </section>
                </div>
                <div id="ocr-compare-results" hidden><p id="ocr-compare-note"></p><div id="ocr-change-list"></div><div class="ocr-full-texts"><div><h3>Reference text</h3><pre id="ocr-reference-text" class="ocr-text"></pre></div><div><h3>Compared image text</h3><pre id="ocr-comparison-text" class="ocr-text"></pre></div></div></div>
                </div></section>
              </section>
            </section>

            <section id="sessions" class="panel" hidden aria-hidden="true">
              <h2>Your sessions</h2><div id="session-list"></div>
            </section>

          </div>
        </main>

      <script src="/static/js/app.js?v=field-difference-text-20261203" defer></script>
      </body>
    </html>
    """.replace("<body>", f'<body data-initial-module="{initial_module}">')


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    username = html.escape(request.state.account["username"])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Image Forgery Detection</title><link rel="stylesheet" href="/static/css/landing.css?v=teal-amber-1"></head><body class="landing-page"><header class="landing-header"><div><h1>IMAGE FORGERY DETECTION</h1><p class="header-subtitle">Multi-image analysis and comparison</p></div><span class="header-accent" aria-hidden="true"></span></header><main class="landing-main"><section class="welcome-block"><p class="eyebrow">ANALYSIS WORKSPACE</p><h2>Choose a module</h2><p>Open a focused workspace for the task you need to complete.</p></section><section class="module-cards" aria-label="Analysis modules"><a class="module-card manipulation-card" href="/module/manipulation"><span class="card-icon" aria-hidden="true"><svg viewBox="0 0 48 48"><rect x="5" y="7" width="30" height="27" rx="4"/><circle cx="27" cy="16" r="3"/><path d="m9 29 8-9 6 6 4-4 6 7"/><circle cx="34" cy="34" r="9"/><path d="m40.5 40.5 5 5"/></svg></span><span class="card-kicker">IMAGE INTEGRITY</span><h3>Manipulation Detection</h3><p>Review possible edits, removed objects, and visual changes.</p><span class="card-action">Open module <span aria-hidden="true">→</span></span></a><a class="module-card duplicate-card" href="/module/duplicates"><span class="card-icon" aria-hidden="true"><svg viewBox="0 0 48 48"><rect x="5" y="7" width="28" height="24" rx="3"/><rect x="15" y="17" width="28" height="24" rx="3"/><path d="m9 26 7-8 6 6 4-4 5 6"/></svg></span><span class="card-kicker">COLLECTION REVIEW</span><h3>Duplicate Detection</h3><p>Find exact copies, reused photos, and photos that may show a similar scene.</p><span class="card-action">Open module <span aria-hidden="true">→</span></span></a><a class="module-card ocr-card" href="/module/ocr"><span class="card-icon" aria-hidden="true"><svg viewBox="0 0 48 48"><path d="M10 4h19l10 10v30H10z"/><path d="M29 4v11h10M16 24h17M16 30h17M16 36h12"/><text x="16" y="21">OCR</text></svg></span><span class="card-kicker">TEXT REVIEW</span><h3>OCR &amp; Document Comparison</h3><p>Extract text from images and compare document versions.</p><span class="card-action">Open module <span aria-hidden="true">→</span></span></a></section><footer class="landing-account"><a href="/account" class="account-link"><span class="avatar" aria-hidden="true"><svg viewBox="0 0 24 24"><circle cx="12" cy="7.5" r="4.4"/><path d="M2.5 21c.6-5.1 4.3-8 9.5-8s8.9 2.9 9.5 8z"/></svg></span><span class="account-name">{username}<small>My account · Activity history</small></span></a><button id="landing-sign-out" type="button"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5M14 16l4-4-4-4m4 4H9"/></svg>Sign out</button></footer></main><script src="/static/js/landing.js?v=1" defer></script></body></html>"""


@app.get("/module/{module_key}", response_class=HTMLResponse)
def module_page(module_key: str):
    if module_key not in {"manipulation", "duplicates", "ocr"}:
        raise HTTPException(status_code=404, detail="Analysis module not found.")
    return render_module_workspace(module_key)


@app.get("/api/sessions")
def list_sessions(module_key: str = "manipulation"):
    if module_key not in {"manipulation", "duplicates", "ocr"}:
        raise HTTPException(status_code=400, detail="Choose a valid analysis module.")
    with sqlite3.connect(DATABASE_PATH) as database:
        database.row_factory = sqlite3.Row
        rows = database.execute(
            """
            SELECT id, name, created_at, module_key
            FROM sessions
            WHERE module_key = ?
            ORDER BY created_at DESC
            """,
            (module_key,),
        ).fetchall()

    return [dict(row) for row in rows]


@app.post("/api/sessions", status_code=201)
def create_session(request: NewSession):
    name = request.name.strip()[:120] or "Untitled analysis"
    if request.module_key not in {"manipulation", "duplicates", "ocr"}:
        raise HTTPException(status_code=400, detail="Choose a valid analysis module.")
    session_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    with sqlite3.connect(DATABASE_PATH) as database:
        database.execute(
            """
            INSERT INTO sessions (id, name, created_at, module_key)
            VALUES (?, ?, ?, ?)
            """,
            (session_id, name, created_at, request.module_key),
        )

    _record_audit_event(
        session_id,
        "session_created",
        {"created_at": created_at, "module_key": request.module_key},
        session_name=name,
    )

    return {
        "id": session_id,
        "name": name,
        "created_at": created_at,
        "module_key": request.module_key,
    }


def remove_image_files(images):
    for image_id, stored_name in images:
        for directory, path in (
            (ORIGINALS_DIR, ORIGINALS_DIR / stored_name),
            (THUMBNAILS_DIR, THUMBNAILS_DIR / f"{image_id}.jpg"),
        ):
            try:
                if path.resolve().parent == directory.resolve():
                    path.unlink(missing_ok=True)
            except OSError:
                # The database entry is the source of truth; an already-missing
                # file should not prevent the session or image from being deleted.
                pass


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str):
    with sqlite3.connect(DATABASE_PATH) as database:
        database.execute("PRAGMA foreign_keys = ON")
        image_rows = database.execute(
            "SELECT id, stored_name, original_name, sha256 FROM images WHERE session_id = ?",
            (session_id,),
        ).fetchall()
        session = database.execute(
            "SELECT id, name FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if session is None:
            raise HTTPException(status_code=404, detail="Analysis session not found.")
        _record_audit_event(
            session_id,
            "session_deleted",
            {
                "images_deleted": len(image_rows),
                "files": [
                    {"name": row[2], "sha256": row[3]}
                    for row in image_rows
                ],
            },
            session_name=session[1],
        )
        database.execute("DELETE FROM sessions WHERE id = ?", (session_id,))

    remove_image_files(image_rows)
    return {"deleted": True, "images_deleted": len(image_rows)}


@app.delete("/api/images/{image_id}")
def delete_image(image_id: str):
    with sqlite3.connect(DATABASE_PATH) as database:
        image = database.execute(
            """SELECT images.id, images.stored_name, images.session_id,
                      images.original_name, images.sha256, sessions.name
               FROM images JOIN sessions ON sessions.id = images.session_id
               WHERE images.id = ?""",
            (image_id,),
        ).fetchone()
        if image is None:
            raise HTTPException(status_code=404, detail="Image not found.")
        _record_audit_event(
            image[2],
            "image_deleted",
            {"name": image[3], "sha256": image[4]},
            image_id=image_id,
            session_name=image[5],
        )
        database.execute("DELETE FROM images WHERE id = ?", (image_id,))

    remove_image_files([(image[0], image[1])])
    return {"deleted": True, "image_id": image_id}


@app.delete("/api/sessions/{session_id}/images")
def delete_session_images(session_id: str):
    with sqlite3.connect(DATABASE_PATH) as database:
        rows = database.execute(
            "SELECT id, stored_name, original_name, sha256 FROM images WHERE session_id = ?",
            (session_id,),
        ).fetchall()
        session = database.execute(
            "SELECT id, name FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if session is None:
            raise HTTPException(status_code=404, detail="Analysis session not found.")
        _record_audit_event(
            session_id,
            "image_collection_deleted",
            {
                "images_deleted": len(rows),
                "files": [{"name": row[2], "sha256": row[3]} for row in rows],
            },
            session_name=session[1],
        )
        database.execute("DELETE FROM images WHERE session_id = ?", (session_id,))

    remove_image_files([(row[0], row[1]) for row in rows])
    return {"deleted": True, "images_deleted": len(rows)}


@app.post("/api/sessions/{session_id}/images", status_code=201)
async def upload_images(
    session_id: str,
    files: list[UploadFile] = File(...),
    ocr_task: str = "",
):
    if ocr_task not in {"", "official", "extract", "compare"}:
        raise HTTPException(status_code=400, detail="Choose a valid OCR task.")
    with sqlite3.connect(DATABASE_PATH) as database:
        database.execute("PRAGMA foreign_keys = ON")

        session = database.execute(
            "SELECT id FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()

        if session is None:
            raise HTTPException(
                status_code=404,
                detail="Analysis session not found.",
            )

        current_count = database.execute(
            "SELECT COUNT(*) FROM images WHERE session_id = ?",
            (session_id,),
        ).fetchone()[0]

    if current_count + len(files) > 50:
        raise HTTPException(
            status_code=413,
            detail="A session can contain at most 50 images.",
        )

    saved_images = []

    for upload in files:
        image = await validate_and_store(upload)
        uploaded_at = datetime.now(timezone.utc).isoformat()

        with sqlite3.connect(DATABASE_PATH) as database:
            database.execute("PRAGMA foreign_keys = ON")
            database.execute(
                """
                INSERT INTO images (
                    id,
                    session_id,
                    original_name,
                    stored_name,
                    sha256,
                    image_format,
                    width,
                    height,
                    size_bytes,
                    uploaded_at,
                    ocr_task
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    image["id"],
                    session_id,
                    image["original_name"],
                    image["stored_name"],
                    image["sha256"],
                    image["image_format"],
                    image["width"],
                    image["height"],
                    image["size_bytes"],
                    uploaded_at,
                    ocr_task,
                ),
            )

        saved_images.append({
            **image,
            "session_id": session_id,
            "uploaded_at": uploaded_at,
        })
        _record_audit_event(
            session_id,
            "image_uploaded",
            {
                "name": image["original_name"],
                "sha256": image["sha256"],
                "format": image["image_format"],
                "width": image["width"],
                "height": image["height"],
                "size_bytes": image["size_bytes"],
                "uploaded_at": uploaded_at,
                "ocr_task": ocr_task or None,
            },
            image_id=image["id"],
        )

    return saved_images


@app.get("/api/sessions/{session_id}/images")
def list_session_images(session_id: str, ocr_task: str | None = None):
    if ocr_task not in {None, "official", "extract", "compare"}:
        raise HTTPException(status_code=400, detail="Choose a valid OCR task.")
    with sqlite3.connect(DATABASE_PATH) as database:
        database.row_factory = sqlite3.Row

        session = database.execute(
            "SELECT id FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()

        if session is None:
            raise HTTPException(
                status_code=404,
                detail="Analysis session not found.",
            )

        rows = database.execute(
            """
            SELECT
                id,
                original_name,
                sha256,
                image_format,
                width,
                height,
                size_bytes,
                uploaded_at,
                ocr_task
            FROM images
            WHERE session_id = ? AND (? IS NULL OR ocr_task = ?)
            ORDER BY uploaded_at DESC
            """,
            (session_id, ocr_task, ocr_task),
        ).fetchall()

    return [dict(row) for row in rows]


def _read_session_audit(session_id: str) -> dict:
    with sqlite3.connect(DATABASE_PATH) as database:
        database.row_factory = sqlite3.Row
        session = database.execute(
            "SELECT id, name, created_at FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if session is None:
            raise HTTPException(status_code=404, detail="Analysis session not found.")
        rows = database.execute(
            "SELECT * FROM audit_events WHERE session_id = ? ORDER BY rowid",
            (session_id,),
        ).fetchall()

    events = []
    previous_hash = "0" * 64
    chain_valid = True
    for row in rows:
        event = {
            "id": row["id"],
            "session_id": row["session_id"],
            "session_name": row["session_name"],
            "image_id": row["image_id"],
            "event_type": row["event_type"],
            "actor": row["actor"],
            "occurred_at": row["occurred_at"],
            "details": json.loads(row["details_json"]),
        }
        canonical = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        computed_hash = hashlib.sha256((row["previous_hash"] + canonical).encode("utf-8")).hexdigest()
        if row["previous_hash"] != previous_hash or computed_hash != row["event_hash"]:
            chain_valid = False
        previous_hash = row["event_hash"]
        events.append({
            **event,
            "previous_hash": row["previous_hash"],
            "event_hash": row["event_hash"],
        })
    return {
        "session": dict(session),
        "events": events,
        "hash_chain_valid": chain_valid,
        "chain_head": previous_hash,
    }


@app.get("/api/sessions/{session_id}/audit")
def get_session_audit(session_id: str):
    return _read_session_audit(session_id)


@app.get("/api/sessions/{session_id}/report")
def download_session_report(session_id: str):
    audit = _read_session_audit(session_id)
    with sqlite3.connect(DATABASE_PATH) as database:
        database.row_factory = sqlite3.Row
        images = database.execute(
            """
            SELECT id, original_name, sha256, image_format, width, height, size_bytes, uploaded_at
            FROM images WHERE session_id = ? ORDER BY uploaded_at
            """,
            (session_id,),
        ).fetchall()

    esc = html.escape
    image_rows = "".join(
        "<tr>"
        f"<td>{esc(image['original_name'])}</td>"
        f"<td>{esc(image['image_format'])} · {image['width']} × {image['height']} · {image['size_bytes']} bytes</td>"
        f"<td><code>{esc(image['sha256'])}</code></td>"
        f"<td>{esc(image['uploaded_at'])}</td>"
        "</tr>"
        for image in images
    ) or '<tr><td colspan="4">No images currently stored in this session.</td></tr>'
    event_rows = "".join(
        "<tr>"
        f"<td>{esc(event['occurred_at'])}</td>"
        f"<td>{esc(event['event_type'].replace('_', ' ').title())}</td>"
        f"<td>{esc(json.dumps(event['details'], ensure_ascii=False, sort_keys=True))}</td>"
        f"<td><code>{esc(event['event_hash'])}</code></td>"
        "</tr>"
        for event in audit["events"]
    ) or '<tr><td colspan="4">No activity recorded.</td></tr>'
    chain_label = "Valid for recorded entries" if audit["hash_chain_valid"] else "Integrity check failed"
    created = esc(audit["session"]["created_at"])
    session_name = esc(audit["session"]["name"])
    report = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Case report — {session_name}</title>
    <style>body{{font:15px/1.55 Arial,sans-serif;max-width:1180px;margin:32px auto;padding:0 20px;color:#1b2e49}}h1{{margin-bottom:4px}}h2{{margin-top:30px}}.muted{{color:#62748c}}.notice{{padding:12px 14px;background:#fff8e8;border:1px solid #ecd69e;border-radius:8px}}table{{width:100%;border-collapse:collapse;margin:12px 0 22px}}th,td{{padding:9px;border:1px solid #dce4ee;text-align:left;vertical-align:top}}th{{background:#f2f6fb}}code{{font-size:12px;overflow-wrap:anywhere}}@media print{{body{{margin:0;max-width:none}}}}</style></head><body>
    <h1>Image Forensics — Case Report</h1><p class="muted">Session: {session_name} · Created: {created}</p>
    <p class="notice"><strong>Scope:</strong> This report records files and actions performed in this local workspace. It is a review aid, not a certified forensic examination or a legal conclusion. The local hash-linked activity log can reveal edits to recorded entries, but it is not protected from a person with access to the database and is not independently notarized.</p>
    <h2>Stored images ({len(images)})</h2><table><thead><tr><th>File</th><th>File details</th><th>SHA-256</th><th>Uploaded (UTC)</th></tr></thead><tbody>{image_rows}</tbody></table>
    <h2>Activity log</h2><p>Hash-chain check: <strong>{chain_label}</strong>. Chain head: <code>{esc(audit['chain_head'])}</code></p><table><thead><tr><th>Time (UTC)</th><th>Action</th><th>Recorded details</th><th>Event hash</th></tr></thead><tbody>{event_rows}</tbody></table>
    <h2>Methods and limitations</h2><ul><li>Duplicate Detection: SHA-256 identifies byte-identical files; perceptual fingerprints and ORB feature alignment screen for likely photo reuse and similar scenes. Crops and scene matches are approximate clues that need human review; separate photos of the same place can be grouped for review.</li><li>Image comparison: channel differences use a 20/255 pixel threshold; images may be aligned using ORB features and RANSAC. Alignment and changed regions are approximate and need review.</li><li>OCR: Tesseract text recognition and confidence estimates are not field verification. No external database cross-check was performed.</li><li>Metadata can be absent or changed during ordinary export and sharing.</li></ul>
    <p class="muted">Generated {esc(datetime.now(timezone.utc).isoformat())}. SHA-256 values shown are recorded at upload; files are rechecked before analysis, not when this report is generated. Original uploaded bytes are preserved separately from generated thumbnails and comparison maps while the session remains in storage.</p></body></html>"""
    return HTMLResponse(
        report,
        headers={"Content-Disposition": f'attachment; filename="case-report-{session_id}.html"'},
    )


@app.get("/api/sessions/{session_id}/duplicates")
def check_session_duplicates(session_id: str):
    with sqlite3.connect(DATABASE_PATH) as database:
        database.row_factory = sqlite3.Row
        session = database.execute(
            "SELECT id FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if session is None:
            raise HTTPException(status_code=404, detail="Analysis session not found.")

        images = database.execute(
            """
            SELECT id, original_name, stored_name, sha256, image_format, width, height, size_bytes
            FROM images
            WHERE session_id = ?
            ORDER BY uploaded_at
            """,
            (session_id,),
        ).fetchall()

    if len(images) < 2:
        raise HTTPException(
            status_code=400,
            detail="Upload at least two images before checking for duplicates.",
        )

    verified_hashes = []
    for image in images:
        verified_hashes.append(
            _require_stored_image_integrity(
                session_id,
                image[0],
                image[1],
                ORIGINALS_DIR / image[2],
                image[3],
            )
        )

    try:
        result = find_duplicate_candidates(images, ORIGINALS_DIR)
    except DuplicateDetectionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    _record_audit_event(
        session_id,
        "duplicate_check_completed",
        {
            "method": result["method"],
            "images_checked": result["images_checked"],
            "groups": result["groups"],
            "stored_upload_hashes_verified": verified_hashes,
        },
    )
    return result


@app.post("/api/sessions/{session_id}/verify-official-image")
def verify_official_image(
    session_id: str,
    request: OfficialVerificationRequest,
):
    """Verify a submitted image without exposing private official references."""
    with sqlite3.connect(DATABASE_PATH) as database:
        database.row_factory = sqlite3.Row
        session = database.execute(
            "SELECT id, name FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if session is None:
            raise HTTPException(status_code=404, detail="Analysis session not found.")
        image = database.execute(
            """
            SELECT id, original_name, stored_name, sha256, image_format, width, height
            FROM images WHERE id = ? AND session_id = ?
            """,
            (request.image_id, session_id),
        ).fetchone()

    if image is None:
        raise HTTPException(status_code=404, detail="Choose an uploaded image from this session.")
    if not reference_library_status()["ready"]:
        raise HTTPException(
            status_code=503,
            detail="The official image library is not connected. Ask an administrator to complete cloud setup.",
        )

    _require_stored_image_integrity(
        session_id,
        image["id"],
        image["original_name"],
        ORIGINALS_DIR / image["stored_name"],
        image["sha256"],
    )
    try:
        references = list_references(include_storage_path=True)
    except ReferenceLibraryError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    if not references:
        raise HTTPException(
            status_code=503,
            detail="The official image library does not contain active reference images yet.",
        )

    try:
        result = verify_against_official_library(
            ORIGINALS_DIR / image["stored_name"], references
        )
    except ReferenceLibraryError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except DuplicateDetectionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    _record_audit_event(
        session_id,
        "official_image_verification_completed",
        {
            "submitted_image": image["original_name"],
            "submitted_sha256": image["sha256"],
            "result_category": result["category"],
            "references_checked": result["references_checked"],
            "official_references_remained_private": True,
        },
        image_id=image["id"],
        session_name=session["name"],
    )
    return {
        "submitted_image": {
            "id": image["id"],
            "original_name": image["original_name"],
            "width": image["width"],
            "height": image["height"],
        },
        **result,
    }


@app.post("/api/sessions/{session_id}/compare")
def compare_session_images(session_id: str, request: CompareImagesRequest):
    if request.reference_image_id == request.comparison_image_id:
        raise HTTPException(
            status_code=400,
            detail="Choose two different uploaded images.",
        )

    with sqlite3.connect(DATABASE_PATH) as database:
        session = database.execute(
            "SELECT id FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if session is None:
            raise HTTPException(status_code=404, detail="Analysis session not found.")

        rows = database.execute(
            """
            SELECT id, original_name, stored_name, sha256
            FROM images
            WHERE session_id = ? AND id IN (?, ?)
            """,
            (
                session_id,
                request.reference_image_id,
                request.comparison_image_id,
            ),
        ).fetchall()

    if len(rows) != 2:
        raise HTTPException(
            status_code=404,
            detail="Both selected images must belong to this session.",
        )

    images_by_id = {row[0]: row for row in rows}
    reference_row = images_by_id[request.reference_image_id]
    comparison_row = images_by_id[request.comparison_image_id]
    reference_path = ORIGINALS_DIR / reference_row[2]
    comparison_path = ORIGINALS_DIR / comparison_row[2]
    reference_hash = _require_stored_image_integrity(
        session_id, reference_row[0], reference_row[1], reference_path, reference_row[3]
    )
    comparison_hash = _require_stored_image_integrity(
        session_id, comparison_row[0], comparison_row[1], comparison_path, comparison_row[3]
    )
    comparison_id = str(uuid.uuid4())
    try:
        comparison_details = create_comparison(
            reference_path,
            comparison_path,
            comparison_id,
            COMPARISONS_DIR,
        )
    except ImageComparisonError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    comparison_details.update(
        compare_file_signals(reference_path, comparison_path)
    )
    comparison_details["ml_analysis"] = analyze_manipulation(
        comparison_path,
        comparison_id,
        COMPARISONS_DIR,
    )
    comparison_details["object_change_analysis"] = analyze_object_changes(
        reference_path,
        comparison_path,
    )
    _record_audit_event(
        session_id,
        "image_comparison_completed",
        {
            "comparison_id": comparison_id,
            "reference_image_id": request.reference_image_id,
            "reference_name": reference_row[1],
            "reference_sha256_verified": reference_hash,
            "comparison_image_id": request.comparison_image_id,
            "comparison_name": comparison_row[1],
            "comparison_sha256_verified": comparison_hash,
            "changed_pixel_percent": comparison_details["changed_pixel_percent"],
            "any_change_percent": comparison_details["any_change_percent"],
            "change_regions": comparison_details["change_regions"],
            "alignment_method": comparison_details["alignment_method"],
            "overlap_percent": comparison_details["overlap_percent"],
            "file_checks": comparison_details.get("file_checks", []),
            "ml_analysis": comparison_details.get("ml_analysis", {}),
            "object_change_analysis": comparison_details.get("object_change_analysis", {}),
            "difference_map_sha256": _sha256_file(COMPARISONS_DIR / f"{comparison_id}.png"),
            "overlay_sha256": _sha256_file(COMPARISONS_DIR / f"{comparison_id}_overlay.png"),
        },
    )

    return {
        "comparison_id": comparison_id,
        "reference_image": reference_row[1],
        "comparison_image": comparison_row[1],
        **comparison_details,
    }


@app.get("/api/comparisons/{comparison_id}/difference")
def get_comparison_difference(comparison_id: str):
    try:
        safe_id = str(uuid.UUID(comparison_id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Difference map not found.") from error

    difference_path = COMPARISONS_DIR / f"{safe_id}.png"
    if not difference_path.is_file():
        raise HTTPException(status_code=404, detail="Difference map not found.")

    return FileResponse(difference_path, media_type="image/png")


@app.get("/api/comparisons/{comparison_id}/overlay")
def get_comparison_overlay(comparison_id: str):
    try:
        safe_id = str(uuid.UUID(comparison_id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Comparison overlay not found.") from error

    overlay_path = COMPARISONS_DIR / f"{safe_id}_overlay.png"
    if not overlay_path.is_file():
        raise HTTPException(status_code=404, detail="Comparison overlay not found.")

    return FileResponse(overlay_path, media_type="image/png")


@app.get("/api/comparisons/{comparison_id}/ml-heatmap")
def get_comparison_ml_heatmap(comparison_id: str):
    try:
        safe_id = str(uuid.UUID(comparison_id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Model heatmap not found.") from error

    heatmap_path = COMPARISONS_DIR / f"{safe_id}_ml_heatmap.png"
    if not heatmap_path.is_file():
        raise HTTPException(status_code=404, detail="Model heatmap not found.")
    return FileResponse(heatmap_path, media_type="image/png")


@app.get("/api/comparisons/{comparison_id}/ml-overlay")
def get_comparison_ml_overlay(comparison_id: str):
    try:
        safe_id = str(uuid.UUID(comparison_id))
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Model overlay not found.") from error

    overlay_path = COMPARISONS_DIR / f"{safe_id}_ml_overlay.png"
    if not overlay_path.is_file():
        raise HTTPException(status_code=404, detail="Model overlay not found.")
    return FileResponse(overlay_path, media_type="image/png")


@app.get("/api/images/{image_id}/thumbnail")
def get_image_thumbnail(image_id: str):
    with sqlite3.connect(DATABASE_PATH) as database:
        row = database.execute(
            "SELECT id FROM images WHERE id = ?",
            (image_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Image not found.")

    thumbnail_path = THUMBNAILS_DIR / f"{image_id}.jpg"
    if not thumbnail_path.is_file():
        raise HTTPException(status_code=404, detail="Image thumbnail not found.")

    return FileResponse(thumbnail_path, media_type="image/jpeg")


@app.post("/api/sessions/{session_id}/ocr/verify-official-document")
def verify_official_document(
    session_id: str,
    request: OfficialDocumentVerificationRequest,
):
    """Verify submitted OCR text against private cloud documents only on the server."""
    with sqlite3.connect(DATABASE_PATH) as database:
        row = database.execute(
            "SELECT id, original_name, stored_name, sha256 FROM images WHERE id = ? AND session_id = ? AND ocr_task = 'official'",
            (request.image_id, session_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Choose an uploaded document from this session.")
    if not reference_library_status()["ready"]:
        raise HTTPException(
            status_code=503,
            detail="The official document library is not connected. Ask an administrator to complete cloud setup.",
        )

    image_hash = _require_stored_image_integrity(
        session_id, row[0], row[1], ORIGINALS_DIR / row[2], row[3]
    )
    try:
        references = list_references(include_storage_path=True)
    except ReferenceLibraryError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    if not references:
        raise HTTPException(
            status_code=422,
            detail="No official document images are available. Ask an administrator to add official records first.",
        )
    try:
        result = verify_document_against_official_library(
            ORIGINALS_DIR / row[2], references, request.language
        )
    except OfficialDocumentVerificationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    case_id = str(uuid.uuid4())
    with sqlite3.connect(DATABASE_PATH) as database:
        database.execute(
            "INSERT INTO ocr_review_cases (id, session_id, image_id, submitted_name, outcome, status, details_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                case_id,
                session_id,
                row[0],
                row[1],
                result["outcome"],
                "approved" if result["outcome"] == "verified" else "pending",
                json.dumps({
                    "text_similarity": result["text_similarity"],
                    "field_checks": result["field_checks"],
                    "summary": result["summary"],
                }),
                datetime.now(timezone.utc).isoformat(),
            ),
        )

    _record_audit_event(
        session_id,
        "official_document_verification_completed",
        {
            "submitted_image_id": row[0],
            "submitted_name": row[1],
            "submitted_sha256_verified": image_hash,
            "language": request.language,
            "outcome": result["outcome"],
            "review_case_id": case_id,
            "text_similarity": result["text_similarity"],
            "official_documents_remained_private": True,
        },
        image_id=row[0],
    )
    return result


@app.post("/api/sessions/{session_id}/ocr/compare")
def compare_session_image_text(session_id: str, request: CompareOCRRequest):
    if request.reference_image_id == request.comparison_image_id:
        raise HTTPException(
            status_code=400,
            detail="Choose two different uploaded images to compare.",
        )

    with sqlite3.connect(DATABASE_PATH) as database:
        session = database.execute(
            "SELECT id FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if session is None:
            raise HTTPException(status_code=404, detail="Analysis session not found.")

        rows = database.execute(
            """
            SELECT id, original_name, stored_name, sha256
            FROM images
            WHERE session_id = ? AND id IN (?, ?) AND ocr_task = 'compare'
            """,
            (
                session_id,
                request.reference_image_id,
                request.comparison_image_id,
            ),
        ).fetchall()

    if len(rows) != 2:
        raise HTTPException(
            status_code=404,
            detail="Both selected images must belong to this session.",
        )

    images_by_id = {row[0]: row for row in rows}
    reference_row = images_by_id[request.reference_image_id]
    comparison_row = images_by_id[request.comparison_image_id]
    reference_hash = _require_stored_image_integrity(
        session_id,
        reference_row[0],
        reference_row[1],
        ORIGINALS_DIR / reference_row[2],
        reference_row[3],
    )
    comparison_hash = _require_stored_image_integrity(
        session_id,
        comparison_row[0],
        comparison_row[1],
        ORIGINALS_DIR / comparison_row[2],
        comparison_row[3],
    )

    try:
        result = compare_image_texts(
            ORIGINALS_DIR / reference_row[2],
            ORIGINALS_DIR / comparison_row[2],
            request.language,
        )
    except OCRAnalysisError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    _record_audit_event(
        session_id,
        "ocr_text_comparison_completed",
        {
            "reference_image_id": request.reference_image_id,
            "reference_name": reference_row[1],
            "reference_sha256_verified": reference_hash,
            "comparison_image_id": request.comparison_image_id,
            "comparison_name": comparison_row[1],
            "comparison_sha256_verified": comparison_hash,
            "language": result["language"],
            "changed_word_groups": len(result["changes"]),
            "reference_average_confidence": result["reference_average_confidence"],
            "comparison_average_confidence": result["comparison_average_confidence"],
            "note": "Recognized text is not stored in the activity log.",
        },
    )

    return {
        "reference_image": reference_row[1],
        "comparison_image": comparison_row[1],
        **result,
    }
@app.get("/api/images/{image_id}/ocr")
def extract_image_ocr(image_id: str, language: str = "eng"):
    with sqlite3.connect(DATABASE_PATH) as database:
        row = database.execute(
            """
            SELECT session_id, original_name, stored_name, sha256, ocr_task
            FROM images
            WHERE id = ?
            """,
            (image_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Image not found.")

    image_session_id, original_name, stored_name, expected_hash, ocr_task = row
    if ocr_task != "extract":
        raise HTTPException(status_code=422, detail="Choose a document uploaded for Extract Text.")
    image_path = ORIGINALS_DIR / stored_name
    verified_hash = _require_stored_image_integrity(
        image_session_id, image_id, original_name, image_path, expected_hash
    )

    try:
        result = extract_text(image_path, language)
    except OCRAnalysisError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    _record_audit_event(
        image_session_id,
        "ocr_extraction_completed",
        {
            "image_id": image_id,
            "name": original_name,
            "sha256_verified": verified_hash,
            "language": result["language"],
            "recognized_word_count": len(result["words"]),
            "average_word_confidence": result["average_word_confidence"],
            "note": "Extracted OCR text is not stored in the activity log.",
        },
        image_id=image_id,
    )

    return {
        "image_id": image_id,
        "original_name": original_name,
        **result,
    }

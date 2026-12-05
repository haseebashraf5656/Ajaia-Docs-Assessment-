"""Ajaia Docs — lightweight collaborative document editor (assessment build).

Stack: FastAPI + SQLite (file-based) + vanilla JS frontend served by the same app.
Auth is a lightweight demo login (seeded users + create-on-login by email).
Intentionally scoped for a 4-hour build; see ARCHITECTURE.md.
"""

import html as html_lib
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import nh3
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"


def db_path() -> str:
    return os.environ.get("DOCS_DB", str(BASE_DIR / "docs.db"))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_conn():
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    content_html TEXT NOT NULL DEFAULT '',
    owner_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shares (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER NOT NULL REFERENCES documents(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    role TEXT NOT NULL DEFAULT 'editor',
    shared_by INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(doc_id, user_id)
);
"""

SEED_DOC_HTML = (
    "<h1>Welcome to Ajaia Docs</h1>"
    "<p>This is a shared document. Try editing it, then share it with someone else.</p>"
    "<ul><li><b>Bold</b>, <i>italic</i> and <u>underline</u> work from the toolbar.</li>"
    "<li>Use the Share panel to give another person access.</li></ul>"
)


def init_db():
    conn = get_conn()
    try:
        conn.executescript(SCHEMA)
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0:
            t = now_iso()
            haseeb = conn.execute(
                "INSERT INTO users (email, name, created_at) VALUES (?, ?, ?)",
                ("haseeb@demo.local", "Haseeb Ashraf", t),
            ).lastrowid
            amina = conn.execute(
                "INSERT INTO users (email, name, created_at) VALUES (?, ?, ?)",
                ("amina@demo.local", "Amina Khan", t),
            ).lastrowid
            doc = conn.execute(
                "INSERT INTO documents (title, content_html, owner_id, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?)",
                ("Welcome to Ajaia Docs", sanitize_html(SEED_DOC_HTML), haseeb, t, t),
            ).lastrowid
            conn.execute(
                "INSERT INTO shares (doc_id, user_id, role, shared_by, created_at)"
                " VALUES (?, ?, 'editor', ?, ?)",
                (doc, amina, haseeb, t),
            )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Markdown / text conversion (upload)
# ---------------------------------------------------------------------------

def _inline_md(s: str) -> str:
    s = html_lib.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"\*(.+?)\*", r"<i>\1</i>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    return s


def md_to_html(text: str) -> str:
    """Minimal Markdown -> HTML: headings, bold, italic, code, lists, paragraphs."""
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    in_ul = False
    in_ol = False
    para: list[str] = []

    def flush_para():
        nonlocal para
        if para:
            out.append("<p>" + " ".join(para) + "</p>")
            para = []

    def close_lists():
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    for raw in lines:
        line = raw.rstrip()
        if not line.strip():
            flush_para()
            close_lists()
            continue
        m = re.match(r"^(#{1,3})\s+(.*)$", line)
        if m:
            flush_para()
            close_lists()
            level = len(m.group(1))
            out.append(f"<h{level}>{_inline_md(m.group(2).strip())}</h{level}>")
            continue
        m = re.match(r"^[-*]\s+(.*)$", line)
        if m:
            flush_para()
            if not in_ul:
                close_lists()
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{_inline_md(m.group(1).strip())}</li>")
            continue
        m = re.match(r"^\d+[.)]\s+(.*)$", line)
        if m:
            flush_para()
            if not in_ol:
                close_lists()
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{_inline_md(m.group(1).strip())}</li>")
            continue
        para.append(_inline_md(line.strip()))
    flush_para()
    close_lists()
    return "".join(out) or "<p></p>"


def txt_to_html(text: str) -> str:
    paras = [p.strip() for p in text.replace("\r\n", "\n").split("\n\n") if p.strip()]
    if not paras:
        return "<p></p>"
    return "".join(f"<p>{html_lib.escape(p).replace(chr(10), '<br>')}</p>" for p in paras)


ALLOWED_TAGS = {
    "p", "br", "b", "strong", "i", "em", "u",
    "h1", "h2", "h3", "ul", "ol", "li", "code", "blockquote",
}


def sanitize_html(raw: str) -> str:
    """Keep only the editor's tags. No attributes, so event handlers cannot be stored."""
    return nh3.clean(
        raw or "",
        tags=ALLOWED_TAGS,
        attributes={},
        generic_attribute_prefixes=set(),
        strip_comments=True,
    )


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

class LoginIn(BaseModel):
    email: str
    name: str | None = None


class DocCreate(BaseModel):
    title: str | None = None


class DocUpdate(BaseModel):
    title: str | None = None
    content_html: str | None = None


class ShareIn(BaseModel):
    email: str
    role: str = "editor"


def current_user_id(request: Request) -> int:
    raw = request.headers.get("X-User-Id")
    if not raw:
        raise HTTPException(status_code=401, detail="Log in first (missing user id).")
    try:
        uid = int(raw)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid user id.")
    conn = get_conn()
    try:
        row = conn.execute("SELECT id FROM users WHERE id = ?", (uid,)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(status_code=401, detail="Unknown user. Log in again.")
    return uid


def doc_role(conn, user_id: int, doc) -> str | None:
    if doc["owner_id"] == user_id:
        return "owner"
    row = conn.execute(
        "SELECT role FROM shares WHERE doc_id = ? AND user_id = ?",
        (doc["id"], user_id),
    ).fetchone()
    return row["role"] if row else None


def get_doc_and_role(conn, uid: int, doc_id: int, need: str, owner_error: str = "Only the owner can do that."):
    """Load a document and the caller's role.

    need is "read", "edit", or "owner".
    No row, or no relationship to it, is 404 so document ids cannot be probed.
    403 is only for someone who can already read the document but cannot do this action.
    """
    doc = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    role = doc_role(conn, uid, doc)
    if role is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if need == "edit" and role not in ("owner", "editor"):
        raise HTTPException(status_code=403, detail="You can view this document but not edit it.")
    if need == "owner" and role != "owner":
        raise HTTPException(status_code=403, detail=owner_error)
    return doc, role


def doc_summary(row, role: str) -> dict:
    return {
        "id": row["id"],
        "title": row["title"],
        "owner_name": row["owner_name"],
        "role": role,
        "updated_at": row["updated_at"],
    }


app = FastAPI(title="Ajaia Docs")


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/login")
def login(body: LoginIn):
    email = body.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    name = (body.name or "").strip() or email.split("@")[0].replace(".", " ").title()
    conn = get_conn()
    try:
        row = conn.execute("SELECT id, email, name FROM users WHERE email = ?", (email,)).fetchone()
        if row:
            return {"id": row["id"], "email": row["email"], "name": row["name"]}
        cur = conn.execute(
            "INSERT INTO users (email, name, created_at) VALUES (?, ?, ?)",
            (email, name, now_iso()),
        )
        conn.commit()
        return {"id": cur.lastrowid, "email": email, "name": name}
    finally:
        conn.close()


@app.get("/api/documents")
def list_documents(request: Request):
    uid = current_user_id(request)
    conn = get_conn()
    try:
        owned = conn.execute(
            "SELECT d.*, u.name AS owner_name FROM documents d"
            " JOIN users u ON u.id = d.owner_id WHERE d.owner_id = ? ORDER BY d.updated_at DESC",
            (uid,),
        ).fetchall()
        shared = conn.execute(
            "SELECT d.*, u.name AS owner_name, s.role AS role FROM documents d"
            " JOIN users u ON u.id = d.owner_id JOIN shares s ON s.doc_id = d.id"
            " WHERE s.user_id = ? ORDER BY d.updated_at DESC",
            (uid,),
        ).fetchall()
        return {
            "owned": [doc_summary(r, "owner") for r in owned],
            "shared": [doc_summary(r, r["role"]) for r in shared],
        }
    finally:
        conn.close()


@app.post("/api/documents", status_code=201)
def create_document(body: DocCreate, request: Request):
    uid = current_user_id(request)
    title = (body.title or "").strip() or "Untitled document"
    if len(title) > 200:
        raise HTTPException(status_code=400, detail="Title is too long (max 200 characters).")
    t = now_iso()
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO documents (title, content_html, owner_id, created_at, updated_at)"
            " VALUES (?, '', ?, ?, ?)",
            (title, uid, t, t),
        )
        conn.commit()
        return {"id": cur.lastrowid, "title": title, "content_html": "",
                "role": "owner", "updated_at": t}
    finally:
        conn.close()


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: int, request: Request):
    uid = current_user_id(request)
    conn = get_conn()
    try:
        doc, role = get_doc_and_role(conn, uid, doc_id, "read")
        owner = conn.execute("SELECT name FROM users WHERE id = ?", (doc["owner_id"],)).fetchone()
        return {
            "id": doc["id"], "title": doc["title"], "content_html": doc["content_html"],
            "owner_name": owner["name"], "role": role,
            "created_at": doc["created_at"], "updated_at": doc["updated_at"],
        }
    finally:
        conn.close()


@app.put("/api/documents/{doc_id}")
def update_document(doc_id: int, body: DocUpdate, request: Request):
    uid = current_user_id(request)
    conn = get_conn()
    try:
        doc, _role = get_doc_and_role(conn, uid, doc_id, "edit")
        title = doc["title"]
        content = doc["content_html"]
        if body.title is not None:
            title = body.title.strip()
            if not title:
                raise HTTPException(status_code=400, detail="Title cannot be empty.")
            if len(title) > 200:
                raise HTTPException(status_code=400, detail="Title is too long (max 200 characters).")
        if body.content_html is not None:
            if len(body.content_html) > 2_000_000:
                raise HTTPException(status_code=400, detail="Document content is too large.")
            content = sanitize_html(body.content_html)
        t = now_iso()
        conn.execute(
            "UPDATE documents SET title = ?, content_html = ?, updated_at = ? WHERE id = ?",
            (title, content, t, doc_id),
        )
        conn.commit()
        return {"id": doc_id, "title": title, "updated_at": t}
    finally:
        conn.close()


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: int, request: Request):
    uid = current_user_id(request)
    conn = get_conn()
    try:
        get_doc_and_role(
            conn, uid, doc_id, "owner",
            owner_error="Only the owner can delete a document.",
        )
        conn.execute("DELETE FROM shares WHERE doc_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@app.post("/api/documents/{doc_id}/share")
def share_document(doc_id: int, body: ShareIn, request: Request):
    uid = current_user_id(request)
    email = body.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    if body.role not in ("editor", "viewer"):
        raise HTTPException(status_code=400, detail="Role must be editor or viewer.")
    conn = get_conn()
    try:
        get_doc_and_role(
            conn, uid, doc_id, "owner",
            owner_error="Only the owner can share a document.",
        )
        target = conn.execute("SELECT id, email, name FROM users WHERE email = ?", (email,)).fetchone()
        if target is None:
            raise HTTPException(
                status_code=404,
                detail="No user with that email. Ask them to log in once first.",
            )
        target_id, target_name = target["id"], target["name"]
        if target_id == uid:
            raise HTTPException(status_code=400, detail="You already own this document.")
        conn.execute(
            "INSERT INTO shares (doc_id, user_id, role, shared_by, created_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(doc_id, user_id) DO UPDATE SET role = excluded.role",
            (doc_id, target_id, body.role, uid, now_iso()),
        )
        conn.commit()
        return {"email": email, "name": target_name, "role": body.role}
    finally:
        conn.close()


@app.get("/api/documents/{doc_id}/shares")
def list_shares(doc_id: int, request: Request):
    uid = current_user_id(request)
    conn = get_conn()
    try:
        get_doc_and_role(
            conn, uid, doc_id, "owner",
            owner_error="Only the owner can see who a document is shared with.",
        )
        rows = conn.execute(
            "SELECT u.id, u.email, u.name, s.role FROM shares s"
            " JOIN users u ON u.id = s.user_id WHERE s.doc_id = ? ORDER BY u.name",
            (doc_id,),
        ).fetchall()
        return [{"id": r["id"], "email": r["email"], "name": r["name"], "role": r["role"]} for r in rows]
    finally:
        conn.close()


@app.delete("/api/documents/{doc_id}/shares/{user_id}")
def remove_share(doc_id: int, user_id: int, request: Request):
    uid = current_user_id(request)
    conn = get_conn()
    try:
        get_doc_and_role(
            conn, uid, doc_id, "owner",
            owner_error="Only the owner can remove access.",
        )
        conn.execute("DELETE FROM shares WHERE doc_id = ? AND user_id = ?", (doc_id, user_id))
        conn.commit()
        return {"ok": True}
    finally:
        conn.close()


@app.post("/api/upload", status_code=201)
async def upload_file(request: Request, file: UploadFile = File(...)):
    uid = current_user_id(request)
    filename = file.filename or "upload"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ("txt", "md"):
        raise HTTPException(status_code=400, detail="Only .txt and .md files are supported.")
    raw = await file.read()
    if len(raw) == 0:
        raise HTTPException(status_code=400, detail="File is empty.")
    if len(raw) > 1_000_000:
        raise HTTPException(status_code=400, detail="File is too large (max 1 MB).")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be UTF-8 text.")
    content_html = sanitize_html(md_to_html(text) if ext == "md" else txt_to_html(text))
    title = filename.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").strip() or "Imported document"
    t = now_iso()
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO documents (title, content_html, owner_id, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (title, content_html, uid, t, t),
        )
        conn.commit()
        return {"id": cur.lastrowid, "title": title, "role": "owner", "updated_at": t}
    finally:
        conn.close()


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def root():
    return FileResponse(str(STATIC_DIR / "index.html"))


init_db()

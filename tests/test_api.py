"""API tests for Ajaia Docs. Run with: python -m pytest tests/ -q"""

import os
import tempfile

os.environ["DOCS_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def login(email, name=None):
    payload = {"email": email}
    if name:
        payload["name"] = name
    r = client.post("/api/login", json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def test_login_creates_user_and_returns_same_user():
    u1 = login("tester1@example.com", "Tester One")
    u2 = login("tester1@example.com")
    assert u1["id"] == u2["id"]
    assert u1["email"] == "tester1@example.com"


def test_create_rename_save_and_reopen_preserves_formatting():
    owner = login("owner1@example.com", "Owner One")
    h = {"X-User-Id": str(owner["id"])}
    r = client.post("/api/documents", json={"title": "My doc"}, headers=h)
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]
    r = client.put(
        f"/api/documents/{doc_id}",
        json={"title": "Renamed doc", "content_html": "<h1>Hi</h1><p><b>bold</b> text</p>"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    r = client.get(f"/api/documents/{doc_id}", headers=h)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["title"] == "Renamed doc"
    assert "<b>bold</b>" in data["content_html"]


def test_share_viewer_can_read_but_not_edit():
    owner = login("owner2@example.com", "Owner Two")
    viewer = login("viewer2@example.com", "Viewer Two")
    oh = {"X-User-Id": str(owner["id"])}
    vh = {"X-User-Id": str(viewer["id"])}
    doc_id = client.post("/api/documents", json={"title": "Shared doc"}, headers=oh).json()["id"]
    r = client.post(
        f"/api/documents/{doc_id}/share",
        json={"email": "viewer2@example.com", "role": "viewer"},
        headers=oh,
    )
    assert r.status_code == 200, r.text
    r = client.get(f"/api/documents/{doc_id}", headers=vh)
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "viewer"
    r = client.put(f"/api/documents/{doc_id}", json={"content_html": "<p>nope</p>"}, headers=vh)
    assert r.status_code == 403, r.text


def test_upload_md_creates_document():
    owner = login("owner3@example.com", "Owner Three")
    h = {"X-User-Id": str(owner["id"])}
    files = {"file": ("notes.md", b"# Notes\n\nHello **world**\n\n- one\n- two\n", "text/markdown")}
    r = client.post("/api/upload", files=files, headers=h)
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]
    r = client.get(f"/api/documents/{doc_id}", headers=h)
    assert r.status_code == 200, r.text
    assert "<h1>Notes</h1>" in r.json()["content_html"]
    assert "<b>world</b>" in r.json()["content_html"]


def test_upload_rejects_unsupported_type():
    owner = login("owner4@example.com", "Owner Four")
    h = {"X-User-Id": str(owner["id"])}
    files = {"file": ("notes.pdf", b"%PDF-1.4 fake", "application/pdf")}
    r = client.post("/api/upload", files=files, headers=h)
    assert r.status_code == 400, r.text


def make_doc(owner, title="Doc"):
    h = {"X-User-Id": str(owner["id"])}
    r = client.post("/api/documents", json={"title": title}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_stranger_gets_404_on_get_put_delete():
    owner = login("stranger-owner@example.com", "Owner S")
    stranger = login("stranger-outsider@example.com", "Stranger S")
    doc_id = make_doc(owner)
    sh = {"X-User-Id": str(stranger["id"])}
    assert client.get(f"/api/documents/{doc_id}", headers=sh).status_code == 404
    assert client.put(f"/api/documents/{doc_id}", json={"content_html": "<p>x</p>"}, headers=sh).status_code == 404
    assert client.delete(f"/api/documents/{doc_id}", headers=sh).status_code == 404


def test_viewer_gets_403_on_delete_and_share():
    owner = login("viewer403-owner@example.com", "Owner V")
    viewer = login("viewer403-user@example.com", "Viewer V")
    oh = {"X-User-Id": str(owner["id"])}
    doc_id = make_doc(owner)
    client.post(f"/api/documents/{doc_id}/share",
                json={"email": "viewer403-user@example.com", "role": "viewer"}, headers=oh)
    vh = {"X-User-Id": str(viewer["id"])}
    assert client.delete(f"/api/documents/{doc_id}", headers=vh).status_code == 403
    r = client.post(f"/api/documents/{doc_id}/share",
                    json={"email": "nobody@example.com", "role": "viewer"}, headers=vh)
    assert r.status_code == 403, r.text


def test_editor_can_put_but_not_share_or_delete():
    owner = login("editor-owner@example.com", "Owner E")
    editor = login("editor-user@example.com", "Editor E")
    oh = {"X-User-Id": str(owner["id"])}
    doc_id = make_doc(owner)
    client.post(f"/api/documents/{doc_id}/share",
                json={"email": "editor-user@example.com", "role": "editor"}, headers=oh)
    eh = {"X-User-Id": str(editor["id"])}
    assert client.put(f"/api/documents/{doc_id}", json={"content_html": "<p>ok</p>"}, headers=eh).status_code == 200
    assert client.delete(f"/api/documents/{doc_id}", headers=eh).status_code == 403
    r = client.post(f"/api/documents/{doc_id}/share",
                    json={"email": "someone@example.com", "role": "viewer"}, headers=eh)
    assert r.status_code == 403, r.text


def test_removing_share_revokes_access():
    owner = login("revoke-owner@example.com", "Owner R")
    guest = login("revoke-guest@example.com", "Guest R")
    oh = {"X-User-Id": str(owner["id"])}
    gh = {"X-User-Id": str(guest["id"])}
    doc_id = make_doc(owner)
    client.post(f"/api/documents/{doc_id}/share",
                json={"email": "revoke-guest@example.com", "role": "viewer"}, headers=oh)
    assert client.get(f"/api/documents/{doc_id}", headers=gh).status_code == 200
    assert client.delete(f"/api/documents/{doc_id}/shares/{guest['id']}", headers=oh).status_code == 200
    assert client.get(f"/api/documents/{doc_id}", headers=gh).status_code == 404


def test_reshare_upgrades_viewer_to_editor():
    owner = login("upgrade-owner@example.com", "Owner U")
    guest = login("upgrade-guest@example.com", "Guest U")
    oh = {"X-User-Id": str(owner["id"])}
    gh = {"X-User-Id": str(guest["id"])}
    doc_id = make_doc(owner)
    client.post(f"/api/documents/{doc_id}/share",
                json={"email": "upgrade-guest@example.com", "role": "viewer"}, headers=oh)
    assert client.get(f"/api/documents/{doc_id}", headers=gh).json()["role"] == "viewer"
    client.post(f"/api/documents/{doc_id}/share",
                json={"email": "upgrade-guest@example.com", "role": "editor"}, headers=oh)
    assert client.get(f"/api/documents/{doc_id}", headers=gh).json()["role"] == "editor"


def test_share_unknown_email_404_self_400_invalid_role_400():
    owner = login("shareval-owner@example.com", "Owner SV")
    oh = {"X-User-Id": str(owner["id"])}
    doc_id = make_doc(owner)
    r = client.post(f"/api/documents/{doc_id}/share",
                    json={"email": "ghost-user@example.com", "role": "viewer"}, headers=oh)
    assert r.status_code == 404, r.text
    assert "No user with that email" in r.json()["detail"]
    r = client.post(f"/api/documents/{doc_id}/share",
                    json={"email": "shareval-owner@example.com", "role": "viewer"}, headers=oh)
    assert r.status_code == 400, r.text
    r = client.post(f"/api/documents/{doc_id}/share",
                    json={"email": "somebody@example.com", "role": "admin"}, headers=oh)
    assert r.status_code == 400, r.text


def test_missing_user_id_is_401():
    assert client.get("/api/documents").status_code == 401
    assert client.post("/api/documents", json={"title": "x"}).status_code == 401


def test_title_validation():
    owner = login("title-owner@example.com", "Owner T")
    oh = {"X-User-Id": str(owner["id"])}
    doc_id = make_doc(owner)
    r = client.put(f"/api/documents/{doc_id}", json={"title": "   "}, headers=oh)
    assert r.status_code == 400, r.text
    r = client.put(f"/api/documents/{doc_id}", json={"title": "x" * 201}, headers=oh)
    assert r.status_code == 400, r.text
    r = client.post("/api/documents", json={"title": "y" * 201}, headers=oh)
    assert r.status_code == 400, r.text


def test_sanitize_strips_script_onerror_onclick_on_save():
    owner = login("sanitize-owner@example.com", "Owner Z")
    oh = {"X-User-Id": str(owner["id"])}
    doc_id = make_doc(owner)
    payload = (
        '<p onclick="alert(1)">hi</p>'
        "<script>alert(1)</script>"
        "<img src=x onerror=alert(1)>"
        "<b>keep</b>"
    )
    assert client.put(f"/api/documents/{doc_id}", json={"content_html": payload}, headers=oh).status_code == 200
    html = client.get(f"/api/documents/{doc_id}", headers=oh).json()["content_html"]
    assert "script" not in html.lower()
    assert "onerror" not in html.lower()
    assert "onclick" not in html.lower()
    assert "<b>keep</b>" in html


def test_upload_empty_and_docx_rejected_uppercase_md_accepted():
    owner = login("upload-edge-owner@example.com", "Owner UE")
    h = {"X-User-Id": str(owner["id"])}
    r = client.post("/api/upload", files={"file": ("empty.txt", b"", "text/plain")}, headers=h)
    assert r.status_code == 400, r.text
    r = client.post("/api/upload", files={"file": ("doc.docx", b"PK\x03\x04fake", "application/octet-stream")}, headers=h)
    assert r.status_code == 400, r.text
    r = client.post("/api/upload", files={"file": ("NOTES.MD", b"# Uppercase\n", "text/markdown")}, headers=h)
    assert r.status_code == 201, r.text

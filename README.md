# Ajaia Docs

A lightweight collaborative document editor, inspired by Google Docs — built as a
4-hour assessment slice. Create, edit, share and reopen documents in the browser.

## Stack

- **Backend:** Python + FastAPI, SQLite (file-based, no server to install)
- **Frontend:** Vanilla HTML/CSS/JS, no framework, no build step
- **Editor:** `contenteditable` with a small toolbar (bold, italic, underline,
  H1–H3, bulleted and numbered lists, undo/redo)
- **Sanitization:** every saved document passes through `nh3` with a small tag
  allowlist and no attributes, so `<script>`, `onerror`, `onclick` and similar
  cannot be stored
- **Tests:** pytest + FastAPI TestClient

## Run it locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000

## Demo accounts

No password — log in with any email. New emails create an account.
Two accounts are seeded:

| Who | Email | Sees on login |
|---|---|---|
| Haseeb (owner demo) | `haseeb@demo.local` | Owns a "Welcome to Ajaia Docs" document |
| Amina (teammate demo) | `amina@demo.local` | The same document under "Shared with me" |

To test sharing: the other person must log in once first — sharing with an
unknown email returns a clear `404` error and does not create an account. Log
in as Haseeb, open a document, share it with `amina@demo.local` as editor or
viewer, then log in as Amina and check "Shared with me".

## What works

- Create, rename, edit, save, reopen and delete documents
- Rich text: bold, italic, underline, H1–H3, bulleted and numbered lists,
  undo/redo
- Autosave (2 seconds after you stop typing) + manual Save; the title saves on
  blur or Enter. Leaving the editor flushes pending changes, and a failed save
  keeps you in the editor instead of dropping the edit; `beforeunload` sends a
  keepalive save
- Saved HTML is sanitized server-side with `nh3` — allowed formatting survives,
  while scripts, images, links and all attributes are dropped
- Upload a `.txt` or `.md` file and it becomes a new editable document
  (uppercase extensions like `.MD` work; `.docx` and `.pdf` are rejected with a
  400 — see "Known limits")
- Sharing by email with `editor` / `viewer` roles; the owner can change a
  collaborator's role from the share list or remove their access. Sharing with
  an unknown email returns a clear 404 error. Viewers see a read-only editor
  and cannot save (the backend returns 403)
- A caller with no relationship to a document gets 404; someone who can read it
  but lacks permission (viewer save, non-owner share/delete) gets 403
- Owned vs shared documents are shown in separate tabs
- Everything persists in `docs.db` (SQLite) across refreshes and restarts

## Run the tests

```bash
python -m pytest tests/ -q
```

15 tests covering: login; create/rename/save/reopen with formatting kept;
`.md` upload and upload edge cases (empty file, `.docx` rejected, uppercase
extension accepted); viewer/editor/stranger access (404 vs 403); share
validation (unknown email 404, self-share 400, invalid role 400); role upgrade
and share removal; missing `X-User-Id` 401; title validation; and HTML
sanitization (script, `onerror` and `onclick` stripped on save).

## Deploy (Railway, free trial, no card needed)

Render asks for a credit card, Koyeb closed its free plan to new users in
February 2026, and Hugging Face Spaces now needs a paid plan to create a
Docker Space. The live deployment uses Railway instead — a one-time $5 trial
credit, no card required, which covers this small app for the assessment.

1. Push this repo to GitHub.
2. Sign up at railway.app with GitHub (no card).
3. New Project → Deploy from GitHub repo → select this repo.
4. Railway detects Python and installs `requirements.txt`. If it asks for a
   start command, use `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   (a `Procfile` with the same command is included).
5. Settings → Networking → Generate Domain. Open the public URL it gives you.
6. Add a Volume mounted at /data and set DOCS_DB=/data/docs.db, then redeploy.
7. Log in as Haseeb and check a document opens.

Notes: the free service sleeps after a few idle minutes and wakes on the next
visit. Without an attached Volume, its disk is ephemeral, so documents reset
when the service restarts — the seeded accounts and welcome document are
recreated on boot.

Alternative: Render works too with the included `render.yaml`, but Render
asks for a card (a $1 verification hold, released immediately, no charge on
the free tier) before it deploys a web service.

## Known limits (deliberate scope cuts)

- **No real-time co-editing.** Two people can share and edit the same
  document, but there is no live cursor or live sync. Last save wins.
- **Demo login, not real auth.** Any email logs in; there are no passwords.
  This is a review build, not a production identity system.
- **Upload is `.txt` / `.md` only.** No `.docx` support in this slice.
- **Formatting allowlist.** Only the toolbar's tags are stored. Pasted links,
  images and inline styles are stripped on save, and documents can only be
  shared with someone who has logged in at least once (unknown email → 404).
- **Undo/redo is the browser's `execCommand` history.** It is per editing
  session and resets on reload.
- **SQLite on one file.** On Railway the database lives on an attached Volume
  (`DOCS_DB=/data/docs.db`), so data survives restarts and redeploys. Without a
  Volume, data resets on redeploy. Postgres is the next step.
- **No comments, no version history, no export.** Listed as next steps.

See `ARCHITECTURE.md` for decisions and trade-offs, `AI_WORKFLOW.md` for how
AI was used, and `SUBMISSION.md` for the full deliverables list.

# SUBMISSION.md — Ajaia Docs

## Live product

- **Live URL:** _TODO — paste the Railway URL after deploying_
- **Hosting:** Railway, free trial ($5 credit, no card). `render.yaml` is also
  included if a reviewer prefers Render, but Render asks for a card before
  deploying a web service; Koyeb closed its free plan to new users in Feb 2026
  and Hugging Face Spaces needs a paid plan for Docker Spaces.
- **Test accounts (no password, demo login):**
  - Haseeb (owner demo): `haseeb@demo.local`
  - Amina (teammate demo): `amina@demo.local` — a document is already shared with her
  - Any other email also works — it creates a new account on login.

## Walkthrough video

- **Video URL:** _TODO — paste the unlisted Loom/YouTube link after recording_

## What is included in this folder

- `app/main.py` — FastAPI backend + SQLite storage + API (login, documents,
  sharing, upload) + static file serving
- `static/index.html`, `static/styles.css`, `static/app.js` — the frontend
  (login, document lists, rich-text editor, sharing panel, upload)
- `tests/test_api.py` — 15 automated API tests
- `requirements.txt` — Python dependencies (FastAPI, uvicorn, nh3, pytest, httpx)
- `render.yaml` — one-click Render deploy config
- `README.md` — setup and run instructions (local + deploy)
- `ARCHITECTURE.md` — architecture note: decisions, trade-offs, next steps
- `AI_WORKFLOW.md` — AI-native workflow note
- `SUBMISSION.md` — this file

## How to run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
# open http://127.0.0.1:8000
```

Tests: `python -m pytest tests/ -q`

## What is working

- Create, rename, edit, save, reopen, delete documents
- Rich text: bold, italic, underline, H1–H3, bulleted + numbered lists,
  undo/redo
- Autosave + manual Save; title saves on blur/Enter; leaving the editor flushes
  pending changes and keeps you in place if the save fails; `beforeunload`
  keepalive save; formatting preserved across refreshes
- Saved HTML is sanitized server-side with `nh3` (tag allowlist, no attributes):
  scripts, `onerror`/`onclick` handlers, images and links are stripped
- Upload `.txt` / `.md` → new editable document (uppercase extensions accepted;
  empty files and other types like `.docx` rejected with 400)
- Sharing by email with editor / viewer roles; the owner can change a
  collaborator's role from the share list and remove access; unknown email
  returns a clear 404 and does not create an account
- Correct access semantics: stranger → 404, viewer trying to save or
  non-owner trying to share/delete → 403
- Owned vs shared tabs; viewers get a read-only editor
- Seeded demo accounts so reviewers can test sharing immediately

## What is incomplete

- No real-time co-editing (last save wins)
- No comments, suggestion mode, or version history
- No export to PDF / Markdown
- No `.docx` import
- Demo login only — no passwords or OAuth
- Sanitizer is an allowlist: pasted links, images and inline styles are not
  kept, and undo/redo history is per session

## What I would build next with another 2–4 hours

1. Postgres instead of SQLite (persistent storage on a host with a real database)
2. Version history with restore
3. Export to Markdown
4. `.docx` import
5. Presence indicator (who else has the document open)

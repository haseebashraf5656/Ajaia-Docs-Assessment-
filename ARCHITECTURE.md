# Architecture note — Ajaia Docs

## What this is

A single-service full stack app: FastAPI serves the JSON API and the static
frontend from one process, backed by a SQLite file. One deploy, one URL,
nothing else to run.

## Data model

- **users** — `id, email (unique), name, created_at`. Created on first login.
- **documents** — `id, title, content_html, owner_id, created_at, updated_at`.
  The editor produces HTML; the server sanitizes it against a small tag
  allowlist (toolbar tags only, no attributes) before storing it, so formatting
  survives a save/reopen round-trip with no conversion step.
- **shares** — `doc_id, user_id, role (editor | viewer), shared_by, created_at`,
  unique per (doc, user). Sharing requires an email that has already logged in
  once. An unknown email is rejected; the app does not create a user for it.

## Auth model

Lightweight demo login. The frontend sends the logged-in user's id in an
`X-User-Id` header; the backend checks it exists on every request. There are
no passwords by design for this review build. Access is enforced server-side,
not just in the UI: every document endpoint resolves the caller's role
(`owner` / `editor` / `viewer` / none). Someone with no relationship to the
document gets 404. Someone who can read it but cannot do the action gets 403
(viewers cannot save, non-owners cannot share or delete).

## API (all under `/api`)

- `POST /login` — find or create a user by email
- `GET /documents` — owned + shared lists for the caller
- `POST /documents` — create
- `GET /documents/{id}` — read (any role)
- `PUT /documents/{id}` — rename / save content (owner + editor only)
- `DELETE /documents/{id}` — owner only
- `POST /documents/{id}/share` — owner only, by email + role
- `GET /documents/{id}/shares` — owner only
- `DELETE /documents/{id}/shares/{user_id}` — owner only
- `POST /upload` — `.txt` / `.md` file → new document

## Editor

Plain `contenteditable` + `document.execCommand` for the toolbar. No editor
library and no build step. Content is saved as HTML and reloaded as HTML, so
formatting survives round-trips; each save is sanitized with `nh3` against the
toolbar's tag allowlist, with all attributes dropped. Autosave fires 2 seconds
after typing stops; a manual Save button does the same call immediately.

## File upload

`.txt` becomes paragraphs. `.md` goes through a small hand-written converter
(headings, bold, italic, code, lists, paragraphs) that first HTML-escapes the
input, so Markdown cannot inject markup. Anything else is rejected with a
clear 400 message, and the limit is stated in the UI and the README.

## Decisions and why

| Decision | Why | Trade-off |
|---|---|---|
| FastAPI + SQLite, one service | Fastest path to a working, deployable full stack; zero external services | Single file DB; no real-time sync |
| Store content as HTML | The editor already produces HTML; zero conversion loss | HTML in the DB is less portable than Markdown |
| `contenteditable`, no editor library | No dependency, no build step, full control in the timebox | Fewer features than Quill/TipTap; `execCommand` is old but works everywhere |
| Demo login by email | Reviewers can test sharing in seconds with no setup | Not production auth; stated clearly |
| `.txt` / `.md` upload only | The conversion is small, safe and testable | No `.docx` — named as a cut |
| Railway free trial, one service | Free $5 trial, no card; deploys from GitHub in minutes | Ephemeral disk: data resets on restart; service sleeps when idle |

## What was deliberately cut

- Real-time co-editing (cursors, live sync) — biggest cut; last-save-wins instead.
- Comments / suggestion mode.
- Version history.
- Export to PDF / Markdown.
- `.docx` import.
- Real passwords / OAuth.

## With another 2–4 hours

1. Postgres instead of SQLite (persistent on a host with a real database) — first, because it
   makes the live link trustworthy.
2. Version history: keep a row per save with a timestamp and a restore button.
3. Export to Markdown (HTML → Markdown on download).
4. `.docx` import via `python-docx`.
5. Presence: show who else has the document open (simple heartbeat, not full
   live editing).

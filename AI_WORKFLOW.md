# AI workflow note — Ajaia Docs

## Which AI tools I used

- **Mano (Muse Spark), my AI assistant** — used as a pair programmer through
  the whole build: scaffolding, code generation, debugging, and drafting these
  notes. I drove the decisions; Mano wrote code to my direction.
- **Gemini** — quick reference while building (editor behaviour, FastAPI
  details). No code was pasted in blindly.

## Where AI materially sped up my work

- **Backend scaffolding.** Mano generated the FastAPI app, the SQLite schema,
  and the sharing/access-control endpoints from the plan we agreed in the
  first 20 minutes. That saved roughly an hour of boilerplate.
- **The Markdown converter.** Mano drafted the `.md` → HTML conversion and
  the test cases for it.
- **The editor frontend.** Mano wrote the toolbar, autosave and share-panel
  JavaScript from a short spec I gave it.
- **Tests.** Mano wrote the five pytest cases from the behaviours I listed.
- **Docs.** Mano drafted the README, architecture note and this file; I
  reviewed and corrected them.

## What AI-generated output I changed or rejected

- **Rejected: Quill via CDN for the editor.** Mano first suggested it. I
  rejected it — a CDN dependency and a different content format (Delta) would
  have added conversion work and a failure mode. I chose dependency-free
  `contenteditable` instead.
- **Rejected: Postgres from the start.** Suggested for "real" persistence. I
  rejected it for the timebox — SQLite needed zero setup and the deployment
  still works; Postgres is listed as the first next step.
- **Rejected: `.docx` upload.** Mano offered it via `python-docx`. I cut it:
  the `.txt` / `.md` path already proves the upload flow, and `.docx` parsing
  would have eaten testing time.
- **Changed: the sharing model.** The first draft let any editor re-share a
  document. I changed it so only the owner can share or remove access — the
  permission story is clearer for reviewers.
- **Changed: autosave timing.** First draft saved on every keystroke. I
  changed it to a 2-second debounce plus a manual Save button, so the server
  is not hit while typing.

## How I verified correctness, UX quality and reliability

- **Automated tests:** 5 pytest tests, all passing — login, create/rename/
  save/reopen with formatting preserved, sharing + viewer cannot edit,
  `.md` upload, unsupported upload rejected. Run with
  `python -m pytest tests/ -q`.
- **Live smoke test:** started the real server and exercised the API with
  curl — login, create, save, reopen, `.md` upload, share as viewer, and a
  viewer read of the shared document. All returned the expected results.
- **Manual browser test:** logged in as both seeded demo accounts, created
  and edited a document, shared it, and confirmed the "Shared with me" tab
  and the read-only view for a viewer.
- **Review:** I read every generated file before keeping it, and I fixed the
  issues I found (for example, the debounce change above) rather than
  accepting the first draft.

## Bottom line

AI did the fast typing; I did the product judgment. Every scope cut, every
rejection above, and the final submission are my decisions, and I tested the
result myself before submitting it.

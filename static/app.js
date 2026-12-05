/* Ajaia Docs — frontend. Vanilla JS, no framework. Talks to the FastAPI backend. */
const $ = (s) => document.querySelector(s);

let user = JSON.parse(localStorage.getItem("ajaia_user") || "null");
let currentDoc = null;
let saveTimer = null;
let dirty = false;
let editVersion = 0;
let saveChain = Promise.resolve();

function toast(msg, isError) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast show" + (isError ? " error" : "");
  setTimeout(() => { t.className = "toast"; }, 3500);
}

async function api(path, method = "GET", body = null, isForm = false) {
  const headers = {};
  if (user) headers["X-User-Id"] = user.id;
  const opts = { method, headers };
  if (body) {
    if (isForm) opts.body = body;
    else { headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
  }
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || ("Request failed (" + res.status + ")"));
  return data;
}

function setSaveStatus(text) {
  $("#save-status").textContent = text;
}

/* ---------------- login ---------------- */

async function doLogin(email, name) {
  const u = await api("/api/login", "POST", { email, name });
  user = u;
  localStorage.setItem("ajaia_user", JSON.stringify(u));
  showApp();
}

function showApp() {
  $("#login-view").hidden = true;
  $("#app-view").hidden = false;
  $("#user-chip").hidden = false;
  $("#logout-btn").hidden = false;
  $("#user-chip").textContent = user.name + " (" + user.email + ")";
  loadDocs();
}

function showLogin() {
  $("#login-view").hidden = false;
  $("#app-view").hidden = true;
  $("#user-chip").hidden = true;
  $("#logout-btn").hidden = true;
}

/* ---------------- document list ---------------- */

function fmtDate(iso) {
  try { return new Date(iso).toLocaleString(); } catch (e) { return iso; }
}

function renderList(el, docs, showDelete) {
  el.innerHTML = "";
  docs.forEach((d) => {
    const li = document.createElement("li");
    const left = document.createElement("div");
    const title = document.createElement("span");
    title.className = "doc-title-link";
    title.textContent = d.title;
    title.addEventListener("click", () => openDoc(d.id));
    const meta = document.createElement("div");
    meta.className = "doc-meta";
    meta.textContent = (d.role === "owner" ? "Owned by you" : "Shared by " + d.owner_name)
      + " · Updated: " + fmtDate(d.updated_at);
    left.appendChild(title);
    left.appendChild(meta);
    const right = document.createElement("div");
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = d.role === "owner" ? "Owner" : d.role === "editor" ? "Can edit" : "View only";
    right.appendChild(badge);
    if (showDelete) {
      const del = document.createElement("button");
      del.className = "delete-btn";
      del.textContent = "Delete";
      del.addEventListener("click", async () => {
        if (!confirm("Delete “" + d.title + "”? This cannot be undone.")) return;
        try {
          await api("/api/documents/" + d.id, "DELETE");
          toast("Document deleted");
          loadDocs();
        } catch (e) { toast(e.message, true); }
      });
      right.appendChild(del);
    }
    li.appendChild(left);
    li.appendChild(right);
    el.appendChild(li);
  });
}

function updateEmptyMsg() {
  const ownedVisible = !$("#owned-list").hidden;
  const list = ownedVisible ? $("#owned-list") : $("#shared-list");
  $("#empty-msg").hidden = list.children.length > 0;
}

async function loadDocs() {
  try {
    const data = await api("/api/documents");
    renderList($("#owned-list"), data.owned, true);
    renderList($("#shared-list"), data.shared, false);
    $("#owned-count").textContent = data.owned.length;
    $("#shared-count").textContent = data.shared.length;
    updateEmptyMsg();
  } catch (e) { toast(e.message, true); }
}

/* ---------------- editor ---------------- */

async function openDoc(id) {
  clearTimeout(saveTimer);
  saveTimer = null;
  if (currentDoc && dirty && currentDoc.id !== id) {
    try {
      await flushDirty();
    } catch (e) {
      return;
    }
  }
  try {
    const doc = await api("/api/documents/" + id);
    currentDoc = doc;
    $("#docs-view").hidden = true;
    $("#editor-view").hidden = false;
    $("#doc-title").value = doc.title;
    $("#editor").innerHTML = doc.content_html || "";
    const canEdit = doc.role === "owner" || doc.role === "editor";
    $("#editor").contentEditable = canEdit ? "true" : "false";
    $("#toolbar").style.display = canEdit ? "flex" : "none";
    $("#save-btn").style.display = canEdit ? "" : "none";
    $("#viewer-banner").hidden = canEdit;
    $("#role-badge").textContent = doc.role === "owner" ? "Owner" : doc.role === "editor" ? "Can edit" : "View only";
    if (doc.role === "owner") {
      $("#share-panel").hidden = false;
      loadShares(id);
    } else {
      $("#share-panel").hidden = true;
    }
    dirty = false;
    setSaveStatus("Saved");
  } catch (e) { toast(e.message, true); }
}

async function closeEditor() {
  clearTimeout(saveTimer);
  saveTimer = null;
  try {
    if (currentDoc) await saveTitle();
    if (dirty) await flushDirty();
  } catch (e) {
    return;
  }
  currentDoc = null;
  dirty = false;
  $("#editor-view").hidden = true;
  $("#docs-view").hidden = false;
  loadDocs();
}

function scheduleSave() {
  dirty = true;
  editVersion += 1;
  setSaveStatus("Saving…");
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveDoc, 2000);
}

function enqueue(task) {
  const job = saveChain.then(task);
  saveChain = job.then(() => {}, () => {});
  return job;
}

function saveDoc() {
  clearTimeout(saveTimer);
  saveTimer = null;
  if (!currentDoc) return Promise.resolve();
  return enqueue(() => writeContent());
}

async function flushDirty() {
  while (dirty && currentDoc) {
    await saveDoc();
  }
}

async function writeContent() {
  if (!currentDoc) return;
  const docId = currentDoc.id;
  const version = editVersion;
  const html = $("#editor").innerHTML;
  try {
    await api("/api/documents/" + docId, "PUT", { content_html: html });
    if (!currentDoc || currentDoc.id !== docId) return;
    if (editVersion === version) {
      dirty = false;
      setSaveStatus("Saved " + new Date().toLocaleTimeString());
    }
  } catch (e) {
    dirty = true;
    setSaveStatus("Save failed");
    toast(e.message, true);
    throw e;
  }
}

function saveTitle() {
  if (!currentDoc) return Promise.resolve();
  return enqueue(() => writeTitle());
}

async function writeTitle() {
  if (!currentDoc) return;
  const title = $("#doc-title").value.trim();
  if (!title || title === currentDoc.title) return;
  const docId = currentDoc.id;
  try {
    await api("/api/documents/" + docId, "PUT", { title });
    if (currentDoc && currentDoc.id === docId) {
      currentDoc.title = title;
      setSaveStatus("Saved " + new Date().toLocaleTimeString());
    }
  } catch (e) {
    toast(e.message, true);
    throw e;
  }
}

function keepaliveSave() {
  if (!user || !currentDoc) return;
  const title = $("#doc-title").value.trim();
  const titleChanged = !!title && title !== currentDoc.title;
  if (!dirty && !titleChanged) return;
  const body = {};
  if (dirty) body.content_html = $("#editor").innerHTML;
  if (titleChanged) body.title = title;
  clearTimeout(saveTimer);
  saveTimer = null;
  fetch("/api/documents/" + currentDoc.id, {
    method: "PUT",
    keepalive: true,
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": String(user.id),
    },
    body: JSON.stringify(body),
  });
}

/* ---------------- sharing ---------------- */

async function loadShares(docId) {
  try {
    const shares = await api("/api/documents/" + docId + "/shares");
    const ul = $("#shares-list");
    ul.innerHTML = "";
    if (shares.length === 0) {
      ul.innerHTML = "<li class='muted'>Not shared with anyone yet.</li>";
      return;
    }
    shares.forEach((s) => {
      const li = document.createElement("li");
      const span = document.createElement("span");
      span.textContent = s.name + " (" + s.email + ")";
      const actions = document.createElement("div");
      actions.className = "share-actions";
      const sel = document.createElement("select");
      sel.setAttribute("aria-label", "Role for " + s.name);
      [["editor", "Can edit"], ["viewer", "Can view"]].forEach((pair) => {
        const opt = document.createElement("option");
        opt.value = pair[0];
        opt.textContent = pair[1];
        sel.appendChild(opt);
      });
      sel.value = s.role === "viewer" ? "viewer" : "editor";
      sel.addEventListener("change", async () => {
        const next = sel.value;
        try {
          await api("/api/documents/" + docId + "/share", "POST", { email: s.email, role: next });
          s.role = next;
          toast(next === "editor" ? "Can edit" : "Can view");
        } catch (e) {
          sel.value = s.role === "viewer" ? "viewer" : "editor";
          toast(e.message, true);
        }
      });
      const btn = document.createElement("button");
      btn.className = "delete-btn";
      btn.textContent = "Remove";
      btn.addEventListener("click", async () => {
        try {
          await api("/api/documents/" + docId + "/shares/" + s.id, "DELETE");
          toast("Access removed");
          loadShares(docId);
        } catch (e) { toast(e.message, true); }
      });
      actions.appendChild(sel);
      actions.appendChild(btn);
      li.appendChild(span);
      li.appendChild(actions);
      ul.appendChild(li);
    });
  } catch (e) { toast(e.message, true); }
}

/* ---------------- wiring ---------------- */

document.addEventListener("DOMContentLoaded", () => {
  $("#login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await doLogin($("#login-email").value.trim(), $("#login-name").value.trim() || null);
    } catch (err) { toast(err.message, true); }
  });

  document.querySelectorAll("[data-demo]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try { await doLogin(btn.dataset.demo, btn.dataset.name); }
      catch (err) { toast(err.message, true); }
    });
  });

  $("#logout-btn").addEventListener("click", async () => {
    try {
      if (currentDoc && dirty) await flushDirty();
    } catch (e) {
      return;
    }
    localStorage.removeItem("ajaia_user");
    user = null;
    currentDoc = null;
    location.reload();
  });

  $("#new-doc-btn").addEventListener("click", async () => {
    try {
      const doc = await api("/api/documents", "POST", { title: "Untitled document" });
      loadDocs();
      openDoc(doc.id);
    } catch (e) { toast(e.message, true); }
  });

  $("#upload-input").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      const doc = await api("/api/upload", "POST", form, true);
      toast("Imported as “" + doc.title + "”");
      loadDocs();
      openDoc(doc.id);
    } catch (err) { toast(err.message, true); }
    e.target.value = "";
  });

  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      const which = tab.dataset.tab;
      $("#owned-list").hidden = which !== "owned";
      $("#shared-list").hidden = which !== "shared";
      updateEmptyMsg();
    });
  });

  $("#back-btn").addEventListener("click", () => { closeEditor(); });
  $("#save-btn").addEventListener("click", () => { saveDoc(); });
  $("#editor").addEventListener("input", scheduleSave);
  $("#doc-title").addEventListener("blur", () => { saveTitle().catch(() => {}); });
  $("#doc-title").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      saveTitle().catch(() => {});
    }
  });
  window.addEventListener("beforeunload", keepaliveSave);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") keepaliveSave();
  });

  document.querySelectorAll("#toolbar button[data-cmd]").forEach((btn) => {
    btn.addEventListener("mousedown", (e) => {
      e.preventDefault();
      document.execCommand(btn.dataset.cmd, false, btn.dataset.val || null);
      $("#editor").focus();
      scheduleSave();
    });
  });

  $("#share-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!currentDoc) return;
    const email = $("#share-email").value.trim();
    const role = $("#share-role").value;
    try {
      await api("/api/documents/" + currentDoc.id + "/share", "POST", { email, role });
      toast("Shared with " + email);
      $("#share-email").value = "";
      loadShares(currentDoc.id);
    } catch (err) { toast(err.message, true); }
  });

  if (user) showApp();
  else showLogin();
});

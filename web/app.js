const state = { roleId: null };

async function api(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed: ${res.status}`);
  }
  return res.json();
}

// ---- roles ----

async function loadRoles() {
  const roles = await api("/roles");
  const select = document.getElementById("role-select");
  select.replaceChildren(...roles.map(role => {
    const option = document.createElement("option");
    option.value = role.id;
    option.textContent = role.name;
    return option;
  }));
  state.roleId = roles[0]?.id;
  select.addEventListener("change", (e) => {
    state.roleId = e.target.value;
    loadHistory();
  });
}

// ---- chat ----

function appendMessage(speaker, content) {
  const el = document.createElement("div");
  el.className = `msg ${speaker}`;
  el.textContent = content;
  document.getElementById("messages").appendChild(el);
  el.scrollIntoView({ behavior: "smooth" });
  return el;
}

async function loadHistory() {
  document.getElementById("messages").innerHTML = "";
  const history = await api(`/chat/${state.roleId}/history`);
  history.forEach(m => appendMessage(m.speaker, m.content));
}

async function sendMessage() {
  const input = document.getElementById("message-input");
  const message = input.value.trim();
  if (!message || !state.roleId) return;

  input.value = "";
  appendMessage("user", message);
  const thinking = appendMessage("thinking", "Thinking...");

  try {
    const { answer } = await api("/chat", {
      method: "POST",
      body: JSON.stringify({ role_id: state.roleId, message }),
    });
    thinking.remove();
    appendMessage("assistant", answer);
  } catch (err) {
    thinking.remove();
    appendMessage("assistant", `Error: ${err.message}`);
  }
}

// ---- folders ----

async function loadFolders() {
  const folders = await api("/folders");
  const list = document.getElementById("folder-list");
  list.replaceChildren();
  if (!folders.length) {
    const empty = document.createElement("li");
    empty.textContent = "No folders watched yet";
    list.appendChild(empty);
    return;
  }

  for (const path of folders) {
    const item = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = path;
    const removeButton = document.createElement("button");
    removeButton.textContent = "Remove";
    removeButton.addEventListener("click", () => removeFolder(path));
    item.append(label, removeButton);
    list.appendChild(item);
  }
}

async function addFolder() {
  const input = document.getElementById("folder-input");
  const path = input.value.trim();
  if (!path) return;
  try {
    await api("/folders", { method: "POST", body: JSON.stringify({ path }) });
    input.value = "";
    await loadFolders();
    await reindex();
  } catch (err) {
    alert(err.message);
  }
}

async function removeFolder(path) {
  await api("/folders", { method: "DELETE", body: JSON.stringify({ path }) });
  await loadFolders();
}

// ---- files ----

async function loadFiles() {
  const files = await api("/files");
  document.getElementById("file-count").textContent = files.length;
  const list = document.getElementById("file-list");
  list.replaceChildren();
  if (!files.length) {
    const empty = document.createElement("li");
    empty.textContent = "No files indexed yet";
    list.appendChild(empty);
    return;
  }

  for (const file of files) {
    const item = document.createElement("li");
    const path = document.createElement("span");
    path.textContent = file.path;
    const count = document.createElement("span");
    count.textContent = `${file.chunk_count} chunks`;
    item.append(path, count);
    list.appendChild(item);
  }
}

async function reindex() {
  const status = document.getElementById("reindex-status");
  status.textContent = "Reindexing...";
  try {
    const result = await api("/reindex", { method: "POST" });
    status.textContent = `Indexed ${result.indexed}, skipped ${result.skipped}, failed ${result.failed}`;
    await loadFiles();
  } catch (err) {
    status.textContent = `Error: ${err.message}`;
  }
}

// ---- memory ----

async function loadMemories() {
  const memories = await api("/memories");
  const list = document.getElementById("memory-list");
  list.replaceChildren();
  if (!memories.length) {
    const empty = document.createElement("li");
    empty.textContent = "No memories built yet";
    list.appendChild(empty);
    return;
  }

  for (const memory of memories) {
    const item = document.createElement("li");
    const content = document.createElement("span");
    content.textContent = `[${memory.category}] ${memory.content}`;
    item.appendChild(content);
    list.appendChild(item);
  }
}

async function buildMemory() {
  const status = document.getElementById("memory-status");
  status.textContent = "Extracting facts from indexed files...";
  try {
    const result = await api("/memories/build", { method: "POST" });
    status.textContent = `Added ${result.facts_added} new fact(s)`;
    await loadMemories();
  } catch (err) {
    status.textContent = `Error: ${err.message}`;
  }
}

// ---- wiring ----

document.getElementById("send-btn").addEventListener("click", sendMessage);
document.getElementById("message-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendMessage();
});
document.getElementById("add-folder-btn").addEventListener("click", addFolder);
document.getElementById("reindex-btn").addEventListener("click", reindex);
document.getElementById("build-memory-btn").addEventListener("click", buildMemory);

(async function init() {
  await loadRoles();
  await loadHistory();
  await loadFolders();
  await loadFiles();
  await loadMemories();
})();

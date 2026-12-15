const VAULT_KEY = "saw-all-god-vault-v1";
const REMOTE_TOKEN_KEY = "saw-remote-access-token";
const encoder = new TextEncoder();
const decoder = new TextDecoder();
let vaultCryptoKey = null;
let vaultSalt = null;
let settings = null;
let chatMessages = [];
let chatEpoch = 0;
let chatEndpoint = "";
let memoryEndpoint = "";
let driveEndpoint = "";
let memoryBusy = false;

const byId = (id) => document.getElementById(id);
const setStatus = (id, message, isError = false) => {
  const element = byId(id);
  element.textContent = message;
  element.classList.toggle("error", isError);
};
function toBase64(value) {
  const bytes = new Uint8Array(value);
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000));
  }
  return btoa(binary);
}
const fromBase64 = (value) => Uint8Array.from(atob(value), (char) => char.charCodeAt(0));

async function deriveKey(passphrase, salt) {
  const material = await crypto.subtle.importKey("raw", encoder.encode(passphrase), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", salt, iterations: 310000, hash: "SHA-256" },
    material,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
}

async function persistVault() {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ciphertext = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, vaultCryptoKey, encoder.encode(JSON.stringify(settings)));
  localStorage.setItem(VAULT_KEY, JSON.stringify({ version: 1, salt: toBase64(vaultSalt), iv: toBase64(iv), ciphertext: toBase64(ciphertext) }));
}

function settingsFromForm() {
  settings = {
    ...(settings || {}),
    githubToken: byId("github-token").value.trim(),
    modelBaseUrl: byId("model-base-url").value.trim(),
    modelName: byId("model-name").value.trim(),
    modelKey: byId("model-key").value.trim(),
  };
}

function fillForm() {
  byId("github-token").value = settings.githubToken || "";
  byId("model-base-url").value = settings.modelBaseUrl || "https://api.openai.com/v1";
  byId("model-name").value = settings.modelName || "";
  byId("model-key").value = settings.modelKey || "";
}

async function unlockVault() {
  if (!window.crypto?.subtle) throw new Error("เบราว์เซอร์นี้ไม่รองรับ Web Crypto; เปิดผ่าน localhost และใช้เบราว์เซอร์รุ่นใหม่");
  const passphrase = byId("vault-passphrase").value;
  if (passphrase.length < 12) throw new Error("รหัสผ่านห้องเก็บคีย์ต้องมีอย่างน้อย 12 ตัวอักษร");
  const saved = localStorage.getItem(VAULT_KEY);
  if (saved) {
    const record = JSON.parse(saved);
    if (record.version !== 1) throw new Error("รูปแบบห้องเก็บคีย์นี้ไม่รองรับ");
    vaultSalt = fromBase64(record.salt);
    vaultCryptoKey = await deriveKey(passphrase, vaultSalt);
    const plaintext = await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: fromBase64(record.iv) },
      vaultCryptoKey,
      fromBase64(record.ciphertext),
    );
    settings = JSON.parse(decoder.decode(plaintext));
    if (!settings || typeof settings !== "object" || Array.isArray(settings)) throw new Error("ข้อมูลห้องเก็บคีย์ไม่ถูกต้อง");
    if (!Array.isArray(settings.history)) settings.history = [];
  } else {
    vaultSalt = crypto.getRandomValues(new Uint8Array(16));
    vaultCryptoKey = await deriveKey(passphrase, vaultSalt);
    settings = { githubToken: "", modelBaseUrl: "https://api.openai.com/v1", modelName: "", modelKey: "", history: [] };
    await persistVault();
  }
  byId("vault-passphrase").value = "";
  byId("vault-lock").classList.add("hidden");
  byId("dashboard").classList.remove("hidden");
  fillForm();
  resetChat();
  updateChatModel();
  renderHistory();
  memoryEndpoint = "";
  byId("memory-enable").checked = false;
  driveEndpoint = "";
  byId("drive-enable").checked = false;
  const unlockedKey = vaultCryptoKey;
  refreshMemory().catch(error => { if (vaultCryptoKey === unlockedKey) setStatus("memory-status", error.message, true); });
  setStatus("connection-status", "ปลดล็อกแล้ว · คีย์จะบันทึกเมื่อกดปุ่มบันทึกหรือเริ่มใช้งาน");
}

async function saveSettings() {
  if (!vaultCryptoKey) throw new Error("ปลดล็อกห้องเก็บคีย์ก่อน");
  settingsFromForm();
  await persistVault();
  setStatus("connection-status", "บันทึกการตั้งค่าแบบเข้ารหัสในเบราว์เซอร์แล้ว");
}

async function api(path, body) {
  const headers = { "Content-Type": "application/json" };
  const remoteToken = sessionStorage.getItem(REMOTE_TOKEN_KEY);
  if (remoteToken) headers["X-SAW-Access-Token"] = remoteToken;
  const response = await fetch(path, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
    cache: "no-store",
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

async function healthCheck(token = "") {
  const headers = token ? { "X-SAW-Access-Token": token } : {};
  const response = await fetch("/api/health", { headers, cache: "no-store" });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Remote access token is invalid");
  return data;
}

async function initializeAccess() {
  try {
    const response = await fetch("/api/health", { cache: "no-store" });
    const data = await response.json();
    if (response.status === 401 && data.remote_auth_required) {
      byId("access-label").textContent = "Codespaces ส่วนตัว";
      byId("scope-note").textContent = "เชื่อมต่อผ่าน private Codespaces · ล็อกเอาต์เมื่อใช้งานเสร็จ";
      byId("vault-lock").classList.add("hidden");
      byId("remote-access").classList.remove("hidden");
      const saved = sessionStorage.getItem(REMOTE_TOKEN_KEY);
      if (saved) {
        try {
          await healthCheck(saved);
          showVaultUnlock();
        } catch {
          sessionStorage.removeItem(REMOTE_TOKEN_KEY);
        }
      }
      byId("remote-logout").classList.remove("hidden");
      return;
    }
    if (!response.ok) throw new Error(data.error || "ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ได้");
  } catch (error) {
    setStatus("vault-status", error.message, true);
  }
}

function showVaultUnlock() {
  byId("remote-access").classList.add("hidden");
  byId("vault-lock").classList.remove("hidden");
}

function currentSettings() {
  settingsFromForm();
  return settings;
}

async function rememberHistory(question, answer) {
  settings.history = [{ time: new Date().toISOString(), question, answer }, ...(settings.history || [])].slice(0, 30);
  await persistVault();
  renderHistory();
}

function renderHistory() {
  const list = byId("history-list");
  list.replaceChildren();
  for (const item of settings?.history || []) {
    const li = document.createElement("li");
    const time = document.createElement("span");
    time.className = "history-time";
    time.textContent = new Date(item.time).toLocaleString();
    const text = document.createElement("span");
    text.textContent = `${item.question}\n${item.answer}`;
    li.append(time, text);
    list.append(li);
  }
}

function setBusy(button, busy) {
  button.disabled = busy;
}

byId("remote-unlock").addEventListener("click", async () => {
  const token = byId("remote-token").value;
  try {
    if (token.length < 32) throw new Error("Remote Access Token ต้องยาวอย่างน้อย 32 ตัวอักษร");
    await healthCheck(token);
    sessionStorage.setItem(REMOTE_TOKEN_KEY, token);
    byId("remote-token").value = "";
    showVaultUnlock();
    setStatus("vault-status", "ยืนยันการเข้าใช้ระยะไกลแล้ว");
  } catch (error) {
    setStatus("remote-status", error.message, true);
  }
});

byId("unlock-button").addEventListener("click", async () => {
  try {
    setStatus("vault-status", "กำลังปลดล็อก…");
    await unlockVault();
  } catch (error) {
    setStatus("vault-status", error.name === "OperationError" ? "รหัสผ่านไม่ถูกต้อง หรือข้อมูลห้องเก็บคีย์เสียหาย" : error.message, true);
  }
});

byId("save-settings").addEventListener("click", async () => {
  try {
    await saveSettings();
  } catch (error) {
    setStatus("connection-status", error.message, true);
  }
});

function clearVaultView() {
  vaultCryptoKey = null;
  vaultSalt = null;
  settings = null;
  resetChat();
  memoryEndpoint = "";
  byId("memory-enable").checked = false;
  byId("memory-list").replaceChildren();
  driveEndpoint = "";
  byId("drive-enable").checked = false;
  byId("drive-menu").open = false;
  setStatus("drive-status", "");
  byId("memory-menu").open = false;
  setStatus("memory-status", "");
  byId("tools-menu").open = false;
  for (const element of byId("dashboard").querySelectorAll("input, textarea")) element.value = "";
  byId("repository").replaceChildren();
  byId("answer").textContent = "";
  byId("history-list").replaceChildren();
  byId("proposal-status").replaceChildren();
  byId("dashboard").classList.add("hidden");
}

byId("lock-button").addEventListener("click", () => {
  clearVaultView();
  byId("vault-lock").classList.remove("hidden");
  setStatus("vault-status", "ห้องเก็บคีย์ถูกล็อกแล้ว");
});

byId("remote-logout").addEventListener("click", () => {
  sessionStorage.removeItem(REMOTE_TOKEN_KEY);
  clearVaultView();
  byId("vault-lock").classList.add("hidden");
  byId("remote-access").classList.remove("hidden");
  byId("remote-token").value = "";
});

byId("connect-github").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  try {
    const config = currentSettings();
    await persistVault();
    if (!config.githubToken) throw new Error("ใส่ GitHub Fine-grained PAT ก่อน");
    if (!window.confirm("อนุมัติให้แอปส่ง GitHub token ไปยัง GitHub API เพื่ออ่านรายชื่อรีโพที่ token เข้าถึงได้หรือไม่?")) return;
    setBusy(button, true);
    const result = await api("/api/repos", { github_token: config.githubToken });
    const select = byId("repository");
    select.replaceChildren();
    for (const repo of result.repositories) {
      const option = document.createElement("option");
      option.value = repo.full_name;
      option.textContent = `${repo.full_name} · ${repo.private ? "private" : "public"}`;
      select.append(option);
    }
    if (!result.repositories.length) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = "ไม่พบรีโพที่ token เข้าถึงได้";
      select.append(option);
    }
    setStatus("connection-status", `เชื่อมต่อสำเร็จ · พบ ${result.repositories.length} รีโพ`);
  } catch (error) {
    setStatus("connection-status", error.message, true);
  } finally {
    setBusy(button, false);
  }
});

byId("ask-button").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  try {
    const config = currentSettings();
    await persistVault();
    const repository = byId("repository").value;
    const path = byId("file-path").value.trim();
    const question = byId("question").value.trim();
    if (!repository || !path || !question || !config.githubToken || !config.modelKey || !config.modelName) {
      throw new Error("เลือกรีโพ ใส่พาธ คำถาม และตั้งค่า GitHub/Model API ให้ครบ");
    }
    if (!window.confirm("การทำงานนี้จะอ่านไฟล์ที่เลือกจาก GitHub และส่งไฟล์กับคำถามไปยัง Model API ที่ตั้งค่าไว้ ดำเนินการหรือไม่?")) return;
    setBusy(button, true);
    byId("answer").classList.remove("hidden");
    byId("answer").textContent = "กำลังทำงาน…";
    const result = await api("/api/ask", {
      github_token: config.githubToken,
      model_base_url: config.modelBaseUrl,
      model_name: config.modelName,
      model_api_key: config.modelKey,
      repository,
      path,
      question,
    });
    byId("answer").textContent = result.answer;
    await rememberHistory(`${repository} · ${path}\n${question}`, result.answer);
    setStatus("connection-status", "ได้คำตอบแล้ว · ตรวจสอบก่อนนำไปใช้");
  } catch (error) {
    byId("answer").classList.remove("hidden");
    byId("answer").textContent = error.message;
    setStatus("connection-status", error.message, true);
  } finally {
    setBusy(button, false);
  }
});

byId("propose-button").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  try {
    const config = currentSettings();
    await persistVault();
    const repository = byId("repository").value;
    const path = byId("change-path").value.trim();
    const title = byId("change-title").value.trim();
    const content = byId("change-content").value;
    if (!repository || !path || !title || !config.githubToken) throw new Error("เลือกรีโพและกรอกพาธ หัวข้อ และ GitHub token ให้ครบ");
    if (!window.confirm(`ยืนยันให้สร้าง branch และเปิด Pull Request ใน ${repository} สำหรับไฟล์ ${path} หรือไม่? จะไม่มีการ merge อัตโนมัติ`)) return;
    setBusy(button, true);
    const result = await api("/api/propose", {
      approved: true,
      github_token: config.githubToken,
      repository,
      path,
      title,
      content,
    });
    const link = document.createElement("a");
    link.href = result.url;
    link.textContent = `เปิด Pull Request: ${result.url}`;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const status = byId("proposal-status");
    status.replaceChildren(link);
  } catch (error) {
    setStatus("proposal-status", error.message, true);
  } finally {
    setBusy(button, false);
  }
});

byId("clear-history").addEventListener("click", async () => {
  if (!window.confirm("ลบประวัติคำถามและคำตอบจากห้องเก็บคีย์นี้หรือไม่?")) return;
  try {
    settings.history = [];
    await persistVault();
    renderHistory();
    setStatus("connection-status", "ล้างประวัติแล้ว");
  } catch (error) {
    setStatus("connection-status", error.message, true);
  }
});

function updateChatModel() {
  const model = byId("model-name").value.trim();
  let destination = "";
  try { destination = new URL(byId("model-base-url").value.trim()).host; } catch {}
  byId("model-picker").textContent = model || "เลือกโมเดล";
  byId("chat-disclosure").textContent =
    "ส่งข้อความและบริบทล่าสุดสูงสุด 10 รอบ (50,000 ตัวอักษร) ไปยัง " +
    (destination || "Model API ที่เลือก") + " · อาจมีค่าใช้จ่าย · แชทนี้ไม่บันทึกถาวร";
}

function renderChat(pending = "") {
  const thread = byId("chat-thread");
  thread.replaceChildren();
  if (!chatMessages.length && !pending) {
    const empty = document.createElement("p");
    empty.className = "chat-empty";
    empty.textContent = "วันนี้ให้ GOD ช่วยอะไร?";
    thread.append(empty);
    return;
  }
  const visible = pending ? [...chatMessages, {role: "user", content: pending}] : chatMessages;
  for (const message of visible) {
    const row = document.createElement("article");
    row.className = "chat-message " + (message.role === "user" ? "from-user" : "from-god");
    const name = document.createElement("strong");
    name.textContent = message.role === "user" ? "คุณ" : "GOD";
    const body = document.createElement("div");
    body.textContent = message.content;
    row.append(name, body);
    thread.append(row);
  }
  thread.scrollTop = thread.scrollHeight;
}

function resetChat() {
  chatEpoch += 1;
  chatMessages = [];
  chatEndpoint = "";
  byId("chat-input").value = "";
  byId("chat-input").disabled = false;
  byId("chat-send").disabled = false;
  setStatus("chat-status", "");
  renderChat();
}

function recentChat(question, reserved = 0) {
  const recent = chatMessages.slice(-20);
  const chars = (value) => Array.from(value).length;
  let size = recent.reduce((total, message) => total + chars(message.content), chars(question));
  while (recent.length && size + reserved > 50000) {
    size -= chars(recent.shift().content) + chars(recent.shift().content);
  }
  return [...recent, {role: "user", content: question}];
}

byId("model-picker").addEventListener("click", () => {
  byId("tools-menu").open = true;
  byId("model-name").focus();
});
byId("model-name").addEventListener("input", updateChatModel);
byId("model-base-url").addEventListener("input", () => {
  updateChatModel();
  if (driveEndpoint && driveEndpoint !== byId("model-base-url").value.trim()) {
    driveEndpoint = "";
    byId("drive-enable").checked = false;
    resetChat();
    setStatus("drive-status", "ปลายทางเปลี่ยนแล้ว · ปิดความจำ Drive");
  }
  if (memoryEndpoint && memoryEndpoint !== byId("model-base-url").value.trim()) {
    memoryEndpoint = "";
    byId("memory-enable").checked = false;
    resetChat();
    setStatus("memory-status", "ปลายทางเปลี่ยนแล้ว · ปิดการส่งความจำและเริ่มบริบทใหม่");
  }
});
byId("new-chat").addEventListener("click", () => {
  if ((chatMessages.length || byId("chat-input").value) &&
      !window.confirm("เริ่มแชทใหม่และล้างบทสนทนาในหน้านี้หรือไม่?")) return;
  resetChat();
  byId("chat-input").focus();
});

function memoryScope() {
  if (!vaultCryptoKey || !vaultSalt) throw new Error("ปลดล็อกห้องเก็บคีย์ก่อน");
  return { key: vaultCryptoKey, scope: toBase64(vaultSalt) };
}

async function refreshMemory() {
  const { key, scope } = memoryScope();
  const records = await GodMemory.list(key, scope);
  if (vaultCryptoKey !== key) return;
  const list = byId("memory-list");
  list.replaceChildren();
  for (const record of records) {
    const row = document.createElement("li");
    const body = document.createElement("span");
    body.textContent = record.text;
    const remove = document.createElement("button");
    remove.className = "button secondary memory-remove";
    remove.type = "button";
    remove.textContent = "ลบ";
    remove.addEventListener("click", async () => {
      try {
        if (vaultCryptoKey !== key || !window.confirm("ลบความจำรายการนี้หรือไม่?")) return;
        await GodMemory.remove(scope, record.id);
        if (vaultCryptoKey !== key) return;
        resetChat();
        await refreshMemory();
        setStatus("memory-status", "ลบแล้ว · เริ่มบริบทแชทใหม่");
      } catch (error) { if (vaultCryptoKey === key) setStatus("memory-status", error.message, true); }
    });
    row.append(body, remove);
    list.append(row);
  }
  setStatus("memory-status", "ความจำในเครื่อง " + records.length + " รายการ");
}

async function saveMemoryNote(text) {
  if (memoryBusy) throw new Error("กำลังบันทึกความจำ");
  const { key, scope } = memoryScope();
  const config = currentSettings();
  for (const credential of [config.githubToken, config.modelKey]) {
    if (credential && text.includes(credential)) throw new Error("ห้ามเก็บคีย์หรือรหัสลับในความจำ");
  }
  memoryBusy = true;
  try {
    await GodMemory.save(key, scope, text);
    if (vaultCryptoKey !== key) return;
    await refreshMemory();
    setStatus("memory-status", "บันทึกความจำแบบเข้ารหัสแล้ว");
  } finally { memoryBusy = false; }
}

byId("memory-enable").addEventListener("change", () => {
  if (!byId("memory-enable").checked) {
    memoryEndpoint = "";
    resetChat();
    setStatus("memory-status", "ปิดการส่งความจำแล้ว · เริ่มบริบทแชทใหม่");
    return;
  }
  const endpoint = byId("model-base-url").value.trim();
  try {
    const url = new URL(endpoint);
    if (url.protocol !== "https:" && !(url.protocol === "http:" && ["localhost","127.0.0.1","[::1]"].includes(url.hostname))) throw new Error("invalid");
    if (url.username || url.password || url.search || url.hash) throw new Error("invalid");
  } catch {
    byId("memory-enable").checked = false;
    setStatus("memory-status", "ตั้งค่า Model API Base URL ให้ถูกต้องก่อน", true);
    return;
  }
  if (!vaultCryptoKey || !window.confirm("อนุญาตให้ส่งเฉพาะความจำที่ค้นพบว่าเกี่ยวข้อง (สูงสุด 4 รายการ) ไปยัง " + endpoint + " ในเซสชันนี้หรือไม่?")) {
    byId("memory-enable").checked = false;
    return;
  }
  memoryEndpoint = endpoint;
  setStatus("memory-status", "เปิดการค้นความจำอัตโนมัติสำหรับปลายทางนี้แล้ว");
});

byId("memory-save").addEventListener("click", async () => {
  const key = vaultCryptoKey;
  try {
    await saveMemoryNote(byId("memory-note").value);
    if (vaultCryptoKey === key) byId("memory-note").value = "";
  } catch (error) { if (vaultCryptoKey === key) setStatus("memory-status", error.message, true); }
});

byId("memory-clear").addEventListener("click", async () => {
  if (memoryBusy || !window.confirm("ล้างความจำทั้งหมดในฐานข้อมูลเฉพาะเครื่องนี้หรือไม่? ไม่กระทบ GOD_MEMORY_CORE บนคลาวด์")) return;
  const key = vaultCryptoKey;
  try {
    const { scope } = memoryScope();
    memoryBusy = true;
    await GodMemory.clear(scope);
    if (vaultCryptoKey !== key) return;
    resetChat();
    await refreshMemory();
    setStatus("memory-status", "ล้างความจำเฉพาะเครื่องแล้ว · เริ่มบริบทแชทใหม่");
  } catch (error) { if (vaultCryptoKey === key) setStatus("memory-status", error.message, true); }
  finally { memoryBusy = false; }
});

byId("drive-check").addEventListener("click", async () => {
  if (!vaultCryptoKey || !window.confirm("ตรวจการเชื่อมต่อฐานความจำกลางบน Drive หรือไม่?")) return;
  const key = vaultCryptoKey;
  try {
    const result = await api("/api/drive/status", {approved: true});
    if (vaultCryptoKey === key) setStatus("drive-status", "เชื่อมต่อแล้ว · " + result.notes + " บันทึก");
  } catch (error) { if (vaultCryptoKey === key) setStatus("drive-status", error.message, true); }
});

byId("drive-enable").addEventListener("change", () => {
  if (!byId("drive-enable").checked) {
    driveEndpoint = "";
    resetChat();
    setStatus("drive-status", "ปิดการค้นความจำกลางแล้ว");
    return;
  }
  const endpoint = byId("model-base-url").value.trim();
  try {
    const url = new URL(endpoint);
    if (url.protocol !== "https:" && !(url.protocol === "http:" && ["localhost","127.0.0.1","[::1]"].includes(url.hostname))) throw new Error();
    if (url.username || url.password || url.search || url.hash) throw new Error();
  } catch {
    byId("drive-enable").checked = false;
    setStatus("drive-status", "ตั้งค่า Model API URL ให้ถูกต้อง", true);
    return;
  }
  if (!vaultCryptoKey || !window.confirm("อนุญาตให้ค้นบันทึกและเอกสารใน GOD_MEMORY_CORE แล้วส่งเฉพาะส่วนที่ตรงคำถามไปยัง " + endpoint + " ในเซสชันนี้หรือไม่?")) {
    byId("drive-enable").checked = false;
    return;
  }
  driveEndpoint = endpoint;
  setStatus("drive-status", "เปิดค้นความจำกลางแล้ว");
});

byId("chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!vaultCryptoKey || byId("chat-send").disabled) return;
  const question = byId("chat-input").value.trim();
  if (!question) return;
  const driveRemember = question.match(/^(?:จำใน\s*drive\s*ว่า|remember\s*in\s*drive:)\s*(.+)$/is);
  if (driveRemember) {
    const note = driveRemember[1].trim();
    const config = currentSettings();
    if ([config.githubToken, config.modelKey].some(key => key && note.includes(key))) {
      setStatus("chat-status", "ห้ามเก็บคีย์หรือรหัสลับในความจำ", true); return;
    }
    if (!window.confirm("เพิ่มบันทึกนี้ใน GOD_MEMORY_LEDGER บน Drive ส่วนตัวหรือไม่?")) return;
    const epoch = chatEpoch;
    byId("chat-input").disabled = true;
    byId("chat-send").disabled = true;
    try {
      const receipt = await api("/api/drive/remember", {approved: true, note, category: "knowledge"});
      if (epoch === chatEpoch && vaultCryptoKey && receipt.saved) {
        byId("chat-input").value = "";
        setStatus("chat-status", "บันทึกความจำกลางแล้ว · ID " + receipt.id);
      }
    } catch (error) {
      if (epoch === chatEpoch && vaultCryptoKey) setStatus("chat-status", error.message, true);
    } finally {
      if (epoch === chatEpoch && vaultCryptoKey) {
        byId("chat-input").disabled = false;
        byId("chat-send").disabled = false;
      }
    }
    return;
  }
  const remember = question.match(/^(?:จำว่า|remember:)\s*(.+)$/is);
  if (remember) {
    const epoch = chatEpoch;
    byId("chat-send").disabled = true;
    try {
      await saveMemoryNote(remember[1]);
      if (epoch === chatEpoch && vaultCryptoKey) {
        byId("chat-input").value = "";
        setStatus("chat-status", "GOD บันทึกความจำไว้ในเครื่องแล้ว");
      }
    } catch (error) {
      if (epoch === chatEpoch && vaultCryptoKey) setStatus("chat-status", error.message, true);
    } finally {
      if (epoch === chatEpoch && vaultCryptoKey) byId("chat-send").disabled = false;
    }
    return;
  }
  const config = currentSettings();
  if (!config.modelBaseUrl || !config.modelName || !config.modelKey) {
    byId("tools-menu").open = true;
    setStatus("chat-status", "ตั้งค่า Model API และบันทึกคีย์ก่อน", true);
    return;
  }
  if (chatMessages.length && chatEndpoint !== config.modelBaseUrl &&
      !window.confirm("ปลายทางโมเดลเปลี่ยนไป ต้องการส่งบริบทแชทเดิมไปยังปลายทางใหม่หรือไม่?")) return;
  const epoch = chatEpoch;
  byId("chat-input").disabled = true;
  byId("chat-send").disabled = true;
  renderChat(question);
  setStatus("chat-status", "กำลังตอบ…");
  try {
    let notes = [];
    if (memoryEndpoint && memoryEndpoint === config.modelBaseUrl && byId("memory-enable").checked) {
      const { key, scope } = memoryScope();
      notes = await GodMemory.recall(key, scope, question);
    }
    if (epoch !== chatEpoch || !vaultCryptoKey) return;
    if (notes.length && (memoryEndpoint !== config.modelBaseUrl || !byId("memory-enable").checked)) return;
    if (driveEndpoint === config.modelBaseUrl && byId("drive-enable").checked) {
      const found = await api("/api/drive/search", {approved: true, question, include_documents: true});
      if (epoch !== chatEpoch || !vaultCryptoKey || driveEndpoint !== config.modelBaseUrl || !byId("drive-enable").checked) return;
      const merged = [];
      let count = 0;
      for (const note of [...found.notes, ...notes]) {
        const length = Array.from(note).length;
        if (merged.length === 4) break;
        if (length <= 2000 && count + length <= 6000 && !merged.includes(note)) {
          merged.push(note); count += length;
        }
      }
      notes = merged;
    }
    const reserved = notes.reduce((sum, note) => sum + Array.from(note).length, 0);
    const messages = recentChat(question, reserved);
    const result = await api("/api/chat", {
      messages,
      ...(notes.length ? {memory_approved: true, memory_notes: notes} : {}),
      model_base_url: config.modelBaseUrl,
      model_name: config.modelName,
      model_api_key: config.modelKey,
    });
    if (epoch !== chatEpoch || !vaultCryptoKey) return;
    chatEndpoint = config.modelBaseUrl;
    chatMessages.push({role: "user", content: question}, {role: "assistant", content: result.answer});
    byId("chat-input").value = "";
    setStatus("chat-status", "");
    renderChat();
  } catch (error) {
    if (epoch !== chatEpoch || !vaultCryptoKey) return;
    renderChat();
    setStatus("chat-status", error.message, true);
  } finally {
    if (epoch === chatEpoch && vaultCryptoKey) {
      byId("chat-input").disabled = false;
      byId("chat-send").disabled = false;
      byId("chat-input").focus();
    }
  }
});

initializeAccess();


// One owner click starts the scoped, read-only audit using the existing vault.
byId("god-audit").addEventListener("click", async (event) => {
  if (!vaultCryptoKey || byId("chat-send").disabled) return;
  const config = currentSettings();
  if (!config.githubToken) {
    setStatus("chat-status", "ยังไม่มี GitHub Token ใน Vault เดิม", true);
    return;
  }
  if (!confirm("ตรวจ SAW_ALL_GOD ที่ main แบบอ่านอย่างเดียว ไม่เรียก Model API และไม่แก้ไฟล์?")) return;
  const epoch = chatEpoch;
  setBusy(event.currentTarget, true);
  byId("chat-send").disabled = true;
  setStatus("chat-status", "กำลังตรวจระบบ GOD…");
  try {
    const result = await api("/api/mission/audit", {approved: true, goal: "all", github_token: config.githubToken});
    if (epoch !== chatEpoch || !vaultCryptoKey) return;
    const report = ["GOD audit: " + result.state, "Commit: " + result.commit,
      ...Object.entries(result.checks).map(([name, item]) => name + ": " + item.state + " · " + item.path),
      "Model API: $0 · ไม่ได้ทดสอบการรันโค้ดหรือ API จริง"].join("\n");
    chatMessages.push({role: "user", content: "ตรวจระบบ GOD"}, {role: "assistant", content: report});
    renderChat();
    setStatus("chat-status", "");
  } catch (error) {
    if (epoch === chatEpoch && vaultCryptoKey) setStatus("chat-status", error.message, true);
  } finally {
    setBusy(byId("god-audit"), false);
    if (epoch === chatEpoch && vaultCryptoKey) byId("chat-send").disabled = false;
  }
});

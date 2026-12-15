const VAULT_KEY = "saw-all-god-vault-v1";
const REMOTE_TOKEN_KEY = "saw-remote-access-token";
const encoder = new TextEncoder();
const decoder = new TextDecoder();
let vaultCryptoKey = null;
let vaultSalt = null;
let settings = null;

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
  const record = {
    version: 1,
    vaultId: settings.vaultId,
    salt: toBase64(vaultSalt),
    iv: toBase64(iv),
    ciphertext: toBase64(ciphertext),
  };
  localStorage.setItem(VAULT_KEY, JSON.stringify(record));
  try {
    const result = await api("/api/memory/save", { vault_id: settings.vaultId, record });
    setStatus(
      "memory-status",
      result.cloud_enabled ? "ความจำเข้ารหัสแล้ว · สำรองใน SQLite และ cloud" : "ความจำเข้ารหัสแล้ว · บันทึกใน SQLite ในเครื่อง",
    );
  } catch (error) {
    setStatus("memory-status", `บันทึกในเบราว์เซอร์แล้ว แต่ซิงก์ SQLite/cloud ไม่สำเร็จ: ${error.message}`, true);
  }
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

function migrateHistory(history) {
  return history.map((item) => {
    if (!item || typeof item !== "object" || item.repository || typeof item.question !== "string") return item;
    const newline = item.question.indexOf("\n");
    if (newline < 0) return item;
    const match = item.question.slice(0, newline).match(/^([A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+) · (.+)$/);
    if (!match) return item;
    return {
      ...item,
      repository: match[1],
      path: match[2],
      question: item.question.slice(newline + 1),
    };
  });
}

async function unlockVault() {
  if (!window.crypto?.subtle) throw new Error("เบราว์เซอร์นี้ไม่รองรับ Web Crypto; เปิดผ่าน localhost และใช้เบราว์เซอร์รุ่นใหม่");
  const passphrase = byId("vault-passphrase").value;
  if (passphrase.length < 12) throw new Error("รหัสผ่านห้องเก็บคีย์ต้องมีอย่างน้อย 12 ตัวอักษร");
  const saved = localStorage.getItem(VAULT_KEY);
  const requestedVaultId = byId("vault-id").value.trim();
  let record = saved ? JSON.parse(saved) : null;
  let vaultId = record?.vaultId || requestedVaultId;
  if (record?.vaultId && requestedVaultId && record.vaultId !== requestedVaultId) {
    throw new Error("Vault ID ไม่ตรงกับ vault ที่บันทึกอยู่ในเบราว์เซอร์นี้");
  }
  if (!vaultId) vaultId = crypto.randomUUID();
  try {
    const remote = await api("/api/memory/load", { vault_id: vaultId });
    if (remote.record) record = remote.record;
  } catch (error) {
    setStatus("memory-status", `เปิด vault จากเบราว์เซอร์ได้ แต่โหลด/ซิงก์ความจำจาก SQLite/cloud ไม่สำเร็จ: ${error.message}`, true);
  }
  if (record) {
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
    settings.history = migrateHistory(settings.history);
  } else {
    vaultSalt = crypto.getRandomValues(new Uint8Array(16));
    vaultCryptoKey = await deriveKey(passphrase, vaultSalt);
    settings = { githubToken: "", modelBaseUrl: "https://api.openai.com/v1", modelName: "", modelKey: "", history: [] };
  }
  settings.vaultId = vaultId;
  byId("vault-id").value = vaultId;
  byId("vault-id-display").textContent = vaultId;
  await persistVault();
  byId("vault-passphrase").value = "";
  byId("vault-lock").classList.add("hidden");
  byId("dashboard").classList.remove("hidden");
  fillForm();
  renderHistory();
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
  settings.history = [
    { id: crypto.randomUUID(), time: new Date().toISOString(), ...question, answer },
    ...(settings.history || []),
  ].slice(0, 30);
  await persistVault();
  renderHistory();
}

function relevantMemory(repository, path, question) {
  const terms = typeof Intl.Segmenter === "function"
    ? [...new Intl.Segmenter("th", { granularity: "word" }).segment(question.toLowerCase())]
      .filter((segment) => segment.isWordLike && segment.segment.length > 1)
      .map((segment) => segment.segment)
    : question.toLowerCase().split(/\W+/).filter((term) => term.length > 2);
  const memories = (settings?.history || [])
    .filter((item) => item.repository === repository && typeof item.question === "string" && typeof item.answer === "string")
    .map((item) => {
      const pathMatch = item.path === path ? 2 : 0;
      const previous = `${item.question}\n${item.answer}`.toLowerCase();
      const overlap = new Set(terms.filter((term) => previous.includes(term))).size;
      return { item, score: pathMatch + overlap };
    })
    .sort((left, right) => right.score - left.score || right.item.time.localeCompare(left.item.time))
    .slice(0, 3)
    .map(({ item }) => ({
      repository: item.repository,
      path: item.path,
      question: item.question.slice(0, 1000),
      answer: item.answer.slice(0, 2000),
    }));
  return JSON.stringify(memories);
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
    const location = item.repository ? `${item.repository}${item.path ? ` · ${item.path}` : ""}\n` : "";
    text.textContent = `${location}${item.question}\n${item.answer}`;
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
  for (const element of byId("dashboard").querySelectorAll("input, textarea")) element.value = "";
  byId("repository").replaceChildren();
  byId("answer").textContent = "";
  byId("history-list").replaceChildren();
  byId("vault-id-display").textContent = "";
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
    const memoryContext = byId("include-memory").checked ? relevantMemory(repository, path, question) : "[]";
    const memoryIncluded = JSON.parse(memoryContext).length > 0;
    if (!repository || !path || !question || !config.githubToken || !config.modelKey || !config.modelName) {
      throw new Error("เลือกรีโพ ใส่พาธ คำถาม และตั้งค่า GitHub/Model API ให้ครบ");
    }
    const memoryNotice = memoryIncluded ? " รวมประวัติที่เกี่ยวข้องจาก vault นี้ด้วย" : "";
    if (!window.confirm(`การทำงานนี้จะอ่านไฟล์ที่เลือกจาก GitHub และส่งไฟล์กับคำถามไปยัง Model API ที่ตั้งค่าไว้${memoryNotice} ดำเนินการหรือไม่?`)) return;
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
      memory_context: memoryContext,
    });
    byId("answer").textContent = result.answer;
    await rememberHistory({ repository, path, question }, result.answer);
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

initializeAccess();

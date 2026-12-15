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
  byId("advanced-controls").open = !settings.githubToken;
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
  discardChatProposal();
  byId("chat-log").replaceChildren();
  byId("chat-status").textContent = "";
  byId("advanced-controls").open = false;
  byId("god-audit-result").textContent = "";
  vaultCryptoKey = null;
  vaultSalt = null;
  settings = null;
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

initializeAccess();

byId("god-audit").addEventListener("click", async (event) => {
  if (!vaultCryptoKey) return;
  const key = vaultCryptoKey;
  const config = currentSettings();
  const output = byId("god-audit-result");
  if (!config.githubToken) { output.textContent = "GitHub token required."; return; }
  if (!confirm("Read-only audit of SAW_ALL_GOD main? No Model API calls.")) return;
  const button = event.currentTarget;
  setBusy(button, true);
  output.textContent = "Auditing...";
  try {
    const result = await api("/api/mission/audit", {approved: true, goal: "all", github_token: config.githubToken});
    if (vaultCryptoKey !== key) return;
    output.textContent = ["GOD audit: " + result.state, result.commit || result.reason || "",
      ...Object.entries(result.checks || {}).map(([name, item]) => name + ": " + item.state + " - " + item.path),
      "Model API cost: $0. File integrity only; not provider or runtime verification."].join("\n");
  } catch (error) {
    if (vaultCryptoKey === key) output.textContent = error.message;
  } finally {
    setBusy(button, false);
  }
});

// The send action authorizes one scoped, read-only request. No provider call.
byId("chat-send").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  if (!vaultCryptoKey || modelChatBusy) return;
  const key = vaultCryptoKey;
  const message = byId("chat-message").value.trim();
  if (!message) return;
  const config = currentSettings();
  if (!config.githubToken) {
    byId("advanced-controls").open = true;
    setStatus("chat-status", "GitHub token required in settings.", true);
    return;
  }
  chatBusy(true);
  setStatus("chat-status", "Searching GOD...");
  try {
    await persistVault();
    if (vaultCryptoKey !== key) return;
    const result = await api("/api/chat", {
      approved: true, message, github_token: config.githubToken
    });
    if (vaultCryptoKey !== key) return;
    const entry = document.createElement("div");
    entry.textContent = "WARIS: " + message + "\nGOD: " +
      (result.repository || "") + " " + (result.commit || "") + "\n" + result.answer;
    const log = byId("chat-log");
    log.append(entry);
    while (log.children.length > 20) log.firstElementChild.remove();
    byId("chat-message").value = "";
    setStatus("chat-status", result.state + " | Model API calls: 0");
  } catch (error) {
    if (vaultCryptoKey === key) setStatus("chat-status", error.message, true);
  } finally {
    chatBusy(false);
  }
});

let pendingChatProposal = null;
let modelChatBusy = false;
function discardChatProposal() {
  pendingChatProposal = null;
  byId("chat-proposal").classList.add("hidden");
  byId("chat-proposal-meta").textContent = "";
  byId("chat-proposal-content").textContent = "";
}
function chatBusy(busy) {
  modelChatBusy = busy;
  for (const id of ["chat-send","chat-model","chat-code","chat-publish","chat-discard"]) byId(id).disabled = busy;
}
async function sendModelChat(mode) {
  if (!vaultCryptoKey || modelChatBusy) return;
  const key = vaultCryptoKey;
  const message = byId("chat-message").value.trim();
  if (!message) return;
  const config = currentSettings();
  if (!config.githubToken || !config.modelKey) {
    byId("advanced-controls").open = true;
    setStatus("chat-status","Existing GitHub PAT and OpenAI API key required.",true);
    return;
  }
  if (!confirm("Send message and GOD source to OpenAI GPT-5.4 mini? Reserve $0.10 from the $2 ledger. Do not include secrets.")) return;
  discardChatProposal();
  chatBusy(true);
  setStatus("chat-status","GOD is working...");
  try {
    await persistVault();
    if (vaultCryptoKey !== key) return;
    const result = await api("/api/chat/model", {
      approved:true, mode, message, request_id:crypto.randomUUID(),
      github_token:config.githubToken, model_api_key:config.modelKey
    });
    if (vaultCryptoKey !== key) return;

    const entry = document.createElement("div");
    entry.textContent = "WARIS: " + message + "\nGOD: " +
      (result.repository || "") + " " + (result.commit || "") + "\n" +
      (result.proposal ? "Code draft ready for review." : result.answer);
    const log = byId("chat-log");
    log.append(entry);
    while (log.children.length > 20) log.firstElementChild.remove();
    if (result.proposal) {
      pendingChatProposal = result.proposal;
      byId("chat-proposal-meta").textContent = result.proposal.path + " | base " + result.proposal.base_commit;
      byId("chat-proposal-content").textContent = result.proposal.content;
      byId("chat-proposal").classList.remove("hidden");
    }
    byId("chat-message").value = "";
    const remaining = typeof result.remaining_microusd === "number" ?
      " | remaining reserved budget: $" + (result.remaining_microusd / 1000000).toFixed(2) : "";
    setStatus("chat-status",result.state + (result.reason ? " | " + result.reason : "") + remaining);
  } catch (error) {
    if (vaultCryptoKey === key) setStatus("chat-status",error.message,true);
  } finally { chatBusy(false); }
}
byId("chat-model").addEventListener("click", () => sendModelChat("ask"));
byId("chat-code").addEventListener("click", () => sendModelChat("code"));
byId("chat-discard").addEventListener("click", discardChatProposal);

byId("chat-publish").addEventListener("click", async () => {
  if (!vaultCryptoKey || modelChatBusy || !pendingChatProposal) return;
  const key = vaultCryptoKey, proposal = pendingChatProposal;
  if (!confirm("Open PR for " + proposal.path + "? No automatic merge.")) return;
  chatBusy(true);
  try {
    const result = await api("/api/chat/propose",{approved:true,github_token:currentSettings().githubToken,proposal});
    if (vaultCryptoKey !== key) return;
    setStatus("chat-status","PR submitted: " + result.url);
    discardChatProposal();
  } catch(error) {
    if (vaultCryptoKey === key) setStatus("chat-status",error.message,true);
  } finally { chatBusy(false); }
});

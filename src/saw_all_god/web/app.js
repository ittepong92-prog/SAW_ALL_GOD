const VAULT_KEY = "saw-all-god-vault-v1";
const REMOTE_TOKEN_KEY = "saw-remote-access-token";
const encoder = new TextEncoder();
const decoder = new TextDecoder();
let vaultCryptoKey = null;
let vaultSalt = null;
let settings = null;
let vaultRevision = null;
let accessReady = false;
let remoteAuthRequired = false;
let publicChatEpoch = 0;
let localAIEnabled = false;
let localConversation = [];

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

async function encryptedSnapshot(key, salt, data) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ciphertext = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, encoder.encode(JSON.stringify(data)));
  return JSON.stringify({version:1,salt:toBase64(salt),iv:toBase64(iv),ciphertext:toBase64(ciphertext)});
}
async function persistVault() {
  const key=vaultCryptoKey, expected=vaultRevision;
  if (!key || !settings || !vaultSalt) throw new Error("Unlock the vault first.");
  const next=await encryptedSnapshot(key,vaultSalt,settings);
  await GodVault.writeSnapshot(localStorage,navigator.locks,expected,next,()=>vaultCryptoKey===key);
  if (vaultCryptoKey===key) vaultRevision=next;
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

async function unlockVault(importFile = null) {
  if (!accessReady) throw new Error("ยืนยันการเชื่อมต่อก่อน");
  if (!window.crypto?.subtle) throw new Error("Web Crypto unavailable; use a current browser on localhost or private HTTPS.");
  const passphrase = byId("vault-passphrase").value;
  if (passphrase.length < 12) throw new Error("Use a vault passphrase of at least 12 characters.");
  const existing = localStorage.getItem(VAULT_KEY);
  if (importFile && (existing !== null || importFile.size > 4000000))
    throw new Error("Restore requires an empty browser vault and a backup below 4 MB. Existing data was not changed.");
  const saved = importFile ? await importFile.text() : existing;
  let key, salt, data, revision;
  if (saved !== null) {
    const record=GodVault.parseSnapshot(saved);
    salt=fromBase64(record.salt);
    key=await deriveKey(passphrase,salt);
    const plaintext=await crypto.subtle.decrypt({name:"AES-GCM",iv:fromBase64(record.iv)},key,fromBase64(record.ciphertext));
    data=JSON.parse(decoder.decode(plaintext));
    if (!data || typeof data!=="object" || Array.isArray(data)) throw new Error("Invalid vault data.");
    for (const field of ["githubToken","modelBaseUrl","modelName","modelKey"]) {
      if (data[field] !== undefined && typeof data[field] !== "string") throw new Error("Invalid vault settings.");
    }
    if (!Array.isArray(data.history)) data.history=[];
    revision=saved;
    if (importFile) await GodVault.writeSnapshot(localStorage,navigator.locks,null,saved);
    else if (localStorage.getItem(VAULT_KEY)!==saved) throw new Error("Vault changed; unlock again.");
  } else {
    salt=crypto.getRandomValues(new Uint8Array(16));
    key=await deriveKey(passphrase,salt);
    data={githubToken:"",modelBaseUrl:"https://api.openai.com/v1",modelName:"",modelKey:"",history:[]};
    revision=await encryptedSnapshot(key,salt,data);
    await GodVault.writeSnapshot(localStorage,navigator.locks,null,revision);
  }
  vaultCryptoKey=key;
  vaultSalt=salt;
  settings=data;
  vaultRevision=revision;
  byId("vault-passphrase").value="";
  byId("vault-restore-file").value="";
  clearPublicChat();
  byId("public-chat").classList.add("hidden");
  byId("vault-lock").classList.add("hidden");
  byId("dashboard").classList.remove("hidden");
  fillForm();
  byId("advanced-controls").open=!settings.modelKey;
  byId("remember-chat").checked=false;
  renderHistory();
  setStatus("connection-status","Vault unlocked. GitHub PAT is optional for public reads.");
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
      remoteAuthRequired = true;
      byId("startup-status").classList.add("hidden");
      byId("access-label").textContent = "Codespaces ส่วนตัว";
      byId("scope-note").textContent = "เชื่อมต่อผ่าน private Codespaces · ล็อกเอาต์เมื่อใช้งานเสร็จ";
      byId("vault-lock").classList.add("hidden");
      byId("remote-access").classList.remove("hidden");
      const saved = sessionStorage.getItem(REMOTE_TOKEN_KEY);
      if (saved) {
        try {
          await healthCheck(saved);
          accessReady = true;
          showPublicChat();
        } catch {
          sessionStorage.removeItem(REMOTE_TOKEN_KEY);
        }
      }
      byId("remote-logout").classList.remove("hidden");
      return;
    }
    if (!response.ok) throw new Error(data.error || "ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์ได้");
    accessReady = true;
    localAIEnabled = data.local_ai_enabled === true && data.remote_auth_required === false;
    showPublicChat();
  } catch (error) {
    setStatus("startup-status", error.message, true);
  }
}

function clearPublicChat() {
  publicChatEpoch++;
  localConversation = [];
  byId("public-search").disabled = false;
  byId("public-message").value = "";
  byId("public-log").replaceChildren();
  byId("public-log").classList.add("hidden");
  byId("public-send").disabled = false;
  setStatus("public-status", "");
}

function showPublicChat() {
  if (!accessReady || vaultCryptoKey) return;
  byId("startup-status").classList.add("hidden");
  byId("remote-access").classList.add("hidden");
  byId("vault-lock").classList.add("hidden");
  byId("vault-passphrase").value = "";
  byId("vault-restore-file").value = "";
  byId("public-remote-logout").classList.toggle("hidden", !remoteAuthRequired);
  byId("public-chat").classList.remove("hidden");
  byId("public-send").textContent = localAIEnabled ? "ส่งข้อความ" : "ค้นข้อมูล (ฟรี)";
  byId("public-search").classList.toggle("hidden", !localAIEnabled);
  byId("public-new-chat").classList.toggle("hidden", !localAIEnabled);
  byId("public-mode-description").textContent = localAIEnabled
    ? "GOD · AI บนคอม (Qwen3 4B) · ไม่ต้องใช้ API Key · ไม่มีสิทธิ์แก้ไฟล์"
    : "ค้นข้อมูลสาธารณะของ SAW_ALL_GOD ได้ทันที ไม่ต้องใช้คีย์ ไม่เรียก AI และไม่แก้ไขรีโพ";
  byId("public-message-label").textContent = localAIEnabled ? "ข้อความถึง GOD" : "ข้อความค้นหา";
  byId("public-message").placeholder = localAIEnabled ? "ถาม GOD ได้เลย…" : "เช่น README หรือโครงสร้างโปรเจกต์";
}

function showVaultUnlock() {
  if (!accessReady || vaultCryptoKey) return;
  clearPublicChat();
  byId("remote-access").classList.add("hidden");
  byId("public-chat").classList.add("hidden");
  byId("vault-remote-logout").classList.toggle("hidden", !remoteAuthRequired);
  byId("vault-lock").classList.remove("hidden");
  try {
    setStatus("vault-status", localStorage.getItem(VAULT_KEY)
      ? "ใช้รหัสเดิมเพื่อเปิดคีย์ที่บันทึกไว้ ไม่ต้องกรอกคีย์ซ้ำ"
      : "ตั้งรหัสห้องเก็บคีย์ครั้งแรก แล้วบันทึกคีย์แบบเข้ารหัส");
  } catch (error) {
    setStatus("vault-status", error.message, true);
  }
  byId("vault-passphrase").focus();
}

byId("open-vault").addEventListener("click", showVaultUnlock);
byId("back-public-chat").addEventListener("click", showPublicChat);

async function sendPublic(useAI) {
  const button = byId("public-send");
  const message = byId("public-message").value.trim();
  if (!accessReady || vaultCryptoKey || button.disabled || !message ||
      byId("public-chat").classList.contains("hidden")) return;
  const epoch = publicChatEpoch;
  button.disabled = true;
  byId("public-search").disabled = true;
  setStatus("public-status", useAI ? "GOD กำลังคิด…" : "กำลังค้นข้อมูลสาธารณะ…");
  try {
    const messages = [...localConversation.slice(-8), {role:"user",content:message}];
    while (messages.reduce((sum,item)=>sum+item.content.length,0)>12000 && messages.length>1) messages.splice(0,2);
    const result = useAI ? await api("/api/chat/local", {approved:true,messages})
      : await api("/api/chat", {approved: true, message});
    if (epoch !== publicChatEpoch || !accessReady) return;
    const entry = document.createElement("div");
    const answer = result.answer || result.reason || result.state || "";
    entry.textContent = "คุณ: " + message + "\nGOD: " + answer;
    if (useAI && result.state==="succeeded") localConversation = [...messages,{role:"assistant",content:answer}].slice(-8);
    const log = byId("public-log");
    log.classList.remove("hidden");
    log.append(entry);
    while (log.children.length > 10) log.firstElementChild.remove();
    byId("public-message").value = "";
    setStatus("public-status", "สถานะ: " + result.state + (useAI ? " · AI บนคอม" : " · ไม่เรียก AI"));
  } catch (error) {
    if (epoch === publicChatEpoch) setStatus("public-status", error.message, true);
  } finally {
    if (epoch === publicChatEpoch) {button.disabled = false;byId("public-search").disabled=false;}
  }
}
byId("public-send").addEventListener("click",()=>sendPublic(localAIEnabled));
byId("public-search").addEventListener("click",()=>sendPublic(false));
byId("public-new-chat").addEventListener("click",clearPublicChat);
byId("public-message").addEventListener("keydown",event=>{if(event.key==="Enter" && !event.shiftKey && !event.isComposing){event.preventDefault();sendPublic(localAIEnabled);}});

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
    accessReady = true;
    showPublicChat();
  } catch (error) {
    setStatus("remote-status", error.message, true);
  }
});

async function unlockAction(importFile=null) {
  const buttons=[byId("unlock-button"),byId("vault-restore"),byId("back-public-chat"),byId("vault-remote-logout")];
  if (buttons.some(b=>b.disabled)) return;
  buttons.forEach(b=>b.disabled=true);
  try {
    setStatus("vault-status","Unlocking...");
    await unlockVault(importFile);
  } catch(error) {
    setStatus("vault-status",error.name==="OperationError" ? "Incorrect passphrase or damaged backup." : error.message,true);
  } finally {buttons.forEach(b=>b.disabled=false);}
}
byId("unlock-button").addEventListener("click",()=>unlockAction());
byId("vault-passphrase").addEventListener("keydown",event=>{
  if (event.key==="Enter") {event.preventDefault();unlockAction();}
});
byId("vault-restore").addEventListener("click",()=>{
  const file=byId("vault-restore-file").files[0];
  if (!file) {setStatus("vault-status","Choose an encrypted GOD backup.",true);return;}
  if (confirm("Restore this encrypted backup into an empty vault?")) unlockAction(file);
});
byId("vault-export").addEventListener("click",()=>{
  if (!vaultCryptoKey) return;
  try {
    const saved=localStorage.getItem(VAULT_KEY);
    if (saved!==vaultRevision) throw new Error("Vault changed; unlock latest version first.");
    GodVault.parseSnapshot(saved);
    const url=URL.createObjectURL(new Blob([saved],{type:"application/json"}));
    const a=document.createElement("a");
    a.href=url;a.download="god-vault-encrypted.json";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
    setStatus("connection-status","Encrypted backup of last saved settings exported.");
  } catch(error) {setStatus("connection-status",error.message,true);}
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
  byId("owner-overview-result").textContent = "";
  byId("team-desk").open=false;
  byId("team-overview").replaceChildren();
  byId("team-result").replaceChildren();
  byId("team-status").textContent="";
  vaultCryptoKey = null;
  vaultSalt = null;
  vaultRevision = null;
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
  showPublicChat();
  setStatus("public-status", "ห้องเก็บคีย์ถูกล็อกแล้ว");
});

function logoutRemote() {
  if (!remoteAuthRequired) return;
  accessReady = false;
  sessionStorage.removeItem(REMOTE_TOKEN_KEY);
  clearVaultView();
  clearPublicChat();
  byId("public-chat").classList.add("hidden");
  byId("vault-lock").classList.add("hidden");
  byId("vault-passphrase").value = "";
  byId("vault-restore-file").value = "";
  byId("remote-access").classList.remove("hidden");
  byId("remote-token").value = "";
  setStatus("remote-status", "ออกจากระบบแล้ว");
}
for (const id of ["remote-logout","public-remote-logout","vault-remote-logout"])
  byId(id).addEventListener("click", logoutRemote);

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
  if (!config.modelKey) {
    byId("advanced-controls").open = true;
    setStatus("chat-status","OpenAI API key required. GitHub PAT is optional for public reads.",true);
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
    if (mode==="ask" && result.state==="succeeded" && result.model_calls===1 && byId("remember-chat").checked) {
      await rememberHistory(message,result.answer);
      if (vaultCryptoKey!==key) return;
    }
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
  if (!currentSettings().githubToken) {
    byId("advanced-controls").open=true;
    setStatus("chat-status","A GitHub PAT with scoped Contents and Pull requests permissions is required for PR submission.",true);
    return;
  }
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

byId("owner-overview").addEventListener("click",async(event)=>{
  if (!vaultCryptoKey) return;
  const key=vaultCryptoKey, button=event.currentTarget;
  setBusy(button,true);
  try {
    const result=await api("/api/owner/overview",{approved:true});
    if (vaultCryptoKey!==key) return;
    const receipts=result.receipts||{}, ledger=receipts.ledger, device=receipts.device;
    byId("owner-overview-result").textContent=[
      "GOD: "+result.state,
      result.owner_stopped?"Owner stop is active.":"",
      ledger?"Remaining reserved budget: $"+(ledger.remaining_microusd/1000000).toFixed(2):"",
      ledger?"Steps: "+ledger.succeeded+" succeeded / "+ledger.failed+" failed / "+ledger.blocked+" blocked / "+ledger.running+" active":"",
      device?"Host: "+device.platform+" | Python "+device.python+" | Screen not requested":"",
      "Model API calls: 0. Status evidence only."
    ].filter(Boolean).join("\n");
  } catch(error) {
    if (vaultCryptoKey===key) byId("owner-overview-result").textContent=error.message;
  } finally {setBusy(button,false);}
});


const teamStateLabels={complete:"เสร็จแล้ว",queued:"คิวงาน",blocked:"ติดข้อจำกัด",awaiting_client:"รอผู้ปฏิบัติงาน",proposed:"เสนอไอเดีย"};
function teamText(parent,tag,value) {
  const el=document.createElement(tag); el.textContent=value; parent.append(el); return el;
}
function teamResult(t) {
  const box=byId("team-result");box.replaceChildren();
  teamText(box,"strong",t.goal || t.title || "บันทึกแล้ว");
  if(t.status) teamText(box,"p",teamStateLabels[t.status]||t.status);
  if(t.blocker) teamText(box,"p",t.blocker);
  for(const m of t.artifact?.matches||[]) {
    teamText(box,"strong",m.path+" · บรรทัด "+m.line);
    teamText(box,"p",m.excerpt);
    teamText(box,"small","SHA-256: "+m.sha256);
  }
}
function teamOverview(data) {
  const box=byId("team-overview");box.replaceChildren();
  teamText(box,"h3","สมาชิกทีม");
  for (const p of data.profiles) teamText(box,"p",p.name+" · "+p.responsibility);
  teamText(box,"small","บทบาทที่ลงทะเบียน ไม่ใช่ AI ที่เปิดทำงานตลอดเวลา");
  teamText(box,"h3","ความสามารถ");
  for (const c of data.capabilities) teamText(box,"p",c.id+" · "+c.status);
  teamText(box,"h3","งานล่าสุด");
  for(const task of data.tasks) {
    const b=teamText(box,"button",(teamStateLabels[task.status]||task.status)+" · "+task.goal);
    b.className="button secondary team-task"; b.type="button";
    b.addEventListener("click",()=>teamAction({action:"get",id:task.id},false));
  }
  if(!data.tasks.length) teamText(box,"p","ยังไม่มีงาน");
  teamText(box,"h3","ไอเดียล่าสุด");
  for(const idea of data.ideas) teamText(box,"p",idea.title+" · "+(teamStateLabels[idea.status]||idea.status));
  teamText(box,"h3","กระดานกลาง");
  for(const c of data.comments) teamText(box,"p",c.author+" · "+c.text);
}
let teamBusy=false;
async function teamAction(payload, refresh=true) {
  if(teamBusy || !vaultCryptoKey) return;
  const key=vaultCryptoKey;teamBusy=true;
  setStatus("team-status","กำลังทำงาน…");
  try {
    const result=await api("/api/team",payload);
    if(vaultCryptoKey!==key) return;
    if(payload.action==="overview") teamOverview(result);
    else {
      teamResult(result);
      if(refresh) {
        const overview=await api("/api/team",{action:"overview"});
        if(vaultCryptoKey===key) teamOverview(overview);
      }
    }
    if(vaultCryptoKey===key) setStatus("team-status","เรียบร้อย · ไม่เรียก Model API");
  } catch(error) {if(vaultCryptoKey===key) setStatus("team-status",error.message,true);}
  finally {teamBusy=false;}
}
byId("team-refresh").addEventListener("click",()=>teamAction({action:"overview"}));
byId("team-research").addEventListener("click",()=>teamAction({action:"research",goal:byId("team-goal").value}));
byId("team-development").addEventListener("click",()=>teamAction({action:"development",goal:byId("team-dev-goal").value,path:byId("team-path").value}));
byId("team-idea").addEventListener("click",()=>teamAction({action:"idea",title:byId("team-idea-title").value,source:byId("team-source").value,category:byId("team-category").value}));
byId("team-comment").addEventListener("click",()=>teamAction({action:"comment",text:byId("team-comment-text").value}));

/* Local provisional memory. Only ciphertext is persisted; never log note content. */
(() => {
  "use strict";
  const DB = "god-local-memory-v1";
  const STORE = "notes";
  const MAX_NOTES = 200;
  const enc = new TextEncoder();
  const dec = new TextDecoder("utf-8", {fatal: true});
  const secret = /(?:sk-[A-Za-z0-9_-]{20,}|github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|Bearer\s+[A-Za-z0-9._-]{20,})/i;
  const aad = (scope, id) => enc.encode(JSON.stringify(["GOD-memory-v1", scope, id]));
  function validate(text) {
    if (typeof text !== "string" || !text.trim() || Array.from(text).length > 2000 || secret.test(text)) {
      throw new Error("ความจำไม่ถูกต้อง ยาวเกินกำหนด หรืออาจมีข้อมูลลับ");
    }
    return text.trim();
  }
  function open() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open(DB, 1);
      request.onupgradeneeded = () => {
        const store = request.result.createObjectStore(STORE, {keyPath: "id"});
        store.createIndex("scope", "scope", {unique: false});
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(new Error("เปิดฐานข้อมูลความจำไม่ได้"));
      request.onblocked = () => reject(new Error("ฐานข้อมูลความจำถูกล็อกโดยอีกแท็บ"));
    });
  }
  async function transaction(mode, work) {
    const db = await open();
    try {
      return await new Promise((resolve, reject) => {
        const tx = db.transaction(STORE, mode);
        let value;
        let failure;
        tx.oncomplete = () => resolve(value);
        tx.onabort = () => reject(failure || new Error("ฐานข้อมูลความจำดำเนินการไม่สำเร็จ"));
        const done = result => { value = result; };
        const fail = error => { failure = error; tx.abort(); };
        try { work(tx.objectStore(STORE), done, fail); } catch (error) { fail(error); }
      });
    } finally { db.close(); }
  }
  async function save(key, scope, text) {
    const note = validate(text);
    const id = crypto.randomUUID();
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const ciphertext = await crypto.subtle.encrypt(
      {name: "AES-GCM", iv, additionalData: aad(scope, id)}, key,
      enc.encode(JSON.stringify({text: note, time: new Date().toISOString()})));
    return transaction("readwrite", (store, done, fail) => {
      const count = store.index("scope").count(scope);
      count.onsuccess = () => {
        if (count.result >= MAX_NOTES) { fail(new Error("ความจำเต็ม 200 รายการ กรุณาลบรายการที่ไม่ใช้")); return; }
        const request = store.add({id, scope, iv, ciphertext});
        request.onsuccess = () => done(id);
      };
    });
  }
  async function list(key, scope) {
    const rows = await transaction("readonly", (store, done) => {
      const request = store.index("scope").getAll(scope, MAX_NOTES);
      request.onsuccess = () => done(request.result);
    });
    const notes = await Promise.all(rows.map(async row => {
      try {
        const data = JSON.parse(dec.decode(await crypto.subtle.decrypt(
          {name: "AES-GCM", iv: row.iv, additionalData: aad(scope, row.id)}, key, row.ciphertext)));
        return {id: row.id, text: validate(data.text), time: String(data.time)};
      } catch { throw new Error("อ่านความจำไม่ได้: คีย์ไม่ถูกต้องหรือข้อมูลเสียหาย"); }
    }));
    return notes.sort((a,b) => b.time.localeCompare(a.time));
  }
  function tokenize(value) {
    const normalized = value.normalize("NFKC").toLowerCase();
    if (typeof Intl.Segmenter === "function") {
      return [...new Intl.Segmenter("th", {granularity: "word"}).segment(normalized)]
        .filter(part => part.isWordLike && part.segment.length >= 2)
        .map(part => part.segment);
    }
    return normalized.split(/[^\p{L}\p{N}]+/u).filter(word => word.length >= 2);
  }
  function select(notes, question) {
    const words = new Set(tokenize(question));
    const ranked = notes.map(note => {
      const terms = new Set(tokenize(note.text));
      const score = [...words].reduce((sum, word) => sum + (terms.has(word) ? 1 : 0), 0);
      return {note, score};
    }).filter(item => item.score > 0).sort((a,b) => b.score-a.score);
    const result = [];
    let count = 0;
    for (const {note} of ranked) {
      const length = Array.from(note.text).length;
      if (result.length === 4) break;
      if (count + length <= 6000) { result.push(note.text); count += length; }
    }
    return result;
  }
  async function recall(key, scope, question) { return select(await list(key, scope), question); }
  async function remove(scope, id) {
    return transaction("readwrite", (store, done, fail) => {
      const request = store.get(id);
      request.onsuccess = () => {
        if (!request.result || request.result.scope !== scope) { fail(new Error("ไม่พบความจำในขอบเขตนี้")); return; }
        const deletion = store.delete(id);
        deletion.onsuccess = () => done(true);
      };
    });
  }
  async function clear(scope) {
    return transaction("readwrite", (store, done) => {
      const cursor = store.index("scope").openKeyCursor(IDBKeyRange.only(scope));
      cursor.onsuccess = () => {
        if (!cursor.result) { done(true); return; }
        store.delete(cursor.result.primaryKey);
        cursor.result.continue();
      };
    });
  }
  globalThis.GodMemory = Object.freeze({save, list, recall, remove, clear});
})();

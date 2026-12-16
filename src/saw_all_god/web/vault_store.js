"use strict";
const GodVault = (() => {
  const KEY = "saw-all-god-vault-v1";
  function parseSnapshot(raw) {
    if (typeof raw !== "string" || raw.length > 4000000) throw new Error("Invalid encrypted vault size");
    const r = JSON.parse(raw);
    if (!r || Object.keys(r).sort().join(",") !== "ciphertext,iv,salt,version" || r.version !== 1)
      throw new Error("Unsupported encrypted vault format");
    for (const field of ["salt","iv","ciphertext"]) {
      if (typeof r[field] !== "string" || !/^[A-Za-z0-9+/]+={0,2}$/.test(r[field])) throw new Error("Invalid vault encoding");
    }
    if (atob(r.salt).length !== 16 || atob(r.iv).length !== 12 || atob(r.ciphertext).length < 16)
      throw new Error("Invalid vault cryptographic record");
    return r;
  }
  async function writeSnapshot(storage, locks, expected, next, guard = () => true) {
    parseSnapshot(next);
    if (!locks || typeof locks.request !== "function") throw new Error("Browser locking unavailable; use a current browser");
    return locks.request(KEY, () => {
      if (!guard()) throw new Error("Vault locked during operation");
      if (storage.getItem(KEY) !== expected) throw new Error("Vault changed in another tab; unlock the latest version");
      storage.setItem(KEY,next);
      return next;
    });
  }
  return {parseSnapshot,writeSnapshot};
})();
if (typeof module !== "undefined" && module.exports) module.exports = GodVault;

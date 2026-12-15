"""End-to-end browser regression with synthetic data and a mocked model endpoint."""
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import MagicMock, patch
from urllib.parse import urlsplit

from saw_all_god import webapp


HARNESS = r"""
(async () => {
  const $ = id => document.getElementById(id);
  const assert = (condition, message) => { if (!condition) throw new Error(message); };
  const wait = async predicate => {
    for (let i = 0; i < 240; i++) {
      if (predicate()) return;
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    throw new Error("Timed out waiting for UI");
  };
  const report = result => fetch("/test-result", {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(result)
  });
  const send = async message => {
    $("chat-input").value = message;
    $("chat-form").requestSubmit();
    await wait(() => !$("chat-send").disabled && $("chat-input").value === "");
  };
  const stored = () => GodMemory.list(vaultCryptoKey, toBase64(vaultSalt));
  try {
    window.confirm = () => true;
    $("vault-passphrase").value = "synthetic-vault-password";
    $("unlock-button").click();
    await wait(() => !$("dashboard").classList.contains("hidden"));
    assert(!$("tools-menu").open, "Tools collapsed");
    assert(!$("memory-enable").checked, "Recall defaults to off");
    if (!sessionStorage.getItem("god-test-phase")) {
      $("model-name").value = "synthetic-model";
      $("model-key").value = "fake-test-key";
      $("model-base-url").value = "https://example.com/v1";
      $("save-settings").click();
      await wait(() => $("connection-status").textContent.includes("บันทึกการตั้งค่าแบบเข้ารหัส"));
      await send("จำว่า project unicorn is blue");
      assert((await stored()).length === 1, "Note saved");
      const db = await new Promise((resolve,reject) => {
        const req = indexedDB.open("god-local-memory-v1",1);
        req.onsuccess = () => resolve(req.result);
        req.onerror = reject;
      });
      const rows = await new Promise((resolve,reject) => {
        const req = db.transaction("notes","readonly").objectStore("notes").getAll();
        req.onsuccess = () => resolve(req.result);
        req.onerror = reject;
      });
      db.close();
      assert(rows.length === 1, "One IndexedDB record");
      assert(Object.keys(rows[0]).sort().join(",") === "ciphertext,id,iv,scope", "No plaintext record fields");
      assert(rows[0].ciphertext instanceof ArrayBuffer && rows[0].iv.length === 12, "Encrypted payload and nonce");
      const otherKey = await crypto.subtle.generateKey({name:"AES-GCM",length:256},false,["encrypt","decrypt"]);
      let rejected = false;
      try { await GodMemory.list(otherKey,toBase64(vaultSalt)); } catch { rejected = true; }
      assert(rejected,"Wrong key rejected");
      assert((await GodMemory.list(vaultCryptoKey,"different-scope")).length === 0,"Scope isolation");
      rejected = false;
      try { await GodMemory.save(vaultCryptoKey,toBase64(vaultSalt),"sk-"+"A".repeat(40)); } catch { rejected=true; }
      assert(rejected,"Obvious secret rejected");
      sessionStorage.setItem("god-test-phase","2");
      location.reload();
      return;
    }
    assert((await stored()).length === 1,"Note survives reload");
    await send("What is project unicorn?");
    $("memory-enable").click();
    assert($("memory-enable").checked,"Recall enabled");
    await send("What is project unicorn?");
    $("model-base-url").value = "https://another.example/v1";
    $("model-base-url").dispatchEvent(new Event("input"));
    assert(!$("memory-enable").checked,"Endpoint change revokes recall");
    assert(chatMessages.length === 0,"Endpoint change resets context");
    await send("What is project unicorn?");
    $("memory-list").querySelector("button").click();
    await wait(() => $("memory-list").children.length === 0);
    assert((await stored()).length === 0,"Single note deleted");
    await send("จำว่า another synthetic note");
    $("memory-clear").click();
    await wait(() => $("memory-list").children.length === 0);
    assert((await stored()).length === 0,"Memory cleared");
    $("lock-button").click();
    assert(vaultCryptoKey === null && !$("dashboard").classList.contains("visible"),"Vault locked");
    await report({ok:true});
  } catch (error) { await report({ok:false,error:String(error)}); }
})();
"""


class BrowserMemoryTests(unittest.TestCase):
    def test_real_browser_memory_lifecycle(self):
        chrome = next((path for name in ("google-chrome", "chromium", "chromium-browser")
                       if (path := shutil.which(name))), None)
        if not chrome:
            self.skipTest("Chromium not installed; browser verification unavailable")
        results = []
        event = threading.Event()

        class Handler(webapp.AgentHandler):
            def _send_static(self, filename, content_type):
                if filename == "index.html":
                    body = (webapp.STATIC_DIR / filename).read_text(encoding="utf-8")
                    body = body.replace("</head>", '<script src="/test-harness.js" defer></script></head>').encode()
                elif filename == "test-harness.js":
                    body = HARNESS.encode()
                else:
                    return super()._send_static(filename, content_type)
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if urlsplit(self.path).path == "/test-harness.js":
                    return self._send_static("test-harness.js", "text/javascript")
                return super().do_GET()

            def do_POST(self):
                if urlsplit(self.path).path == "/test-result":
                    results.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                    self.send_response(200)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    event.set()
                    return
                return super().do_POST()

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.remote_access = False
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        upstream_response = MagicMock()
        upstream_response.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"synthetic reply"}}]}'
        try:
            with tempfile.TemporaryDirectory() as profile, patch(
                    "saw_all_god.model.URL_OPENER.open", return_value=upstream_response) as upstream:
                proc = subprocess.Popen([chrome, "--headless", "--no-sandbox", "--disable-dev-shm-usage",
                    "--disable-background-networking", "--no-first-run", "--no-default-browser-check",
                    "--user-data-dir=" + profile, f"http://127.0.0.1:{server.server_port}/"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    self.assertTrue(event.wait(60), "Browser did not report a result")
                    self.assertEqual(results, [{"ok": True}])
                    self.assertEqual(upstream.call_count, 3)
                    requests = [json.loads(call.args[0].data) for call in upstream.call_args_list]
                    self.assertNotIn("project unicorn is blue", json.dumps(requests[0]))
                    self.assertIn("project unicorn is blue", json.dumps(requests[1]))
                    self.assertNotIn("project unicorn is blue", json.dumps(requests[2]))
                finally:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

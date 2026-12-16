const fs=require("node:fs");
const os=require("node:os");
const path=require("node:path");
const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),"god-browser-test-"));
const profile=path.join(tmp,"profile");
const downloads=path.join(tmp,"downloads");
fs.mkdirSync(downloads);
const delay=ms=>new Promise(r=>setTimeout(r,ms));
let server,edge,browserWs,tabWs;
const liveLocalAI=process.env.GOD_SMOKE_LOCAL_AI==="1";
async function wait(fn,label,ms=20000){
  const stop=Date.now()+ms;
  while(Date.now()<stop){try{const r=await fn();if(r)return r;}catch{}await delay(150);}
  throw Error("Timed out: "+label);
}
async function connect(url){
  const ws=new WebSocket(url);
  await new Promise((res,rej)=>{ws.addEventListener("open",res,{once:true});ws.addEventListener("error",rej,{once:true});});
  let id=0;
  const pending=new Map();
  const errors=[];
  ws.addEventListener("message",event=>{
    const m=JSON.parse(event.data);
    if(m.method==="Runtime.exceptionThrown")errors.push(m.params.exceptionDetails.text);
    const p=pending.get(m.id);
    if(p){pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result);}
  });
  return {ws,errors,call:(method,params={})=>new Promise((resolve,reject)=>{
    const n=++id;pending.set(n,{resolve,reject});ws.send(JSON.stringify({id:n,method,params}));
    setTimeout(()=>{if(pending.delete(n))reject(Error("CDP timeout: "+method));},10000).unref();
  })};
}
(async()=>{
  const py='from http.server import ThreadingHTTPServer; from pathlib import Path; import sys; from saw_all_god.webapp import AgentHandler; s=ThreadingHTTPServer(("127.0.0.1",0),AgentHandler); s.mission_state_path=Path(sys.argv[1])/"test.sqlite"; s.local_ai_enabled=sys.argv[2]=="1"; print(s.server_port,flush=True); s.serve_forever()';
  server=spawn("python",["-u","-c",py,tmp,liveLocalAI?"1":"0"],{env:{...process.env,PYTHONPATH:path.join(process.cwd(),"src")},windowsHide:true});
  let output="";
  server.stdout.on("data",b=>output+=b.toString());
  const port=await wait(()=>/^\d+\s*$/.test(output.trim())&&Number(output.trim()),"isolated app");
  edge=spawn("C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",["--headless=new","--disable-gpu","--no-first-run","--no-default-browser-check","--remote-debugging-address=127.0.0.1","--remote-debugging-port=0","--user-data-dir="+profile,"about:blank"],{windowsHide:true,stdio:"ignore"});
  const dt=await wait(()=>fs.readFileSync(path.join(profile,"DevToolsActivePort"),"utf8").trim().split(/\r?\n/),"isolated Edge");
  const base="http://127.0.0.1:"+dt[0];
  browserWs=await connect("ws://127.0.0.1:"+dt[0]+dt[1]);
  await browserWs.call("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:downloads});
  const targets=await (await fetch(base+"/json/list")).json();
  const target=targets.find(x=>x.type==="page");
  tabWs=await connect(target.webSocketDebuggerUrl);
  await tabWs.call("Runtime.enable");
  await tabWs.call("Page.enable");
  const evaluate=async expression=>{
    const r=await tabWs.call("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true});
    if(r.exceptionDetails)throw Error("Browser evaluation error");
    return r.result.value;
  };
  await tabWs.call("Page.navigate",{url:"http://127.0.0.1:"+port+"/"});
  const publicReady=()=>wait(()=>evaluate('document.readyState==="complete" && !document.getElementById("public-chat").classList.contains("hidden") && document.getElementById("vault-lock").classList.contains("hidden") && document.getElementById("dashboard").classList.contains("hidden")'),"keyless start");
  const openVault=async()=>{
    await publicReady();
    await evaluate('document.getElementById("open-vault").click();true');
    await wait(()=>evaluate('!document.getElementById("vault-lock").classList.contains("hidden") && document.getElementById("public-chat").classList.contains("hidden")'),"vault on demand");
  };
  await publicReady();
  if(liveLocalAI){
    assert.equal(await evaluate('document.getElementById("public-send").textContent'),"ส่งข้อความ");
    await evaluate('document.getElementById("public-message").value="สวัสดี คุณชื่ออะไร ตอบสั้น ๆ";document.getElementById("public-send").click();true');
    await wait(()=>evaluate('document.getElementById("public-status").textContent.includes("succeeded") && document.getElementById("public-log").textContent.includes("GOD:")'),"real local model through browser",120000);
    console.log("LIVE_LOCAL_AI=PASS: "+await evaluate('document.getElementById("public-log").textContent'));
    await evaluate('document.getElementById("public-new-chat").click();true');
    assert.equal(await evaluate('document.getElementById("public-log").textContent'),"");
  }
  // Stub only the public search in this synthetic browser profile; assert no key or provider request.
  await evaluate(`(()=>{const original=window.fetch;window.fetch=async(input,opts)=>{if(input==="/api/chat"){const data=JSON.parse(opts.body);if(JSON.stringify(data)!==JSON.stringify({approved:true,message:"README"}))throw Error("Unexpected credentials or payload");return new Response(JSON.stringify({state:"succeeded",answer:"Synthetic public result",model_calls:0}),{status:200,headers:{"Content-Type":"application/json"}})}return original(input,opts)};document.getElementById("public-message").value="README";document.getElementById(document.getElementById("public-search").classList.contains("hidden")?"public-send":"public-search").click();return true})()`);
  await wait(()=>evaluate('document.getElementById("public-log").textContent.includes("Synthetic public result")'),"keyless read-only result");
  await openVault();
  const unlock='document.getElementById("vault-passphrase").value="synthetic-test-passphrase-123";document.getElementById("unlock-button").click();true';
  await evaluate(unlock);
  await wait(()=>evaluate('!document.getElementById("dashboard").classList.contains("hidden")'),"vault unlock");
  await evaluate('document.getElementById("model-name").value="synthetic-test-model";document.getElementById("save-settings").click();true');
  await wait(()=>evaluate('document.getElementById("connection-status").textContent.includes("บันทึก") && !document.getElementById("connection-status").classList.contains("error")'),"settings saved");
  await evaluate('document.getElementById("owner-overview").click();true');
  await wait(()=>evaluate('document.getElementById("owner-overview-result").textContent.includes("Remaining reserved budget: $2.00")'),"ledger/device overview");
  await evaluate('document.getElementById("vault-export").click();true');
  const file=await wait(()=>fs.readdirSync(downloads).find(f=>f.endsWith(".json")),"encrypted backup download");
  const backup=JSON.parse(fs.readFileSync(path.join(downloads,file),"utf8"));
  assert.deepEqual(Object.keys(backup).sort(),["ciphertext","iv","salt","version"]);
  assert.equal(backup.version,1);
  await tabWs.call("Page.reload",{ignoreCache:true});
  await openVault();
  await evaluate(unlock);
  await wait(()=>evaluate('!document.getElementById("dashboard").classList.contains("hidden") && document.getElementById("model-name").value==="synthetic-test-model"'),"saved setting survives reload");
  await tabWs.call("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:2,mobile:true});
  assert.equal(await evaluate('document.documentElement.scrollWidth<=window.innerWidth'),true);
  assert.equal(await evaluate('document.getElementById("chat-model").getBoundingClientRect().height>=44'),true);
  assert.deepEqual(tabWs.errors,[]);
  // A second synthetic tab must not overwrite the first tab's newer snapshot.
  const first=tabWs;
  const secondTarget=await browserWs.call("Target.createTarget",{url:"http://127.0.0.1:"+port+"/"});
  const secondInfo=await wait(async()=> (await (await fetch(base+"/json/list")).json()).find(x=>x.id===secondTarget.targetId),"second tab");
  tabWs=await connect(secondInfo.webSocketDebuggerUrl);
  await tabWs.call("Runtime.enable");
  await tabWs.call("Page.enable");
  await openVault();
  await evaluate(unlock);
  await wait(()=>evaluate('!document.getElementById("dashboard").classList.contains("hidden")'),"second vault unlock");
  const second=tabWs;
  tabWs=first;
  await evaluate('document.getElementById("model-name").value="newer-test-model";document.getElementById("save-settings").click();true');
  await wait(()=>evaluate('document.getElementById("connection-status").textContent.includes("บันทึก") && !document.getElementById("connection-status").classList.contains("error")'),"first tab save");
  await delay(300);
  tabWs=second;
  await evaluate('document.getElementById("model-name").value="stale-test-model";document.getElementById("save-settings").click();true');
  await wait(()=>evaluate('document.getElementById("connection-status").textContent.includes("Vault changed")'),"stale write denied");
  assert.deepEqual(tabWs.errors,[]);
  second.ws.close();
  first.ws.close();
  // A distinct synthetic browser context starts without any existing Vault.
  const context=await browserWs.call("Target.createBrowserContext",{disposeOnDetach:true});
  const fresh=await browserWs.call("Target.createTarget",{url:"http://127.0.0.1:"+port+"/",browserContextId:context.browserContextId});
  const freshInfo=await wait(async()=> (await (await fetch(base+"/json/list")).json()).find(x=>x.id===fresh.targetId),"fresh context");
  tabWs=await connect(freshInfo.webSocketDebuggerUrl);
  await tabWs.call("Runtime.enable");
  await tabWs.call("Page.enable");
  await openVault();
  await tabWs.call("DOM.enable");
  const dom=await tabWs.call("DOM.getDocument");
  const input=await tabWs.call("DOM.querySelector",{nodeId:dom.root.nodeId,selector:"#vault-restore-file"});
  await tabWs.call("DOM.setFileInputFiles",{nodeId:input.nodeId,files:[path.join(downloads,file)]});
  await evaluate('window.confirm=()=>true;document.getElementById("vault-passphrase").value="incorrect-test-passphrase";document.getElementById("vault-restore").click();true');
  await wait(()=>evaluate('document.getElementById("vault-status").textContent.includes("Incorrect passphrase")'),"wrong backup passphrase rejected");
  await evaluate('document.getElementById("vault-passphrase").value="synthetic-test-passphrase-123";document.getElementById("vault-restore").click();true');
  await wait(()=>evaluate('!document.getElementById("dashboard").classList.contains("hidden") && document.getElementById("model-name").value==="synthetic-test-model"'),"authenticated backup restore");
  await evaluate('document.getElementById("lock-button").click();true');
  await publicReady();
  await openVault();
  const dom2=await tabWs.call("DOM.getDocument");
  const input2=await tabWs.call("DOM.querySelector",{nodeId:dom2.root.nodeId,selector:"#vault-restore-file"});
  await tabWs.call("DOM.setFileInputFiles",{nodeId:input2.nodeId,files:[path.join(downloads,file)]});
  await evaluate('document.getElementById("vault-passphrase").value="synthetic-test-passphrase-123";document.getElementById("vault-restore").click();true');
  await wait(()=>evaluate('document.getElementById("vault-status").textContent.includes("Existing data was not changed")'),"existing vault overwrite denied");
  assert.deepEqual(tabWs.errors,[]);
  console.log("BROWSER_SMOKE=PASS: keyless public start and synthetic lookup, on-demand unlock, save, backup, reload, overview, mobile layout, stale-write denial, wrong-passphrase denial, restore, lock returns to keyless mode, existing-vault protection, no JS exceptions");
})().catch(e=>{console.error("BROWSER_SMOKE=FAIL: "+e.message);process.exitCode=1;}).finally(async()=>{
  if(browserWs){try{await browserWs.call("Browser.close");}catch{}browserWs.ws.close();}
  if(tabWs)tabWs.ws.close();
  if(edge&&!edge.killed)edge.kill();
  if(server&&!server.killed)server.kill();
  await delay(500);
  try{fs.rmSync(tmp,{recursive:true,force:true});}catch{}
});

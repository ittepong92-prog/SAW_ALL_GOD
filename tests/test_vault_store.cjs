const assert = require("node:assert/strict");
const {parseSnapshot, writeSnapshot} = require("../src/saw_all_god/web/vault_store.js");
const key="saw-all-god-vault-v1";
const snapshot=JSON.stringify({version:1,salt:Buffer.alloc(16).toString("base64"),iv:Buffer.alloc(12).toString("base64"),ciphertext:Buffer.alloc(32).toString("base64")});
(async()=>{
  let current=null;
  const storage={getItem:()=>current,setItem:(k,v)=>{assert.equal(k,key);current=v;}};
  const locks={request:async(name,callback)=>callback()};
  assert.equal(parseSnapshot(snapshot).version,1);
  assert.throws(()=>parseSnapshot('{"version":2}'));
  assert.throws(()=>parseSnapshot(snapshot.replace('"version":1','"version":1,"secret":"x"')));
  await writeSnapshot(storage,locks,null,snapshot);
  await assert.rejects(writeSnapshot(storage,locks,null,snapshot),/changed/);
  assert.equal(current,snapshot);
  await assert.rejects(writeSnapshot(storage,locks,snapshot,snapshot,()=>false),/locked/);
  await assert.rejects(writeSnapshot(storage,null,snapshot,snapshot),/locking/);
  assert.equal(current,snapshot);
  console.log("Vault snapshot tests: passed");
})().catch(error=>{console.error(error.message);process.exitCode=1;});

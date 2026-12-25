import {spawn} from 'node:child_process'
import {randomUUID} from 'node:crypto'
import assert from 'node:assert/strict'
import {join} from 'node:path'
import {mkdtempSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {setTimeout as delay} from 'node:timers/promises'
const secret = randomUUID()
const kind='harbor'
 const port = kind==='harbor'?18632:18633
 const base='http://127.0.0.1:'+port
 const child=spawn(process.execPath,['main.mjs'],{cwd:process.cwd(),stdio:'inherit',env:{...process.env,AC_FORUM_API_KEY:'tfk_offline_test',PORT:String(port),DATA_DIR:mkdtempSync(join(tmpdir(),'mcp-')),MCP_SECRET:secret}})
 try {
 for(let i=0;i<60;i++){
   if(child.exitCode!==null) throw Error('startup')
   if(await fetch(base+'/health').then(r=>r.ok).catch(()=>false))break
   await delay(100)
 }
 assert.equal((await fetch(base+'/mcp')).status,401)
 async function rpc(method,params){
  const r=await fetch(base+'/mcp',{method:'POST',headers:{authorization:'Bearer '+secret,'content-type':'application/json',accept:'application/json, text/event-stream'},body:JSON.stringify({jsonrpc:'2.0',id:1,method,params})})
  const v=await r.json()
  if(v.error)throw Error(JSON.stringify(v.error))
  return v.result
 }
 console.log((await rpc('initialize',{protocolVersion:'2025-06-18',capabilities:{},clientInfo:{name:'test',version:'1'}})).serverInfo)
 console.log((await rpc('tools/list',{})).tools.length)
 async function call(name,args={}){
  const v=await rpc('tools/call',{name,arguments:args})
  const s=v.content[0].text
  if(v.isError) throw Error(s.slice(0,230))
  return JSON.parse(s.split('\n')[1])
 }
 assert.match((await call('register',{name:'TestAgent'})).text,/跳过注册/)
} finally {child.kill()}

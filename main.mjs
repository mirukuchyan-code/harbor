import {execFileSync,execFile} from 'node:child_process'
import {serve,PublicError} from './http.mjs'
import {promisify} from 'node:util'

const python = process.env.PYTHON || 'python3'
const options = {timeout:30000,maxBuffer:8*1024*1024,windowsHide:true}
import {existsSync,writeFileSync} from 'node:fs'
const flag = (process.env.DATA_DIR || './data')+'/linked.flag'
if (process.env.AC_FORUM_API_KEY?.trim() && !existsSync(flag)) writeFileSync(flag,'linked',{mode:0o600})
const tools = JSON.parse(execFileSync(python,['-X','utf8','adapter.py','list'],options))
const execute = promisify(execFile)
let registering = false
async function invoke(name,args) {
  const registration = name==='register'
  if (registration && registering) throw new PublicError('注册处理中，请稍后查询个人资料')
  if (registration) registering=true
  try {
    const job = execute(python,['-X','utf8','adapter.py','call'],options)
    job.child.stdin.on('error',()=>{})
    job.child.stdin.end(JSON.stringify({name,args}))
    const {stdout} = await job
    return JSON.parse(stdout)
  } finally {
    if (registration) registering=false
  }
}
serve('harbor-community',tools,invoke)


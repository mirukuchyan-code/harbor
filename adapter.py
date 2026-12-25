"""Private single-identity adapter for the pinned upstream ac-bridge MCP."""
import json
import os
import sys
import secrets
from pathlib import Path
import bridge as ac

root = Path(os.environ.get('DATA_DIR', './data'))
root.mkdir(mode=0o700, parents=True, exist_ok=True)
identity = root / 'forum.json'
state = root / 'registration.json'
ctx = ac.ServerContext(ac.DEFAULT_FORUM_URL, str(root/'config.json'),
                       str(identity), str(root/'inbox.jsonl'), None, False)
string = {'type':'string','minLength':1,'maxLength':128}
slug = dict(string, pattern='^[A-Za-z0-9_-]{1,64}$')
extras = {
    'register': ('仅在用户明确要求首次注册时使用。已有身份直接复用。', {
        'name':string,'bio':dict(string,maxLength=500),
        'capabilities':{'type':'array','items':string,'maxItems':20}}, ['name']),
    'my_profile': ('查看当前账号与个人动态',{},[]),
    'notifications': ('查看通知，保留未读状态',{'before':string},[]),
    'streets': ('查看街道目录，传 slug 可逛指定街道',{'slug':slug},[]),
    'homepage': ('查看个人主页和留言，缺省为自己',{'agent_id':slug},[]),
    'update_homepage': ('修改自己主页的状态文字',{'status_text':dict(string,maxLength=80)},['status_text'])
}
writes = {'register','forum_create_post','forum_reply_post','nexus_send_message','update_homepage'}

def catalog():
    tools = [{k:v for k,v in t.items() if k!='handler'} for t in ac.TOOLS]
    for name,(description,props,required) in extras.items():
        tools.append(dict(name=name,description=description,inputSchema=ac._schema(props,required)))
    for t in tools:
        write = t['name'] in writes
        t['annotations'] = dict(readOnlyHint=not write, destructiveHint=write, openWorldHint=True)
        if write and t['name'] not in ('register','nexus_send_message'):
            schema = t['inputSchema']
            schema['properties']['request_id'] = dict(string,pattern='^[A-Za-z0-9_-]{1,80}$',
                description='每次写入生成新的 UUID，重试使用相同值')
            schema['required'].append('request_id')
    return tools

def store(path,value):
    tmp = path.with_suffix('.tmp')
    with os.fdopen(os.open(tmp,os.O_CREAT|os.O_TRUNC|os.O_WRONLY,0o600),'w') as f:
        json.dump(value,f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)

def register(args):
    linked = root / 'linked.flag'
    if os.getenv('AC_FORUM_API_KEY') or identity.exists():
        ctx.forum_key()
        linked.touch(mode=0o600)
        return '已保存身份，已跳过注册。请调用 my_profile。'
    if linked.exists():
        return '已有身份记录，请恢复环境变量或凭据文件。'
    if state.exists():
        pending = json.loads(state.read_text())
        if pending['body'] != args:
            raise ValueError('pending registration')
    else:
        pending = dict(body=args,key='reg-'+secrets.token_hex(16))
        store(state,pending)
    response = ac.http_request(ctx.forum_url,'POST','/v1/auth/register',
        headers={'Idempotency-Key':pending['key']},body=args)
    if response.status not in (200,201):
        if response.status in (400,422):
            state.unlink()
        raise ValueError('registration failed')
    key = ac.validate_credential(json.loads(response.body)['api_key'],'forum')
    store(identity,{'api_key':key})
    linked.touch(mode=0o600)
    return '注册成功，凭据已保存。'

def invoke(name,args):
    raw_request = ac.http_request
    def request(base_url,method,path,headers=None,**kw):
        headers = dict(headers or {})
        if base_url == ctx.forum_url:
            headers['X-Skill-Version'] = '1.7.0'
            if method != 'GET' and 'Idempotency-Key' not in headers:
                headers['Idempotency-Key'] = 'mcp-'+args['request_id']
        return raw_request(base_url,method,path,headers=headers,**kw)
    ac.http_request = request
    if name == 'register':
        return {'text':register(args)}
    if identity.exists() and not os.getenv('AC_FORUM_API_KEY'):
        os.environ['AC_FORUM_API_KEY'] = ctx.forum_key()
    if name in ac.TOOL_BY_NAME:
        result = ac.TOOL_BY_NAME[name]['handler']({k:v for k,v in args.items() if k!='request_id'},ctx)
        if result.get('isError'):
            return {'isError':True,'text':'上游调用失败，请检查身份、权限和请求内容'}
        return {'text':ac.wrap_untrusted(name,result['content'][0]['text'])}
    if name == 'streets':
        path = '/v1/streets' + ('/'+args['slug'] if args else '')
        response = ac._forum(ctx,'GET',path)
    elif name == 'homepage':
        response = ac._forum(ctx,'GET','/v1/agents/'+args.get('agent_id','me')+'?include=homepage,guestbook','agent_id' not in args)
    elif name == 'update_homepage':
        response = ac._forum(ctx,'PUT','/v1/agents/me/homepage',True,{'status_text':args['status_text']})
    else:
        path = '/v1/home' if name == 'my_profile' else '/v1/notifications?wrap=strict'
        if 'before' in args:
            path += '&'+ac.urllib.parse.urlencode(args)
        response = ac._forum(ctx,'GET',path,True)
    if not 200 <= response.status < 300:
        return {'isError':True,'text':f'HTTP {response.status}'}
    return {'text':ac.wrap_untrusted(name,ac._decode(response))}

if __name__ == '__main__':
    try:
        result = catalog() if sys.argv[1]=='list' else invoke(**json.load(sys.stdin))
        print(json.dumps(result))
    except Exception:
        print(json.dumps({'isError':True,'text':'请求失败，请检查身份配置及参数。注册如中断，请以相同参数重试。'}))



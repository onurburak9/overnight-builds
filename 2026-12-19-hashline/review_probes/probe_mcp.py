import json, subprocess, sys
def session(msgs, mode='rebase'):
    p = subprocess.run([sys.executable, '-I', '/home/user/on19/hashline_mcp.py'], input='\n'.join(msgs)+'\n',
        capture_output=True, text=True, cwd='/tmp/review/root', env={'HASHLINE_MODE': mode})
    return p.stdout, p.stderr[-300:], p.returncode
def call(i, name, args): return json.dumps({"jsonrpc":"2.0","id":i,"method":"tools/call","params":{"name":name,"arguments":args}})
cases = {
 'escape ..': [call(1,'hl_read',{'path':'../outside/s.txt'})],
 'escape abs': [call(1,'hl_read',{'path':'/etc/hostname'})],
 'symlink': [call(1,'hl_read',{'path':'link.txt'})],
 'bad start': [call(1,'hl_read',{'path':'a.py','start':'x'}), call(2,'hl_read',{'path':'a.py'})],
 'str end': [call(1,'hl_read',{'path':'a.py','end':'1'}), call(2,'hl_read',{'path':'a.py'})],
 'binary': [call(1,'hl_read',{'path':'bin.dat'}), call(2,'hl_read',{'path':'a.py'})],
 'args list': [json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"hl_read","arguments":["a.py"]}}), call(2,'hl_read',{'path':'a.py'})],
 'non-dict msg': ['[1,2]', call(2,'hl_read',{'path':'a.py'})],
 'patch not str': [call(1,'hl_edit',{'patch':5}), call(2,'hl_read',{'path':'a.py'})],
 'stale tag strict': [call(1,'hl_edit',{'patch':'[a.py#0000]\nPUT 1:\n+x\n'})],
 'dir path': [call(1,'hl_read',{'path':'.'})],
 'edit new file': [call(1,'hl_edit',{'patch':'[new.py#0000]\nPUT >$:\n+x\n'})],
}
for k,v in cases.items():
    out, err, rc = session(v)
    print('==',k,'rc',rc); print(out.strip()[:400]); 
    if err.strip(): print('STDERR:', err.strip().splitlines()[-1])

import os, sys, subprocess, socket, secrets, re, time, select, json, hashlib, struct
from pathlib import Path
if len(sys.argv)!=3:
    raise SystemExit('usage: python3 tests/verify_local_http.py /absolute/altra /absolute/stories.gguf')
bin=str(Path(sys.argv[1]).resolve())
model=str(Path(sys.argv[2]).resolve())
env={'PATH':'/usr/bin:/bin','LC_ALL':'C'}
assert hashlib.sha256(Path(model).read_bytes()).hexdigest()=='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
assert subprocess.run([bin,'serve-local',model,'0','1'],env=env,capture_output=True,timeout=15).returncode==2
env['ALTRA_HTTP_TOKEN']='invalid'
assert subprocess.run([bin,'serve-local',model,'0','1'],env=env,capture_output=True,timeout=15).returncode==2
key=secrets.token_hex(32);env['ALTRA_HTTP_TOKEN']=key
p=subprocess.Popen([bin,'serve-local',model,'0','14'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
try:
    r,_,_=select.select([p.stderr],[],[],20)
    assert r, 'no readiness'
    ready=p.stderr.readline().decode().strip()
    match=re.search(r'http://127\.0\.0\.1:(\d+)',ready);assert match, (ready,p.poll())
    port=int(match.group(1))
    assert ready.find(key)<0
    state=Path('/proc/net/tcp').read_text().splitlines()
    binds=[ln.split()[1] for ln in state[1:] if ln.split()[1].endswith(f':{port:04X}') and ln.split()[3]=='0A']
    assert binds==[f'0100007F:{port:04X}'],binds
    print('startup: actual loopback-only TCP bind, no key in log')
    def parse(data):
        head,body=data.split(b'\r\n\r\n',1)
        lines=head.decode().split('\r\n');status=int(lines[0].split()[1]);headers={k.lower():v.strip() for k,v in (s.split(':',1) for s in lines[1:])}
        assert headers['connection']=='close' and headers['cache-control']=='no-store' and headers['content-type']=='application/json'
        assert int(headers['content-length'])==len(body)
        return status,json.loads(body),headers
    def req(method='GET',path='/health',extra='',body=b'',auth=True,host=None,partial=False,timeout=20):
        host=host or f'127.0.0.1:{port}'
        head=f'{method} {path} HTTP/1.1\r\nHost: {host}\r\n'+(f'Authorization: Bearer {key}\r\n' if auth else '')+extra+'\r\n'
        with socket.create_connection(('127.0.0.1',port),timeout=5) as s:
            s.settimeout(timeout)
            if partial:
                s.sendall(head.encode()+body[:4]);time.sleep(.1);s.sendall(body[4:])
            else:s.sendall(head.encode()+body)
            data=b''
            while True:
                chunk=s.recv(4096)
                if not chunk:break
                data+=chunk
                assert len(data)<100000
        return parse(data)
    actual=[]
    def assert_status(expected,*args,**kwargs):
        status,body,h=req(*args,**kwargs)
        assert status==expected,(status,body,expected)
        actual.append(status)
        return body,h
    assert assert_status(200)[0]['status']=='ready'
    assert assert_status(401,auth=False)[1]['www-authenticate']=='Bearer'
    assert_status(400,host='evil.invalid')
    m=assert_status(200,path='/altra/v1/models')[0]['models'][0]
    assert m['sha256']==hashlib.sha256(Path(model).read_bytes()).hexdigest()
    caps=assert_status(200,path='/altra/v1/capabilities')[0]; assert not caps['openai_compatible'] and not caps['streaming'] and not caps['network_fallback']
    assert_status(404,path='/v1/completions')
    bad=b'{"input_ids":[-1],"max_tokens":1}'
    assert_status(400,'POST','/altra/v1/generate',f'Content-Type: application/json\r\nContent-Length: {len(bad)}\r\n',bad)
    assert_status(400,'POST','/altra/v1/generate','Content-Type: application/json\r\nContent-Length: 2\r\ncontent-length: 2\r\n',b'{}')
    assert_status(413,'POST','/altra/v1/generate','Content-Type: application/json\r\nContent-Length: 999999\r\n')
    prompt=[9038,2501];body=json.dumps({'input_ids':prompt,'max_tokens':8}).encode()
    extra=f'Content-Type: application/json\r\nContent-Length: {len(body)}\r\n'
    first=assert_status(200,'POST','/altra/v1/generate',extra,body,partial=True)[0]
    oracle=subprocess.check_output([bin,'run-ids',model,'8',*map(str,prompt)],timeout=30)
    expected=list(map(int,oracle.split()))
    assert first['token_ids']==expected,(first,expected)
    second=assert_status(200,'POST','/altra/v1/generate',extra,body)[0]
    assert second==first
    with socket.create_connection(('127.0.0.1',port),timeout=5) as s:
        s.settimeout(8)
        s.sendall(b'GET /health HTTP/1.1\r\n')
        start=time.monotonic();data=b''
        while True:
            chunk=s.recv(4096)
            if not chunk:break
            data+=chunk
        elapsed=time.monotonic()-start
        status,_,_=parse(data)
        assert status==408 and 4.0<=elapsed<=7.0,(status,elapsed)
        actual.append(status)
        print(f'absolute read deadline: status 408 in {elapsed:.3f}s')
    with socket.create_connection(('127.0.0.1',port),timeout=5) as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0))
        s.sendall(b'GET /health HTTP/1.1\r\n')
    assert assert_status(200)[0]['status']=='ready'
    out,err=p.communicate(timeout=15)
    assert p.returncode==0 and out==b'' and key.encode() not in err
    print('HTTP status sequence:',actual)
    print('real TinyStories tokens, direct native CLI parity, repeated separate sessions:',expected)
    print('14 connection cap, abrupt peer disconnect and readiness afterwards; clean exit, no stdout leak')
finally:
    if p.poll() is None:
        p.kill();p.wait()

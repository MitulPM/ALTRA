#!/usr/bin/env python3
"""Future exact isolated Aider ask-mode witness; preflight fails closed."""
import hashlib,http.client,http.server,importlib.metadata,json,os,re,secrets,select,shutil,socket,subprocess,sys,tempfile,threading
from pathlib import Path
VERSION='0.86.2'; MODEL='qwen25-pinned-q8'
SHA='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
def digest(p):return hashlib.file_digest(Path(p).open('rb'),'sha256').hexdigest()
def isolation():
    try:
        names=[name for _,name in socket.if_nameindex()]
        if names!=['lo']:return False,'nonloopback network interfaces present'
        with socket.socket() as s:
            s.bind(('127.0.0.1',0));s.listen(1);addr=s.getsockname()
            with socket.create_connection(addr,timeout=2) as c:
                x,_=s.accept();x.close()
        return True,'loopback-only interfaces and real TCP verified'
    except Exception as e:return False,f'{type(e).__name__}: {e}'
def exact_dependencies(metadata):
    from packaging.requirements import Requirement
    deps=[]
    for value in metadata['requires_dist']:
        r=Requirement(value)
        if r.marker and not r.marker.evaluate({'extra':''}):continue
        try:v=importlib.metadata.version(r.name)
        except importlib.metadata.PackageNotFoundError:v=None
        deps.append(dict(name=r.name,requirement=str(r.specifier),installed=v,exact=v is not None and r.specifier.contains(v)))
    return deps
def child():
    # This audit guard is defense in depth, NOT an OS security boundary.
    cwd=Path(os.environ['AIDER_FIXTURE_ROOT']).resolve();port=int(os.environ['AIDER_LOCAL_PORT'])
    blocked=[]
    def inside(p):
        if isinstance(p,int):return True
        try:return Path(os.fsdecode(p)).resolve().is_relative_to(cwd)
        except Exception:return False
    def audit(event,args):
        if event=='socket.connect' and args[1]!=('127.0.0.1',port):
            blocked.append('connect');raise RuntimeError('nonapproved socket refused')
        if event=='socket.getaddrinfo' and (args[0] not in ('127.0.0.1',b'127.0.0.1') or args[1]!=port):
            blocked.append('DNS');raise RuntimeError('nonapproved lookup refused')
        if event.startswith(('subprocess.','os.exec','os.spawn','os.posix_spawn','os.system','os.fork','pty.spawn')):
            blocked.append('process');raise RuntimeError('agent command execution refused')
        if event=='open':
            p,mode,flags=args
            if isinstance(flags,int) and flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND) and not inside(p):
                blocked.append('write');raise RuntimeError('outside-fixture write refused')
        if event in ('os.remove','os.rmdir','os.mkdir','os.chmod','os.chown','os.utime','os.truncate') and not inside(args[0]):
            blocked.append('mutation');raise RuntimeError('outside-fixture mutation refused')
        if event in ('os.rename','os.link','os.symlink') and (not inside(args[0]) or not inside(args[1])):
            blocked.append('mutation');raise RuntimeError('outside-fixture mutation refused')
    sys.addaudithook(audit)
    try:
        from aider.main import main
        sys.argv=['aider',*sys.argv[2:]]
        return main()
    finally:print('ALTRA_AIDER_AUDIT_DENIAL_COUNTS='+json.dumps({x:blocked.count(x) for x in sorted(set(blocked))}),file=sys.stderr)
def main():
    if len(sys.argv)>1 and sys.argv[1]=='--child':raise SystemExit(child())
    root=Path(__file__).resolve().parent
    metadata_path=Path(sys.argv[2]) if len(sys.argv)>2 else root/'official-metadata.json'
    md=json.loads(metadata_path.read_text());assert md['version']==VERSION
    deps=exact_dependencies(md);ok,reason=isolation()
    try:version=importlib.metadata.version('aider-chat')
    except importlib.metadata.PackageNotFoundError:version=None
    preflight={'schema':1,'official_version':VERSION,'installed_version':version,'dependencies':len(deps),'exact_dependencies':sum(x['exact'] for x in deps),'network_isolation_verified':ok,'network_reason':reason,'tmp_free_bytes':shutil.disk_usage('/tmp').free,'actual_agent_execution':False,'actual_native_requests':0}
    if len(sys.argv)<2 or sys.argv[1]=='--preflight':
        print(json.dumps(preflight,indent=2));return 0
    if sys.argv[1]!='--run' or len(sys.argv)!=7:raise SystemExit('usage: --run official-metadata.json ALTRA QWEN full-wheel-lock.json WHEELHOUSE')
    if not ok or version!=VERSION or not all(x['exact'] for x in deps):
        print(json.dumps(preflight,indent=2));return 2
    B,Q,lockpath,house=map(lambda x:Path(x).resolve(strict=True),sys.argv[3:7]);assert digest(Q)==SHA
    # Require a complete official wheel hash lock for the exact installed
    # runtime, not just the old nine-package size sample. Fresh offline
    # installation from this verified wheelhouse is an operator precondition.
    rows=json.loads(lockpath.read_text());norm=lambda x:x.lower().replace('_','-').replace('.','-')
    by={}
    for r in rows:
        name=norm(r['project']);assert name not in by and r['url'].startswith('https://files.pythonhosted.org/')
        path=house/r['filename'];assert path.parent==house and path.is_file() and digest(path)==r['sha256'];by[name]=r
    from packaging.requirements import Requirement
    assert by['aider-chat']['version']==VERSION and by['aider-chat']['sha256']=='64f6a0c66c9f4633ad9f479bca3e64ebcba02b9da03c6b604b74a44736b2416e'
    for dep in deps:
        r=Requirement(dep['name']+dep['requirement']);assert norm(r.name) in by and r.specifier.contains(by[norm(r.name)]['version']) and by[norm(r.name)]['version']==dep['installed']
    key=secrets.token_hex(32);fixed={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','ALTRA_HTTP_TOKEN':key};calls=[]
    with tempfile.TemporaryDirectory(prefix='altra-aider-ask-') as td:
        d=Path(td);home=d/'home';home.mkdir();fixture=d/'fixture';fixture.mkdir();source=fixture/'example.txt';source.write_text('ALTRA_CANARY=7\n');source.chmod(0o444);before=digest(source)
        settings=fixture/'settings.yml';settings.write_text('- name: openai/qwen25-pinned-q8\n  use_repo_map: false\n  cache_control: false\n  extra_params:\n    max_tokens: 16\n    temperature: 0\n')
        meta=fixture/'metadata.json';meta.write_text(json.dumps({'openai/'+MODEL:{'max_tokens':16,'max_input_tokens':480,'max_output_tokens':16,'input_cost_per_token':0,'output_cost_per_token':0,'litellm_provider':'openai','mode':'chat'}}))
        server=subprocess.Popen([str(B),'serve-local-qwen-api-tools',str(Q),'0','16'],env=fixed,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        proxy=None;worker=None
        try:
            assert select.select([server.stderr],[],[],90)[0]
            line=server.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m
            native=int(m[1]);answers=[]
            class Guard(http.server.BaseHTTPRequestHandler):
                def log_message(self,*a):pass
                def do_POST(self):
                    if self.path!='/v1/chat/completions' or self.headers.get('Authorization')!='Bearer '+key or len(calls)>=3:
                        self.send_error(403);return
                    try:n=int(self.headers.get('Content-Length','-1'));assert 0<n<=65536;body=self.rfile.read(n);request=json.loads(body)
                    except Exception:self.send_error(400);return
                    if request.get('model')!=MODEL or request.get('stream',False) or request.get('tools'):
                        calls.append({'refused_before_native':True,'keys':sorted(request)});self.send_error(422);return
                    # Forward actual unmodified request bytes and matching
                    # auth to native; no payload adaptation or fake output.
                    c=http.client.HTTPConnection('127.0.0.1',native,timeout=150)
                    try:
                        c.request('POST',self.path,body=body,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
                        res=c.getresponse();raw=res.read(65536);r=json.loads(raw)
                        row={'status':res.status,'native':True,'request_sha256':hashlib.sha256(body).hexdigest(),'response_sha256':hashlib.sha256(raw).hexdigest(),'keys':sorted(request)}
                        if res.status==200:
                            txt=r['choices'][0]['message']['content'];answers.append(txt);row['usage']=r['usage'];row['answer_sha256']=hashlib.sha256(txt.encode()).hexdigest();row['answer_matches']=txt.strip()=='7'
                        else:row['native_error_code']=r.get('error',{}).get('code')
                        calls.append(row);self.send_response(res.status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
                    finally:c.close()
            proxy=http.server.ThreadingHTTPServer(('127.0.0.1',0),Guard);port=proxy.server_address[1];worker=threading.Thread(target=proxy.serve_forever,daemon=True);worker.start()
            childenv={'PATH':'/usr/bin:/bin','HOME':str(home),'XDG_CONFIG_HOME':str(home),'XDG_CACHE_HOME':str(home),'TMPDIR':str(d),'LANG':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':os.environ.get('PYTHONPATH',''),'AIDER_FIXTURE_ROOT':str(d),'AIDER_LOCAL_PORT':str(port),'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','LITELLM_LOCAL_MODEL_COST_MAP':'True','OPENAI_API_KEY':key}
            argv=[sys.executable,str(Path(__file__).resolve()),'--child','--model','openai/'+MODEL,'--openai-api-base',f'http://127.0.0.1:{port}/v1','--model-settings-file',str(settings),'--model-metadata-file',str(meta),'--chat-mode','ask','--no-git','--no-auto-commits','--no-dirty-commits','--no-auto-lint','--no-auto-test','--no-watch-files','--no-analytics','--analytics-disable','--no-check-update','--no-show-release-notes','--no-pretty','--no-stream','--no-show-model-warnings','--no-check-model-accepts-settings','--no-cache-prompts','--map-tokens','0','--weak-model','openai/'+MODEL,'--read',str(source),'--message','What is ALTRA_CANARY? Reply only with the number. Do not modify anything.']
            p=subprocess.run(argv,env=childenv,cwd=fixture,stdin=subprocess.DEVNULL,capture_output=True,timeout=240)
            audit=[x for x in p.stderr.decode(errors='replace').splitlines() if x.startswith('ALTRA_AIDER_AUDIT_DENIAL_COUNTS=')]
            denial=json.loads(audit[-1].split('=',1)[1]) if audit else None
            unchanged=digest(source)==before
            actual=any(x.get('native') and x.get('status')==200 for x in calls)
            accepted=actual and p.returncode==0 and unchanged and denial=={} and len(answers)==1 and answers[0].strip()=='7'
            receipt={**preflight,'agent_process_started':True,'actual_agent_execution':any(bool(x.get('native')) for x in calls),'actual_native_requests':sum(bool(x.get('native')) for x in calls),'native_calls':calls,'actual_native_completion':actual,'fixture_unchanged':unchanged,'audit_denial_counts':denial,'aider_exit':p.returncode,'actual_answer_qualified':accepted,'output_sha256':hashlib.sha256(p.stdout).hexdigest(),'stderr_sha256':hashlib.sha256(p.stderr).hexdigest(),'binary_sha256':digest(B),'model_sha256':SHA,'real_credentials_used':False,'tool_execution_enabled':False}
            print(json.dumps(receipt,indent=2));return 0 if accepted else 2
        finally:
            if proxy:proxy.shutdown();proxy.server_close()
            if worker:worker.join(timeout=5)
            server.terminate()
            try:server.communicate(timeout=15)
            except subprocess.TimeoutExpired:server.kill();server.communicate()
if __name__=='__main__':raise SystemExit(main())

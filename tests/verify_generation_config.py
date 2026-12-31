"""Disposable installed candidate witness. No model downloads or mutation."""
import argparse, hashlib, json, os, re, secrets, select, subprocess, sys, tempfile
from pathlib import Path
from http.client import HTTPConnection
p=argparse.ArgumentParser()
p.add_argument('--binary',required=True,type=Path);p.add_argument('--tiny',required=True,type=Path)
p.add_argument('--sdk',required=True,type=Path)
a=p.parse_args()
sys.path.insert(0,str(a.sdk.resolve()))
from altra_client.client import LocalEngine, LoopbackClient
binary=str(a.binary.resolve()); model=str(a.tiny.resolve())
sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
assert hashlib.sha256(Path(model).read_bytes()).hexdigest()==sha
env={k:v for k,v in os.environ.items() if not k.startswith('ALTRA_GENERATE_')}
env.update(ALTRA_GENERATE_CONTEXT='32',ALTRA_GENERATE_MAX_TOKENS='3',ALTRA_GENERATE_THREADS='1',ALTRA_GENERATE_MODE='fast')
def run(args,expected=0,e=env):
    x=subprocess.run([binary,*args],env=e,capture_output=True,timeout=60)
    assert x.returncode==expected,(args,x.returncode,x.stderr.decode(errors='replace')[:800])
    return x
schema=json.loads(run(['generation-config-schema']).stdout)
assert schema['precedence']==['explicit-cli','opted-in-environment','explicit-profile','ordinary-default']
assert schema['http']['context_tokens']==128 and schema['http']['workers']==1
for row in schema['settings']:
    assert row['environment'].encode() in run(['generate','--help']).stdout
    assert row['environment'].encode() in run(['generation-config-man']).stdout
ids=['1','9038','2501']
base=['--model',model,'--sha256',sha]
def receipt(x):
    return json.loads(next(s for s in x.stderr.decode().splitlines() if s.startswith('ALTRA feature-state ')).split(' ',2)[2])
def tokens(x): return list(map(int,x.stdout.split()))
with tempfile.TemporaryDirectory() as tmp:
    config=Path(tmp)/'custom.profile'
    config.write_text('ALTRA_PROFILE_V1\ncontext=64\nmax-tokens=2\nthreads=1\nmode=scalar\n')
    direct=run(['generate',*base,'--context','128','--max-tokens','2','--mode','scalar','--threads','1','--ids',*ids])
    # inherited environment does not modify ordinary generation
    assert tokens(run(['generate','--config',str(config),*base,'--ids',*ids]))==tokens(direct)
    opted=run(['generate','--env','--config',str(config),*base,'--context','128','--max-tokens','2','--mode','scalar','--ids',*ids])
    assert tokens(opted)==tokens(direct)
    marker=json.loads(next(s for s in opted.stderr.decode().splitlines() if s.startswith('ALTRA config-sources ')).split(' ',2)[2])
    assert marker['environment_selected_fields']==['threads']
    assert set(marker['environment_shadowed_fields'])=={'context','max_tokens','mode'}
    # Essential runtime receipt must be unchanged at parity.
    assert receipt(opted)==receipt(direct)
    inherited=run(['generate','--env','--config',str(config),*base,'--ids',*ids])
    assert len(tokens(inherited))<=3
    assert receipt(inherited)!=receipt(direct)
    missing=['--model','/does-not-exist','--ids','1']
    bad=dict(env,ALTRA_GENERATE_THREADS='not-a-number')
    refused=run(['generate','--env',*missing],2,bad)
    assert b'Invalid opted-in generation environment' in refused.stderr
    run(['generate',*base,'--env','--ids',*ids],2)
    run(['generate','--env',*base,'--threads','0','--ids',*ids],2)
    run(['generate','--env',*base,'--context','3','--ids',*ids],2)
    run(['generate','--env',*base,'--sha256','0'*64,'--ids',*ids],2)
    # SDK uses the same native engine and explicit config contract.
    old=os.environ.copy()
    try:
        os.environ.update(env)
        local=LocalEngine(binary)
        assert local.generation_config_schema()==schema
        assert local.generate_ids(model,list(map(int,ids)),max_tokens=2,context=128,threads=1,sha256=sha,mode='scalar')==tokens(direct)
        assert local.generate_ids(model,list(map(int,ids)),max_tokens=2,context=128,sha256=sha,mode='scalar',profile=config,use_environment=True)==tokens(direct)
    finally:
        os.environ.clear();os.environ.update(old)
    # Native HTTP has the same bounded request count but strictly fixed policy.
    key=secrets.token_hex(32)
    proc=subprocess.Popen([binary,'serve-local',model,'0','12'],env=dict(env,ALTRA_HTTP_TOKEN=key),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        ready,_,_=select.select([proc.stderr],[],[],20)
        assert ready
        line=proc.stderr.readline().decode()
        port=int(re.search(r'http://127\.0\.0\.1:(\d+)',line).group(1))
        sdk=LoopbackClient(port,key)
        actual=sdk.generate_ids(list(map(int,ids)),max_tokens=2)
        assert actual['token_ids']==tokens(direct)
        def request(path,body=None):
            c=HTTPConnection('127.0.0.1',port,timeout=15)
            try:
                headers={'Authorization':'Bearer '+key}
                payload=None
                if body is not None: headers['Content-Type']='application/json';payload=json.dumps(body)
                c.request('POST' if body is not None else 'GET',path,payload,headers)
                r=c.getresponse();return r.status,json.loads(r.read())
            finally:c.close()
        code,caps=request('/altra/v1/capabilities')
        assert code==200 and caps['max_prompt_tokens']==schema['http']['max_prompt_tokens'] and caps['max_new_tokens']==schema['http']['max_output_tokens']
        assert caps['active_configuration'] is not None
        for extra in ({'threads':1},{'context':128},{'mode':'scalar'},{'max_tokens':17},{'max_tokens':True}):
            body={'input_ids':list(map(int,ids)),'max_tokens':2,**extra}
            assert request('/altra/v1/generate',body)[0]==400
        print(json.dumps({'native_cli_sdk_http_token_ids':tokens(direct),'configuration':receipt(direct),'env_sources':marker,'http_effective':caps['active_configuration'],'invalid_requests_refused':True}))
    finally:
        proc.terminate();proc.wait(timeout=10)

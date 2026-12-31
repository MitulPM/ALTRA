#!/usr/bin/env python3
"""Actual Tiny raw SSE interruption, native retained state, owner isolation and exact resume."""
import hashlib,http.client,json,os,re,secrets,select,socket,struct,subprocess,sys,tempfile,time
from pathlib import Path
import jsonschema
ROOT=Path(__file__).resolve().parents[1];SPEC=json.loads((ROOT/'docs/openapi-prefix-stream-v1.json').read_text());SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6';BASE='/altra/v1/prefix-stream/'
def audit():
    native=set(re.findall(r'"(GET|POST) (/[a-z0-9/-]+) HTTP/1\.1"=>', (ROOT/'src/http_prefix_stream.blood').read_text()));declared={(m.upper(),p) for p,v in SPEC['paths'].items() for m in v};assert native==declared=={('GET','/health'),('GET',BASE+'status'),*{('POST',BASE+x) for x in ('generate','evict','stop')}}
    for sc in SPEC['components']['schemas'].values():jsonschema.Draft202012Validator.check_schema(sc)
    return len(native)
def validator(x,sc):jsonschema.Draft202012Validator(sc,resolver=jsonschema.RefResolver.from_schema(SPEC)).validate(x)
def verify(binary,model,replay_all=False):
    routes=audit();binary,model=map(lambda p:Path(p).resolve(strict=True),(binary,model));assert hashlib.file_digest(model.open('rb'),'sha256').hexdigest()==SHA
    def cli(*args):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=90);assert r.returncode==0,(args[0],r.returncode,r.stderr[-1000:]);return r.stdout
    prompt=[1,9038,2501]*5;other=[306,1724];extended=prompt+[263]
    oracle=list(map(int,cli('run-ids',model,16,*prompt).split()));oracle_b=list(map(int,cli('run-ids',model,8,*other).split()));oracle_extended=list(map(int,cli('run-ids',model,3,*extended).split()));assert len(oracle)==16
    keys={r:secrets.token_hex(32) for r in ('admin','a','b')};env={**os.environ,'ALTRA_PREFIX_ADMIN_TOKEN':keys['admin'],'ALTRA_PREFIX_USER_A_TOKEN':keys['a'],'ALTRA_PREFIX_USER_B_TOKEN':keys['b']}
    body={'session_id':'a'*64,'request_id':'1'*64,'alias':'tiny','sha256':SHA,'input_ids':prompt,'max_tokens':16};validated=0;events_validated=0
    with tempfile.TemporaryDirectory(prefix='altra-prefix-stream-') as d:
        cat=Path(d)/'catalog';cli('catalog-init',cat);cli('catalog-add-reference',cat,'tiny',model,SHA)
        def start():
            p=subprocess.Popen([str(binary),'serve-local-prefix-stream',str(cat),'tiny',SHA,'0','128'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:assert select.select([p.stderr],[],[],30)[0];line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m,(line,p.poll());return p,int(m[1])
            except BaseException:p.kill();p.wait();raise
        def stop(p):
            if p.poll() is None:p.terminate()
            try:o,e=p.communicate(timeout=15)
            except subprocess.TimeoutExpired:p.kill();o,e=p.communicate()
            assert all(k.encode() not in e for k in keys.values())
        p,port=start()
        def request(path,data=None,role='a',status=200,stream=False):
            nonlocal validated,events_validated
            h={'Content-Type':'application/json'}
            if role in keys:h['Authorization']='Bearer '+keys[role]
            method='GET' if data is None else 'POST';c=http.client.HTTPConnection('127.0.0.1',port,timeout=60)
            try:
                c.request(method,path,None if data is None else json.dumps(data,separators=(',',':')),h);r=c.getresponse();assert r.status==status,(path,r.status,status,r.read());assert r.getheader('Cache-Control')=='no-store' and r.getheader('Access-Control-Allow-Origin') is None
                if not stream:
                    raw=r.read();assert not any(k in raw.decode() for k in keys.values());x=json.loads(raw);validator(x,SPEC['paths'][path][method.lower()]['responses'][str(status)]['content']['application/json']['schema']);validated+=1;return x
                assert r.getheader('Content-Type').startswith('text/event-stream');events=[];done=False
                while True:
                    l=r.readline()
                    if not l:break
                    assert l.startswith(b'data: ') and r.readline()==b'\n'
                    if l.strip()==b'data: [DONE]':assert not done;done=True;continue
                    assert not done;x=json.loads(l[6:]);validator(x,SPEC['components']['schemas']['TokenEvent' if x['type']=='token' else 'CompleteEvent']);events.append(x);events_validated+=1
                assert done and events and events[-1]['type']=='complete';return events
            finally:c.close()
        def status(role='a'):return request(BASE+'status',role=role)
        def token_events(rows):return [x for x in rows if x['type']=='token']
        try:
            assert request('/health',role='admin')['retained'] is None;assert status('a')['retained'] is None and status('b')['retained'] is None
            request(BASE+'generate',body,role='none',status=401);request(BASE+'generate',body,role='admin',status=403);request(BASE+'generate',dict(body,acknowledged_ids=[]),status=404)
            # Real TCP RST immediately after first actually received native token.
            raw=json.dumps(body,separators=(',',':')).encode();s=socket.create_connection(('127.0.0.1',port),timeout=30);s.settimeout(30)
            try:
                s.sendall(f'POST {BASE}generate HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {keys["a"]}\r\nContent-Type: application/json\r\nContent-Length: {len(raw)}\r\n\r\n'.encode()+raw)
                def until(marker):
                    data=b''
                    while not data.endswith(marker):
                        b=s.recv(1);assert b;data+=b
                    return data
                assert until(b'\r\n\r\n').startswith(b'HTTP/1.1 200')
                first=until(b'\n\n');assert first.startswith(b'data: ');event=json.loads(first[6:]);validator(event,SPEC['components']['schemas']['TokenEvent']);events_validated+=1;assert event['index']==0 and event['token_id']==oracle[0]
                s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0))
            finally:s.close()
            partial=status('a')['retained'];assert partial and not partial['finished'] and not partial['terminal_sent'] and 1<=partial['generated_tokens']<len(oracle) and partial['prefill_computed_tokens']==len(prompt)
            assert partial['decode_graph_steps'] in (partial['generated_tokens']-1,partial['generated_tokens']) and partial['scope_sha256']
            assert status('b')['retained'] is None and status('admin')['retained'] is None
            request(BASE+'generate',dict(body,acknowledged_ids=[event['token_id']]),'b',404)
            request(BASE+'generate',dict(body,acknowledged_ids=[(event['token_id']+1)%32000]),status=400)
            request(BASE+'generate',dict(body,acknowledged_ids=[event['token_id']],input_ids=prompt+[1]),status=400)
            request(BASE+'generate',dict(body,acknowledged_ids=[],max_tokens=15),status=400)
            request(BASE+'generate',dict(body,request_id='2'*64),status=400)
            assert status('a')['retained']['generated_tokens']==partial['generated_tokens']
            print('actual RST retained native state and strict ack/prompt/owner refusal',file=sys.stderr,flush=True)
            # Same request ID/session in another owner's namespace, actual distinct output.
            bbody=dict(body,input_ids=other,max_tokens=8)
            br=request(BASE+'generate',bbody,'b',stream=True);assert [x['token_id'] for x in token_events(br)]==oracle_b
            bstatus=status('b')['retained'];assert bstatus['scope_sha256']!=partial['scope_sha256'] and status('a')['retained']['generated_tokens']==partial['generated_tokens']
            resume=dict(body,acknowledged_ids=[] if replay_all else [event['token_id']]);ar=request(BASE+'generate',resume,stream=True);remaining=token_events(ar)
            assert [x['index'] for x in remaining]==list(range(0 if replay_all else 1,len(oracle))) and ([] if replay_all else [event['token_id']])+[x['token_id'] for x in remaining]==oracle and ar[-1]['output_tokens']==len(oracle)
            complete=status('a')['retained'];assert complete['finished'] and complete['terminal_sent'] and complete['prefill_computed_tokens']==len(prompt) and complete['decode_graph_steps']==len(oracle)-1 and complete['generated_tokens']==len(oracle)
            again=request(BASE+'generate',dict(body,acknowledged_ids=oracle),stream=True);assert len(again)==1 and again[0]['type']=='complete';assert status('a')['retained']['decode_graph_steps']==len(oracle)-1
            print('actual reconnect replay/generate parity and idempotent terminal',file=sys.stderr,flush=True)
            nextbody=dict(body,request_id='3'*64,input_ids=extended,max_tokens=3)
            nxt=request(BASE+'generate',nextbody,stream=True);assert [x['token_id'] for x in token_events(nxt)]==oracle_extended
            reuse=status('a')['retained'];assert reuse['prefill_reused_tokens']==len(prompt) and reuse['prefill_computed_tokens']==1 and reuse['scope_sha256']==partial['scope_sha256']
            # Another session is an exact isolation boundary; no prefix reuse.
            fresh=dict(nextbody,session_id='b'*64,request_id='4'*64);f=request(BASE+'generate',fresh,stream=True);assert [x['token_id'] for x in token_events(f)]==oracle_extended
            fresh_status=status('a')['retained'];assert fresh_status['prefill_reused_tokens']==0 and fresh_status['prefill_computed_tokens']==len(extended) and fresh_status['scope_sha256']!=reuse['scope_sha256']
            assert request(BASE+'evict',{},'b')['retained'] is None and status('a')['retained']['request_id']==fresh['request_id']
            assert request(BASE+'stop',{},'admin')['retained'] is None
        finally:stop(p)
        p,port=start()
        try:assert status('a')['retained'] is None;request(BASE+'generate',dict(fresh,acknowledged_ids=oracle_extended),status=404)
        finally:stop(p)
    return {'schema':1,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'model_sha256':SHA,'routes':routes,'validated_json':validated,'validated_sse_events':events_validated,'actual_first_received_id':event['token_id'],'acknowledgement_mode':'empty' if replay_all else 'one-token','actual_unacknowledged_retained_id_replayed':remaining[0]['token_id']==event['token_id'] and remaining[0]['index']==0 if replay_all else None,'actual_retained_ids_after_rst_count':partial['generated_tokens'],'actual_resume_exact_serial_ids':oracle,'actual_other_owner_ids':oracle_b,'actual_prefill_no_recompute':complete['prefill_computed_tokens']==len(prompt),'actual_decode_graph_steps':complete['decode_graph_steps'],'actual_terminal_idempotent':True,'actual_same_owner_session_prefix_reused':reuse['prefill_reused_tokens'],'actual_new_prefix_tokens_computed':reuse['prefill_computed_tokens'],'actual_new_session_reuse_zero':True,'actual_wrong_identity_ack_refused':True,'actual_owner_eviction_isolated':True,'actual_restart_resume_refused':True,'persistent_partial_state':False,'network_fallback':False}
if __name__=='__main__':print(json.dumps(verify(*sys.argv[1:3],replay_all='--replay-all' in sys.argv[3:]),indent=2))

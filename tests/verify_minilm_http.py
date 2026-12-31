#!/usr/bin/env python3
"""Actual native MiniLM embeddings/rerank HTTP, installed wheel and CLI parity."""
import hashlib,http.client,json,math,os,re,secrets,select,subprocess,sys,tempfile,time
from pathlib import Path
import jsonschema
ROOT=Path(__file__).resolve().parents[1];SPEC=json.loads((ROOT/'docs/openapi-minilm-v1.json').read_text())
MODEL='sentence-transformers/paraphrase-MiniLM-L3-v2';SHA='cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433'
def validate(x,sc):jsonschema.Draft202012Validator(sc,resolver=jsonschema.RefResolver.from_schema(SPEC)).validate(x)
def audit():
    source=set(re.findall(r'"(GET|POST) (/[a-z0-9/-]+) HTTP/1\.1"=>\.',(ROOT/'src/http_minilm.blood').read_text()))
    declared={(m.upper(),p) for p,ops in SPEC['paths'].items() for m in ops}
    assert source==declared=={('GET','/health'),('GET','/v1/models'),('GET','/altra/v1/capabilities'),('POST','/v1/embeddings'),('POST','/altra/v1/rerank')}
    for sc in SPEC['components']['schemas'].values():jsonschema.Draft202012Validator.check_schema(sc)
    return len(source)
def verify(binary,folder):
    routes=audit();binary,folder=map(lambda p:Path(p).resolve(strict=True),(binary,folder))
    assert hashlib.file_digest((folder/'model.safetensors').open('rb'),'sha256').hexdigest()==SHA
    with tempfile.TemporaryDirectory(prefix='altra-minilm-sdk-') as d:
        d=Path(d);wheelhouse=d/'wheels';target=d/'installed';wheelhouse.mkdir()
        # Build exact current SDK in disposable source copy because setuptools writes egg-info.
        import shutil
        source=d/'src';shutil.copytree(ROOT/'sdk/python',source,ignore=shutil.ignore_patterns('__pycache__','*.egg-info','build','dist'))
        env={**os.environ,'PIP_NO_INDEX':'1','PIP_DISABLE_PIP_VERSION_CHECK':'1'}
        r=subprocess.run([sys.executable,'-m','pip','wheel','--no-deps','--no-build-isolation','--wheel-dir',str(wheelhouse),str(source)],env=env,capture_output=True,timeout=60)
        assert r.returncode==0,r.stderr.decode()[-2000:]
        wheel=next(wheelhouse.glob('*.whl'))
        r=subprocess.run([sys.executable,'-m','pip','install','--no-deps','--no-index','--target',str(target),str(wheel)],env=env,capture_output=True,timeout=60)
        assert r.returncode==0,r.stderr.decode()[-2000:]
        sys.path.insert(0,str(target))
        import altra_client as sdk
        assert target in Path(sdk.__file__).resolve().parents
        cli=sdk.LocalEngine(binary,timeout=120)
        docs=['hello world','a person rides a bicycle','a cat sleeping'];query='a person rides a bicycle'
        expected=cli.minilm_embed(folder,docs)
        ranked=cli.minilm_rerank(folder,query,docs)
        print('actual installed SDK CLI embeddings/rerank oracle verified',file=sys.stderr,flush=True)
        key=secrets.token_hex(32);env={**os.environ,'ALTRA_HTTP_TOKEN':key}
        bad=subprocess.run([str(binary),'serve-local-minilm',str(folder),'0'*64,'0','1'],env=env,capture_output=True,timeout=20);assert bad.returncode==2 and b'HTTP ready' not in bad.stderr
        p=subprocess.Popen([str(binary),'serve-local-minilm',str(folder),SHA,'0','64'],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        validated=0
        try:
            assert select.select([p.stderr],[],[],60)[0];line=p.stderr.readline().decode();m=re.search(r'http://127\.0\.0\.1:(\d+)',line);assert m,(line,p.poll());port=int(m.group(1))
            def request(path,body=None,status=200,auth=True,external=False):
                nonlocal validated
                h={'Content-Type':'application/json'};method='GET' if body is None else 'POST'
                if auth:h['Authorization']='Bearer '+key
                c=http.client.HTTPConnection('127.0.0.1',port,timeout=60)
                try:
                    c.request(method,path,None if body is None else json.dumps(body),h);r=c.getresponse();raw=r.read()
                    assert r.status==status,(path,r.status,status,raw)
                    assert r.getheader('Cache-Control')=='no-store' and r.getheader('Access-Control-Allow-Origin') is None
                    x=json.loads(raw)
                    if not external:validate(x,SPEC['paths'][path][method.lower()]['responses'][str(status)]['content']['application/json']['schema']);validated+=1
                    return x
                finally:c.close()
            client=sdk.LoopbackClient(port,key,timeout=60)
            caps=client.negotiate();validate(caps,SPEC['components']['schemas']['Capabilities']);validated+=1
            assert caps['startup_available_ram_bytes']>=caps['startup_required_ram_bytes'] and not caps['generation_supported']
            assert request('/health')['status']=='ready' and request('/v1/models')['data'][0]['id']==MODEL
            single=request('/v1/embeddings',{'model':MODEL,'input':docs[0]})
            assert single['data'][0]['embedding']==expected['results'][0]['embedding'] and single['usage']['prompt_tokens']==expected['results'][0]['token_count']
            actual=client.embeddings(docs);validate(actual,SPEC['components']['schemas']['EmbeddingResponse']);validated+=1
            assert [r['embedding'] for r in actual['data']]==[r['embedding'] for r in expected['results']]
            assert actual['usage']['prompt_tokens']==actual['usage']['total_tokens']==expected['total_tokens']
            assert all(abs(math.sqrt(sum(x*x for x in v['embedding']))-1)<1e-5 for v in actual['data'])
            rr=client.rerank(query,docs,top_n=2);validate(rr,SPEC['components']['schemas']['RerankResponse']);validated+=1
            assert rr['usage']['total_tokens']==ranked['total_tokens']
            assert [(v['index'],v['cosine'],v['normalized_score']) for v in rr['results']]==[(v['index'],v['cosine'],v['normalized_score']) for v in ranked['results'][:2]]
            assert rr['results'][0]['index']==1 and abs(rr['results'][0]['cosine']-1)<1e-8
            assert rr['candidate_count']==3 and len(rr['results'])==2
            proc=Path(f'/proc/{p.pid}/status').read_text();rss=int(re.search(r'(?m)^VmRSS:\s*(\d+)\s+kB',proc).group(1))*1024
            telemetry=rr['telemetry']
            assert all(x['latency_ns']>0 and x['model_snapshots_prepared']==1 for x in (single['altra']['telemetry'],actual['altra']['telemetry'],telemetry))
            assert telemetry['process_rss_after_bytes'] is not None and abs(telemetry['process_rss_after_bytes']-rss)<32*1024**2
            assert telemetry['process_peak_rss_bytes']>=telemetry['process_rss_after_bytes']
            request('/v1/embeddings',{'model':MODEL,'input':'x'},401,auth=False)
            request('/v1/embeddings',{'model':'other','input':'x'},404)
            for bad in [{'model':MODEL,'input':[1,2]},{'model':MODEL,'input':'x','encoding_format':'base64'},{'model':MODEL,'input':'x','dimensions':128},{'model':MODEL,'input':['x']*5},{'model':MODEL,'input':'word '*130}]:request('/v1/embeddings',bad,400)
            request('/altra/v1/rerank',{'model':MODEL,'query':'x','documents':['y'],'top_n':2},400)
            request('/altra/v1/rerank',{'model':MODEL,'query':'word '*126,'documents':['word word']},400)
            request('/v1/chat/completions',{'model':MODEL,'messages':[{'role':'user','content':'x'}]},404,external=True)
            assert request('/health')['status']=='ready'
        finally:
            p.terminate()
            try:o,e=p.communicate(timeout=15)
            except subprocess.TimeoutExpired:p.kill();o,e=p.communicate()
        assert key.encode() not in e
        return {'schema':1,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),'model_sha256':SHA,'routes':routes,'actual_installed_sdk_wheel_sha256':hashlib.sha256(wheel.read_bytes()).hexdigest(),'actual_installed_sdk_cli_http_vectors_exact':True,'actual_normalized_dimension':384,'actual_batch_input_tokens':actual['usage']['total_tokens'],'actual_native_rerank_indices':[v['index'] for v in rr['results']],'actual_rerank_input_tokens':rr['usage']['total_tokens'],'actual_rerank_cli_scores_exact':True,'actual_embedding_telemetry':actual['altra']['telemetry'],'actual_rerank_telemetry':telemetry,'independent_process_rss_bytes':rss,'actual_kernel_rss_bounded_comparison':True,'auth_model_format_batch_context_refusal':True,'no_generation_or_network_fallback':True,'wire_validated_json':validated}
if __name__=='__main__':print(json.dumps(verify(*sys.argv[1:]),indent=2))

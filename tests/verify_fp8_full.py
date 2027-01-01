#!/usr/bin/env python3
"""Offline exact complete publisher FP8 conversion and raw CPU reference witness."""
import argparse,hashlib,json,mmap,struct,subprocess,tempfile,socket,secrets,urllib.request,time
from pathlib import Path
import numpy as np
from verify_fp8_projection import decode,MODEL
from verify_gguf_defensive_admission import parse,enc
from verify_dense_reference_score import identity,FLAGS,BASE
PINS={'model.safetensors':(1062975744,MODEL),'config.json':(894,'06cfd761f687dc74c366a546949c2896b18854a647dac9ea6e43b849d57dbd47'),'tokenizer.json':(11422654,'aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4'),'tokenizer_config.json':(9732,'d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101')}
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def roles():
 r={'model.embed_tokens.weight':('token_embd.weight',(151936,1024)),'lm_head.weight':('output.weight',(151936,1024)),'model.norm.weight':('output_norm.weight',(1024,))}
 for i in range(28):
  for source,target,n in [('input_layernorm','attn_norm',1024),('post_attention_layernorm','ffn_norm',1024),('self_attn.q_norm','attn_q_norm',128),('self_attn.k_norm','attn_k_norm',128)]:r[f'model.layers.{i}.{source}.weight']=(f'blk.{i}.{target}.weight',(n,))
  for source,target,rows,cols in [('self_attn.q_proj','attn_q',2048,1024),('self_attn.k_proj','attn_k',1024,1024),('self_attn.v_proj','attn_v',1024,1024),('self_attn.o_proj','attn_output',1024,2048),('mlp.gate_proj','ffn_gate',3072,1024),('mlp.up_proj','ffn_up',3072,1024),('mlp.down_proj','ffn_down',1024,3072)]:r[f'model.layers.{i}.{source}.weight']=(f'blk.{i}.{target}.weight',(rows,cols))
 return r
def reference(server, output, cases, save):
    with tempfile.TemporaryFile() as log:
        sock = socket.socket(); sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]; sock.close()
        key = secrets.token_hex(32)
        proc = subprocess.Popen([server, '-m', output, '--host', '127.0.0.1', '--port', str(port), '--api-key', key, *FLAGS], stdout=log, stderr=log)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def get(path, data=None):
            req = urllib.request.Request(f'http://127.0.0.1:{port}'+path, data=None if data is None else json.dumps(data).encode(), headers={'Authorization': 'Bearer '+key, 'Content-Type': 'application/json'})
            with opener.open(req, timeout=180) as f: return json.load(f)
        try:
            for _ in range(180):
                if proc.poll() is not None:
                    log.seek(0); raise RuntimeError(log.read()[-3000:].decode(errors='replace'))
                try:
                    if get('/health').get('status') == 'ok': break
                except OSError: time.sleep(1)
            else: raise RuntimeError('comparator timeout')
            for row in cases:
                row['reference_ids'] = get('/completion', {**BASE, 'prompt': row['ids'], 'n_predict': 2})['tokens']
                row['exact'] = row['native_ids'] == row['reference_ids']; save()
        finally:
            proc.terminate()
            try: proc.wait(timeout=15)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()



def main():
 p=argparse.ArgumentParser()
 for n in ['binary','bundle','server','work','output']:p.add_argument('--'+n,type=Path,required=True)
 a=p.parse_args();a.work.mkdir(mode=0o700)
 pins={k:( (a.bundle/k).stat().st_size,sha(a.bundle/k)) for k in PINS};assert pins==PINS
 r={'baseline':subprocess.check_output(['git','rev-parse','HEAD'],cwd=Path(__file__).resolve().parents[1],text=True).strip(),'source_pins':pins,'binary_sha256':sha(a.binary),'reference':identity(a.server),'qualification':'hold','cases':[]}
 def save():a.output.write_text(json.dumps(r,sort_keys=True,indent=2)+'\n')
 save()
 def call(command,*args,ok=True):
  q=subprocess.run([a.binary,command,*map(str,args)],capture_output=True,timeout=1800)
  assert (q.returncode==0)==ok,(command,q.returncode,q.stdout[-800:],q.stderr[-1000:])
  if not ok:assert q.returncode==2 and not q.stdout
  return q.stdout
 base=[a.bundle/'model.safetensors',MODEL,a.bundle/'config.json',a.bundle/'tokenizer.json',a.bundle/'tokenizer_config.json'];out=a.work/'full.gguf';cap=3*1024**3
 r['conversion']=json.loads(call('fp8-convert-full',*base,out,cap));r['output_bytes']=out.stat().st_size;assert sha(out)==r['conversion']['sha256'];save()
 observed=set();records=[]
 with base[0].open('rb') as f,out.open('rb') as g,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as src,mmap.mmap(g.fileno(),0,access=mmap.ACCESS_READ) as dst:
  start=8+struct.unpack_from('<Q',src)[0];h=json.loads(src[8:start]);h.pop('__metadata__',None);assert len(h)==507
  md,ts,_,_,payload,_=parse(dst);assert len(ts)==311 and set(ts)=={v[0] for v in roles().values()}
  def get(n):
   observed.add(n);u,v=h[n]['data_offsets'];return src[start+u:start+v]
  for name,(target,shape) in roles().items():
   dims,code,off=ts[target];assert dims==tuple(reversed(shape))
   if h[name]['dtype']=='F8_E4M3':
    rows,cols=shape;data=decode(cols,rows,get(name),get(name.removesuffix('.weight')+'.weight_scale_inv')).tobytes();assert code==0
   else:
    raw=get(name);assert h[name]['dtype']=='BF16'
    data=raw if len(shape)==2 else (np.frombuffer(raw,'<u2').astype('<u4')<<16).tobytes();assert code==(30 if len(shape)==2 else 0)
   assert dst[payload+off:payload+off+len(data)]==data,target
   records.append({'source':name,'target':target,'values':int(np.prod(shape)),'independent_and_native_sha256':hashlib.sha256(data).hexdigest()})
  assert observed==set(h)
  r['stored_embedding_equals_stored_head']=get('model.embed_tokens.weight')==get('lm_head.weight')
  tok=json.loads((a.bundle/'tokenizer.json').read_bytes());tc=json.loads((a.bundle/'tokenizer_config.json').read_bytes());pieces=[None]*151936
  for s,i in tok['model']['vocab'].items():pieces[i]=s
  for t in tok['added_tokens']:pieces[t['id']]=t['content']
  for i in range(151669,151936):pieces[i]=f'[PAD{i}]'
  types=[1 if i<151643 else 5 if i>=151669 else 4 if i in [151657,151658] else 3 for i in range(151936)]
  for k,t,v in [('tokenizer.ggml.tokens',9,(8,pieces)),('tokenizer.ggml.merges',9,(8,[' '.join(m) for m in tok['model']['merges']])),('tokenizer.ggml.token_type',9,(5,types)),('tokenizer.chat_template',8,tc['chat_template'])]:assert md[k][:2]==(t,enc(t,v)),k
 r['roles']=records;r['exact_values']=sum(x['values'] for x in records);r['all_507_source_roles_covered']=True;r['tokenizer_arrays_template_exact']=True;save()
 refused=a.work/'refused.gguf'
 call('fp8-convert-full',base[0],'0'*64,*base[2:],refused,cap,ok=False)
 call('fp8-convert-full',*base,refused,1024,ok=False)
 call('fp8-convert-full',*base,out,cap,ok=False)
 call('llama-run-ids',out,128,1,'scalar',9707,ok=False)
 call('fp8-run-ids',*base,out,'0'*64,128,1,9707,ok=False)
 call('fp8-run-ids',*base,out,sha(out),129,1,9707,ok=False)
 assert not refused.exists();r['refusals']=6;save()
 for ids in [[9707],[785,6722,315,9625,374],[16,488,220,16,284]]:
  got=[int(v) for v in call('fp8-run-ids',*base,out,sha(out),128,2,*ids).splitlines()];assert 0<len(got)<=2
  r['cases'].append({'ids':ids,'native_ids':got});save()
 reference(a.server,out,r['cases'],save)
 assert all(((a.bundle/k).stat().st_size,sha(a.bundle/k))==v for k,v in PINS.items()) and sha(out)==r['conversion']['sha256']
 r['source_and_output_unchanged']=True;r['qualification']='pass' if all(v['exact'] for v in r['cases']) else 'hold';save()
 return 0 if r['qualification']=='pass' else 2
if __name__=='__main__':raise SystemExit(main())

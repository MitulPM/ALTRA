#!/usr/bin/env python3
import argparse, hashlib, json, pathlib, struct, subprocess, tempfile
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('target',type=pathlib.Path);a=p.parse_args()
b=a.binary.resolve();m=a.target.resolve();sha='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
def digest(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert digest(m)==sha
def cli(*args,code=0):
 r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=120)
 assert r.returncode==code,(args[0],r.returncode,r.stderr[-1500:],r.stdout[-1500:]);return r
# Derive a separate exact-header test variant by zeroing one output row.
# This is a deliberately perturbed test model, not trained/smaller/faster draft.
with m.open('rb') as f:
 def n(fmt):return struct.unpack('<'+fmt,f.read(struct.calcsize('<'+fmt)))[0]
 def string():return f.read(n('Q'))
 def val(t):
  if t==8:return string()
  if t==9:
   typ=n('I');ct=n('Q')
   for _ in range(ct):val(typ)
   return None
  return n({0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}[t])
 assert f.read(4)==b'GGUF';assert n('I')==3;nt=n('Q');nm=n('Q');align=32
 for _ in range(nm):
  key=string();v=val(n('I'))
  if key==b'general.alignment':align=v
 tensors={}
 for _ in range(nt):
  name=string().decode();nd=n('I');dims=[n('Q') for _ in range(nd)];typ=n('I');off=n('Q');tensors[name]=(dims,typ,off)
 start=(f.tell()+align-1)//align*align
dims,typ,off=tensors['output.weight'];assert dims==[288,32000];row={0:288*4,8:288//32*34}[typ]
base=list(map(int,cli('generate','--model',m,'--sha256',sha,'--context',128,'--max-tokens',8,'--ids',1,9038,2501).stdout.split()))
assert base==[263,931,29892,727,471,263,2217,7826]
with tempfile.TemporaryDirectory(prefix='altra-draft-') as td:
 root=pathlib.Path(td);draft=root/'variant.gguf';raw=bytearray(m.read_bytes());at=start+off+base[1]*row;raw[at:at+row]=bytes(row);draft.write_bytes(raw)
 dsha=digest(draft);assert dsha!=sha and raw[:start]==m.read_bytes()[:start]
 # Actual draft alone from native graph is independent oracle of each proposal.
 draft_plain=list(map(int,cli('generate','--model',draft,'--sha256',dsha,'--context',128,'--max-tokens',8,'--ids',1,9038,2501).stdout.split()))
 assert draft_plain[0]==base[0] and draft_plain[1]!=base[1],(draft_plain,base)
 args=[m,sha,draft,dsha,128,8,4,0,'cpu',1,'f32','q8-header-exact',1024**3,'refuse',1,9038,2501]
 r=cli('tiny-draft-verify',*args);events=[json.loads(l) for l in r.stdout.splitlines()];cfg,finish=events[0],events[-1]
 assert cfg['draft_sha256']==dsha and cfg['target_sha256']==sha and cfg['exact_header_tokenizer_sha256']==hashlib.sha256(raw[:start]).hexdigest()
 assert finish['token_ids']==base and finish['accepted_tokens']>0 and finish['mismatch_windows']>0
 assert sum(len(e['proposed_ids']) for e in events[1:-1])==finish['proposed_tokens']
 assert sum(e['accepted_prefix'] for e in events[1:-1])==finish['accepted_tokens']
 prefix=[1,9038,2501];committed=[]
 for e in events[1:-1]:
  assert e['proposed_ids'][:e['accepted_prefix']]==e['committed_ids'][:e['accepted_prefix']]
  if e['proposed_ids']:
   oracle=list(map(int,cli('generate','--model',draft,'--sha256',dsha,'--context',128,'--max-tokens',len(e['proposed_ids']),'--ids',*prefix).stdout.split()))
   assert e['proposed_ids']==oracle
  prefix+=e['committed_ids'];committed+=e['committed_ids']
 assert committed==base and not finish['speed_claimed'] and not finish['fallback_occurred']
 # Explicit confidence gate can select no proposal; target identity preserved.
 high=args.copy();high[7]=10000;hf=json.loads(cli('tiny-draft-verify',*high).stdout.splitlines()[-1]);assert hf['proposed_tokens']==0 and hf['confidence_declines']>0 and hf['token_ids']==base
 off=args.copy();off[6]=0;of=json.loads(cli('tiny-draft-verify',*off).stdout.splitlines()[-1]);assert of['proposed_tokens']==0 and of['token_ids']==base
 # Header mutation refused before weights mapped, no stdout config/finish.
 bad=root/'bad.gguf';wrong=bytearray(raw);wrong[0]=0;bad.write_bytes(wrong)
 denied=args.copy();denied[2]=bad;denied[3]=digest(bad);res=cli('tiny-draft-verify',*denied,code=2);assert not res.stdout
 for idx,val in [(8,'gpu'),(9,2),(10,'f16'),(11,'q4'),(12,256*1024*1024),(6,5),(7,10001),(3,'0'*64)]:
  denied=args.copy();denied[idx]=val;assert not cli('tiny-draft-verify',*denied,code=2).stdout
 assert digest(m)==sha
 standard=['--model',m,'--sha256',sha,'--ctx-size',128,'--max-tokens',8,'--threads',1,'--mode','scalar']
 common=['--batch-size',1,'--ubatch-size',1,'--activation-type','f32','--kv-offload','false','--flash-attn','false','--context-shift','false','--rope-scaling','original','--strict','true','--seed',77,'--deadline',120000,'--power-profile','inherit','--thermal-limit',0,'--no-cache','true']
 ids=['--ids',1,9038,2501]
 off=cli('generate',*standard,*common,'--spec-type','off','--trace','false',*ids)
 assert list(map(int,off.stdout.split()))==base
 opt=json.loads(next(l.split(b'ALTRA optimization-state ',1)[1] for l in off.stderr.splitlines() if b'ALTRA optimization-state ' in l));assert opt['seed']==77 and opt['seed_effect']=='greedy-independent' and not opt['persistent_cache']
 separate=['--spec-type','separate','--draft-model',draft,'--draft-sha256',dsha,'--draft-depth',4,'--draft-device','cpu','--draft-kv','f32','--draft-confidence-bp',0]
 actual=cli('generate',*standard,*common,*separate,'--trace','false',*ids);assert list(map(int,actual.stdout.split()))==base
 traced=cli('generate',*standard,*common,*separate,'--trace','true',*ids)
 done=json.loads(traced.stdout.splitlines()[-1]);assert done['token_ids']==base and done['accepted_tokens']>0 and done['mismatch_windows']>0
 lookup_ids=['--ids',1,9038,2501,9038]
 expected=list(map(int,cli('generate','--model',m,'--sha256',sha,'--context',128,'--max-tokens',8,*lookup_ids).stdout.split()))
 lookup=cli('generate',*standard,*common,'--spec-type','lookup','--draft-depth',4,'--trace','true',*lookup_ids)
 lr=json.loads(lookup.stdout.splitlines()[-1]);assert lr['token_ids']==expected and lr['proposed_tokens']>0
 typed=cli('generate',*standard,'--strict','false','--kv-type-k','f16','--kv-type-v','bf16',*ids)
 ref=cli('generate','--model',m,'--sha256',sha,'--context',128,'--max-tokens',8,'--k-precision','f16','--v-precision','bf16',*ids)
 assert list(map(int,typed.stdout.split()))==list(map(int,ref.stdout.split()))
 for bad in [['--spec-type','mtp'],['--batch-size',17],['--kv-offload','true'],['--flash-attn','true'],['--context-shift','true'],['--power-profile','turbo'],['--draft-device','gpu'],['--no-cache','false'],['--strict','true','--kv-type-k','f16']]:
  assert not cli('generate',*standard,*bad,*ids,code=2).stdout
 limited=cli('generate',*standard,'--spec-type','off','--deadline',1,'--ids',*([1]*100),code=124);assert not limited.stdout and b'reason=deadline' in limited.stderr
 # Actual profile alias maps exact current named revision.
 profile=root/'profile.altra-profile';profile.write_text('ALTRA_PROFILE_V1\nmode=scalar\nthreads=1\ncontext=128\nmax-tokens=8\n');profile.chmod(0o600)
 reg=root/'registry';cli('profiles-init',reg);rev=json.loads(cli('profiles-import',reg,'scope',profile).stdout)['revision_sha256'];rev=json.loads(cli('profiles-bind',reg,'scope',rev,m,sha,'batch').stdout)['revision_sha256']
 assert list(map(int,cli('generate','--profile',reg,'scope',rev,'--model',m,'--spec-type','off',*ids).stdout.split()))==base
 tr=subprocess.run([str(b),'generate',*map(str,standard),'--thermal-limit','1',*map(str,ids)],capture_output=True,timeout=120)
 assert tr.returncode in (0,2)
 if tr.returncode==2:assert b'thermal-limit-unobserved-or-exceeded' in tr.stderr and not tr.stdout
 print(json.dumps({'status':'passed','binary_sha256':digest(b),'target_sha256':sha,'draft_sha256':dsha,'ordinary_off_exact':True,'ordinary_separate_exact':True,'ordinary_separate_trace':done,'ordinary_lookup_trace':lr,'typed_alias_parity':True,'actual_profile_alias':True,'actual_deadline_exit':124,'thermal_limit_refused':tr.returncode==2,'unsupported_controls_refused':9,'speed_claimed':False}))

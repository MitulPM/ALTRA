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
 print(json.dumps({'status':'passed','binary_sha256':digest(b),'target_sha256':sha,'draft_sha256':dsha,'actual_draft_variant':True,'draft_trained':False,'proposed_tokens':finish['proposed_tokens'],'accepted_tokens':finish['accepted_tokens'],'committed_tokens':finish['committed_tokens'],'mismatch_windows':finish['mismatch_windows'],'actual_independent_draft_oracle':True,'actual_exact_target_tokens':base,'confidence_gate':True,'depth_zero_no_proposals':True,'negative_refusals':9,'sequential_not_acceleration':True}))

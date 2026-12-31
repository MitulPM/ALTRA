#!/usr/bin/env python3
"""Actual narrow pre-content gate check; does not claim long-context success."""
import argparse, ctypes, hashlib, json, os, pathlib, subprocess
p=argparse.ArgumentParser();p.add_argument('binary',type=pathlib.Path);p.add_argument('model',type=pathlib.Path);a=p.parse_args()
assert os.name=='posix' and pathlib.Path('/proc/self').exists()
model=a.model.resolve();binary=a.binary.resolve();qwen='ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e'
assert model.stat().st_size==675710816
lib=ctypes.CDLL(None,use_errno=True);fd=lib.inotify_init1(os.O_NONBLOCK|os.O_CLOEXEC);assert fd>=0
assert lib.inotify_add_watch(fd,os.fsencode(model),0x20)>=0
ids=['9707']*8192;total='1585965920';extended=('execute-compat-full-extended','2700000');original=('execute-compat-full','1800000')
base=[str(binary),'llama-context-range',str(model),qwen,'original','f32','f32']
rows=[]
try:
 for label,args,needle in [
  ('original-over-bound',base+[original[0],total,'1800001',*ids],b'30min'),
  ('extended-over-bound',base+[extended[0],total,'2700001',*ids],b'45min'),
  ('extended-zero-deadline',base+[extended[0],total,'0',*ids],b'exact-Qwen'),
  ('extended-one-byte-under',base+[extended[0],str(int(total)-1),extended[1],*ids],b'before-model-content-io'),
  ('original-one-byte-under',base+[original[0],str(int(total)-1),original[1],*ids],b'before-model-content-io'),
  ('extended-short',base+[extended[0],total,extended[1],*ids[:-1]],b''),
  ('extended-over-capacity',base+[extended[0],total,extended[1],*ids,'1'],b''),
  ('extended-out-of-vocab',base+[extended[0],total,extended[1],*ids[:-1],'151936'],b'token-id'),
  ('extended-wrong-pin',base[:3]+['0'*64]+base[4:]+[extended[0],total,extended[1],*ids],b''),
  ('extended-wrong-K',base[:5]+['f16','f32']+[extended[0],total,extended[1],*ids],b''),
  ('extended-rope',base[:4]+['linear2','f32','f32']+[extended[0],total,extended[1],*ids],b'')]:
  r=subprocess.run(args,capture_output=True,timeout=15);assert r.returncode==2 and not r.stdout and needle in r.stderr,(label,r.returncode,r.stdout[:200],r.stderr[:200])
  try: events=os.read(fd,4096)
  except BlockingIOError:events=b''
  assert not events,(label,'artifact content opened')
  rows.append({'case':label,'exit':2,'actual_model_open_events':0,'diagnostic':r.stderr.decode().strip()})
finally:os.close(fd)
with binary.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
print(json.dumps({'status':'passed','binary_sha256':sha,'expected_model_sha256':qwen,'cases':rows,'model_contents_loaded':False,'full_context_success_claimed':False,'original_30min_gate_preserved':True,'extended_45min_gate_distinct':True}))

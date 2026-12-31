#!/usr/bin/env python3
"""Actual publisher BF16 connector, independent numeric hidden-state graph.
No image encoder, processor, text model, or image inference qualification."""
import argparse,hashlib,json,os,struct,subprocess,tempfile
from pathlib import Path
import numpy as np
from verify_gguf_defensive_admission import parse
SHA='74dea5904032e5ae99a2e0eef5179e6ac0f1dedc3ab0c7c2a5d4d387c843203e';SIZE=513028808;REV='d039ab0d4b9311b617e8ffec1d06c8464364aeb3';HEAD='aa10d06ce394f9f1ba247ab6445e44eb96993a1ec453be663deadb53292e0c75';PREFIX='6b54020c760777288962861d35c442b113f2b524b5f64e71a9494fd3afe4a083';CFG='b70fb4bfde88df9eeebc9d8ff523733b8bf70d6c9b06c610325960e06ae9db52';ROLE='10621da122bbc6fcce7523947a603f47fc0a629063f181cea8ef6bdb932f92d8'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--config',type=Path,required=True);p.add_argument('--prefix',type=Path);p.add_argument('--range',dest='range_path',type=Path);p.add_argument('--full-source',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 assert sha(a.config)==CFG and (a.full_source is not None or (a.prefix and a.range_path));cfg=json.loads(a.config.read_bytes());assert cfg['scale_factor']==4 and cfg['vision_config']['hidden_size']==768 and cfg['text_config']['hidden_size']==576
 r={'binary_sha256':sha(a.binary),'publisher_source_sha256':SHA,'publisher_revision':REV,'header_sha256':HEAD,'role_sha256':ROLE,'full_source_verified':False,'cases':[],'qualified':False,'scope':'numeric connector from publisher BF16 weights; no image inference'}
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+'\n')
 save()
 def call(*args,ok=True):
  q=subprocess.run([a.binary,*map(str,args)],capture_output=True,timeout=80);assert (q.returncode==0)==ok,(args[0],q.returncode,q.stderr[-500:],q.stdout[:400]);assert ok or (q.returncode>0 and not q.stdout);return q.stdout
 with tempfile.TemporaryDirectory(prefix='altra-vlm-connector-') as td:
  t=Path(td)
  if a.full_source:
   assert a.full_source.stat().st_size==SIZE and sha(a.full_source)==SHA
   prefix=t/'header.bin';piece=t/'connector.bin'
   with a.full_source.open('rb') as f:prefix.write_bytes(f.read(131072));f.seek(56829512);piece.write_bytes(f.read(14155776))
   r['full_source_verified']=True
  else:prefix=a.prefix;piece=a.range_path
  assert sha(prefix)==PREFIX and sha(piece)==ROLE;ph=prefix.read_bytes();n=struct.unpack('<Q',ph[:8])[0];assert n+8==58952 and hashlib.sha256(ph[:n+8]).hexdigest()==HEAD
  header=json.loads(ph[8:n+8]);role=header['model.connector.modality_projection.proj.weight'];assert role=={'dtype':'BF16','shape':[576,12288],'data_offsets':[56770560,70926336]} and len(header)-1==471
  out=t/'connector.gguf';receipt=json.loads(call('vlm-project-sample',prefix,a.config,piece,out));assert receipt['output_sha256']==sha(out) and not receipt['full_source_verified'] and not receipt['image_inference_qualified'];r['range_receipt']=receipt
  packed=piece.read_bytes();wbits=np.frombuffer(packed,dtype='<u2');w=(wbits.astype(np.uint32)<<16).view(np.float32).reshape(576,12288);assert np.isfinite(w).all()
  parsed=out.read_bytes();md,ts,_,_,base,_=parse(parsed);assert ts=={'connector.modality_projection.weight':((12288,576),30,0)} and parsed[base:]==packed;r['bf16_bytes_exact']=True;save()
  if a.full_source:
   full=t/'full.gguf';rec=json.loads(call('vlm-project',a.full_source,SHA,a.config,full));assert rec['full_source_verified'] and rec['output_sha256']==sha(full);pp=full.read_bytes();_,tt,_,_,bb,_=parse(pp);assert tt==ts and pp[bb:]==packed;r['full_receipt']=rec;save()
  for grid in (4,8):
   # Continuous nonuniform values expose any spatial/channel order mistakes.
   ix=np.arange(grid*grid*768,dtype=np.float64);x=(np.sin(ix*0.013)+np.cos(ix*0.007)*0.25).astype('<f4').reshape(1,grid*grid,768);f=t/f'hidden-{grid}.f32';f.write_bytes(x.tobytes());h=sha(f)
   # Official v4.46 Idefics3Connector reshape/permute, independent of native loops.
   y=x.reshape(1,grid,grid,768).reshape(1,grid,grid//4,768*4).transpose(0,2,1,3).reshape(1,grid//4,grid//4,768*16).transpose(0,2,1,3).reshape(grid*grid//16,12288)
   expected=(y.astype(np.float64)@w.astype(np.float64).T).astype('<f4')
   n=json.loads(call('vlm-connector-run',out,sha(out),f,h,grid));actual=np.frombuffer(bytes.fromhex(n['output_f32le_hex']),dtype='<f4').reshape(expected.shape);assert n['output_tokens']==grid*grid//16 and n['output_channels']==576 and not n['image_inference_qualified']
   err=float(np.max(np.abs(actual-expected)));r['cases'].append({'grid':grid,'input_sha256':h,'values':actual.size,'native_sha256':n['output_sha256'],'oracle_sha256':hashlib.sha256(expected.tobytes()).hexdigest(),'max_abs_error':err,'exact':np.array_equal(actual.view(np.uint32),expected.view(np.uint32))});save();assert np.isfinite(actual).all() and err<1e-5
  for name,source,check,expected in [('wrong-range',piece,a.config,prefix),('wrong-config',piece,a.config,prefix)]:
   # Independent corruption of each exact pin, with no writer outside disposable path.
   if name=='wrong-range':bad=t/'bad-range.bin';bad.write_bytes(bytes([packed[0]^1])+packed[1:]);source=bad
   else:bad=t/'bad-config.json';bad.write_bytes(a.config.read_bytes()+b' ');check=bad
   dest=t/(name+'.gguf');call('vlm-project-sample',expected,check,source,dest,ok=False);assert not dest.exists()
  call('vlm-project-sample',prefix,a.config,piece,out,ok=False);assert sha(out)==receipt['output_sha256']
  call('vlm-connector-run',out,'0'*64,f,sha(f),8,ok=False);call('vlm-connector-run',out,sha(out),f,'0'*64,8,ok=False);call('vlm-connector-run',out,sha(out),f,sha(f),5,ok=False)
  bad=t/'nan-input.f32';corrupt=x.copy();corrupt.flat[0]=np.nan;bad.write_bytes(corrupt.tobytes());call('vlm-connector-run',out,sha(out),bad,sha(bad),8,ok=False)
  call('llama-model-probe',out,128,ok=False);r['refusals']=8
  assert sha(prefix)==PREFIX and sha(piece)==ROLE and sha(a.config)==CFG
 if a.full_source:assert sha(a.full_source)==SHA
 r['source_unchanged']=True;r['qualified']=True;save();print(json.dumps(r,sort_keys=True))
if __name__=='__main__':main()

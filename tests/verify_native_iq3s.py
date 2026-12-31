#!/usr/bin/env python3
"""Actual ALTRA IQ3_S independent coordinate-fit and full mixed Tiny witness.

Pinned GGML dequantizer extracts the reference codebook and all packed
decoded model values. Native policy differs from upstream quantize_chunk;
report both weighted reconstruction errors, not a false byte-parity claim.
"""
import argparse,ctypes as C,hashlib,json,pathlib,struct,subprocess,tempfile,time
import numpy as np
from verify_iq_model import EXTRA,CALIBRATION,pack
from verify_whole_model_quantization import TINY,sha,read,decoder,independent_logits
from verify_gguf_defensive_admission import parse
REF="7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157"
def codebook(lib):
 # Construct official wire code/index, unit base, coefficient 0, no signs.
 # The independent GGML decoder supplies grid magnitudes, not ALTRA constants.
 grid=[]
 for i in range(512):
  b=bytearray(110);b[:2]=struct.pack("<e",1.0);b[2]=i&255;b[66]=i>>8
  grid.append(decoder(lib,21,(256,),bytes(b))[:4])
 g=np.asarray(grid,np.float64);assert g.shape==(512,4) and len(set(map(tuple,g)))==512
 assert np.all((g>=1)&(g<=15)&(g%2==1))
 return g
def oracle(x,w,grid):
 # Independent NumPy implementation of the exact ALTRA objective; direct
 # weighted residual matrix, stable lowest-index tie. Pin the FP16 roundtrip.
 x=np.asarray(x,np.float32).astype(np.float64);w=np.asarray(w,np.float32).astype(np.float64)
 z=np.abs(x).reshape(8,8,4);wt=w.reshape(8,8,4);sc=[]
 def choose(y,q,a):
  e=grid*a-y
  return int(np.argmin(np.sum(q*e*e,axis=1)))
 for y,q in zip(z,wt):
  peak=y.max()
  if not peak:sc.append(0.);continue
  idx=[choose(v,k,peak/13.) for v,k in zip(y,q)]
  c=grid[idx];sc.append(float(np.sum(q*c*y)/np.sum(q*c*c)))
 base=np.float16(np.float32(max(sc)/31.));d=float(base);b=bytearray(110);b[:2]=base.astype("<f2").tobytes()
 for g,(y,q) in enumerate(zip(z,wt)):
  k=min(range(16),key=lambda n:abs(sc[g]-d*(2*n+1)));b[106+g//2]|=k<<(4*(g%2));a=d*(2*k+1)
  for j,(v,qv) in enumerate(zip(y,q)):
   idx=choose(v,qv,a);b[2+g*8+j]=idx&255;b[66+g]|=(idx>>8)<<j
   for m in range(4):
    k0=g*32+j*4+m
    if x[k0]<0:b[74+k0//8]|=1<<(k0%8)
 return bytes(b)
def error(x,y,w):
 return float(np.sum((x.astype(np.float64)-y.astype(np.float64))**2*w.astype(np.float64)))
def main():
 p=argparse.ArgumentParser()
 for k in ("altra","tiny","reference-library","output"):p.add_argument("--"+k,type=pathlib.Path,required=True)
 a=p.parse_args();b=a.altra.resolve(strict=True);m=a.tiny.resolve(strict=True);ref=a.reference_library.resolve(strict=True)
 assert sha(m)==TINY and sha(ref)==REF
 lib=C.CDLL(str(ref));lib.ggml_quantize_chunk.argtypes=[C.c_int,C.c_void_p,C.c_void_p,C.c_int64,C.c_int64,C.c_int64,C.c_void_p];lib.ggml_quantize_chunk.restype=C.c_size_t
 lib.ggml_quantize_free.argtypes=[];lib.ggml_quantize_free.restype=None
 grid=codebook(lib);raw=m.read_bytes();md,ts,_,_,base,_=parse(raw);roles=[f"blk.{i}.ffn_down.weight" for i in range(6)]
 W={n:decoder(lib,c,dims,read(raw,ts,base,n)) for n,(dims,c,_) in ts.items()}
 def invoke(*args,ok=True,timeout=180):
  r=subprocess.run([str(b),*map(str,args)],capture_output=True,text=True,timeout=timeout)
  assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[-500:])
  if not ok:assert not r.stdout
  return r.stdout
 cases=[]
 xs=[np.zeros(256,np.float32),np.ones(256,np.float32),np.array([((i*17)%43-21)/16*(1+(i//32)%5) for i in range(256)],np.float32),np.array([(-1)**i*(i%31)/128 for i in range(256)],np.float32)]
 for x in xs:
  v=json.loads(invoke("quantize-row",21,*map(str,x.tolist())));got=bytes.fromhex(v["payload_hex"]);expected=oracle(x,np.ones(256,np.float32),grid)
  assert got==expected,(got.hex(),expected.hex())
  cases.append({"packed_sha256":hashlib.sha256(got).hexdigest(),"fp32_reconstruction_error":error(x,decoder(lib,21,(256,),got),np.ones(256,np.float32))})
 r={"binary_sha256":sha(b),"reference_sha256":REF,"source_sha256":TINY,"code":21,"independent_grid_count":len(grid),"unweighted_block_cases":cases,"scope":"Native ALTRA IQ3_S weighted coordinate fit; same wire and decode, not identical upstream encoder search.","quality_validated":False,"finished":False}
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
 save()
 with tempfile.TemporaryDirectory(prefix="altra-iq3s-native-") as td:
  d=pathlib.Path(td);matrix=d/"measured.altra-imatrix";candidate=d/"candidate.gguf"
  saved=json.loads(invoke("importance-save",m,TINY,matrix,*CALIBRATION));ms=sha(matrix);shown=json.loads(invoke("importance-show",matrix,ms))
  assert shown["source_sha256"]==TINY and shown["samples"]==len(CALIBRATION)
  w=np.asarray(shown["weight_f32_bits"],dtype="<u4").view("<f4").reshape(6,768);assert np.isfinite(w).all() and (w>0).all()
  start=time.monotonic()
  receipt=json.loads(invoke("quantize-iq3s-importance",m,candidate,TINY,"allow-lossy",21,matrix,ms,timeout=900))
  r["conversion_seconds_observed"]=time.monotonic()-start;cs=sha(candidate);assert receipt["recipe"]=="ALTRA-IQ3S-WEIGHTED-COORDINATE-v1" and receipt["target_code"]==21 and receipt["output_sha256"]==cs
  assert receipt["calibration_matrix_sha256"]==ms and receipt["importance_sha256"]==shown["importance_sha256"]
  assert receipt["changed_tensors"]==6 and receipt["preserved_tensors"]==51 and receipt["samples"]==len(CALIBRATION)
  assert receipt["output_verified"] and receipt["durable"] and receipt["temp_clean"] and not receipt["quality_validated"]
  r["native_conversion"]=receipt;save()
  dst=candidate.read_bytes();dm,dt,_,_,db,_=parse(dst);assert set(ts)==set(dt)
  proof=json.loads(invoke("quant-tensor-proof",candidate,cs,*roles));assert len(proof["tensors"])==6
  checked={v["name"]:v for v in proof["tensors"]};expectedW=W.copy();summary=[];changed=False
  for n,(dims,c,_) in ts.items():
   actual=read(dst,dt,db,n);assert dt[n][0]==dims
   if n not in roles:
    assert dt[n][1]==c and actual==read(raw,ts,base,n);continue
   i=roles.index(n);assert dt[n][1]==21
   expectedW[n]=decoder(lib,21,dims,actual);z=expectedW[n].copy();z[z==0]=0
   assert checked[n]["packed_sha256"]==hashlib.sha256(actual).hexdigest()
   assert checked[n]["decoded_f32_sha256"]==hashlib.sha256(z.astype("<f4").tobytes()).hexdigest()
   # Verify exact packed weighted algorithm over deterministic representative
   # rows at both ends of each real tensor; all 1,728 rows independently decoded.
   for row in (0,1,dims[1]-1):
    for k in range(3):
     off=row*330+k*110;want=oracle(W[n][row,k*256:(k+1)*256],w[i,k*256:(k+1)*256],grid)
     assert actual[off:off+110]==want,(n,row,k)
     flat=oracle(W[n][row,k*256:(k+1)*256],np.ones(256,np.float32),grid);changed|=flat!=want
   upstream=pack(lib,21,W[n],w[i]);up=decoder(lib,21,dims,upstream)
   al=error(W[n],expectedW[n],w[i]);gg=error(W[n],up,w[i]);assert np.isfinite(al) and np.isfinite(gg) and gg>0
   summary.append({"role":n,"rows_decoded_exact":dims[1],"independent_weighted_algorithm_blocks_exact":9,"altra_weighted_squared_error":al,"upstream_weighted_squared_error":gg,"error_ratio":al/gg})
  assert changed;r["roles"]=summary;r["weighted_differs_from_flat"]=changed;r["unselected_tensors_exact"]=51;save()
  expected,ids=independent_logits(expectedW,[1,9038,2501]);actual=np.array([float(x.split()[1]) for x in invoke("llama-score-ids",candidate,32,"scalar",1,9038,2501).splitlines()],np.float32)
  err=float(np.max(np.abs(actual-expected)));assert len(actual)==32000 and np.isfinite(actual).all() and err<0.003,err
  actual_ids=list(map(int,invoke("llama-run-ids",candidate,32,2,"scalar",1,9038,2501).split()));assert actual_ids==ids
  r["native_graph"]={"logits":len(actual),"max_abs_logit_error":err,"actual_ids":actual_ids,"independent_ids":ids}
  refusal=0
  for args in [("quantize-iq3s-importance",m,candidate,TINY,"allow-lossy",21,matrix,ms),("quantize-iq3s-importance",m,d/"refused.gguf",TINY,"allow-lossy",20,matrix,ms),
    ("quantize-iq3s-importance",m,d/"refused.gguf",TINY,"no",21,matrix,ms),("quantize-iq3s-importance",m,d/"refused.gguf",TINY,"allow-lossy",21,matrix,"0"*64),
    ("llama-run-ids",candidate,32,2,"q8a",1),("quantize-row",21,1,2)]:
   invoke(*args,ok=False);refusal+=1
  assert sha(candidate)==cs and sha(m)==TINY and sha(matrix)==ms and not (d/"refused.gguf").exists()
  r["refusals"]=refusal;r["originals_unchanged"]=True;r["finished"]=True;save()
 lib.ggml_quantize_free();print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()

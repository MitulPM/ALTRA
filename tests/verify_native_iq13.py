#!/usr/bin/env python3
"""Native IQ1 and IQ3_XXS independent wire/parity fit and complete mixed Tiny graph.

Pinned GGML decoder supplies grids and decoded weights, not ALTRA constants.
Upstream bulk quantization is a separate weighted error observation, not
asserted equal to this distinct native deterministic coordinate fit.
"""
import argparse,ctypes as C,hashlib,json,pathlib,struct,subprocess,tempfile,time
import numpy as np
from verify_iq_model import EXTRA,CALIBRATION,pack
from verify_whole_model_quantization import TINY,sha,read,decoder,independent_logits
from verify_gguf_defensive_admission import parse
REF="7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157"
COUNTS={18:256,19:2048,29:2048}
def codebook(lib,c):
 _,size,_=EXTRA[c];grid=[]
 for i in range(COUNTS[c]):
  b=bytearray(size)
  if c==18:b[:2]=struct.pack("<e",4.0);b[2]=i
  elif c==19:b[:2]=struct.pack("<e",1.0);b[2]=i&255;struct.pack_into("<H",b,34,i>>8)
  else:
   bits=struct.unpack("<H",struct.pack("<e",1.0))[0]
   for n in range(4):struct.pack_into("<H",b,48+2*n,((bits>>(4*n))&15)<<12)
   b[0]=i&255;b[32]=i>>8
  v=decoder(lib,c,(256,),bytes(b))
  grid.append(v[:4] if c==18 else v[:8]-.125)
 g=np.asarray(grid,np.float64);assert g.shape==(COUNTS[c],4 if c==18 else 8) and len(set(map(tuple,g)))==COUNTS[c]
 assert np.isin(g,[4,12,20,28,36,44,52,62] if c==18 else [-1.,0.,1.]).all()
 return g
def oracle(c,x,w,grid):
 x=np.asarray(x,np.float32).astype(np.float64);w=np.asarray(w,np.float32).astype(np.float64)
 group=16 if c==29 else 32;z=x.reshape(-1,group//8,8);wt=w.reshape(z.shape);sc=[]
 def half(y,w,a):
  yabs=np.abs(y);res=grid*a-yabs;err=np.sum(w*res*res,axis=1)
  pen=4*w*yabs*(grid*a);loc=np.argmin(pen,axis=1);penalty=pen[np.arange(len(grid)),loc]
  i=int(np.argmin(err));j=int(np.argmin(err+penalty));return i,float(err[i]),j,float(err[j]+penalty[j]),int(loc[j])
 def pair(y,q,a):
  l=half(y[:4],q[:4],a);r=half(y[4:],q[4:],a);mask=sum(int(v<0)<<i for i,v in enumerate(y))
  if mask.bit_count()%2==0:return l[0],r[0],mask
  if l[3]+r[1]<=l[1]+r[3]:return l[2],r[0],mask^(1<<l[4])
  return l[0],r[2],mask^(1<<(r[4]+4))
 def one(y,q,a,neg):
  v=grid+(-.125 if neg else .125);e=y-a*v;cost=np.sum(q*e*e,axis=1);i=int(np.argmin(cost));return i,neg,float(cost[i])
 def group1(y,q,a):
  p=[one(v,k,a,False) for v,k in zip(y,q)];m=[one(v,k,a,True) for v,k in zip(y,q)]
  if c==29:return [a if a[2]<=b[2] else b for a,b in zip(p,m)]
  return m if sum(v[2] for v in m)<sum(v[2] for v in p) else p
 for y,q in zip(z,wt):
  peak=np.max(np.abs(y))
  if not peak:sc.append(0.);continue
  if c==18:
   pp=[pair(v,k,peak/62.) for v,k in zip(y,q)]
   v=np.asarray([np.concatenate([grid[i],grid[j]])*np.asarray([-1 if mask>>n&1 else 1 for n in range(8)]) for i,j,mask in pp])
  else:
   pp=group1(y,q,peak/1.125);v=np.asarray([grid[i]+(-.125 if neg else .125) for i,neg,_ in pp])
  sc.append(max(0.,float(np.sum(q*v*y)/np.sum(q*v*v))))
 factor=4 if c==18 else 1;maxk=15 if c==18 else 7;hf=np.float16(np.float32(max(sc)*factor/(2*maxk+1)));base=float(hf)/factor
 b=bytearray(EXTRA[c][1]);bits=struct.unpack("<H",hf.astype("<f2").tobytes())[0]
 if c!=29:b[:2]=hf.astype("<f2").tobytes()
 mscale=[((bits>>(4*j))&15)<<12 for j in range(4)]
 for g,(y,q) in enumerate(zip(z,wt)):
  k=min(range(maxk+1),key=lambda n:abs(sc[g]-base*(2*n+1)));d=base*(2*k+1)
  if c==18:
   aux=k<<28
   for j,(v,qv) in enumerate(zip(y,q)):
    i,l,mask=pair(v,qv,d);assert not mask.bit_count()%2;b[2+g*8+2*j]=i;b[3+g*8+2*j]=l;aux|=(mask&127)<<(7*j)
   struct.pack_into("<I",b,66+g*4,aux)
  else:
   pp=group1(y,q,d)
   if c==19:
    flags=(k<<12)|(32768 if pp[0][1] else 0)
    for j,(i,neg,_) in enumerate(pp):b[2+g*4+j]=i&255;flags|=(i>>8)<<(3*j)
    struct.pack_into("<H",b,34+g*2,flags)
   else:
    mscale[g//4]|=k<<((g%4)*3)
    for j,(i,neg,_) in enumerate(pp):
     row=g*2+j;b[row]=i&255;b[32+row//2]|=((i>>8)|(8 if neg else 0))<<((row%2)*4)
 if c==29:
  for j,v in enumerate(mscale):struct.pack_into("<H",b,48+2*j,v)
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
 raw=m.read_bytes();md,ts,_,_,base,_=parse(raw);roles=[f"blk.{i}.ffn_down.weight" for i in range(6)]
 W={n:decoder(lib,c,dims,read(raw,ts,base,n)) for n,(dims,c,_) in ts.items()}
 def invoke(*args,ok=True,timeout=180):
  r=subprocess.run([str(b),*map(str,args)],capture_output=True,text=True,timeout=timeout)
  assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[-500:])
  if not ok:assert not r.stdout
  return r.stdout
 r={"binary_sha256":sha(b),"reference_sha256":REF,"source_sha256":TINY,"scope":"Native ALTRA IQ1/IQ3_XXS independent weighted coordinate fit; exact GGML wire and decoded payload, not upstream encoder search.","quality_validated":False,"finished":False,"formats":[]}
 def save():a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
 save()
 with tempfile.TemporaryDirectory(prefix="altra-iq13-native-") as td:
  d=pathlib.Path(td);matrix=d/"measured.altra-imatrix";candidate=d/"candidate.gguf"
  saved=json.loads(invoke("importance-save",m,TINY,matrix,*CALIBRATION));ms=sha(matrix);shown=json.loads(invoke("importance-show",matrix,ms))
  assert shown["source_sha256"]==TINY and shown["samples"]==len(CALIBRATION)
  w=np.asarray(shown["weight_f32_bits"],dtype="<u4").view("<f4").reshape(6,768);assert np.isfinite(w).all() and (w>0).all()
  for c in COUNTS:
   _,size,name=EXTRA[c];grid=codebook(lib,c)
   cases=[];px=np.ones(256,np.float32);px[::8]*=-1 # exact odd parity groups
   xs=[np.zeros(256,np.float32),px,np.array([((i*17)%43-21)/16*(1+(i//32)%5) for i in range(256)],np.float32),np.array([(-1)**i*(i%31)/128 for i in range(256)],np.float32)]
   for x in xs:
    got=bytes.fromhex(json.loads(invoke("quantize-row",c,*map(str,x.tolist())))["payload_hex"]);expected=oracle(c,x,np.ones(256,np.float32),grid)
    assert got==expected,(c,got.hex(),expected.hex())
    cases.append({"packed_sha256":hashlib.sha256(got).hexdigest(),"fp32_reconstruction_error":error(x,decoder(lib,c,(256,),got),np.ones(256,np.float32))})
   z={"code":c,"format":name,"independent_grid_count":len(grid),"unweighted_block_cases":cases,"finished":False};r["formats"].append(z);save()
   start=time.monotonic();receipt=json.loads(invoke("quantize-iq13-importance",m,candidate,TINY,"allow-lossy",c,matrix,ms,timeout=900))
   z["conversion_seconds_observed"]=time.monotonic()-start;cs=sha(candidate)
   assert receipt["recipe"]=="ALTRA-IQ13-WEIGHTED-COORDINATE-v1" and receipt["target_code"]==c and receipt["output_sha256"]==cs
   assert receipt["calibration_matrix_sha256"]==ms and receipt["importance_sha256"]==shown["importance_sha256"]
   assert receipt["changed_tensors"]==6 and receipt["preserved_tensors"]==51 and receipt["samples"]==len(CALIBRATION)
   assert receipt["output_verified"] and receipt["durable"] and receipt["temp_clean"] and not receipt["quality_validated"]
   z["native_conversion"]=receipt;save()
   dst=candidate.read_bytes();dm,dt,_,_,db,_=parse(dst);assert set(ts)==set(dt)
   proof=json.loads(invoke("quant-tensor-proof",candidate,cs,*roles));assert len(proof["tensors"])==6
   checked={v["name"]:v for v in proof["tensors"]};expectedW=W.copy();summary=[];changed=False
   for n,(dims,old,_) in ts.items():
    actual=read(dst,dt,db,n);assert dt[n][0]==dims
    if n not in roles:assert dt[n][1]==old and actual==read(raw,ts,base,n);continue
    i=roles.index(n);assert dt[n][1]==c
    expectedW[n]=decoder(lib,c,dims,actual);clean=expectedW[n].copy();clean[clean==0]=0
    assert checked[n]["packed_sha256"]==hashlib.sha256(actual).hexdigest()
    assert checked[n]["decoded_f32_sha256"]==hashlib.sha256(clean.astype("<f4").tobytes()).hexdigest()
    for row in (0,1,dims[1]-1):
     for k in range(3):
      off=row*3*size+k*size;want=oracle(c,W[n][row,k*256:(k+1)*256],w[i,k*256:(k+1)*256],grid)
      assert actual[off:off+size]==want,(c,n,row,k)
      changed|=oracle(c,W[n][row,k*256:(k+1)*256],np.ones(256,np.float32),grid)!=want
    upstream=pack(lib,c,W[n],w[i]);up=decoder(lib,c,dims,upstream)
    al=error(W[n],expectedW[n],w[i]);gg=error(W[n],up,w[i]);assert np.isfinite(al) and np.isfinite(gg) and gg>0
    summary.append({"role":n,"rows_decoded_exact":dims[1],"independent_weighted_algorithm_blocks_exact":9,"altra_weighted_squared_error":al,"upstream_weighted_squared_error":gg,"error_ratio":al/gg})
   assert changed;z["roles"]=summary;z["weighted_differs_from_flat"]=changed;z["unselected_tensors_exact"]=51;save()
   expected,ids=independent_logits(expectedW,[1,9038,2501]);actual=np.array([float(x.split()[1]) for x in invoke("llama-score-ids",candidate,32,"scalar",1,9038,2501).splitlines()],np.float32)
   err=float(np.max(np.abs(actual-expected)));assert len(actual)==32000 and np.isfinite(actual).all() and err<0.003,(c,err)
   actual_ids=list(map(int,invoke("llama-run-ids",candidate,32,2,"scalar",1,9038,2501).split()));assert actual_ids==ids
   z["native_graph"]={"logits":len(actual),"max_abs_logit_error":err,"actual_ids":actual_ids,"independent_ids":ids}
   refusal=0
   for args in [("quantize-iq13-importance",m,candidate,TINY,"allow-lossy",c,matrix,ms),("quantize-iq13-importance",m,d/"refused.gguf",TINY,"allow-lossy",21,matrix,ms),
     ("quantize-iq13-importance",m,d/"refused.gguf",TINY,"no",c,matrix,ms),("quantize-iq13-importance",m,d/"refused.gguf",TINY,"allow-lossy",c,matrix,"0"*64),
     ("llama-run-ids",candidate,32,2,"q8a",1),("quantize-row",c,1,2)]:
    invoke(*args,ok=False);refusal+=1
   assert sha(candidate)==cs and sha(m)==TINY and sha(matrix)==ms and not (d/"refused.gguf").exists()
   z["refusals"]=refusal;z["originals_unchanged"]=True;z["finished"]=True;save();candidate.unlink();lib.ggml_quantize_free()
 r["finished"]=True;save();print(json.dumps(r,sort_keys=True))
if __name__=="__main__":main()

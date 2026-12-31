"""Independent pinned reference trace numeric verification; no native runtime dependencies."""
import numpy as np,ctypes,gzip,json,hashlib,pathlib,sys
p=pathlib.Path(sys.argv[1]);f=ctypes.CDLL("libm.so.6").expf;f.argtypes=[ctypes.c_float];f.restype=ctypes.c_float
f32=np.float32
def bits(x):return np.asarray([x],dtype=np.uint32).view(f32)[0]
def fused(a,b,c):return (np.asarray(a,dtype=np.float64)*np.asarray(b,dtype=np.float64)+np.asarray(c,dtype=np.float64)).astype(f32)
def poly(x):
    bias=bits(0x4b400000)
    n=fused(x,bits(0x3fb8aa3b),bias)-bias
    b=fused(-n,bits(0x35bfbe8e),fused(-n,bits(0x3f317200),x))
    sq=b*b
    h=fused(bits(0x3c072010),b,bits(0x3d2b9f17));l=fused(bits(0x3e2aaf33),b,bits(0x3efffedb))
    v=fused(fused(h,sq,l),sq,fused(bits(0x3f7ffff6),b,f32(1)))
    return v*((n.astype(np.int32)+127).astype(np.uint32)<<23).view(f32)
rows={}
with (gzip.open(p,"rt") if p.suffix==".gz" else p.open()) as g:
    for line in g:
        t,_,name,n,blob=line.strip().split("\t");role,l=name.split("-");rows.setdefault((int(t),int(l)),{})[role]=np.frombuffer(bytes.fromhex(blob),dtype="<f4")
counts={"total":0,"libm_exact":0,"polynomial_exact":0,"unbounded":0,"examples":[]}
for (tok,layer),r in rows.items():
    a,b,w=(r[k] for k in ("ffn_gate","ffn_up","ffn_swiglu"));valid=np.abs(a)<=80
    counts["unbounded"]+=int((~valid).sum());a,b,w=a[valid],b[valid],w[valid]
    libm=(a/(f32(1)+np.array([f(-x) for x in a],dtype=f32)))*b
    approx=(a/(f32(1)+poly(-a)))*b
    # Signed zero is not significant for downstream Q8 activations.
    counts["total"]+=int(len(w));counts["libm_exact"]+=int((libm==w).sum());counts["polynomial_exact"]+=int((approx==w).sum())
    for i in np.where((libm!=w)&(approx==w))[0][:max(0,8-len(counts["examples"]))]:
        counts["examples"].append({"token":tok,"layer":layer,"gate_bits":hex(a[i].view(np.uint32).item()),"up_bits":hex(b[i].view(np.uint32).item()),"reference_bits":hex(w[i].view(np.uint32).item()),"libm_bits":hex(libm[i].view(np.uint32).item())})
assert len(rows)==96 and set(rows)=={(t,l) for t in range(4) for l in range(24)}
assert all(set(r)=={"ffn_gate","ffn_up","ffn_swiglu"} and all(len(v)==4864 for v in r.values()) for r in rows.values())
counts["trace_sha256"]=hashlib.sha256(p.read_bytes()).hexdigest()
counts["scope"]="Actual independent pinned comparator Qwen2 first four frozen prompt IDs, whole gate/up/SwiGLU across all layers; NumPy F32/F64 explicit polynomial and libm expf reference"
print(json.dumps(counts,indent=2));pathlib.Path(sys.argv[2]).write_text(json.dumps(counts,indent=2)+"\n")

assert counts["total"]==466944 and counts["unbounded"]==0 and counts["polynomial_exact"]==466944 and counts["libm_exact"]<counts["total"]

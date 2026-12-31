import ctypes as C,numpy as np,pathlib,sys,json,hashlib
p=pathlib.Path(sys.argv[1]);dll=C.CDLL(str(p.resolve()))
F=C.POINTER(C.c_float);s=dll.ggml_vec_silu_f32;s.argtypes=[C.c_int,F,F];s.restype=None
f=np.float32
def fl(b):return np.uint32(b).view(np.float32)
def fma(a,b,c):return f(float(a)*float(b)+float(c))
def exp(x):
    bias=fl(0x4b400000);n=fma(x,fl(0x3fb8aa3b),bias)-bias
    b=fma(-n,fl(0x35bfbe8e),fma(-n,fl(0x3f317200),x));sq=f(b*b)
    hi=fma(fl(0x3c072010),b,fl(0x3d2b9f17));lo=fma(fl(0x3e2aaf33),b,fl(0x3efffedb))
    j=fma(fma(hi,sq,lo),sq,f(fl(0x3f7ffff6)*b));k=fl((int(n)+127)<<23)
    return fma(j,k,k)
x=np.array([f(((i*71)%677-338)/11.) for i in range(3072)],dtype=np.float32)
ref=np.empty_like(x);s(len(x),ref.ctypes.data_as(F),x.ctypes.data_as(F));a=np.array([f(v/f(1+exp(-v))) for v in x],dtype=np.float32)
d={"plugin":p.name,"plugin_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"values":len(x),"exact":int((a.view(np.uint32)==ref.view(np.uint32)).sum()),"reference_sha256":hashlib.sha256(ref.tobytes()).hexdigest(),"derived_sha256":hashlib.sha256(a.tobytes()).hexdigest()}
pathlib.Path(sys.argv[2]).write_text(json.dumps(d,indent=2)+"\n");print(d)

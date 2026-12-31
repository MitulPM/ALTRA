import ctypes as C, numpy as np,json,hashlib,pathlib,sys
p=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);dll=C.CDLL(str(p.resolve()))
F=C.POINTER(C.c_float);Z=C.c_size_t;I=C.c_int
D=dll.ggml_vec_dot_f32;D.argtypes=[I,F,Z,F,Z,F,Z,I];D.restype=None
S=dll.ggml_vec_soft_max_f32;S.argtypes=[I,F,F,C.c_float];S.restype=C.c_double
def f(x):return np.float32(x)
def fma(x,y,z):return f(float(x)*float(y)+float(z))
def ptr(a):return a.ctypes.data_as(F)
def bits(x):return int(f(x).view(np.uint32))
def digest(a):return hashlib.sha256(a.astype("<f4").tobytes()).hexdigest()
def dot(a,b):
    acc=np.zeros(32,dtype=np.float32)
    for i in range(len(a)//32*32):acc[i%32]=fma(a[i],b[i],acc[i%32])
    lane=(acc[:8]+acc[16:24])+(acc[8:16]+acc[24:32])
    c=lane[:4]+lane[4:]
    result=float(f(f(c[0]+c[1])+f(c[2]+c[3])))
    for i in range(len(a)//32*32,len(a)):result+=float(f(a[i]*b[i]))
    return f(result)
def exp(x):
    # same bounded polynomial as independently verified native existing path.
    fl=lambda b:np.uint32(b).view(np.float32)
    bias=fl(0x4b400000);n=fma(x,fl(0x3fb8aa3b),bias)-bias
    b=fma(-n,fl(0x35bfbe8e),fma(-n,fl(0x3f317200),x))
    sq=f(b*b);hi=fma(fl(0x3c072010),b,fl(0x3d2b9f17));lo=fma(fl(0x3e2aaf33),b,fl(0x3efffedb))
    u=fma(fma(hi,sq,lo),sq,f(fl(0x3f7ffff6)*b))
    k=fl((int(n)+127)<<23)
    return fma(u,k,k)
def soft(v,n):
    # Comparator receives padded masked row; zero masks included in sums.
    x=np.zeros(n,dtype=np.float32);high=max(v)
    for i,t in enumerate(v):x[i]=exp(f(t-high))
    total=0.
    for j in range(0,n,8):
        a=x[j:j+8];c=a[:4]+a[4:];total+=float(f(f(c[0]+c[2])+f(c[1]+c[3])))
    return x,f(1/total),total
report={"plugin":p.name,"plugin_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"dot":[],"softmax":[]}
for n in (32,64,128,256,512,513):
    a=np.array([f(((i*31)%257-128)/17.) for i in range(n)],dtype=np.float32)
    b=np.array([f(((i*13)%193-96)/31.) for i in range(n)],dtype=np.float32)
    actual=C.c_float();D(n,C.byref(actual),0,ptr(a),0,ptr(b),0,1)
    report["dot"].append({"n":n,"comparator_bits":bits(actual.value),"derived_avx2_bits":bits(dot(a,b)),"exact":bits(actual.value)==bits(dot(a,b))})
for visible in (1,7,8,9,16,17,31,32,33,53,64,65,128,256,257,383):
    n=512;scores=np.array([f(((i*73)%213-106)/11.) for i in range(visible)],dtype=np.float32)
    padded=np.full(n,-np.inf,dtype=np.float32);padded[:visible]=scores
    ref=np.empty(n,dtype=np.float32);total=S(n,ptr(ref),ptr(padded),float(max(scores)))
    actual,k,dt=soft(scores,n)
    report["softmax"].append({"visible":visible,"comparator_hash":digest(ref* f(1/total)),"derived_avx2_hash":digest(actual*k),"comparator_sum":total,"derived_sum":dt,"exact":digest(ref*f(1/total))==digest(actual*k)})
out.write_text(json.dumps(report,indent=2)+"\n")
print(p.name,"dot",sum(x["exact"] for x in report["dot"]),"/",len(report["dot"]),"softmax",sum(x["exact"] for x in report["softmax"]),"/",len(report["softmax"]))

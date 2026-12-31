import ctypes as C,numpy as np,pathlib,sys,json,hashlib
p=pathlib.Path(sys.argv[1]);d=C.CDLL(str(p.resolve()));F=C.POINTER(C.c_float)
S=d.ggml_vec_soft_max_f32;S.argtypes=[C.c_int,F,F,C.c_float];S.restype=C.c_double
L=d.ggml_vec_silu_f32;L.argtypes=[C.c_int,F,F];L.restype=None
f=np.float32
def fl(b):return np.uint32(b&0xffffffff).view(f)
def fma(a,b,c):return f(float(a)*float(b)+float(c))
def exp(x):
    bias=fl(0x4b400000);z=fma(x,fl(0x3fb8aa3b),bias);n=f(z-bias);nn=int(n)
    e=int(z.view(np.uint32))<<23;e&=0xffffffff
    b=fma(-n,fl(0x35bfbe8e),fma(-n,fl(0x3f317200),x));sq=f(b*b)
    hi=fma(fl(0x3c072010),b,fl(0x3d2b9f17));lo=fma(fl(0x3e2aaf33),b,fl(0x3efffedb))
    j=fma(fma(hi,sq,lo),sq,f(fl(0x3f7ffff6)*b));k=fl(e+0x3f800000)
    if abs(nn)<=126:return fma(j,k,k)
    g=0x82000000 if nn<=0 else 0
    s1=fl(g+0x7f000000);s2=fl(e-g)
    if abs(nn)>192:return f(s1*s1)
    return f(fma(s2,j,s2)*s1)
points=[-512,-300,-192,-145,-134,-120,-112,-104,-103,-102,-100,-96,-90,-89,-88,-87,-85,-83,-81,-80,-79,-37,-1,0,1,37,79,80,81,83,85,87,88,89,90,96,100,102,103,104,112,120,134,145,192,300,512]
x=np.array([f(z) for z in points]*8,dtype=f)
y=np.empty_like(x);L(len(x),y.ctypes.data_as(F),x.ctypes.data_as(F))
with np.errstate(over='ignore',under='ignore',invalid='ignore'):
    a=np.array([f(t/f(1+exp(-t)))for t in x],dtype=f)
    # Direct unnormalised exponent exports from masked padded softmax x<=0.
    s=np.full(512,-np.inf,dtype=f);scores=np.array([f(z)for z in points if z<=0],dtype=f);s[:len(scores)]=scores
    ref=np.empty_like(s);total=S(512,ref.ctypes.data_as(F),s.ctypes.data_as(F),0.0)
    derived=np.array([exp(t)for t in scores],dtype=f)
    exact=int((derived.view(np.uint32)==ref[:len(scores)].view(np.uint32)).sum())
r={"plugin_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"extreme_silu_values":len(x),"silu_exact":int((a.view(np.uint32)==y.view(np.uint32)).sum()),"silu_ref_sha256":hashlib.sha256(y.tobytes()).hexdigest(),"silu_candidate_sha256":hashlib.sha256(a.tobytes()).hexdigest(),"unnormalized_exp_values":len(scores),"unnormalized_exp_exact":exact,"exp_ref_bits":[hex(v)for v in ref[:len(scores)].view(np.uint32)],"scores":[float(v)for v in scores],"points":points}
pathlib.Path(sys.argv[2]).write_text(json.dumps(r,indent=2)+"\n");print(r)

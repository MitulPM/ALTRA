# Independent NumPy oracle for the exact tiny fixture; not an engine implementation.
import struct, numpy as np, pathlib
p=pathlib.Path(__file__).resolve().parents[1]/'models/stories15M-q8_0.gguf'
raw=p.read_bytes(); pos=0
def read(fmt):
 global pos
 v=struct.unpack_from('<'+fmt,raw,pos)[0];pos+=struct.calcsize('<'+fmt);return v
def text():
 global pos
 n=read('Q'); b=raw[pos:pos+n];pos+=n;return b.decode('utf8')
def val(t):
 m={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}
 if t in m:return read(m[t])
 if t==8:return text()
 if t==9:
  typ=read('I'); n=read('Q');return [val(typ) for _ in range(n)]
 raise ValueError(t)
assert raw[:4]==b'GGUF';pos=4;assert read('I')==3
n=read('Q'); nm=read('Q');meta={}
for _ in range(nm):
 k=text();meta[k]=val(read('I'))
t={}
for _ in range(n):
 name=text(); dims=[read('Q') for _ in range(read('I'))];typ=read('I');off=read('Q');t[name]=(dims,typ,off)
base=(pos+31)//32*32
def tensor(name):
 dims,typ,off=t[name]; off+=base; n=int(np.prod(dims))
 if typ==0:return np.frombuffer(raw,np.dtype('<f4'),count=n,offset=off).copy().reshape(dims[::-1])
 if typ==8:
  blocks=np.frombuffer(raw,np.uint8,count=n//32*34,offset=off).reshape(-1,34)
  scale=np.ascontiguousarray(blocks[:,:2]).view('<f2').astype(np.float32)
  v=blocks[:,2:].view(np.int8).astype(np.float32)*scale
  return v.reshape(dims[::-1])
 raise ValueError(typ)
W={key:tensor(key) for key in t}
def norm(x,w):return x/np.sqrt(np.mean(x*x)+np.float32(1e-5))*w
def rot(z,pos):
 q=z.reshape(6,48).copy()
 theta=np.float32(pos)/np.power(np.float32(10000),np.arange(24,dtype=np.float32)/24)
 c,s=np.cos(theta),np.sin(theta)
 a=q[:,::2].copy(); b=q[:,1::2].copy()
 q[:,::2]=a*c-b*s;q[:,1::2]=a*s+b*c
 return q
def run(tokens,steps):
 K=np.zeros((6,128,6,48),np.float32);V=K.copy();pos=0
 def forward(tok):
  nonlocal pos
  x=W['token_embd.weight'][tok].copy()
  for layer in range(6):
   p=f'blk.{layer}.'
   z=norm(x,W[p+'attn_norm.weight'])
   q=rot(W[p+'attn_q.weight']@z,pos);K[layer,pos]=rot(W[p+'attn_k.weight']@z,pos);V[layer,pos]=(W[p+'attn_v.weight']@z).reshape(6,48)
   score=np.einsum('hd,thd->th',q,K[layer,:pos+1])/np.sqrt(np.float32(48))
   a=np.exp(score-score.max(0));a/=a.sum(0)
   y=np.einsum('th,thd->hd',a,V[layer,:pos+1]).reshape(288)
   x+=W[p+'attn_output.weight']@y
   z=norm(x,W[p+'ffn_norm.weight']);g=W[p+'ffn_gate.weight']@z;u=W[p+'ffn_up.weight']@z
   x+=W[p+'ffn_down.weight']@(g/(1+np.exp(-g))*u)
  pos+=1
  return W['output.weight']@norm(x,W['output_norm.weight'])
 for tok in tokens:logits=forward(tok)
 emitted=[];top=[]
 for i in range(steps):
  idx=np.argsort(logits)[-3:][::-1];top.append([(int(j),float(logits[j])) for j in idx])
  nxt=int(idx[0]);emitted.append(nxt)
  if nxt==2 or i==steps-1:break
  logits=forward(nxt)
 return emitted,top
if __name__=='__main__':
 import json
 for prompt in [[1],[1,9038,2501],[1,306,1724]]:
  out,top=run(prompt,8)
  print(json.dumps(dict(prompt=prompt,oracle=out,top3=top)))

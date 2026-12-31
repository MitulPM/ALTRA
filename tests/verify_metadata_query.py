#!/usr/bin/env python3
"""Independent GGUF metadata encoder/decoder and actual native CLI witness."""
import argparse,json,struct,subprocess,tempfile,math,hashlib
from pathlib import Path

FORMATS={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'B',10:'Q',11:'q',12:'d'}
def encode(code,value,endian):
    if code==8:
        x=value.encode() if isinstance(value,str) else value
        return struct.pack(endian+'Q',len(x))+x
    if code==9:
        item,items=value
        return struct.pack(endian+'IQ',item,len(items))+b''.join(encode(item,x,endian) for x in items)
    return struct.pack(endian+FORMATS[code],value)
def fixture(entries,endian,version=3):
    out=b'GGUF'+struct.pack(endian+'IQQ',version,0,len(entries))
    for key,code,val in entries:
        out+=encode(8,key,endian)+struct.pack(endian+'I',code)+encode(code,val,endian)
    return out+b'\0'*(-len(out)%32)
def decoded(data,endian):
    code,val=data
    if code==9:
        item,values=val
        return {'type':9,'element_type':item,'count':str(len(values)),'offset':'0','items':[decoded((item,v),endian) for v in values]}
    if code in (6,12):
        f=struct.unpack(endian+FORMATS[code],struct.pack(endian+FORMATS[code],val))[0]
        return {'type':code,'bits':str(int.from_bytes(struct.pack(endian+FORMATS[code],val),'little' if endian=='<' else 'big')),'value':f if math.isfinite(f) else None}
    return {'type':code,'value':bool(val) if code==7 else val if code==8 else str(val)}

def parse_file(path):
    with path.open('rb') as f: data=f.read(64*1024*1024)
    assert data[:4]==b'GGUF'
    endian='<' if data[4] in (2,3) else '>'
    offset=4
    def take(fmt):
        nonlocal offset
        value,=struct.unpack_from(endian+fmt,data,offset);offset+=struct.calcsize(fmt);return value
    def get(code):
        nonlocal offset
        if code==8:
            n=take('Q');v=data[offset:offset+n].decode();offset+=n;return v
        if code==9:
            t=take('I');n=take('Q');return t,[get(t) for _ in range(n)]
        return take(FORMATS[code])
    v=take('I');t=take('Q');n=take('Q');rows={}
    for _ in range(n):
        key=get(8);code=take('I');start=offset;value=get(code);rows[key]=(code,value,start,offset-start)
    return endian,rows

def main():
    p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--tiny',type=Path,required=True);p.add_argument('--qwen',type=Path);a=p.parse_args()
    def query(path,key,offset=None,count=None,ok=True):
        args=[str(a.binary.resolve()),'metadata-get',str(path),key]
        if offset is not None:args += [str(offset),str(count)]
        r=subprocess.run(args,capture_output=True,timeout=60)
        assert (r.returncode==0)==ok,(key,r.returncode,r.stdout,r.stderr)
        if not r.stdout:return None
        j=json.loads(r.stdout)
        if ok:assert j['status']=='metadata-inspection-only' and not j['trusted_provenance'] and not j['runtime_verified']
        else:assert j['status']=='refused'
        return j
    entries=[('general.architecture',8,'custom'),('general.license',8,'Apache-2.0'),('general.source.url',8,'https://example.invalid/project'),('tokenizer.chat_template',8,'{{ message }}\n世界'),
     ('ext.u8',0,255),('ext.i8',1,-128),('ext.u16',2,65535),('ext.i16',3,-32768),('ext.u32',4,4294967295),('ext.i32',5,-2147483648),('ext.f32',6,-2.5),('ext.bool',7,True),('ext.string',8,'Unicode 🧪\n\x00'),
     ('ext.u64',10,2**64-1),('ext.i64',11,-2**63),('ext.f64',12,1.5),('ext.nan',12,float('nan')),('ext.inf',6,float('inf')),('ext.negzero',12,-0.0),
     ('ext.array',9,(10,[0,2**64-1,2**63])),('ext.array_nested',9,(9,[(8,['a','🧪']),(9,[(11,[-2**63,5]),(6,[1.5])])])),('ext.array_bool',9,(7,[False,True])),('ext.empty',9,(8,[])),('ext.large_page',9,(4,list(range(300))))]
    passed=0;negative=0
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        for endian,version in (('<',2),('<',3),('>',3)):
            path=d/f'{version}{ord(endian)}.gguf';path.write_bytes(fixture(entries,endian,version))
            independent=parse_file(path)[1]
            for k,c,v in entries:
                offset,count=(250,60) if k=='ext.large_page' else (0,64)
                returned=query(path,k,offset,count);expected=decoded((c,v),endian)
                if k=='ext.large_page':
                    expected['items']=expected['items'][250:];expected['offset']='250'
                assert returned['typed']==expected,(k,returned['typed'],expected)
                assert (int(returned['value_offset']),int(returned['value_bytes']))==independent[k][2:]
                passed+=1
            for k,offset,count in [('missing.key',0,1),('ext.array',4,1),('ext.array',0,257),('ext.u64',1,1)]:
                query(path,k,offset,count,ok=False);negative+=1
        invalid=[
            [('ext.bad',7,2)],
            [('ext.bad',8,b'\xff')],
            [('ext.bad',9,(7,[0,2]))],
            [('ext.bad',9,(9,[(9,[(9,[(9,[(0,[1])])])])]))],
            [('ext.bad',9,(9,[(0,[0]*4100)]))],
            [('ext.bad',8,'a'*131073)],
            [('ext..bad',8,'x')],
            [('ext.bad',4,1),('ext.bad',4,2)],
        ]
        for endian in ('<','>'):
            for i,rows in enumerate(invalid):
                f=d/f'bad{i}{ord(endian)}.gguf';f.write_bytes(fixture(rows,endian));query(f,'ext.bad',ok=False);negative+=1
            f=d/f'truncated{ord(endian)}.gguf';f.write_bytes(fixture(entries,endian)[:-35]);query(f,'ext.u64',ok=False);negative+=1
    observed=[]
    for path,expected_sha in [(a.tiny,"2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"),(a.qwen,"ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e")]:
        if path is None:continue
        with path.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==expected_sha
        endian,rows=parse_file(path)
        keys=[k for k in rows if k.startswith(('general.','tokenizer.chat_template')) or k.endswith('.context_length')]
        keys+= [k for k in ('tokenizer.ggml.tokens','tokenizer.ggml.merges','tokenizer.ggml.scores','tokenizer.ggml.token_type') if k in rows]
        for k in keys:
            c,v,start,length=rows[k];r=query(path,k,0,3 if c==9 else 1)
            if c==9:
                t,vals=v;e=decoded((9,(t,vals[:3])),endian);e['count']=str(len(vals))
            else:e=decoded((c,v),endian)
            # Exact float bit representation is authoritative; JSON float rendering
            # may differ by a last decimal digit without affecting encoded bits.
            def check(x,y):
                if x['type'] in (6,12):
                    assert x['bits']==y['bits']
                    assert math.isclose(x['value'],y['value'],rel_tol=1e-9,abs_tol=1e-12) if y['value'] is not None else x['value'] is None
                elif x['type']==9:
                    assert {k:v for k,v in x.items() if k!='items'}=={k:v for k,v in y.items() if k!='items'} and len(x['items'])==len(y['items'])
                    for i,j in zip(x['items'],y['items']):check(i,j)
                else:assert x==y
            check(r['typed'],e)
            assert (int(r['value_offset']),int(r['value_bytes']))==(start,length)
        observed.append({'artifact_bytes':path.stat().st_size,'sha256':expected_sha,'keys_verified':keys})
    print(json.dumps({'synthetic_typed_queries':passed,'negative_refusals':negative,'official_artifacts':observed,'status':'pass'}))
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Whole-model independent typed proposal oracle + actual exact target commits."""
import argparse,ctypes as C,hashlib,json,os,subprocess,tempfile
from pathlib import Path
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
import numpy as np
from verify_gguf_defensive_admission import parse
from verify_whole_model_quantization import decoder,read
SHA='2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6'
REF_SHA='7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157'
MODE='q4k-converted-ffn-down'
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def oracle(lib,model):
    raw=model.read_bytes();_,ts,_,_,base,_=parse(raw)
    assert len(ts)==57
    W={n:decoder(lib,code,dims,read(raw,ts,base,n)) for n,(dims,code,_) in ts.items()}
    def run(prompt,steps,dtype):
        K=np.zeros((6,128,6,48),np.float32);V=K.copy();pos=0
        def round_cache(x):
            x=np.ascontiguousarray(x,dtype=np.float32)
            if dtype=='f16':return x.astype(np.float16).astype(np.float32)
            if dtype=='bf16':
                b=x.view(np.uint32)
                return ((b+np.uint32(0x7fff)+((b>>16)&1))&np.uint32(0xffff0000)).view(np.float32)
            assert dtype=='f32';return x
        def norm(x,w):return x/np.sqrt(np.mean(x*x)+np.float32(1e-5))*w
        def rot(z):
            q=z.reshape(6,48).copy()
            theta=np.float32(pos)/np.power(np.float32(10000),np.arange(24,dtype=np.float32)/24)
            c,s=np.cos(theta),np.sin(theta);a=q[:,::2].copy();b=q[:,1::2].copy()
            q[:,::2]=a*c-b*s;q[:,1::2]=a*s+b*c;return q
        def forward(tok):
            nonlocal pos
            x=W['token_embd.weight'][tok].copy()
            for layer in range(6):
                p=f'blk.{layer}.';z=norm(x,W[p+'attn_norm.weight'])
                q=rot(W[p+'attn_q.weight']@z)
                K[layer,pos]=round_cache(rot(W[p+'attn_k.weight']@z))
                V[layer,pos]=round_cache((W[p+'attn_v.weight']@z).reshape(6,48))
                score=np.einsum('hd,thd->th',q,K[layer,:pos+1])/np.sqrt(np.float32(48))
                a=np.exp(score-score.max(0));a/=a.sum(0);y=np.einsum('th,thd->hd',a,V[layer,:pos+1]).reshape(288)
                x+=W[p+'attn_output.weight']@y
                z=norm(x,W[p+'ffn_norm.weight']);g=W[p+'ffn_gate.weight']@z;u=W[p+'ffn_up.weight']@z
                x+=W[p+'ffn_down.weight']@(g/(1+np.exp(-g))*u)
            pos+=1;return W['output.weight']@norm(x,W['output_norm.weight'])
        for tok in prompt:logits=forward(tok)
        ids=[];conf=[]
        for i in range(steps):
            nxt=int(np.argmax(logits));ids.append(nxt);high=float(logits[nxt])
            conf.append(float(1/np.exp(logits.astype(np.float64)-high).sum()))
            if nxt==2 or i+1==steps:break
            logits=forward(nxt)
        return ids,conf
    return run
def verify(binary,target,ref):
    assert digest(target)==SHA and digest(ref)==REF_SHA
    lib=C.CDLL(str(ref))
    def cli(*args,ok=True):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=120)
        assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[-1000:],r.stdout[-500:])
        if not ok:assert not r.stdout and b'ALTRA draft-state ' not in r.stderr
        return r
    def ordinary(prompt,n):return list(map(int,cli('generate','--model',target,'--sha256',SHA,'--context',128,'--max-tokens',n,'--ids',*prompt).stdout.split()))
    p=[1,9038,2501];expected=ordinary(p,8);assert expected==[263,931,29892,727,471,263,2217,7826]
    rows=[]
    with tempfile.TemporaryDirectory(prefix='altra-draft-typed-') as d:
        d=Path(d);draft=d/'derived.gguf'
        receipt=json.loads(cli('tiny-draft-convert',target,SHA,draft).stdout);dsha=digest(draft)
        assert receipt['draft_sha256']==dsha and receipt['profile']==MODE
        def witness(draft,dsha,mode,independent,prompt,n,context,dtype,cap=1024**3,conf=0,trace=True,expect_mismatch=False):
            target_ids=ordinary(prompt,n)
            base=['generate','--model',target,'--sha256',SHA,'--context',128,'--max-tokens',n,
                   '--spec-type','separate','--draft-model',draft,'--draft-sha256',dsha,'--draft-depth',4,
                   '--draft-device','cpu','--draft-threads',1,'--draft-kv',dtype,'--draft-context',context,
                   '--draft-quant',mode,'--draft-confidence-bp',conf,'--ram-limit',cap]
            r=cli(*base,'--trace','true' if trace else 'false','--ids',*prompt)
            def marker(prefix):
                lines=[json.loads(line[len(prefix):]) for line in r.stderr.decode().splitlines() if line.startswith(prefix)]
                assert len(lines)==1,(prefix,r.stderr);return lines[0]
            first=marker('ALTRA draft-state ');last=marker('ALTRA draft-kv-final ')
            # rounded pages and actual u16 storage, both K and V.
            plane=6*288*16*2*2;reservation=((context+15)//16)*plane
            prefill=((len(prompt)+15)//16)*plane
            assert first['actual_draft_state_bytes']==prefill and first['draft_reserved_bytes']==reservation
            assert first['trial_reserved_bytes']==reservation and first['draft_kv']==dtype and first['target_kv']=='f32'
            assert last['raw_u16_planes'] and last['draft_kv']==dtype and last['target_kv']=='f32'
            assert last['per_state_reserved_payload_bytes']==reservation and last['target_payload_bytes']==6*128*288*8
            assert last['actual_final_payload_bytes']<=reservation and last['actual_trial_peak_payload_bytes']<=reservation
            assert last['actual_final_payload_bytes']%plane==0 and last['actual_trial_peak_payload_bytes']%plane==0
            assert first['joint_admitted_bytes']<=cap
            if not trace:
                assert list(map(int,r.stdout.split()))==target_ids
                return first
            events=[json.loads(x) for x in r.stdout.splitlines()];cfg,finish=events[0],events[-1]
            assert cfg['draft_sha256']==dsha and cfg['target_sha256']==SHA and cfg['draft_context']==context
            assert cfg['draft_kv']==dtype and cfg['target_kv']=='f32' and cfg['draft_allocated_payload_at_prefill']==prefill
            assert cfg['draft_state_bytes']==cfg['draft_trial_state_reserved_bytes']==reservation
            assert cfg['target_state_bytes']==6*128*288*8 and cfg['joint_admitted_bytes']==first['joint_admitted_bytes']
            assert finish['token_ids']==target_ids and not finish['speed_claimed'] and not finish['fallback_occurred']
            assert finish['proposed_tokens']>0 if conf==0 else finish['proposed_tokens']==0
            if expect_mismatch:assert finish['mismatch_windows']>0,finish
            prefix=list(prompt);proposed=accepted=0;max_conf=0.0
            for e in events[1:-1]:
                pr=e['proposed_ids'];a=e['accepted_prefix']
                if pr:
                    ids,cs=independent(prefix,len(pr),dtype)
                    assert ids==pr,(mode,dtype,prefix,ids,pr)
                    assert len(cs)==len(e['proposal_confidence'])
                    max_conf=max(max_conf,max(abs(x-y) for x,y in zip(cs,e['proposal_confidence'])))
                    # Predeclared fixed absolute probability tolerance: NumPy
                    # reduction/FMA order differs from native scalar.
                    assert max_conf<=0.002,(max_conf,mode,dtype)
                assert pr[:a]==e['committed_ids'][:a]
                prefix+=e['committed_ids'];proposed+=len(pr);accepted+=a
            assert proposed==finish['proposed_tokens'] and accepted==finish['accepted_tokens'] and prefix==prompt+target_ids
            row={'draft_sha256':dsha,'quant':mode,'draft_kv':dtype,'draft_context':context,'prompt_length':len(prompt),
                 'actual_target_ids':target_ids,'actual_proposed':proposed,'actual_accepted':accepted,'actual_mismatch_windows':finish['mismatch_windows'],
                 'confidence_declines':finish['confidence_declines'],'max_independent_abs_confidence_error':max_conf,
                 'independent_full_graph_proposal_ids_exact':True,'actual_prefill_payload_bytes':prefill,'actual_final':last,
                 'joint_admitted_bytes':cfg['joint_admitted_bytes']}
            rows.append(row);return row
        independent=oracle(lib,draft)
        caps=[]
        for dtype in ('f16','bf16'):
            wide=witness(draft,dsha,MODE,independent,p,8,128,dtype)
            tight=witness(draft,dsha,MODE,independent,p,8,11,dtype)
            assert wide['joint_admitted_bytes']-tight['joint_admitted_bytes']==2*(884736-110592)
            assert wide['actual_final']=={**tight['actual_final'],'per_state_reserved_payload_bytes':884736}
            cap=tight['joint_admitted_bytes'];caps.append(cap)
            assert witness(draft,dsha,MODE,independent,p,8,11,dtype,cap,trace=False)['joint_admitted_bytes']==cap
            invalid=['generate','--model',target,'--sha256',SHA,'--context',128,'--max-tokens',8,'--spec-type','separate',
                     '--draft-model',draft,'--draft-sha256',dsha,'--draft-depth',4,'--draft-quant',MODE,'--draft-context',11,'--draft-kv',dtype]
            r=cli(*invalid,'--ram-limit',cap-1,'--ids',*p,ok=False);assert b'joint-memory-admission' in r.stderr
            q=[1,9038,2501]*5+[263,931];cross=witness(draft,dsha,MODE,independent,q,3,20,dtype)
            assert cross['actual_prefill_payload_bytes']==221184
        assert caps[0]==caps[1] and digest(draft)==dsha
        del independent;draft.unlink()
        # Actual known mismatch variant with exact identical header and an
        # owner-generated distinct local SHA; only a single output row zeroed.
        raw=bytearray(target.read_bytes());_,ts,_,_,base,_=parse(raw);dims,code,offset=ts['output.weight'];assert dims==(288,32000) and code in (0,8)
        width=288*4 if code==0 else 288//32*34;offset=base+offset+expected[1]*width
        raw[offset:offset+width]=bytes(width)
        draft=d/'perturbed.gguf';draft.write_bytes(raw);del raw
        dsha=digest(draft);assert dsha!=SHA
        independent=oracle(lib,draft)
        for dtype in ('f16','bf16'):
            witness(draft,dsha,'q8-header-exact',independent,p,8,11,dtype,expect_mismatch=True)
            witness(draft,dsha,'q8-header-exact',independent,p,8,11,dtype,conf=10000)
        assert digest(draft)==dsha
        for dtype in ('f16','bf16','q4','F16'):
            cli('generate','--model',target,'--sha256',SHA,'--context',128,'--max-tokens',3,'--draft-kv',dtype,'--ids',1,ok=False)
        # Unknown dtype must fail even before missing draft/header can be opened.
        r=cli('generate','--model',target,'--sha256',SHA,'--context',128,'--max-tokens',8,
              '--spec-type','separate','--draft-model',d/'missing.gguf','--draft-sha256',dsha,'--draft-depth',4,'--draft-kv','q4','--ids',*p,ok=False)
        assert b'incompatible-draft-controls' in r.stderr
    assert digest(target)==SHA
    return {'schema':1,'binary_sha256':digest(binary),'target_sha256':SHA,'independent_reference_sha256':REF_SHA,
            'precision':'separate symmetric F16/BF16 K/V only; target unchanged flat F32','independent_confidence_abs_tolerance':.002,
            'actual_runs':rows,'exact_joint_cap_untraced_replays':2,'one_byte_under_cap_refusal':2,'invalid_control_refusals':5,
            'actual_distinct_draft_mismatch_target_exact':True,'actual_confidence_gate_target_exact':True,'source_unchanged':True,
            'speed_claimed':False,'physical_device_claimed':False}
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('binary','target','reference','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();r=verify(a.binary.resolve(),a.target.resolve(),a.reference.resolve())
    a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))

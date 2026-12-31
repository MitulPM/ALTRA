#!/usr/bin/env python3
"""Independent ctypes witness: separately built native BLOOD ABI development v2."""
import argparse, ctypes as C, hashlib, json, subprocess, threading, platform, re, sys, time
from pathlib import Path

U8,U32,U64,SZ=C.c_uint8,C.c_uint32,C.c_uint64,C.c_size_t
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
class Config(C.Structure):
    _fields_=[("size",U32),("version",U32),("max_context",U32),("arithmetic",U32)]
class SamplerConfig(C.Structure):
    _fields_=[("size",U32),("version",U32),("seed",U64),("top_k",U64),
              ("temperature",C.c_double),("top_p",C.c_double),("min_p",C.c_double),
              ("repetition_penalty",C.c_double),("repeat_last_n",U32),("reserved",U32)]
def verify_parallel_host_threads(lib,raw,expected_greedy,prompts,expected_sampled):
    """Real overlapping native calls, independent owner-thread handles, two rounds."""
    p8,p64=C.POINTER(U8),C.POINTER(U64); B=C.byref
    def f(name,args,result=U32):
        op=getattr(lib,"altra_"+name+"_v2");op.argtypes=args;op.restype=result;return op
    mo=f("model_open",[p8,SZ,p64]);mc=f("model_close",[U64])
    co=f("context_open",[U64,C.POINTER(Config),p64]);cc=f("context_close",[U64]);cp=f("context_position",[U64,p64]);cr=f("context_reset",[U64])
    so=f("sampler_open",[C.POINTER(SamplerConfig),p64]);sc=f("sampler_close",[U64]);sr=f("sampler_reset",[U64])
    qo=f("sequence_open",[U64,C.POINTER(Config),p64]);qc=f("sequence_close",[U64]);qp=f("sequence_position",[U64,p64]);qr=f("sequence_reset",[U64])
    g=f("generate",[U64,p64,SZ,U32,p64,SZ,p64]);qg=f("sequence_generate",[U64,U64,p64,SZ,U32,p64,SZ,p64])
    qcb=f("sequence_generate_callback",[U64,U64,p64,SZ,U32,U64,U64,p64,SZ,p64]); Callback=C.CFUNCTYPE(U32,U64,U64,U64)
    enter=lib.altra_v2_thread_enter;leave=lib.altra_v2_thread_leave;trap=lib.altra_v2_last_trap_code
    def ids(values):return (U64*len(values))(*values)
    def out():return (U64*4)(999,999,999,999)
    handles=[[None,None] for _ in range(2)]; rows=[[None,None] for _ in range(2)]; arrivals=[set(),set()]; errors=[]
    rendezvous=threading.Barrier(2,timeout=30); callback_overlap=threading.Barrier(2,timeout=30)
    lock=threading.Lock()
    def worker(lane):
        native_tid=threading.get_native_id()
        try:
            for round_no in range(2):
                assert enter()==0
                try:
                    # Every owner thread snapshots its own authorized model. No
                    # library-owned buffer is passed to the caller or other thread.
                    model,context,sequence,sampler=U64(999),U64(999),U64(999),U64(999)
                    source=(U8*len(raw)).from_buffer_copy(raw)
                    cfg=Config(16,0x20000,16,0);scfg=SamplerConfig(64,0x20000,42,40,2.5,.98,.01,1.1,64,0)
                    assert mo(source,len(source),B(model))==1
                    source[0]=0;del source
                    assert co(model,B(cfg),B(context))==1
                    assert qo(model,B(cfg),B(sequence))==1
                    assert so(B(scfg),B(sampler))==1
                    owned=[model.value,context.value,sequence.value,sampler.value]
                    handles[round_no][lane]=owned
                    rendezvous.wait()
                    foreign=handles[round_no][1-lane];pos=U64(999)
                    assert cp(foreign[1],B(pos))==6 and pos.value==999
                    assert qp(foreign[2],B(pos))==6 and pos.value==999
                    assert mc(foreign[0])==sc(foreign[3])==6 and trap()==0
                    generated=out();count=U64(999)
                    assert g(context,ids([1,9038]),2,3,generated,4,B(count))==1
                    assert count.value==3 and list(generated)==expected_greedy+[999]
                    assert cp(context,B(pos))==1 and pos.value==5
                    assert cr(context)==1 and cp(context,B(pos))==1 and pos.value==0
                    # Both callbacks must be in flight on their respective native
                    # threads at once. A serialized engine or re-routed callback
                    # cannot satisfy this rendezvous.
                    delivered=[];cancel=(lane==round_no);tag=(round_no+1)*100+lane
                    @Callback
                    def notify(token,index,user):
                        try:
                            assert threading.get_native_id()==native_tid and user==tag and index==len(delivered)
                            delivered.append(token)
                            if index==0:
                                with lock:arrivals[round_no].add(native_tid)
                                callback_overlap.wait()
                                return 1 if cancel else 0
                            return 0
                        except BaseException as e:
                            with lock:errors.append((lane,round_no,"callback",repr(e)))
                            return 99
                    generated=out();count=U64(999)
                    rendezvous.wait()
                    expected=expected_sampled[lane];prompt=prompts[lane]
                    status=qcb(sequence,sampler,ids(prompt),len(prompt),3,C.cast(notify,C.c_void_p).value,tag,generated,4,B(count))
                    prefix=expected[:1] if cancel else expected
                    assert status==(10 if cancel else 1) and count.value==len(prefix)
                    assert delivered==prefix and list(generated)==prefix+[999]*(4-len(prefix))
                    assert qp(sequence,B(pos))==1 and pos.value==len(prompt)+len(prefix)
                    if cancel:
                        generated=out();count=U64(999)
                        assert qg(sequence,sampler,None,0,1,generated,4,B(count))==10
                        assert count.value==999 and list(generated)==[999]*4
                        assert qr(sequence)==1 and sr(sampler)==1
                        assert qg(sequence,sampler,ids(prompt),len(prompt),3,generated,4,B(count))==1
                        assert count.value==3 and list(generated)==expected+[999]
                    # Ensure both owners finish the overlap before destroying
                    # every resource. Repeated closes must be explicit STALE.
                    rendezvous.wait()
                    assert qc(sequence)==1 and qc(sequence)==6
                    assert sc(sampler)==1 and sc(sampler)==6
                    assert cc(context)==1 and cc(context)==6
                    assert mc(model)==1 and mc(model)==6
                    assert trap()==0
                    rows[round_no][lane]={"native_tid":native_tid,"greedy":expected_greedy,"callback":delivered,"cancelled":cancel,"closed_and_stale":True,"foreign_handles_refused":True}
                finally:leave()
                rendezvous.wait()
        except BaseException as e:
            with lock:errors.append((lane,"worker",repr(e)))
            rendezvous.abort();callback_overlap.abort()
    workers=[threading.Thread(target=worker,args=(i,)) for i in range(2)]
    for t in workers:t.start()
    for t in workers:t.join(timeout=90)
    assert not any(t.is_alive() for t in workers), "native ABI worker did not finish"
    assert not errors,errors
    assert all(all(item is not None for item in row) for row in rows),rows
    assert all(len(x)==2 for x in arrivals),arrivals
    assert len({h for round_handles in handles for owned in round_handles for h in owned})==16,handles
    return {"owner_threads":2,"rounds_per_thread":2,"coincident_native_callbacks":[sorted(x) for x in arrivals],"independent_lifecycle":rows,"all_16_handles_unique_and_released":True,"caller_owned_outputs":True}

# Only exact native no-output conservative preflight refusal permits a
# retry. Generic BLOOD AdmissionError, crash, parse, quality, signal and
# any partial output are never retried or converted to frozen reference.
_ADMISSION_LINES=(b'Conservative memory admission refused.',b'Generation input or output refused. Check model, UTF-8, size and supported mode.')

def cli_attempt_diagnostics(p):
    lines=p.stderr.splitlines();known=[]
    for raw in lines[:32]:
        if raw in _ADMISSION_LINES:known.append(raw.decode())
        elif re.fullmatch(rb'blood failure: [A-Za-z0-9_.]{1,120}',raw):known.append(raw.decode())
        elif raw.startswith(b'ALTRA feature-state '):known.append('native feature-state emitted')
        elif raw.startswith(b'ALTRA precision-state '):known.append('native precision-state emitted')
        else:known.append('unclassified native stderr line (redacted)')
    return {'exit':p.returncode,'stdout_bytes':len(p.stdout),'stdout_sha256':hashlib.sha256(p.stdout).hexdigest(),'stderr_bytes':len(p.stderr),'stderr_sha256':hashlib.sha256(p.stderr).hexdigest(),'stderr_fixed_categories':known,'stderr_lines_omitted':max(0,len(lines)-32)}

def exact_cli_admission_refusal(p):
    return p.returncode==2 and not p.stdout and tuple(p.stderr.splitlines())==_ADMISSION_LINES

def cli_oracles(cli,model,system):
    """Run unchanged same-host native comparisons before ABI owns model data."""
    evidence={'before_abi_library_or_model_snapshot':True,'native_comparisons':[],'pressure_preflight':system=='Darwin','memory_policy_relaxed':False,'fallback_reference_used':False}
    def diagnostic_fail(reason):
        print(json.dumps({'native_cli_qualification_failed':reason,**evidence},sort_keys=True),file=sys.stderr,flush=True)
        raise AssertionError(reason)
    def invoke(argv):
        try:return subprocess.run(argv,capture_output=True,timeout=30)
        except (OSError,subprocess.TimeoutExpired) as e:
            evidence['subprocess_exception_type']=type(e).__name__;diagnostic_fail('native CLI invocation failed or timed out; not retried')
    def actual_plan(row):
        """Observe actual unchanged native estimate; no inferred capacity."""
        end=time.monotonic()+20
        for i in range(6):
            q=invoke([str(cli),'plan',str(model),'5']);sample=cli_attempt_diagnostics(q)
            row['actual_plan_observations'].append(sample)
            try:
                d=json.loads(q.stdout);required=d['estimated_total_bytes'];available=d['observed_available_upper_bound_bytes'];fit=d['estimated_fit']
                assert d['schema']==1 and d['family_candidate']=='tinystories-llama-reference' and d['context']==5 and d['weights_bytes']==model.stat().st_size and d['headroom_bytes']==256*1024*1024
                assert d['estimate'] is True and d['runtime_validated'] is False and d['backend']=='cpu' and isinstance(required,int) and required>0 and isinstance(fit,bool)
                assert available is None or (isinstance(available,int) and available>=0)
                assert fit==(available is not None and available>=required) and q.returncode==(0 if fit else 2) and not q.stderr
                sample.update(estimated_total_bytes=required,observed_available_upper_bound_bytes=available,estimated_fit=fit,headroom_bytes=d['headroom_bytes'])
            except (ValueError,KeyError,TypeError,AssertionError):diagnostic_fail('native memory plan invalid or unexpected refusal; not retried')
            if fit:return
            if i==5 or time.monotonic()>=end:diagnostic_fail('native memory plan remains below unchanged admission requirement')
            time.sleep(min(4,max(0,end-time.monotonic())))
    def oracle(label,argv,allow_admission_retry):
        row={'operation':label,'actual_plan_observations':[],'actual_native_attempts':[],'admission_retries':0};evidence['native_comparisons'].append(row)
        if system=='Darwin':actual_plan(row)
        p=invoke(argv);row['actual_native_attempts'].append(cli_attempt_diagnostics(p))
        if system=='Darwin' and allow_admission_retry and exact_cli_admission_refusal(p):
            row['admission_retries']=1
            # Explicit measured before/after pressure evidence; no forced
            # memory purge, system change, guessed capacity or ignored error.
            actual_plan(row);p=invoke(argv);row['actual_native_attempts'].append(cli_attempt_diagnostics(p))
        if p.returncode:diagnostic_fail(f'{label}: native comparison failed; no retry except exact one-shot conservative admission refusal')
        return p.stdout
    greedy_raw=oracle('greedy',[str(cli),'generate','--model',str(model),'--max-tokens','3','--output','json','--ids','1','9038'],True)
    opts=['--seed','42','--temperature','2.5','--top-k','40','--top-p','0.98','--min-p','0.01','--repeat-penalty','1.1','--repeat-last-n','64','--','1']
    a_raw=oracle('sample_a',[str(cli),'sample-ids','tiny',str(model),'3',*opts,'9038'],False)
    b_raw=oracle('sample_b',[str(cli),'sample-ids','tiny',str(model),'3',*opts,'15043'],False)
    try:
        greedy=json.loads(greedy_raw)['token_ids']
        a=[json.loads(x) for x in a_raw.splitlines()];b=[json.loads(x) for x in b_raw.splitlines()]
        assert isinstance(greedy,list) and len(greedy)==3 and all(type(x) is int and 0<=x<32000 for x in greedy)
        assert len([r for r in a if r.get('type')=='token'])==len([r for r in b if r.get('type')=='token'])==3
    except (ValueError,KeyError,TypeError,AssertionError) as e:
        evidence['parse_failure_type']=type(e).__name__;diagnostic_fail('native CLI successful exit but invalid reference output')
    return greedy,a,b,evidence

def verify(libpath,model,cli):
    system=platform.system()
    with model.open('rb') as source_file:assert hashlib.file_digest(source_file,'sha256').hexdigest()==SHA
    # Separate the already-authorized native comparisons from the ctypes
    # model/context snapshots. On small macOS runners simultaneous copies
    # waste real admission headroom; all three unchanged comparisons are
    # still required on the same host, independently of the ABI.
    if cli is not None:expected,cli_rows,cli_b,oracle_evidence=cli_oracles(cli,model,system)
    else:
        expected=[2501,263,931];cli_rows=[{"type":"token","id":x} for x in [727,471,263]];cli_b=[{"type":"token","id":x} for x in [14332,29991,739]];oracle_evidence=None
    raw=model.read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA
    lib=C.CDLL(str(libpath.resolve()))
    names={"abi_version","model_open","model_close","context_open","context_close","context_position",
           "context_reset","token_count","tokenize","detokenize","generate","capabilities",
           "sampler_open","sampler_close","sampler_reset","sampler_config",
           "sequence_open","sequence_close","sequence_reset","sequence_cancel",
           "sequence_position","sequence_config","sequence_generate","sequence_generate_callback","sequence_generate_batch","encoder_open","encoder_close","encoder_config","encoder_embed","chat_template_open","chat_template_close","chat_template_config","chat_template_count","chat_template_render","chat_template_metadata_bytes","provider_open","provider_close","provider_config","provider_describe","provider_project"}
    expected_export={"altra_"+s+"_v2" for s in names}|{"altra_v2_"+s for s in
        ("thread_enter","thread_leave","last_trap_code","last_trap_msg","cdylib_last_trap")}
    system=platform.system()
    if system=="Windows":
        output=subprocess.check_output(["dumpbin.exe","/exports",str(libpath)],text=True,errors="replace")
        export=set(re.findall(r"^\s*\d+\s+[0-9A-Fa-f]+\s+[0-9A-Fa-f]{8}\s+(\S+)\s*$",output,re.M))
    elif system=="Darwin":
        output=subprocess.check_output(["nm","-gU",str(libpath)],text=True)
        export={line.split()[-1].removeprefix("_") for line in output.splitlines() if len(line.split())==3}
    elif system=="Linux":
        export={line.split()[-1] for line in subprocess.check_output(["nm","-D","--defined-only",str(libpath)],text=True).splitlines() if len(line.split())==3}
    else:raise ValueError(f"Unsupported export inspector: {system}")
    assert export==expected_export,(expected_export-export,export-expected_export)
    windows_alias_refusal=None
    if system=="Windows":
        get_address=C.WinDLL("kernel32",use_last_error=True).GetProcAddress
        get_address.argtypes=[C.c_void_p,C.c_void_p];get_address.restype=C.c_void_p
        def by_name(name):return get_address(lib._handle,C.cast(C.c_char_p(name.encode("ascii")),C.c_void_p))
        for ordinal,name in enumerate(sorted(export),1):
            address=by_name(name);assert address and address==get_address(lib._handle,ordinal)
        for name in ("blood_last_trap_code","blood_cdylib_last_trap","blood_thread_leave","blood_last_trap_msg","blood_thread_enter"):
            assert by_name(name) is None
        for ordinal in range(len(export)+1,len(export)+6):assert get_address(lib._handle,ordinal) is None
        windows_alias_refusal=True
    p8,p64=C.POINTER(U8),C.POINTER(U64)
    def bind(name,args):
        f=getattr(lib,"altra_"+name+"_v2");f.argtypes=args;f.restype=U32;return f
    ver=bind("abi_version",[])
    mo=bind("model_open",[p8,SZ,p64]);mc=bind("model_close",[U64])
    co=bind("context_open",[U64,C.POINTER(Config),p64]);cc=bind("context_close",[U64])
    cp=bind("context_position",[U64,p64]);cr=bind("context_reset",[U64])
    count=bind("token_count",[U64,p8,SZ,U32,p64]);tok=bind("tokenize",[U64,p8,SZ,U32,p64,SZ,p64])
    detok=bind("detokenize",[U64,p64,SZ,p8,SZ,p64])
    gen=bind("generate",[U64,p64,SZ,U32,p64,SZ,p64])
    cap=bind("capabilities",[]);cap.restype=U64
    so=bind("sampler_open",[C.POINTER(SamplerConfig),p64]);sc=bind("sampler_close",[U64]);sr=bind("sampler_reset",[U64]);sf=bind("sampler_config",[U64,C.POINTER(SamplerConfig)])
    qo=bind("sequence_open",[U64,C.POINTER(Config),p64]);qc=bind("sequence_close",[U64]);qr=bind("sequence_reset",[U64]);qx=bind("sequence_cancel",[U64]);qp=bind("sequence_position",[U64,p64]);qf=bind("sequence_config",[U64,C.POINTER(Config)])
    qg=bind("sequence_generate",[U64,U64,p64,SZ,U32,p64,SZ,p64])
    qcb=bind("sequence_generate_callback",[U64,U64,p64,SZ,U32,U64,U64,p64,SZ,p64])
    qbatch=bind("sequence_generate_batch",[p64,SZ,p64,SZ,p64,SZ,p64,SZ,C.POINTER(U32),SZ,p64,SZ,p64,SZ])
    Callback=C.CFUNCTYPE(U32,U64,U64,U64)
    enter=lib.altra_v2_thread_enter;enter.argtypes=[];enter.restype=C.c_int32
    leave=lib.altra_v2_thread_leave;leave.argtypes=[];leave.restype=None
    trap=lib.altra_v2_last_trap_code;trap.argtypes=[];trap.restype=C.c_int32
    B=C.byref
    assert enter()==0
    m=U64(12345);h=U64(12345);h2=U64(12345);n=U64(987)
    def ids(values):return (U64*len(values))(*values)
    def output(size=6):return (U64*size)(*([999999]*size))
    def pos(handle):
        p=U64(987);assert cp(handle,B(p))==1 and trap()==0;return p.value
    source=(U8*len(raw)).from_buffer_copy(raw)
    text=(U8*5)(*b"Hello")
    try:
        assert ver()==0x20000
        assert mo(source,1,B(m))==2 and m.value==12345
        source[0]=0
        assert mo(source,len(raw),B(m))==3 and m.value==12345
        source[0]=raw[0]
        assert mo(source,len(raw),B(m))==1 and m.value not in (0,12345)
        # No borrowed memory retained after model open.
        source[0]=0;del source
        cfg=Config(16,0x20000,16,0)
        invalid=Config(15,0x20000,16,0)
        assert co(m,B(invalid),B(h))==2 and h.value==12345
        invalid=Config(16,0x20000,129,0)
        assert co(m,B(invalid),B(h))==5
        assert co(m,B(cfg),B(h))==1 and co(m,B(cfg),B(h2))==1
        assert h.value!=h2.value and pos(h)==pos(h2)==0
        assert cc(m)==6 and mc(h)==6
        assert count(m,text,5,1,B(n))==1
        out=output(128);expected_count=n.value
        assert tok(m,text,5,1,out,0,B(n))==8 and n.value==expected_count
        assert tok(m,text,5,1,out,128,B(n))==1 and n.value==expected_count
        assert list(out)[:n.value]==[1,15043]
        assert tok(m,text,5,0,out,128,B(n))==1 and list(out)[:n.value]==[15043]
        assert count(m,text,5,0,B(n))==1 and n.value==1
        decoded=(U8*64)(*([177]*64));n.value=987
        assert detok(m,ids([1,15043]),2,decoded,0,B(n))==8 and n.value==987
        assert detok(m,ids([1,15043]),2,decoded,64,B(n))==1 and bytes(decoded[:n.value])==b" Hello"
        n.value=987;out=output()
        assert gen(h,ids([1,32000]),2,3,out,6,B(n))==4
        assert pos(h)==0 and n.value==987 and list(out)==[999999]*6
        assert gen(h,None,0,3,out,6,B(n))==2
        assert gen(h,ids([1,9038]),2,3,out,2,B(n))==8
        assert gen(h,ids([1,9038]),2,3,out,6,B(n))==1 and n.value==3
        observed=list(out)[:n.value];assert pos(h)==5 and pos(h2)==0
        assert observed==expected
        n.value=987
        assert gen(h,None,0,12,out,6,B(n))==8 and n.value==987 and pos(h)==5
        assert gen(h,None,0,1,out,6,B(n))==1 and pos(h)==6
        first_extra=out[0]
        assert cr(h)==1 and pos(h)==0
        assert gen(h,ids([1,9038]),2,4,out,6,B(n))==1 and list(out)[:n.value]==observed+[first_extra]
        # Foreign thread cannot borrow thread-pinned handles.
        foreign=[]
        def worker():
            assert enter()==0
            try:
                x=U64(987);status=cp(h,B(x));foreign.append((status,x.value,trap()))
            finally:leave()
        t=threading.Thread(target=worker);t.start();t.join()
        assert foreign==[(6,987,0)] and pos(h)==6
        stale=h.value;assert cc(h)==1 and cc(h)==6
        assert co(m,B(cfg),B(h))==1 and h.value!=stale
        assert cp(stale,B(n))==6
        # Additive independent sequence/sampler lifecycle and pull streaming.
        assert cap()==1023 and C.sizeof(SamplerConfig)==64
        sequence=U64(987);sequence2=U64(987);sampler=U64(987);sampler2=U64(987)
        gcfg=SamplerConfig(64,0x20000,42,0,0.,1.,0.,1.,64,0)
        bad=SamplerConfig(64,0x20000,42,0,float("nan"),1.,0.,1.,64,0)
        assert so(B(bad),B(sampler))==4 and sampler.value==987
        assert qo(m,B(cfg),B(sequence))==1 and qo(m,B(cfg),B(sequence2))==1
        assert so(B(gcfg),B(sampler))==1 and so(B(gcfg),B(sampler2))==1
        assert len({sequence.value,sequence2.value,sampler.value,sampler2.value,h.value,m.value})==6
        cfg_out=Config(16,0x20000,0,99);assert qf(sequence,B(cfg_out))==1 and cfg_out.max_context==16 and cfg_out.arithmetic==0
        s_out=SamplerConfig();s_out.size=64;s_out.version=0x20000
        assert sf(sampler,B(s_out))==1 and bytes(s_out)==bytes(gcfg)
        def qpos(handle):
            p=U64(987);assert qp(handle,B(p))==1;return p.value
        def qids(handle,samp,prompt,steps,size=6):
            x=output(size);n=U64(987);status=qg(handle,samp,ids(prompt) if prompt else None,len(prompt),steps,x,size,B(n))
            return status,n.value,list(x)
        assert qids(sequence,sampler,[1,32000],3)==(4,987,[999999]*6)
        assert qids(sequence,h,[1,9038],3)==(6,987,[999999]*6)
        assert qpos(sequence)==qpos(sequence2)==0
        s,nv,x=qids(sequence,sampler,[1,9038],3);assert s==1 and nv==3 and x[:nv]==observed
        assert qpos(sequence)==5 and qpos(sequence2)==0
        # Pull one real token and stop explicitly; no further state advance.
        s,nv,x=qids(sequence2,sampler2,[1,9038],1);assert s==1 and x[0]==observed[0] and qpos(sequence2)==3
        assert qx(sequence2)==1 and qids(sequence2,sampler2,[],1)==(10,987,[999999]*6)
        assert qpos(sequence2)==3 and qr(sequence2)==1 and qpos(sequence2)==0
        assert qids(sequence2,sampler2,[1,9038],3)[2][:3]==observed
        # Native seeded sampling uses the same real logits and RNG as CLI;
        # reset reproduces output, a rejected call modifies neither RNG nor KV.
        assert sc(sampler)==1 and sc(sampler)==6
        assert sc(sampler2)==1
        stoch=SamplerConfig(64,0x20000,42,40,2.5,.98,.01,1.1,64,0)
        assert so(B(stoch),B(sampler))==1 and so(B(stoch),B(sampler2))==1
        assert qr(sequence)==1 and qr(sequence2)==1
        assert qids(sequence,sampler,[1,9038],3,2)==(8,987,[999999]*2)
        s,nv,x=qids(sequence,sampler,[1,9038],3);assert s==1;sampled=x[:nv]
        expected_sampled=[row["id"] for row in cli_rows if row.get("type")=="token"]
        assert sampled==expected_sampled and len(sampled)>0, (sampled,cli_rows)
        assert qids(sequence2,sampler2,[1,9038],3)[2][:nv]==sampled
        assert sampled!=observed
        assert qr(sequence)==1 and sr(sampler)==1 and qids(sequence,sampler,[1,9038],3)[2][:nv]==sampled
        assert qr(sequence2)==1 and sr(sampler2)==1
        pulled=[]
        for i in range(len(sampled)):
            st,nn,xx=qids(sequence2,sampler2,[1,9038] if i==0 else [],1)
            assert st==1 and nn==1
            pulled.append(xx[0])
        assert pulled==sampled and qpos(sequence2)==len(sampled)+2
        foreign2=[]
        def worker2():
            assert enter()==0
            try:
                p=U64(987);foreign2.append((qp(sequence,B(p)),p.value,sc(sampler),trap()))
            finally:leave()
        t=threading.Thread(target=worker2);t.start();t.join()
        assert foreign2==[(6,987,6,0)]
        # The callback receives scalar staged tokens, not caller or engine buffers.
        # It runs on this thread; live hot leases forbid active mutation/reentry.
        owner_thread=threading.get_ident(); delivered=[]; active_refusals=[]; user_tag=0x1234abcddcba4321
        mode="cancel"; callback_faults=[]
        @Callback
        def callback(token,index,user):
            try:
                assert threading.get_ident()==owner_thread and user==user_tag
                assert index==len(delivered)
                delivered.append(token)
                if index==0:
                    scratch=U64(987)
                    active_refusals.append((qp(sequence,B(scratch)),scratch.value,qr(sequence),qx(sequence),qc(sequence),sr(sampler),sc(sampler),mc(m),trap()))
                if mode=="cancel" and index==1:return 1
                if mode=="error" and index==1:return 99
                return 0
            except BaseException as e:
                callback_faults.append(repr(e));return 99
        addr=C.cast(callback,C.c_void_p).value
        def cbcall(pointer=addr,prompt=[1,9038],steps=3,size=6):
            x=output(size);n=U64(987);status=qcb(sequence,sampler,ids(prompt) if prompt else None,len(prompt),steps,pointer,user_tag,x,size,B(n))
            return status,n.value,list(x)
        def restart():
            assert qr(sequence)==1 and sr(sampler)==1
            delivered.clear()
        restart()
        assert cbcall(pointer=0)==(4,987,[999999]*6)
        assert cbcall(size=2)==(8,987,[999999]*2)
        assert cbcall(prompt=[1,32000])==(4,987,[999999]*6)
        assert qpos(sequence)==0 and not delivered
        foreign_callback=[]
        def worker3():
            assert enter()==0
            try:foreign_callback.append(cbcall())
            finally:leave()
        t=threading.Thread(target=worker3);t.start();t.join()
        assert foreign_callback==[(6,987,[999999]*6)] and not delivered
        st,nn,xx=cbcall();assert (st,nn,xx[:2],xx[2:])==(10,2,sampled[:2],[999999]*4)
        assert delivered==sampled[:2] and qpos(sequence)==4
        assert cbcall(prompt=[],steps=1)==(10,987,[999999]*6) and delivered==sampled[:2]
        restart();mode="error"
        assert cbcall()==(11,987,[999999]*6) and delivered==sampled[:2] and qpos(sequence)==0
        # Error must not advance RNG: an immediate retry is identical to the CLI.
        delivered.clear();mode="continue"
        st,nn,xx=cbcall();assert (st,nn,xx[:nn],xx[nn:])==(1,len(sampled),sampled,[999999]*(6-len(sampled)))
        assert delivered==sampled and qpos(sequence)==len(sampled)+2
        assert not callback_faults and active_refusals==[(6,987,6,6,6,6,6,6,0)]*3, (callback_faults,active_refusals)
        # Separate prompts, independent RNG/state, different lengths and continuation.
        def restart_both():
            assert qr(sequence)==qr(sequence2)==sr(sampler)==sr(sampler2)==1
        restart_both()
        prompt_a,prompt_b=[1,9038],[1,15043]
        expected_a=qids(sequence,sampler,prompt_a,3)[2][:3]
        expected_b=qids(sequence2,sampler2,prompt_b,2)[2][:2]
        next_a=qids(sequence,sampler,[],1)[2][0];next_b=qids(sequence2,sampler2,[],1)[2][0]
        assert expected_a==sampled
        expected_b3=[row["id"] for row in cli_b if row.get("type")=="token"]
        assert expected_b+[next_b]==expected_b3
        def batch(seqids=None,sampids=None,prompt=None,lengths=(2,2),steps=(3,2),cap=8,countlen=2):
            qh=[sequence.value,sequence2.value] if seqids is None else seqids
            sh=[sampler.value,sampler2.value] if sampids is None else sampids
            prompt=prompt_a+prompt_b if prompt is None else prompt
            x=output(cap);nn=(U64*countlen)(*([987]*countlen));st=qbatch(ids(qh),len(qh),ids(sh),len(sh),ids(prompt) if prompt else None,len(prompt),ids(lengths),len(lengths),(U32*len(steps))(*steps),len(steps),x,cap,nn,countlen)
            return st,list(nn),list(x)
        restart_both()
        assert batch(seqids=[sequence.value,sequence.value])==(4,[987,987],[999999]*8)
        assert batch(sampids=[sampler.value,sampler.value])==(4,[987,987],[999999]*8)
        assert batch(lengths=(2,1))==(2,[987,987],[999999]*8)
        assert batch(steps=(3,0))==(2,[987,987],[999999]*8)
        assert batch(prompt=[1,9038,1,32000])==(4,[987,987],[999999]*8)
        assert batch(cap=4)==(8,[987,987],[999999]*4)
        assert batch(countlen=1)==(2,[987],[999999]*8)
        assert batch(sampids=[sampler.value,h.value])==(6,[987,987],[999999]*8)
        assert batch(seqids=[sequence.value,h.value])==(6,[987,987],[999999]*8)
        assert qx(sequence2)==1 and batch()==(10,[987,987],[999999]*8)
        assert qpos(sequence)==qpos(sequence2)==0 and qr(sequence2)==1
        foreign_batch=[]
        def worker4():
            assert enter()==0
            try:foreign_batch.append(batch())
            finally:leave()
        t=threading.Thread(target=worker4);t.start();t.join()
        assert foreign_batch==[(6,[987,987],[999999]*8)]
        assert batch()==(1,[3,2],expected_a+expected_b+[999999]*3)
        assert qpos(sequence)==5 and qpos(sequence2)==4
        assert batch(prompt=[],lengths=(0,0),steps=(1,1))==(1,[1,1],[next_a,next_b]+[999999]*6)
        assert qpos(sequence)==6 and qpos(sequence2)==5
        assert qc(sequence)==1 and qc(sequence)==6 and qc(sampler)==6
        assert sc(sampler)==1 and sc(sampler2)==1
        assert mc(m)==1 and mc(m)==6
        assert qr(sequence2)==6 and qc(sequence2)==1
        n.value=987;assert gen(h2,ids([1]),1,1,out,6,B(n))==6 and n.value==987
        assert pos(h2)==0 and cr(h2)==6
        assert cc(h)==1 and cc(h2)==1
        assert mo(None,len(raw),B(m))==0 and trap()!=0
        assert ver()==0x20000 and trap()==0
    finally:leave()
    threaded=verify_parallel_host_threads(lib,raw,observed,[prompt_a,prompt_b],[sampled,expected_b3])
    return {"schema":1,"target":platform.system()+"/"+platform.machine(),"reference_oracle":"native same-host CLI" if cli is not None else "explicit frozen Linux reference token IDs; no native CLI claim","native_cli_pressure_and_attempt_diagnostics":oracle_evidence,"windows_exact_loader_alias_refusal":windows_alias_refusal,"library_sha256":hashlib.sha256(libpath.read_bytes()).hexdigest(),"model_sha256":SHA,
            "exports":sorted(export),"actual_cli_generation_parity":observed if cli is not None else None,"actual_pinned_reference_generation_parity":observed if cli is None else None,"continued_token":first_extra,
            "transactional_error_and_buffer_refusal":True,"ownership_after_caller_buffer_release":True,
            "thread_pinned_refusal":True,"wrong_type_and_stale_handle_refusal":True,"independent_contexts":True,
            "close_invalidates_dependent_context":True,"exact_token_count_decode":True,"native_trap_recovery":True,"sequence_sampler_lifecycle":True,
            "seeded_sampling_cli_parity":sampled if cli is not None else None,"seeded_sampling_reference_parity":sampled,"pull_stream_cancel_reset":True,
            "sampled_pull_matches_batch":True,"sampler_and_sequence_transaction_refusal":True,"config_introspection_capabilities":True,
            "synchronous_foreign_callback_cli_parity":delivered if cli is not None else None,"synchronous_foreign_callback_reference_parity":delivered,"callback_cancel_committed_prefix":sampled[:2],
            "callback_error_rollback_rng_kv_output":True,"callback_active_handle_reentry_refusals":active_refusals,
            "callback_foreign_thread_refusal":True,"callback_pointer_validation":True,
            "native_multi_sequence_batch_tokens":[expected_a,expected_b],"native_multi_sequence_batch_continuation":[next_a,next_b],
            "batch_staged_all_lanes_before_commit":True,"batch_duplicate_layout_capacity_thread_and_late_refusals":True,
            "parallel_owner_threads":threaded}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("library",type=Path);p.add_argument("model",type=Path);p.add_argument("cli",type=Path,nargs="?");p.add_argument("--pinned-reference",action="store_true")
    a=p.parse_args()
    if (a.cli is None)==(not a.pinned_reference):p.error("provide native CLI or explicitly select --pinned-reference")
    print(json.dumps(verify(a.library,a.model,a.cli),sort_keys=True))

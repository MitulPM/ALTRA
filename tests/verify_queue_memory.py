#!/usr/bin/env python3
"""Actual dual-resident status memory and in-flight owner-scoped context compared to Linux procfs."""
import hashlib,json,re,sys,tempfile,time
from pathlib import Path
import verify_multi_queue as v

def kib(text,key):
    m=re.search(rf"(?m)^{re.escape(key)}:\s*(\d+)\s+kB\s*$",text)
    return int(m.group(1))*1024 if m else None

def mapped(raw,path):
    current=False;rss=[];ref=[]
    for line in raw.splitlines():
        if re.match(r"^[0-9a-f]+-[0-9a-f]+ ",line):
            current=line.endswith(" "+str(path))
        if current and line.startswith("Rss:"):rss.append(kib(line,"Rss"))
        if current and line.startswith("Referenced:"):ref.append(kib(line,"Referenced"))
    return (sum(rss),sum(ref)) if rss and ref else (None,None)

def compare(actual,external,tolerance):
    assert actual is not None and external is not None,(actual,external)
    assert abs(actual-external)<=tolerance,(actual,external,tolerance)

def verify(binary,tiny,qwen):
    routes=v.audit();v.checker.SPEC=v.SPEC
    binary,tiny,qwen=map(lambda p:Path(p).resolve(strict=True),(binary,tiny,qwen))
    with tempfile.TemporaryDirectory(prefix="altra-real-memory-") as d:
        cat=Path(d)/"catalog";v.checker.call(binary,"catalog-init",cat)
        v.checker.call(binary,"catalog-add-reference",cat,"tiny",tiny,v.TINY_SHA)
        v.checker.call(binary,"catalog-add-reference",cat,"qwen",qwen,v.QWEN_SHA)
        q=v.Dual(binary,cat,tiny,qwen)
        try:
            admin=q.status();proc=Path(f"/proc/{q.child.pid}")
            status=(proc/"status").read_text();rollup=(proc/"smaps_rollup").read_text();smaps=(proc/"smaps").read_text();io=(proc/"io").read_text()
            m=admin["process_memory"];assert m["scope"]=="admin-process" and m["source"]=="linux-procfs"
            for name,key in [("rss_bytes","VmRSS"),("virtual_bytes","VmSize"),("peak_rss_bytes","VmHWM")]:
                compare(m[name],kib(status,key),4*1024**2)
            for name,key in [("pss_bytes","Pss"),("working_set_referenced_bytes","Referenced")]:
                compare(m[name],kib(rollup,key),4*1024**2)
            rb=int(re.search(r"(?m)^read_bytes: (\d+)",io).group(1));assert 0<=m["host_storage_read_bytes"]<=rb
            assert m["gpu_transfer_bytes"]==m["cache_hits"]==m["cache_evictions"]==0 and not m["persistent_kv"]
            external=[]
            for slot,path in zip(admin["models"],(tiny,qwen)):
                x=mapped(smaps,path);external.append(x)
                compare(slot["mapped_rss_bytes"],x[0],1024**2);compare(slot["mapped_working_set_referenced_bytes"],x[1],1024**2)
                assert 0<slot["mapped_rss_bytes"]<=path.stat().st_size+4096
                assert slot["active_context_position"] is None and slot["active_stage"] is None
            assert sum(z["workspace_reserved_bytes"] for z in admin["models"])==admin["workspace_reserved_bytes"]
            owner=q.req(v.B+"status",role="a")[1];assert owner["process_memory"] is None and all(x["mapped_rss_bytes"] is None and x["mapped_working_set_referenced_bytes"] is None for x in owner["models"])
            # Hold an actual native long Qwen request. Read successive context
            # positions through the authenticated owner and unrelated owner.
            assert q.submit(1,[9707]*56,16,alias="qwen")[0]==200
            q.wait(1,"active")
            seen=[];end=time.monotonic()+10
            while time.monotonic()<end:
                a=q.req(v.B+"status",role="a")[1];b=q.req(v.B+"status",role="b")[1];slot=a["models"][1]
                assert b["process_memory"] is None and b["models"][1]["active_context_position"] is None and b["models"][1]["active_stage"] is None
                pos=slot["active_context_position"]
                if pos is not None:
                    assert 0<=pos<=71 and slot["active_stage"]==("prefill" if pos<56 else "decode")
                    seen.append(pos)
                    if len(set(x for x in seen if x>0))>=3:break
                time.sleep(.03)
            assert len(set(seen))>=3 and seen==sorted(seen),seen
            a=q.status();assert a["models"][1]["active_context_position"]>=seen[-1]
            assert q.cancel(1)[1]["state"]=="cancel-requested";q.wait(1,"cancelled")
            after=q.status();assert all(x["active_context_position"] is None for x in after["models"])
            assert q.submit(2,[1])[0]==200;assert q.wait(2,"complete")["token_ids"]==[9038,2501,263]
            assert q.req(v.B+"stop",{},role="admin")[0]==200 and q.child.wait(timeout=5)==0
        finally:q.close()
    return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"routes":routes,"actual_process":m,"actual_model_slots":admin["models"],"independent_proc_mapping_rss_referenced":external,"independent_status_rollup_and_io_bounded_comparison":True,"actual_owner_context_positions":seen,"unrelated_owner_context_and_process_redacted":True,"actual_cancel_recovery":True,"wire_validated_responses":q.validated}
if __name__=="__main__":print(json.dumps(verify(*sys.argv[1:]),indent=2))

#!/usr/bin/env python3
"""Matched resident HTTP task witness for exact pinned CPU reference profiles.

Both engines load the same pinned model once before the timed interval. Every
paired task starts from separate empty inference state (ALTRA fresh request
state, llama.cpp observed cache_n=0), ends at a parsed completed response, and
uses the same raw IDs, greedy policy, token budget and one logical CPU. Model
startup/hash/health and cleanup are outside timed intervals on both engines.
No transport, server CPU arithmetic or phase-timing equivalence is claimed.
"""
import argparse
import json
import os
import platform
import re
import secrets
import select
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
import urllib.request
import urllib.error

from qualify_llama_server import (
    identity, pinned_files, port_number, request, ENV, CAPTURE_LIMIT
)
from qualify_model_matrix import (
    load_profile, server_args, payload, qualify_server, valid_ids, BUILD, COMMIT
)

PROFILE = "stories15m-q8"
PROFILE_QWEN = "qwen25-raw-exploratory"
MODE_QWEN = "qwen-q8zen4"
QWEN_SHA = "ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
PROFILE_MOE = "lfm2-moe-q8"
MODE_MOE = "x86-q8-moe-comparator"
COMMANDS = {"scalar":"serve-local", "x86-q8-activation":"serve-local-q8a",
            MODE_MOE:"serve-local-moe-compat", MODE_QWEN:"serve-local-qwen"}
MODEL_IDS = {32000:"tinystories-llama-reference",65536:"lfm2-moe-pinned-q8",151936:"qwen25-pinned-q8"}

class Refused(RuntimeError):
    pass

def load_qwen(path):
    from qualify_model_matrix import canonical_hash
    m=json.loads(path.read_text())
    p=m.get("profiles",{}).get(PROFILE_QWEN,{})
    expected={"model_sha256":QWEN_SHA,"vocab":151936,"context":128,"eos":151645,
              "scope":"exploratory-not-frozen-v8","llama_effective_context":256}
    if m.get("schema")!=1 or m.get("llama_cpp")!={"build_number":BUILD,"commit":COMMIT} or any(p.get(k)!=v for k,v in expected.items()):
        raise ValueError("invalid pinned exploratory Qwen profile")
    cases=p.get("cases")
    if not isinstance(cases,list) or not 1<=len(cases)<=20:raise ValueError("invalid Qwen cases")
    seen=set()
    for c in cases:
        if not isinstance(c,dict) or not isinstance(c.get("id"),str) or not c["id"] or c["id"] in seen or not valid_ids(c.get("prompt"),151936) or len(c["prompt"])>64 or type(c.get("output_count")) is not int or not 1<=c["output_count"]<=16:
            raise ValueError("invalid Qwen case")
        seen.add(c["id"])
    return p,canonical_hash(m)

def qualify_altra(obj, case, profile):
    if not isinstance(obj, dict):
        return "invalid_response"
    if profile.get("vocab") not in MODEL_IDS:return "model_identity_mismatch"
    if (obj.get("schema"), obj.get("model"), obj.get("sha256")) != (
        1, MODEL_IDS.get(profile["vocab"]), profile["model_sha256"]
    ):
        return "model_identity_mismatch"
    tokens = obj.get("token_ids")
    if not valid_ids(tokens, profile["vocab"]):
        return "invalid_tokens"
    if len(tokens) != case["output_count"] or obj.get("finish_reason") != "length" or profile["eos"] in tokens:
        return "incomplete_or_eos_not_matched"
    return "success"

def task(opener, url, key, case, profile, engine, timeout):
    if engine=="altra":
        route="/altra/v1/generate"
        body={"input_ids":case["prompt"],"max_tokens":case["output_count"]}
        validate=qualify_altra
        token_key="token_ids"
    else:
        route="/completion"
        body=payload(case)
        validate=qualify_server
        token_key="tokens"
    # Identical client lifecycle on both engines; network loopback only,
    # same Python timing boundary, includes JSON request/response processing.
    begin=time.monotonic_ns()
    try:
        obj=request(opener,url+route,key,body,timeout=timeout)
    except (OSError, ValueError, urllib.error.URLError) as e:
        return {"status":"transport_or_parse_failure","completed_request_ns":time.monotonic_ns()-begin,
                "request":body,"error":type(e).__name__}
    elapsed=time.monotonic_ns()-begin
    return {"status":validate(obj,case,profile),"completed_request_ns":elapsed,
            "request":body,"response":obj,"tokens":obj.get(token_key) if isinstance(obj,dict) else None}

def summarize(profile, pairs, repeats, stable, startup_ok, clean, mode):
    rows=[]
    complete=stable and startup_ok and clean and repeats>=5 and len(pairs)==len(profile['cases'])*(repeats+1)
    for case in profile["cases"]:
        found=[r for r in pairs if r["case_id"]==case["id"]]
        desired=[("warmup",0)]+[("measured",i) for i in range(1,repeats+1)]
        baseline=found[0]["altra"].get("tokens") if found else None
        exact=(stable and [(r["phase"],r["pair"]) for r in found]==desired and
               all(r["quality"]=="exact_tokens" and r["altra"].get("tokens")==baseline and
                   r["llama"].get("tokens")==baseline for r in found))
        measured=[r for r in found if r["phase"]=="measured"]
        timing=exact and all(type(r[e].get("completed_request_ns")) is int and
                     r[e]["completed_request_ns"]>0 for r in measured for e in ("altra","llama"))
        complete=complete and timing
        summary={"case_id":case["id"],"measured_pairs":len(measured),"exact_measured_pairs":
                 sum(r["quality"]=="exact_tokens" for r in measured),"exact_quality":exact}
        if timing:
            for engine in ("altra","llama"):
                times=[r[engine]["completed_request_ns"] for r in measured]
                summary[engine]={"median_ns":statistics.median(times),"min_ns":min(times),
                                 "max_ns":max(times),"mad_ns":statistics.median(abs(x-statistics.median(times)) for x in times)}
            # Do not emit a speedup/winner: compare total-task measurements
            # only, not an engine phase or entire v8 performance gate.
            summary["pair_samples_ns"]=[[r["altra"]["completed_request_ns"],r["llama"]["completed_request_ns"]] for r in measured]
        rows.append(summary)
    return {"all_frozen_cases_exact":bool(rows) and all(r["exact_quality"] for r in rows),
            "matched_short_resident_task_observed":bool(complete and rows),
            "matched_engine_phase_comparison":False,"v8_performance_gate_passed":False,
            "arithmetic_mode":mode,"cases":rows,
            "reason":"CPU-only resident complete-request boundary; no phase, laptop, GPU, sustained, energy or best-tuned claim."}

def start_altra(binary,model,secret,connections,mode,timeout,log):
    cmd=COMMANDS[mode]
    args=[str(binary),cmd,str(model),"0",str(connections)]
    begin=time.monotonic_ns()
    child=subprocess.Popen(args,env={**ENV,"ALTRA_HTTP_TOKEN":secret},stdout=log,stderr=subprocess.PIPE,
                           stdin=subprocess.DEVNULL,start_new_session=True)
    try:
        ready,_,_=select.select([child.stderr],[],[],timeout)
        if not ready: raise Refused("ALTRA startup timeout")
        line=child.stderr.readline(CAPTURE_LIMIT+1)
        if len(line)>CAPTURE_LIMIT:raise Refused("ALTRA startup line exceeds bound")
        log.write(line.replace(secret.encode(),b"[redacted]"));log.flush()
        m=re.search(rb"HTTP ready at http://127\.0\.0\.1:(\d+);",line)
        if not m or child.poll() is not None:raise Refused("ALTRA startup refused")
        return child,int(m[1]),time.monotonic_ns()-begin,args
    except BaseException:
        child.kill();child.communicate();raise

def wait_llama(server,model,secret,profile,timeout,log,opener):
    port=port_number()
    args=server_args(server,model,port,profile,1)
    begin=time.monotonic_ns()
    child=subprocess.Popen(args,env={**ENV,"LLAMA_API_KEY":secret},stdout=log,stderr=subprocess.STDOUT,
                           stdin=subprocess.DEVNULL,start_new_session=True)
    try:
        deadline=begin+timeout*1_000_000_000
        url=f"http://127.0.0.1:{port}"
        while time.monotonic_ns()<deadline:
            if child.poll() is not None:raise Refused("llama startup refused")
            try:
                if request(opener,url+"/health",secret,timeout=.3).get("status")=="ok":
                    return child,port,time.monotonic_ns()-begin,args
            except (OSError,ValueError,urllib.error.URLError):pass
            time.sleep(.025)
        raise Refused("llama startup timeout")
    except BaseException:
        child.kill();child.wait();raise

def moe_preflight(opener,url,key,timeout,vocab=65536):
    """Five untimed actual requests before timing; no stored bearer key."""
    cap=request(opener,url+"/altra/v1/capabilities",key,timeout=timeout)
    if (cap.get("protocol")!="altra-native-http-v1" or cap.get("input")!="raw-token-ids"
          or cap.get("persistent_kv") is not False or cap.get("openai_compatible") is not False
          or cap.get("streaming") is not False or cap.get("max_prompt_tokens")!=64
          or cap.get("max_new_tokens")!=16 or cap.get("loopback_only") is not True
          or cap.get("concurrent_inference")!=1 or cap.get("network_fallback") is not False):
        raise Refused("MoE raw capability mismatch")
    preflight={"capabilities":cap,"statuses":[]}
    for route,auth,body,want in (
        ("/health","invalid",None,401),
        ("/v1/models",key,None,404),
        ("/altra/v1/generate",key,{"input_ids":[vocab],"max_tokens":1},400),
        ("/altra/v1/generate",key,{"input_ids":[1],"max_tokens":17},400),
    ):
        try:request(opener,url+route,auth,body,timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code!=want:raise Refused("MoE unsafe/unsupported request status mismatch") from e
            preflight["statuses"].append({"route":route,"status":e.code})
            e.close()
        else:raise Refused("MoE unsafe/unsupported request unexpectedly succeeded")
    return preflight

def run(binary,server,model,profile,manifest_hash,repeats,mode,timeout,profile_id=PROFILE):
    allowed=((profile_id==PROFILE and mode in ("scalar","x86-q8-activation")) or
             (profile_id==PROFILE_MOE and mode==MODE_MOE) or
             (profile_id==PROFILE_QWEN and mode==MODE_QWEN))
    if not allowed or not 5<=repeats<=20 or not 1<=timeout<=180:
        raise ValueError("invalid benchmark configuration")
    if not hasattr(os,"sched_getaffinity"):
        raise ValueError("Linux CPU affinity required")
    original=os.sched_getaffinity(0)
    if not original:raise ValueError("empty host CPU affinity")
    cpu=min(original)
    identities={k:identity(v) for k,v in (("altra",binary),("server",server),("model",model))}
    if identities["model"]["sha256"]!=profile["model_sha256"]:raise ValueError("pinned model identity mismatch")
    libs=pinned_files(server)
    v=subprocess.run([str(server),"--version"],env=ENV,stdin=subprocess.DEVNULL,capture_output=True,check=False,timeout=10)
    version=(v.stdout+v.stderr).decode(errors="replace")
    if v.returncode or f"build {BUILD}, commit {COMMIT}" not in version:raise ValueError("pinned comparator version mismatch")
    report={"schema":1,"profile_id":profile_id,"profile":profile,"manifest_sha256":manifest_hash,
            "identities":identities,"comparator_libraries":libs,"llama_version":version,
            "host":{"os":platform.system(),"release":platform.release(),"machine":platform.machine()},
            "cpu_affinity_before":sorted(original),"cpu_affinity_benchmark":[cpu],
            "clock":"monotonic_ns","timing_boundary":"resident HTTP request begin through parsed complete response, same client",
            "cache_policy":"OS page cache uncontrolled; resident verified program/model both; no KV reuse; sequential calls; one warmup per case per engine",
            "execution_note":("MoE retains FD+descriptor graph, streamed selected weights; ALTRA commits final output token and may execute more internal work than llama.cpp" if mode==MODE_MOE else ("Qwen mapped reference, requested context 128; llama.cpp rounds slot to 256; no KV reuse and same raw IDs; engine phase comparison not claimed" if mode==MODE_QWEN else "Tiny mapped reference; different internal arithmetic and batching")),
            "environment":ENV,"network_scope":"loopback only","repeats":repeats,"arithmetic_mode":mode,
            "pairs":[],"status":"started"}
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    keys={e:secrets.token_hex(32) for e in ("altra","llama")}
    children={};ports={};startup_ok=False;clean=False
    with tempfile.TemporaryFile() as alog,tempfile.TemporaryFile() as llog:
        try:
            os.sched_setaffinity(0,{cpu})
            # ALTRA exact cap ensures successful completion of all scheduled
            # requests and natural exit. Health and model listing are untimed.
            count=2+len(profile["cases"])*(repeats+1)+(5 if mode in (MODE_MOE,MODE_QWEN) else 0)
            # Comparator first for large MoE so the ALTRA 60s idle deadline
            # never includes a potentially long comparator loading phase.
            if mode in (MODE_MOE,MODE_QWEN):
                l,pl,tl,la=wait_llama(server,model,keys["llama"],profile,timeout,llog,opener)
                children["llama"]=l;ports["llama"]=pl
            a,pa,ta,aa=start_altra(binary,model,keys["altra"],count,mode,timeout,alog)
            children["altra"]=a;ports["altra"]=pa
            if mode not in (MODE_MOE,MODE_QWEN):
                l,pl,tl,la=wait_llama(server,model,keys["llama"],profile,timeout,llog,opener)
                children["llama"]=l;ports["llama"]=pl
            report["startup_ns"]={"altra":ta,"llama":tl}
            report["argv"]={"altra":aa,"llama":la}
            urls={e:f"http://127.0.0.1:{p}" for e,p in ports.items()}
            health=request(opener,urls["altra"]+"/health",keys["altra"],timeout=timeout)
            models=request(opener,urls["altra"]+"/altra/v1/models",keys["altra"],timeout=timeout)
            report["altra_health"]=health;report["altra_models"]=models
            if health.get("status")!="ready" or health.get("workers")!=1 or health.get("model_validated") is not True:
                raise Refused("ALTRA readiness contract mismatch")
            expected_backend={"scalar":"cpu-scalar","x86-q8-activation":"cpu-q8-activation",MODE_MOE:"cpu-moe-compat",MODE_QWEN:"cpu-qwen-q8zen4"}[mode]
            if not any(m.get("sha256")==profile["model_sha256"] and m.get("context")==profile["context"] and
                       m.get("backend")==expected_backend and m.get("id")==MODEL_IDS[profile["vocab"]] and
                       m.get("vocabulary")==profile["vocab"] for m in models.get("models",[])):
                raise Refused("ALTRA model identity or arithmetic mismatch")
            if mode in (MODE_MOE,MODE_QWEN):
                report["moe_raw_safety_preflight" if mode==MODE_MOE else "qwen_raw_safety_preflight"]=moe_preflight(opener,urls["altra"],keys["altra"],timeout,profile["vocab"])
            startup_ok=True
            for case in profile["cases"]:
                for pair in range(repeats+1):
                    order=("altra","llama") if pair%2==0 else ("llama","altra")
                    row={"case_id":case["id"],"pair":pair,"phase":"warmup" if pair==0 else "measured","order":order}
                    for engine in order:
                        row[engine]=task(opener,urls[engine],keys[engine],case,profile,engine,timeout)
                    row["quality"]="exact_tokens" if row["altra"]["status"]==row["llama"]["status"]=="success" and row["altra"]["tokens"]==row["llama"]["tokens"] else "mismatch_or_unqualified"
                    report["pairs"].append(row)
            a.wait(timeout=5)
            live_before_shutdown=l.poll() is None
            l.terminate();l.wait(timeout=5)
            clean=a.returncode==0 and live_before_shutdown and l.returncode in (0,-15,143)
            report["status"]="observed" if clean else "cleanup_failure"
        except (OSError,ValueError,Refused,TimeoutError,subprocess.SubprocessError) as e:
            report.update(status="startup_or_runtime_failure",error=str(e))
        except KeyboardInterrupt:
            report.update(status="interrupted")
        finally:
            for e,c in children.items():
                if c.poll() is None:c.terminate()
                try:c.wait(timeout=5)
                except subprocess.TimeoutExpired:c.kill();c.wait()
                report.setdefault("cleanup_exit",{})[e]=c.returncode
                if e=="altra":
                    raw=c.stderr.read(CAPTURE_LIMIT+1)
                    c.stderr.close()
                    alog.write(raw.replace(keys[e].encode(),b"[redacted]"))
            for e,log in (("altra",alog),("llama",llog)):
                log.seek(0);raw=log.read(CAPTURE_LIMIT+1)
                report.setdefault("logs",{})[e]=raw[:CAPTURE_LIMIT].decode(errors="replace").replace(keys[e],"[redacted]")
                report.setdefault("logs_truncated",{})[e]=len(raw)>CAPTURE_LIMIT
            os.sched_setaffinity(0,original)
    try:stable=all(identity(Path(v["path"]))==v for v in identities.values()) and pinned_files(server)==libs
    except (OSError,ValueError):stable=False
    report["input_hashes_stable"]=stable
    if not stable:report["status"]="changed_input"
    if mode==MODE_QWEN:
        import re
        match=re.search(r"n_ctx_slot\s*=\s*(\d+)",report.get("logs",{}).get("llama",""))
        effective=int(match.group(1)) if match else None
        report["observed_llama_context_slot"]=effective
        if effective!=profile["llama_effective_context"]:
            startup_ok=False
            report["status"]="comparator_context_unverified"
    report["summary"]=summarize(profile,report["pairs"],repeats,stable,startup_ok,clean,mode)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,default=Path(__file__).with_name("benchmark_profiles.json"))
    p.add_argument("--altra",type=Path,required=True);p.add_argument("--server",type=Path,required=True)
    p.add_argument("--model",type=Path,required=True);p.add_argument("--output",type=Path,required=True)
    p.add_argument("--profile",choices=(PROFILE,PROFILE_MOE,PROFILE_QWEN),default=PROFILE)
    p.add_argument("--mode",choices=tuple(COMMANDS),default="scalar")
    p.add_argument("--repeats",type=int,default=5);p.add_argument("--timeout",type=int,default=30)
    a=p.parse_args()
    profile,h=load_qwen(a.manifest) if a.profile==PROFILE_QWEN else load_profile(a.manifest,a.profile)
    with a.output.open("x") as out:
        try:report=run(a.altra.resolve(strict=True),a.server.resolve(strict=True),a.model.resolve(strict=True),profile,h,a.repeats,a.mode,a.timeout,a.profile)
        except (OSError,ValueError,subprocess.SubprocessError) as e:
            report={"schema":1,"status":"configuration_or_identity_failure","error":str(e),
                    "summary":{"matched_short_resident_task_observed":False,"v8_performance_gate_passed":False}}
        json.dump(report,out,indent=2,allow_nan=False);out.write("\n")
    print(json.dumps({"status":report["status"],"summary":report["summary"]},indent=2))
    return 0 if report["summary"]["matched_short_resident_task_observed"] else 1

if __name__=="__main__":raise SystemExit(main())

#!/usr/bin/env python3
"""Frozen model-profile external witness using pinned official llama.cpp.

No downloads or model writes; missing full MoE model remains blocked.
Strict means matching intended CPU/greedy/model settings, not necessarily
equal implementation, output quality or timing boundaries. A full acceptance
gate needs five or more paired measured runs per case plus quality and same
phase boundaries. Smoke never establishes it.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import secrets
import statistics
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import socket
import signal
from qualify_llama_server import identity,pinned_files,port_number,request,ENV,CAPTURE_LIMIT

ARITHMETIC_MODES=("manifest","x86-q8-activation","x86-q8-activation-lanes","x86-q8-moe-comparator")
# An explicit native arithmetic variant, not a modification to the frozen manifest.
# Restrict the registered alternate to cells exercised on the actual comparator.
ALTERNATE_COMMANDS={("stories15m-q8","strict","x86-q8-activation"):"run-ids-q8a",
                    ("lfm25-dense-q8","strict","x86-q8-activation-lanes"):"lfm-run-ids-compat",
                    ("lfm2-moe-q8","strict","x86-q8-moe-comparator"):"moe-run-ids-compat"}
PROFILE_COMMANDS={"stories15m-q8":("run-ids-fast",None,32000,2),
                  "lfm25-dense-q8":("lfm-run-ids-fast","lfm-run-ids-fused",128000,124900),
                  "lfm2-moe-q8":("moe-run-ids",None,65536,7)}
MODEL_SHA={
    'stories15m-q8':'2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6',
    'lfm25-dense-q8':'1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9',
    'lfm2-moe-q8':'3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20',
}
BUILD=13368
COMMIT="7b923e60a"

def canonical_hash(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def valid_ids(ids,vocab):
    return isinstance(ids,list) and bool(ids) and all(type(x) is int and 0<=x<vocab for x in ids)

def load_profile(path,profile):
    manifest=json.loads(path.read_text())
    if manifest.get("schema")!=1 or manifest.get("llama_cpp")!={"build_number":BUILD,"commit":COMMIT}:
        raise ValueError("unsupported manifest schema or comparator")
    if profile not in PROFILE_COMMANDS or profile not in manifest.get("profiles",{}):
        raise ValueError("unknown profile")
    p=manifest["profiles"][profile]
    strict,tuned,vocab,eos=PROFILE_COMMANDS[profile]
    if (p.get("strict_command"),p.get("tuned_command"),p.get("vocab"),p.get("eos"))!=(strict,tuned,vocab,eos):
        raise ValueError("incompatible profile adapter")
    if not isinstance(p.get("model_sha256"),str) or not re.fullmatch(r"[0-9a-f]{64}",p["model_sha256"]):
        raise ValueError("invalid model hash")
    if p["model_sha256"]!=MODEL_SHA[profile]:raise ValueError("official profile artifact hash changed")
    ctx=p.get("context")
    if type(ctx) is not int or not 1<=ctx<=128:
        raise ValueError("unsupported common context")
    cases=p.get("cases")
    if not isinstance(cases,list) or not 1<=len(cases)<=20:
        raise ValueError("invalid frozen cases")
    names=set()
    for c in cases:
        if not isinstance(c,dict) or not isinstance(c.get("id"),str) or not c["id"] or c["id"] in names:
            raise ValueError("invalid case id")
        names.add(c["id"])
        if not valid_ids(c.get("prompt"),vocab) or type(c.get("output_count")) is not int or c["output_count"]<1 or len(c["prompt"])+c["output_count"]>ctx:
            raise ValueError("invalid prompt or generation limit")
    return p,canonical_hash(manifest)

def resolve_command(p,profile,track,workers,arithmetic):
    """Preserve the original manifest selection unless explicitly requested."""
    if arithmetic=="manifest":
        return p["strict_command"] if track=="strict" else p["tuned_command"]
    if arithmetic not in ARITHMETIC_MODES:
        raise ValueError("unknown arithmetic mode")
    if (profile,track,arithmetic) not in ALTERNATE_COMMANDS:
        raise ValueError("arithmetic mode unregistered for this profile/track")
    if workers!=1:
        raise ValueError("alternate arithmetic is qualified only with one worker")
    if p.get("strict_command")!=PROFILE_COMMANDS[profile][0]:
        raise ValueError("alternate arithmetic requires unchanged manifest command")
    return ALTERNATE_COMMANDS[profile,track,arithmetic]

def server_args(server,model,port,p,threads):
    return [str(server),"-m",str(model),"--offline","--host","127.0.0.1","--port",str(port),
            "-t",str(threads),"-tb",str(threads),"-ngl","0","-c",str(p["context"]),"-np","1",
            "-b","32","-ub","32","-ctk","f32","-ctv","f32","-fa","off","--no-cache-prompt",
            "--cache-reuse","0","--no-cache-idle-slots","--no-context-shift","--no-webui","--no-slots"]

def payload(case):
    return {"prompt":case["prompt"],"n_predict":case["output_count"],"temperature":0,"seed":1,
            "top_k":0,"top_p":1,"min_p":0,"repeat_penalty":1,"cache_prompt":False,"return_tokens":True,
            "stream":False,"id_slot":0,"dry_multiplier":0,"presence_penalty":0,"frequency_penalty":0,"ignore_eos":False}

def qualify_server(obj,case,p):
    if not isinstance(obj,dict):return "invalid_response"
    timing=obj.get("timings",{})
    settings=obj.get("generation_settings",{})
    if not isinstance(timing,dict) or not isinstance(settings,dict):return "invalid_response"
    tokens=obj.get("tokens")
    if not valid_ids(tokens,p["vocab"]):return "invalid_tokens"
    if obj.get("truncated") is not False or obj.get("tokens_evaluated")!=len(case["prompt"]):
        return "prompt_mismatch_or_truncated"
    if timing.get("cache_n")!=0 or timing.get("prompt_n")!=len(case["prompt"]):return "cache_or_prompt_mismatch"
    expected={"seed":1,"temperature":0,"top_k":0,"top_p":1,"min_p":0,"repeat_penalty":1,
              "n_predict":case["output_count"],"stream":False,"ignore_eos":False,"presence_penalty":0,
              "frequency_penalty":0,"dry_multiplier":0,"speculative.types":"none"}
    if any(settings.get(k)!=v for k,v in expected.items()):return "sampling_mismatch"
    # EOS may be suppressed by comparator output; strict fixed-length witness
    # refuses early termination rather than inventing an EOS token.
    n=case["output_count"]
    if len(tokens)!=n or obj.get("tokens_predicted")!=n or timing.get("predicted_n")!=n or obj.get("stop_type")!="limit":
        return "incomplete_or_eos_not_matched"
    if any(type(timing.get(k)) not in (int,float) or not 0<timing[k]<180000 for k in ("prompt_ms","predicted_ms")):
        return "invalid_phase_timing"
    return "success"

def invoke_server(opener,url,key,case,p,timeout):
    req=payload(case);start=time.monotonic_ns()
    try:
        obj=request(opener,url+"/completion",key,req,timeout=timeout)
        return {"status":qualify_server(obj,case,p),"request_ns":time.monotonic_ns()-start,
                "request":req,"response":obj,"tokens":obj.get("tokens") if isinstance(obj,dict) else None}
    except urllib.error.HTTPError as e:
        return {"status":"http_error","request_ns":time.monotonic_ns()-start,"http_status":e.code,"request":req,"response_hex":e.read(CAPTURE_LIMIT).hex()}
    except (OSError,ValueError,urllib.error.URLError) as e:
        timed=isinstance(e,(TimeoutError,socket.timeout)) or isinstance(e,urllib.error.URLError) and isinstance(e.reason,(TimeoutError,socket.timeout))
        return {"status":"timeout" if timed else "transport_or_parse_error","request_ns":time.monotonic_ns()-start,"request":req,"error":str(e)}

def invoke_altra(binary,model,case,p,track,workers,timeout,command):
    if not command:return {"status":"unsupported_tuned_path"}
    argv=[str(binary),command,str(model),str(case["output_count"])]
    if track=="best_supported":argv.append(str(workers))
    argv.extend(map(str,case["prompt"]))
    start=time.monotonic_ns()
    try:
        r=subprocess.run(argv,env=ENV,capture_output=True,stdin=subprocess.DEVNULL,timeout=timeout,check=False)
    except subprocess.TimeoutExpired as e:
        return {"status":"timeout","process_ns":time.monotonic_ns()-start,"argv":argv,
                "stdout_hex":(e.stdout or b"")[:CAPTURE_LIMIT].hex(),"stderr_hex":(e.stderr or b"")[:CAPTURE_LIMIT].hex()}
    except OSError as e:
        return {"status":"launch_failure","process_ns":time.monotonic_ns()-start,"argv":argv,"error":str(e)}
    row={"status":"nonzero_exit" if r.returncode else "invalid_tokens","process_ns":time.monotonic_ns()-start,
         "argv":argv,"exit":r.returncode,"stdout_hex":r.stdout[:CAPTURE_LIMIT].hex(),"stderr_hex":r.stderr[:CAPTURE_LIMIT].hex()}
    if len(r.stdout)>CAPTURE_LIMIT or len(r.stderr)>CAPTURE_LIMIT:row["status"]="capture_truncated"
    elif not r.returncode:
        try:
            text=r.stdout.decode("ascii").splitlines()
            if all(x.isascii() and x.isdecimal() and len(x)<=6 for x in text):
                tokens=list(map(int,text));row["tokens"]=tokens
                if len(tokens)==case["output_count"] and valid_ids(tokens,p["vocab"]):row["status"]="success"
                elif valid_ids(tokens,p["vocab"]):row["status"]="incomplete_or_eos_not_matched"
        except (ValueError,UnicodeError):pass
    return row

def summarize(p,pairs,repeats,smoke,stable,track,arithmetic="manifest",command=None):
    result=[]
    for case in p["cases"]:
        rows=[x for x in pairs if x["case_id"]==case["id"]]
        measured=[r for r in rows if r["phase"]=="measured"]
        base=rows[0]["altra"].get("tokens") if rows else None
        exact=bool(stable and len(rows)==repeats+1 and all(r["quality"]=="exact_tokens" and r["altra"].get("tokens")==base and r["llama"].get("tokens")==base for r in rows))
        item={"case_id":case["id"],"prompt_ids":case["prompt"],"output_count":case["output_count"],"exact_quality":exact,
              "measured_pairs":len(measured),"exact_measured_pairs":sum(r["quality"]=="exact_tokens" for r in measured)}
        if exact and measured:
            item["altra_fresh_process_median_ns"]=statistics.median(r["altra"]["process_ns"] for r in measured)
            item["llama_resident_http_median_ns"]=statistics.median(r["llama"]["request_ns"] for r in measured)
            item["llama_internal_prompt_median_ms"]=statistics.median(r["llama"]["response"]["timings"]["prompt_ms"] for r in measured)
            item["llama_internal_generation_median_ms"]=statistics.median(r["llama"]["response"]["timings"]["predicted_ms"] for r in measured)
        result.append(item)
    quality=bool(result) and all(x["exact_quality"] for x in result)
    return {"schema":1,"track":track,"arithmetic_mode":arithmetic,"effective_altra_command":command,
            "smoke_only":smoke,"exact_token_quality_observed":quality,
            "quality_gate_passed":quality and not smoke and repeats>=5,
            "matched_speed_comparison":False,"performance_gate_passed":False,"cases":result,
            "reason":"ALTRA fresh process includes model loading and verification; llama.cpp resident HTTP/internal phases exclude startup. Batch/operator paths differ. No speed ratio or winner."}

def run(binary,server,model,p,manifest_hash,profile,track,workers,repeats,smoke,timeout,arithmetic="manifest"):
    command=None
    report={"schema":2,"manifest_sha256":manifest_hash,"profile_id":profile,"profile":p,"track":track,
            "arithmetic_mode":arithmetic,"manifest_altra_command":p["strict_command"] if track=="strict" else p["tuned_command"],
            "smoke_only":smoke,"requested_repeats":repeats,"workers":workers,"timeout_seconds":timeout,
            "pairs":[],"status":"started","environment":ENV,
            "host":{"os":platform.system(),"kernel":platform.release(),"machine":platform.machine()},
            "timing_contract":"fresh ALTRA process vs resident server HTTP and internal phases; NOT matched",
            "cache_policy":"explicit cache_prompt=false; observed cache_n=0; OS cache uncontrolled",
            "strict_contract":"same pinned model, raw prompt and count, greedy, CPU only, nominal threads 1/f32 KV; differing prefill batches and boundaries not speed comparable"}
    try:
        command=resolve_command(p,profile,track,workers,arithmetic)
    except ValueError as e:
        report.update(status="unsupported_arithmetic",error=str(e),effective_altra_command=None,
                      summary=summarize(p,[],repeats,smoke,False,track,arithmetic))
        return report
    report["effective_altra_command"]=command
    report["execution_contract_sha256"]=canonical_hash({"manifest_sha256":manifest_hash,"profile_id":profile,
            "track":track,"workers":workers,"arithmetic_mode":arithmetic,"effective_altra_command":command})
    if arithmetic=="x86-q8-activation":
        report["strict_contract"]+="; explicit ALTRA x86-style Q8_0 activation rounding; original manifest command unchanged"
    if arithmetic=="x86-q8-activation-lanes":
        report["strict_contract"]+="; explicit ALTRA Q8_0 activation lane accumulation and comparator-style RMS; original manifest command unchanged"
    if track=="best_supported" and p["tuned_command"] is None:
        report["status"]="unsupported_tuned_profile"
        report["summary"]=summarize(p,[],repeats,smoke,False,track,arithmetic,command);return report
    if not model.is_file():
        report["status"]="blocked_model_missing"
        report["summary"]=summarize(p,[],repeats,smoke,False,track,arithmetic,command);return report
    try:
        identities={k:identity(v) for k,v in (("altra",binary),("server",server),("model",model))}
        report["identities"]=identities
        if identities["model"]["sha256"]!=p["model_sha256"]:raise ValueError("pinned model hash mismatch")
        libs=pinned_files(server);report["llama_distribution_libraries"]=libs
        version=subprocess.run([str(server),"--version"],env=ENV,capture_output=True,timeout=10,check=False)
        text=(version.stdout+version.stderr).decode(errors="replace")
        report["llama_version"]=text
        if version.returncode or f"build {BUILD}, commit {COMMIT}" not in text:raise ValueError("pinned server version mismatch")
    except (ValueError,OSError,subprocess.SubprocessError) as e:
        report.update(status="configuration_or_identity_failure",error=str(e),summary=summarize(p,[],repeats,smoke,False,track,arithmetic,command));return report
    port=port_number();key=secrets.token_hex(32)
    args=server_args(server,model,port,p,workers);report["server_argv"]=args
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));url=f"http://127.0.0.1:{port}"
    with tempfile.TemporaryFile() as log:
        child=None;begin=time.monotonic_ns()
        try:
            child=subprocess.Popen(args,env={**ENV,"LLAMA_API_KEY":key},stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            while time.monotonic_ns()-begin<timeout*10**9:
                if child.poll() is not None:raise RuntimeError(f"server exited {child.returncode}")
                try:
                    if request(opener,url+"/health",key,timeout=.3).get("status")=="ok" and child.poll() is None:break
                except (OSError,ValueError,urllib.error.URLError):pass
                time.sleep(.025)
            else:raise TimeoutError("server startup timeout")
            report["server_startup_to_health_ns"]=time.monotonic_ns()-begin
            for case in p["cases"]:
                for pair in range(repeats+1):
                    order=("altra","llama") if pair%2==0 else ("llama","altra")
                    row={"case_id":case["id"],"phase":"warmup" if pair==0 else "measured","pair":pair,"order":order}
                    for engine in order:
                        row[engine]=invoke_altra(binary,model,case,p,track,workers,timeout,command) if engine=="altra" else invoke_server(opener,url,key,case,p,timeout)
                    row["quality"]="exact_tokens" if row["altra"]["status"]==row["llama"]["status"]=="success" and row["altra"]["tokens"]==row["llama"]["tokens"] else "mismatch_or_unqualified"
                    report["pairs"].append(row)
            report["status"]="observed" 
        except KeyboardInterrupt:
            report.update(status="interrupted",error="external qualification cancelled")
        except (OSError,RuntimeError,TimeoutError) as e:
            report.update(status="startup_or_runtime_failure",error=str(e))
        finally:
            if child is not None:
                if child.poll() is None:child.terminate()
                try:child.wait(timeout=5)
                except subprocess.TimeoutExpired:child.kill();child.wait()
                report["server_cleanup_exit"]=child.returncode
            log.seek(0);raw=log.read(CAPTURE_LIMIT+1)
            report["server_log_truncated"]=len(raw)>CAPTURE_LIMIT
            report["server_log"]=raw[:CAPTURE_LIMIT].decode(errors="replace").replace(key,"[redacted]")
    try:stable=all(identity(Path(v["path"]))==v for v in identities.values()) and pinned_files(server)==libs
    except (OSError,ValueError):stable=False
    if not stable:report["status"]="changed_input"
    report["input_hashes_stable"]=stable
    report["summary"]=summarize(p,report["pairs"],repeats,smoke,stable,track,arithmetic,command)
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",type=Path,default=Path(__file__).with_name("benchmark_profiles.json"))
    parser.add_argument("--profile",choices=PROFILE_COMMANDS,required=True)
    parser.add_argument("--altra",type=Path,required=True)
    parser.add_argument("--server",type=Path,required=True)
    parser.add_argument("--model",type=Path,required=True)
    parser.add_argument("--track",choices=("strict","best_supported"),default="strict")
    parser.add_argument("--arithmetic",choices=ARITHMETIC_MODES,default="manifest",
                        help="Select registered ALTRA arithmetic; x86-q8-activation for strict TinyStories; x86-q8-activation-lanes for strict LFM dense; x86-q8-moe-comparator for strict LFM MoE")
    parser.add_argument("--workers",type=int,default=1)
    parser.add_argument("--repeats",type=int,default=5)
    parser.add_argument("--smoke-repeats",type=int)
    parser.add_argument("--timeout",type=int,default=30)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    smoke=a.smoke_repeats is not None; repeats=a.smoke_repeats if smoke else a.repeats
    if not ((1<=repeats<=2) if smoke else 5<=repeats<=20) or not 1<=a.workers<=64 or not 1<=a.timeout<=180 or a.track=="strict" and a.workers!=1:
        parser.error("invalid repeat/worker/timeout settings")
    p,mhash=load_profile(a.manifest,a.profile)
    report=run(a.altra.resolve(),a.server.resolve(),a.model.resolve(),p,mhash,a.profile,a.track,a.workers,repeats,smoke,a.timeout,a.arithmetic)
    with a.output.open("x") as out:json.dump(report,out,indent=2,allow_nan=False)
    print(json.dumps({"status":report["status"],"summary":report["summary"]},indent=2))
    return 0 if report["summary"]["exact_token_quality_observed"] else 1

def _interrupt(_signal,_frame):
    raise KeyboardInterrupt()
if __name__=="__main__":
    signal.signal(signal.SIGTERM,_interrupt)
    raise SystemExit(main())

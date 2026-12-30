#!/usr/bin/env python3
"""Independent ALTRA-vs-pinned-llama.cpp quality witness, not ALTRA runtime code.

The same exact GGUF and raw prompt IDs are used. The resident server's HTTP
request/engine phase times and ALTRA fresh process times are retained separately.
They are NOT used to calculate a relative speedup or winner.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import statistics
import platform
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

BUILD_COMMIT = "7b923e60a"
BUILD_NUMBER = 13368
MODEL_SHA = "2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
CASES = ((1,), (1,9038,2501), (1,306,1724))
N_PREDICT = 8
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "OMP_NUM_THREADS": "1"}
CAPTURE_LIMIT = 1_048_576

def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def identity(path: Path) -> dict:
    st = path.stat()
    h = sha256(path)
    after = path.stat()
    if (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns) != (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns
    ):
        raise ValueError("file changed while hashing")
    return {"path": str(path),"sha256":h,"bytes":st.st_size}

def pinned_files(binary: Path) -> list[dict]:
    # Record official distribution shared libraries, including selected backend.
    files = {p.resolve() for p in binary.parent.glob("*.so*") if p.is_file()}
    return [identity(p) for p in sorted(files)]

def port_number() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def request(opener, url, auth, payload=None, timeout=10.0):
    headers={"Authorization":"Bearer "+auth}
    data = None
    if payload is not None:
        headers["Content-Type"]="application/json"
        data=json.dumps(payload,allow_nan=False).encode()
    req=urllib.request.Request(url,headers=headers,data=data)
    with opener.open(req,timeout=timeout) as response:
        raw=response.read(CAPTURE_LIMIT+1)
    if len(raw)>CAPTURE_LIMIT:
        raise ValueError("HTTP response exceeds capture bound")
    return json.loads(raw,parse_constant=lambda value: (_ for _ in ()).throw(ValueError("non-finite JSON value: "+value)))

def server_args(server, model, port):
    return [str(server), "-m", str(model), "--offline", "--host","127.0.0.1",
            "--port",str(port),"-t","1","-tb","1","-ngl","0","-c","128","-np","1",
            "-b","32","-ub","32","-ctk","f32","-ctv","f32","-fa","off",
            "--no-cache-prompt","--cache-reuse","0","--no-cache-idle-slots",
            "--no-context-shift","--no-webui","--no-slots"]

def payload(ids):
    return {"prompt":list(ids),"n_predict":N_PREDICT,"temperature":0,"seed":1,
            "top_k":0,"top_p":1,"min_p":0,"repeat_penalty":1,"cache_prompt":False,
            "return_tokens":True,"stream":False,"id_slot":0,"dry_multiplier":0,
            "presence_penalty":0,"frequency_penalty":0,"ignore_eos":False}

def valid_ids(ids):
    return isinstance(ids,list) and all(type(x) is int and 0 <= x < 32000 for x in ids)

def qualify_server(obj, ids):
    """Exact full generation budget and no cache hits must be shown, not assumed."""
    if not isinstance(obj,dict):
        return "invalid_response"
    timing=obj.get("timings",{})
    settings=obj.get("generation_settings",{})
    if not isinstance(timing,dict) or not isinstance(settings,dict):
        return "invalid_response"
    emitted=obj.get("tokens")
    if not valid_ids(emitted):
        return "invalid_tokens"
    if obj.get("truncated") is not False or obj.get("tokens_evaluated") != len(ids):
        return "prompt_mismatch_or_truncation"
    if timing.get("cache_n") != 0 or timing.get("prompt_n") != len(ids):
        return "cache_or_prompt_mismatch"
    expected={"seed":1,"temperature":0,"top_k":0,"top_p":1,"min_p":0,"repeat_penalty":1,
              "n_predict":N_PREDICT,"stream":False,"ignore_eos":False,"presence_penalty":0,
              "frequency_penalty":0,"dry_multiplier":0,"speculative.types":"none"}
    if any(settings.get(k) != v for k,v in expected.items()):
        return "sampling_mismatch"
    if len(emitted)!=N_PREDICT or obj.get("tokens_predicted") != N_PREDICT or timing.get("predicted_n")!=N_PREDICT:
        return "incomplete_or_eos_not_matched"
    if obj.get("stop_type") != "limit":
        return "stop_mismatch"
    if any(type(timing.get(k)) not in (int,float) or not 0 < timing[k] < 120000
           for k in ("prompt_ms","predicted_ms")):
        return "invalid_phase_timing"
    return "success"

def invoke_server(opener, url, auth, ids):
    data=payload(ids)
    begin=time.monotonic_ns()
    try:
        obj=request(opener,url+"/completion",auth,data)
        status=qualify_server(obj,ids)
        return {"status":status,"request_ns":time.monotonic_ns()-begin,"request":data,
                "response":obj,"tokens":obj.get("tokens") if isinstance(obj,dict) else None}
    except (TimeoutError,socket.timeout) as e:
        return {"status":"timeout","request_ns":time.monotonic_ns()-begin,"request":data,"error":type(e).__name__}
    except urllib.error.HTTPError as e:
        return {"status":"http_error","http_status":e.code,"request_ns":time.monotonic_ns()-begin,
                "request":data,"response_hex":e.read(CAPTURE_LIMIT).hex()}
    except (urllib.error.URLError,OSError,ValueError) as e:
        is_timeout=isinstance(e,urllib.error.URLError) and isinstance(e.reason,(TimeoutError,socket.timeout))
        return {"status":"timeout" if is_timeout else "transport_or_parse_error","request_ns":time.monotonic_ns()-begin,"request":data,"error":str(e)}

def invoke_altra(binary,model,ids):
    cmd=[str(binary),"run-ids-fast",str(model),str(N_PREDICT),*map(str,ids)]
    begin=time.monotonic_ns()
    try:
        p=subprocess.run(cmd,env=ENV,capture_output=True,timeout=30,check=False,stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as e:
        return {"status":"timeout","process_ns":time.monotonic_ns()-begin,"argv":cmd,
                "stdout_hex":(e.stdout or b"")[:CAPTURE_LIMIT].hex(),
                "stderr_hex":(e.stderr or b"")[:CAPTURE_LIMIT].hex()}
    except OSError as e:
        return {"status":"launch_failure","process_ns":time.monotonic_ns()-begin,"argv":cmd,"error":str(e)}
    row={"status":"nonzero" if p.returncode else "invalid_tokens","process_ns":time.monotonic_ns()-begin,
         "argv":cmd,"exit":p.returncode,"stdout_hex":p.stdout[:CAPTURE_LIMIT].hex(),"stderr_hex":p.stderr[:CAPTURE_LIMIT].hex()}
    if len(p.stdout)>CAPTURE_LIMIT or len(p.stderr)>CAPTURE_LIMIT:
        row["status"]="capture_truncated"
    elif p.returncode==0:
        try:
            raw=p.stdout.decode("ascii").splitlines()
            if all(x.isascii() and x.isdecimal() and len(x)<=5 for x in raw):
                emitted=list(map(int,raw))
                row["tokens"]=emitted
                if len(emitted)==N_PREDICT and valid_ids(emitted):
                    row["status"]="success"
        except (ValueError,UnicodeError):
            pass
    return row

def summary(report):
    pairs=report["pairs"]
    valid=all(pair.get("quality")=="exact_tokens" for pair in pairs)
    cases=[]
    for case in CASES:
        matching=[p for p in pairs if p["prompt_ids"]==list(case)]
        baseline=matching[0]["altra"].get("tokens") if matching else None
        qualified=(len(matching)==report["repeats"]+1 and
                   all(p.get("quality")=="exact_tokens" and
                       p["altra"].get("tokens")==baseline and p["llama"].get("tokens")==baseline
                       for p in matching))
        if not qualified:
            valid=False
        measured=[p for p in matching if p["phase"]=="measured"]
        item={"prompt_ids":list(case),"measured_pairs":len(measured),"exact_token_quality":qualified,
              "exact_measured_pairs":sum(p.get("quality")=="exact_tokens" for p in measured)}
        if qualified and measured:
            item.update(
                altra_fresh_process_median_ms=statistics.median(p["altra"]["process_ns"] for p in measured)/1e6,
                llama_resident_http_median_ms=statistics.median(p["llama"]["request_ns"] for p in measured)/1e6,
                llama_internal_prompt_median_ms=statistics.median(p["llama"]["response"]["timings"]["prompt_ms"] for p in measured),
                llama_internal_generation_median_ms=statistics.median(p["llama"]["response"]["timings"]["predicted_ms"] for p in measured),
                timing_note="different boundaries; no relative speedup"
            )
        cases.append(item)
    return {"exact_token_quality":valid,"paired_records_including_warmups":len(pairs),
            "measured_pairs":sum(p["phase"]=="measured" for p in pairs),
            "exact_measured_pairs":sum(p["phase"]=="measured" and p.get("quality")=="exact_tokens" for p in pairs),
            "cases":cases,"matched_speed_comparison":False,
            "speed_comparison_reason":"ALTRA fresh process includes model loading; llama.cpp resident request and engine phases exclude startup; batching differs (ALTRA sequential prefill vs llama.cpp 32); no cross-boundary relative speed claim"}

def run(binary, server, model, repeats):
    if not 5<=repeats<=20: raise ValueError("repeats must be 5..20")
    identities={key:identity(path) for key,path in (("altra",binary),("server",server),("model",model))}
    if identities["model"]["sha256"] != MODEL_SHA:
        raise ValueError("this witness only supports the exact pinned TinyStories Q8_0 model")
    shared_libraries=pinned_files(server)
    ver=subprocess.run([str(server),"--version"],env=ENV,capture_output=True,timeout=10,check=False)
    version=(ver.stdout+ver.stderr).decode("utf-8",errors="replace")
    if ver.returncode or f"build {BUILD_NUMBER}, commit {BUILD_COMMIT}" not in version:
        raise ValueError("official llama.cpp pinned build mismatch")
    port=port_number()
    key=secrets.token_hex(32)
    args=server_args(server,model,port)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    url=f"http://127.0.0.1:{port}"
    report={"schema":1,"identities":identities,"llama_distribution_libraries":shared_libraries,
            "llama_version":version,"server_argv":args,"environment":ENV,
            "server_auth":"ephemeral local API key; not retained","network_scope":"loopback only","host":{"os":platform.system(),"release":platform.release(),"machine":platform.machine(),"logical_affinity":len(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else None},
            "cache_policy":"OS page cache uncontrolled; server cache_prompt=false and observed cache_n=0 per run; resident model, ALTRA fresh process",
            "phase_boundaries":{"altra":"fresh-process launch to return; includes load, token prefill and generation",
                "llama_http":"resident server POST /completion to full response, includes transport",
                "llama_engine":"returned prompt_ms and predicted_ms; internal server boundaries"},
            "repeats":repeats,"cases":[list(x) for x in CASES],"generation_budget":N_PREDICT,
            "pairs":[],"status":"started","clock":"Python monotonic_ns"}
    with tempfile.TemporaryFile() as log:
        begin=time.monotonic_ns()
        child=None
        try:
            child=subprocess.Popen(args,env={**ENV,"LLAMA_API_KEY":key},stdin=subprocess.DEVNULL,
                                   stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            deadline=begin+15_000_000_000
            while time.monotonic_ns()<deadline:
                if child.poll() is not None: raise RuntimeError(f"server exited {child.returncode}")
                try:
                    health=request(opener,url+"/health",key,timeout=.3)
                    if health.get("status")=="ok" and child.poll() is None: break
                except (urllib.error.URLError,OSError,ValueError): pass
                time.sleep(.025)
            else: raise TimeoutError("server startup deadline")
            report["llama_startup_to_health_ns"]=time.monotonic_ns()-begin
            for case in CASES:
                for pair in range(repeats+1):
                    # Warmup always ALTRA first; alternating measured order.
                    order=("altra","llama") if pair%2==0 else ("llama","altra")
                    row={"prompt_ids":list(case),"phase":"warmup" if pair==0 else "measured",
                         "pair":pair,"order":order}
                    for engine in order:
                        row[engine]=invoke_altra(binary,model,case) if engine=="altra" else invoke_server(opener,url,key,case)
                    row["quality"]=("exact_tokens" if row["altra"]["status"]==row["llama"]["status"]=="success"
                        and row["altra"]["tokens"]==row["llama"]["tokens"] else "mismatch_or_unqualified")
                    report["pairs"].append(row)
            report["status"]="observed"
        except (OSError,RuntimeError,TimeoutError) as e:
            report["status"]="startup_or_execution_failure"
            report["error"]=str(e)
        finally:
            if child is not None:
                if child.poll() is None: child.terminate()
                try: child.wait(timeout=5)
                except subprocess.TimeoutExpired: child.kill(); child.wait(timeout=5)
                report["server_exit_after_cleanup"]=child.returncode
            log.seek(0)
            raw_log=log.read(CAPTURE_LIMIT+1)
            report["server_log_truncated"]=len(raw_log)>CAPTURE_LIMIT
            report["server_log"]=raw_log[:CAPTURE_LIMIT].decode("utf-8",errors="replace").replace(key,"[redacted]")
    stable=all(identity(Path(v["path"]))==v for v in identities.values()) and pinned_files(server)==shared_libraries
    report["input_hashes_stable"]=stable
    report["summary"]=summary(report)
    if not stable:
        report["summary"]["exact_token_quality"]=False
        report["status"]="changed_input"
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--altra",type=Path,required=True)
    parser.add_argument("--server",type=Path,required=True)
    parser.add_argument("--model",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--repeats",type=int,default=5)
    args=parser.parse_args()
    with args.output.open("x",encoding="utf-8") as out:
        try:
            report=run(args.altra.resolve(strict=True),args.server.resolve(strict=True),args.model.resolve(strict=True),args.repeats)
        except (OSError,ValueError,subprocess.SubprocessError) as e:
            report={"schema":1,"status":"configuration_or_identity_failure","error":str(e),"summary":{"exact_token_quality":False}}
        json.dump(report,out,indent=2,allow_nan=False)
        out.write("\n")
    print(json.dumps(report["summary"],indent=2))
    return 0 if report["summary"]["exact_token_quality"] else 1

if __name__=="__main__": raise SystemExit(main())

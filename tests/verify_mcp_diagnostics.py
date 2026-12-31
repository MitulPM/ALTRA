#!/usr/bin/env python3
"""Actual independent JSON-RPC stdio client against scoped native MCP server."""
import argparse,hashlib,json,os,select,shutil,subprocess,tempfile
from pathlib import Path
from verify_gguf_defensive_admission import parse
SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(binary,model):
    assert digest(model)==SHA
    raw=model.read_bytes();md,ts,_,_,base,_=parse(raw)
    total=0;refusals=0;notifications=0;scopes=[]
    with tempfile.TemporaryDirectory(prefix="altra-mcp-") as d:
        d=Path(d);copy=d/"owner-private-model.gguf";shutil.copyfile(model,copy)
        cap=copy.stat().st_size
        def launch(path=copy,sha=SHA,budget=cap,scope="model"):
            return subprocess.Popen([str(binary),"mcp-diagnostics",str(path),sha,str(budget),scope],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0,env={**os.environ,"ALTRA_MCP_UNRELATED_SECRET":"must-not-leak"})
        for path,sha,budget,scope in [(copy,"0"*64,cap,"model"),(copy,SHA,cap-1,"model"),(copy,SHA,cap,"all"),(d/"missing",SHA,cap,"model")]:
            p=launch(path,sha,budget,scope);out,err=p.communicate(b"",timeout=20);assert p.returncode!=0 and not out;refusals+=1
        sym=d/"symlink";sym.symlink_to(copy);p=launch(sym);out,err=p.communicate(b"",timeout=20);assert p.returncode!=0 and not out;refusals+=1
        for scope in ("model","model-and-runtime"):
            p=launch(scope=scope);seen=[]
            try:
                def send(raw):
                    p.stdin.write(raw);p.stdin.flush()
                def receive():
                    nonlocal total
                    assert select.select([p.stdout],[],[],20)[0],"MCP response timeout"
                    line=p.stdout.readline();assert line.endswith(b"\n") and len(line)<65536
                    obj=json.loads(line);assert obj["jsonrpc"]=="2.0" and ("result" in obj)^("error" in obj)
                    assert str(copy).encode() not in line and str(model).encode() not in line and b"must-not-leak" not in line
                    total+=1;return obj
                def req(i,method,params=None,err=None):
                    nonlocal refusals
                    body={"jsonrpc":"2.0","id":i,"method":method}
                    if params is not None:body["params"]=params
                    send(json.dumps(body,separators=(",",":")).encode()+b"\n");x=receive();assert x["id"]==i
                    if err is not None:
                        assert x["error"]["code"]==err,x;refusals+=1
                    else:assert "result" in x;return x["result"]
                def notify(method,params=None):
                    nonlocal notifications
                    b={"jsonrpc":"2.0","method":method}
                    if params is not None:b["params"]=params
                    send(json.dumps(b).encode()+b"\n");notifications+=1
                def call(i,name,arguments=None,is_error=False):
                    r=req(i,"tools/call",dict(name=name,arguments=arguments or {}))
                    assert r["isError"]==is_error and len(r["content"])==1 and r["content"][0]["type"]=="text"
                    assert json.loads(r["content"][0]["text"])==r["structuredContent"]
                    return r["structuredContent"]
                # No tools before complete lifecycle negotiation.
                req(1,"tools/list",err=-32002)
                assert req(2,"ping")=={}
                init=req("init","initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo={"name":"independent-stdlib-client","version":"1.0"}))
                assert init["protocolVersion"]=="2025-06-18" and init["serverInfo"]["name"]=="altra-local-diagnostics" and init["capabilities"]=={"tools":{"listChanged":False}}
                req(3,"tools/list",err=-32002)
                notify("notifications/initialized")
                listed=req(4,"tools/list")["tools"];names={x["name"] for x in listed}
                expected={"altra_model_identity","altra_setup_check"}|({"altra_runtime_identity"} if scope=="model-and-runtime" else set())
                assert names==expected
                for x in listed:
                    assert x["inputSchema"]=={"type":"object","properties":{},"additionalProperties":False}
                    assert x["annotations"]["readOnlyHint"] and not x["annotations"]["destructiveHint"] and not x["annotations"]["openWorldHint"]
                identity=call(5,"altra_model_identity")
                assert identity["sha256"]==SHA and identity["bytes"]==cap and identity["tensor_count"]==len(ts) and identity["metadata_count"]==len(md) and identity["gguf_version"]==3 and identity["alignment"]==32
                assert identity["family_candidate"]=="tinystories-llama-reference" and not identity["model_loaded"] and not identity["runtime_validated"]
                setup=call(6,"altra_setup_check")
                assert setup["scope"]==scope and setup["model_byte_cap"]==cap and setup["owner_approval"]=="explicit-launch-arguments" and setup["transport"]=="stdio"
                assert all(not setup[k] for k in ("network_access","write_access","arbitrary_code_execution","dynamic_path_selection","inference_allowed","setup_mutation_allowed","async_cancellation"))
                if scope=="model-and-runtime":
                    runtime=call(7,"altra_runtime_identity");assert runtime["binary_sha256"]==digest(binary) and runtime["paths_redacted"] and not runtime["inference_active"]
                else:req(7,"tools/call",{"name":"altra_runtime_identity","arguments":{}},err=-32602)
                req(8,"tools/call",{"name":"altra_model_identity","arguments":{"path":"/etc/passwd"}},err=-32602)
                req(9,"tools/call",{"name":"execute","arguments":{}},err=-32602)
                req(10,"resources/list",err=-32601)
                req(11,"tools/list",{"cursor":"other"},err=-32602)
                req(12,"initialize",dict(protocolVersion="2025-06-18",capabilities={},clientInfo={"name":"x","version":"x"}),err=-32600)
                notify("notifications/cancelled",{"requestId":5,"reason":"late notification"})
                # Notifications don't emit response; next ping must be next frame.
                assert req("line\nquoted","ping")=={}
                send(b"{broken\n");assert receive()["error"]["code"]==-32700;refusals+=1
                send(b'{"jsonrpc":"2.0","id":1,"id":2,"method":"ping"}\n');assert receive()["error"]["code"]==-32600;refusals+=1
                send(b'{"jsonrpc":"2.0","id":null,"method":"ping"}\n');assert receive()["error"]["code"]==-32600;refusals+=1
                send(b" "*65537+b"\n");assert receive()["error"]["code"]==-32700;refusals+=1
                req(4,"ping",err=-32600)
                assert req(13,"ping")=={}
                # Files are not created/modified by service. Mutate only our own
                # disposable model path; subsequent identity reports stale as error.
                assert digest(copy)==SHA
                with copy.open("ab") as f:f.write(b"x")
                stale=call(14,"altra_model_identity",is_error=True);assert stale["error"]=="owner-scoped-model-changed";refusals+=1
                with copy.open("r+b") as f:f.truncate(cap)
                assert digest(copy)==SHA
                if scope=="model":
                    # 16 unique prior IDs; 240 additional bring the exact cap to 256.
                    for i in range(100,340):assert req(i,"ping")=={}
                    req(340,"ping",err=-32600)
                p.stdin.close();p.wait(timeout=10);assert p.returncode==0 and not p.stdout.read()
                assert b"must-not-leak" not in p.stderr.read()
                scopes.append(dict(scope=scope,tools=sorted(names),real_model_identity=identity["sha256"],stale_model_refused=True,clean_eof=True))
            finally:
                if p.poll() is None:p.kill();p.wait()
        assert {x.name for x in d.iterdir()}=={copy.name,sym.name}
    assert digest(model)==SHA
    return dict(schema=1,binary_sha256=digest(binary),model_sha256=SHA,protocol="2025-06-18",transport="stdio",scopes=scopes,valid_jsonrpc_lines=total,refusals=refusals,notifications_no_reply=notifications,owner_launch_scope_enforced=True,unknown_methods_and_path_injection_refused=True,model_unchanged=True,network_side_effects=False,arbitrary_code=False,async_cancellation=False,actual_agent_host_qualified=False)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("altra","model","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();r=verify(a.altra.resolve(),a.model.resolve());a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r))

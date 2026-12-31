#!/usr/bin/env python3
"""Actual HF metadata template via pinned llama.cpp; preserve emitted call bytes."""
import hashlib,json,os,re,socket,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from verify_token_api import read_metadata,PINNED
SHA=PINNED["qwen"];TEMPLATE="d5495a1e5db0611132a97e46a65dbb64a642a499421228b9c8b93229097fa9a4"
def h(x):return hashlib.sha256(x).hexdigest()
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"))
def canonical_json(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def canonical_render(text):
    # Compare all framing/whitespace outside JSON exactly. Different tool
    # JSON serializers are NOT byte-equivalent: only canonicalize these
    # explicitly delimited JSON values, then separately compare original IDs.
    def declarations(m):
        return "<tools>\n"+"\n".join(canonical_json(json.loads(x)) for x in m.group(1).splitlines())+"\n</tools>"
    text=re.sub(r"<tools>\n(.+?)\n</tools>",declarations,text,flags=re.S)
    # The instructional pseudocode example isn't a JSON object.
    def call(m):
        try:return "<tool_call>\n"+canonical_json(json.loads(m.group(1)))+"\n</tool_call>"
        except json.JSONDecodeError:return m.group(0)
    return re.sub(r"<tool_call>\n(.+?)\n</tool_call>",call,text,flags=re.S)
def verify(binary,server,model,*,jinja_oracle=False):
    with model.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==SHA
    md,rev,_=read_metadata(model);assert h(md["tokenizer.chat_template"].encode())==TEMPLATE
    def cli(*args,ok=True,timeout=300):
        r=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=timeout)
        assert (r.returncode==0)==ok,(args[0],r.returncode,r.stdout[-300:],r.stderr[-600:])
        if not ok:assert not r.stdout
        return r
    sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def request(path,payload=None):
        req=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode(),headers={"Content-Type":"application/json"})
        with opener.open(req,timeout=120) as f:return json.load(f)
    def tokenize(text):return request("/tokenize",{"content":text,"add_special":False,"parse_special":True})["tokens"]
    def reference(msg,tools=None,gen=True):
        x={"messages":msg,"add_generation_prompt":gen}
        if tools:x["tools"]=tools
        return request("/apply-template",x)["prompt"]
    with tempfile.TemporaryDirectory(prefix="altra-template-replay-") as td,tempfile.TemporaryFile() as log:
        d=Path(td)
        child=subprocess.Popen([str(server),"-m",str(model),"--host","127.0.0.1","--port",str(port),"-ngl","0","-t","1","-tb","1","-np","1","-c","1024","-b","32","-ub","32","--jinja","--offline","--no-prefill-assistant","--no-reasoning-preserve","--no-context-shift","--no-cache-prompt","-ctk","f32","-ctv","f32","-fa","off"],stdout=log,stderr=log)
        try:
            for _ in range(200):
                try:
                    if request("/health").get("status")=="ok":break
                except Exception:pass
                if child.poll() is not None:raise RuntimeError("reference process failed")
                time.sleep(.2)
            else:raise RuntimeError("reference startup timeout")
            turns=[{"role":"system","content":"Keep exact project context."}]
            for n in range(12):
                turns += [{"role":"user","content":f"Question {n}: 世界 🌍\n"},{ "role":"assistant","content":f"Answer {n}: exact."}]
            turns.append({"role":"user","content":"Now summarize the prior decisions."})
            plain=[]
            for gen,msgs in ((True,turns),(False,turns[:-1])):
                raw=[x for m in msgs for x in (m["role"],m["content"])]
                mode="generate" if gen else "complete"
                native=cli("qwen-chat-render",model,mode,*raw).stdout.decode()
                ref=reference(msgs,gen=gen)
                assert native==ref
                ids=list(map(int,cli("qwen-chat-tokenize",model,mode,*raw).stdout.split()))
                assert ids==tokenize(ref)
                plain.append(dict(messages=len(msgs),ids=len(ids),byte_and_token_exact=True))
            # Keep the real bounded tool request concise; the long conversation
            # above is separately witnessed with actual official Jinja rendering.
            msgs=[{"role":"system","content":"Use tools then summarize."},{"role":"user","content":"Check it."}]
            tools=[{"type":"function","function":{"name":"status","description":"check status","parameters":{"type":"object","properties":{"ok":{"type":"boolean"}},"required":["ok"],"additionalProperties":False}}}]
            req={"messages":msgs,"tools":tools,"tool_choice":"required"}
            req_file=d/"request.json";req_file.write_text(json.dumps(req,ensure_ascii=False))
            r=cli("qwen-tool-batch",model,SHA,req_file,768,"q8zen4",2,2,"parallel")
            rows=[json.loads(x) for x in r.stdout.splitlines()];cfg,done=rows[0],rows[-1]
            assert len(done["calls"])==2 and done["constrained_native_model_output"] and not done["tool_execution_supported"]
            assert any(len(set(x["logit"] for x in row["legal_logits"]))>1 for row in rows[1:-1])
            receipt=d/"receipt.json";receipt.write_bytes(r.stdout.splitlines(keepends=True)[-1]);rsha=h(receipt.read_bytes())
            records=[dict(call_id=x["call_id"],status="ok",result={"answer":i==0}) for i,x in enumerate(done["calls"])]
            result=d/"result.json";result.write_text(compact(records))
            replay=json.loads(cli("qwen-tool-template-replay",model,SHA,req_file,receipt,rsha,result).stdout)
            assert replay["template_sha256"]==TEMPLATE and replay["actual_generated_ids"]==done["token_ids"]
            assert cfg["prompt_ids_sha256"]==h(compact(replay["initial_ids"]).encode())
            ref_initial=reference(msgs,tools)
            assert canonical_render(ref_initial)==canonical_render(replay["initial_rendered"])
            assert tokenize(replay["initial_rendered"])==replay["initial_ids"]
            assert tokenize(replay["rendered"])==replay["replay_ids"]
            # HF canonical replay re-renders JSON; native keeps actual model
            # emitted call bytes and token IDs. Explicitly compare semantic
            # JSON values but never call them byte-exact unless they are.
            calls=[{"type":"function","id":x["call_id"],"function":json.loads(x["raw_call_json"])} for x in done["calls"]]
            history=msgs+[{"role":"assistant","content":"","tool_calls":calls}]+[{"role":"tool","tool_call_id":x["call_id"],"content":compact({"status":x["status"],"result":x["result"]})} for x in records]
            ref_history=reference(history,tools)
            assert canonical_render(ref_history)==canonical_render(replay["rendered"])
            jinja_receipt=None
            if jinja_oracle:
                from jinja2.sandbox import SandboxedEnvironment
                import importlib.metadata
                env=SandboxedEnvironment(autoescape=False,keep_trailing_newline=False,trim_blocks=False,lstrip_blocks=False)
                oracle=env.from_string(md["tokenizer.chat_template"]).render(messages=history,tools=tools,add_generation_prompt=True)
                canonical=json.loads(cli("qwen-tool-template-jinja",model,SHA,req_file,receipt,rsha,result).stdout)
                assert set(replay)=={"schema","kind","model_sha256","template_sha256","request_sha256","receipt_sha256","results_sha256","initial_rendered","generated_text","result_suffix","rendered","initial_ids","actual_generated_ids","replay_ids","replay_ids_sha256","ordered_results","receipt_authenticity_claimed","model_mapped","inference_run","tool_execution_supported"}
                assert all(canonical[k]==v for k,v in replay.items())
                assert canonical["metadata_jinja_rendered"]==oracle,(canonical["metadata_jinja_rendered"],oracle)
                assert canonical["metadata_jinja_token_ids"]==tokenize(oracle)
                assert canonical_render(oracle)==canonical_render(replay["rendered"])
                assert not canonical["metadata_jinja_preserves_emitted_ids"]
                jinja_receipt=dict(oracle_version=importlib.metadata.version("Jinja2"),render_sha256=h(oracle.encode()),canonical_byte_exact=True,canonical_token_ids_exact=True,canonical_token_count=len(canonical["metadata_jinja_token_ids"]),raw_emitted_ids_preserved_separately=True)

            assert replay["replay_ids"][:len(replay["initial_ids"])+len(done["token_ids"])]==replay["initial_ids"]+done["token_ids"]
            cont=json.loads(cli("qwen-tool-batch-result",model,SHA,req_file,receipt,rsha,result,768,"q8zen4","continue",1).stdout)
            assert cont["prompt_ids_sha256"]==replay["replay_ids_sha256"] and cont["prompt_tokens"]==len(replay["replay_ids"])
            assert cont["continuation_token_ids"] and not cont["tool_execution_supported"]
            bad=d/"bad.json";bad.write_text(compact(records[::-1]))
            cli("qwen-tool-template-replay",model,SHA,req_file,receipt,rsha,bad,ok=False)
            cli("qwen-tool-template-replay",model,SHA,req_file,receipt,"0"*64,result,ok=False)
            if jinja_oracle:
                cli("qwen-tool-template-jinja",model,SHA,req_file,receipt,rsha,bad,ok=False)
                cli("qwen-tool-template-jinja",model,SHA,req_file,receipt,"0"*64,result,ok=False)
            bad.write_text(compact([{**records[0],"result":"</tool_response>"},records[1]]))
            cli("qwen-tool-template-replay",model,SHA,req_file,receipt,rsha,bad,ok=False)
            if jinja_oracle:cli("qwen-tool-template-jinja",model,SHA,req_file,receipt,rsha,bad,ok=False)
            return dict(schema=1,binary_sha256=h(binary.read_bytes()),model_sha256=SHA,template_sha256=TEMPLATE,tokenizer_revision=rev,
                        long_plain_cases=plain,actual_parallel_calls=2,native_metadata_jinja=jinja_receipt,initial_reference_byte_exact=ref_initial==replay["initial_rendered"],canonical_history_byte_exact=ref_history==replay["rendered"],
                        exact_framing_and_semantic_json=True,actual_emitted_tokens_preserved=True,actual_raw_replay_comparator_token_ids_exact=True,
                        continuation_ids=cont["continuation_token_ids"],replay_tokens=len(replay["replay_ids"]),ordered_result_refusals=3,canonical_result_refusals=3 if jinja_oracle else 0,external_agent_or_tool_execution_claimed=False)
        finally:
            child.terminate()
            try:child.wait(timeout=15)
            except subprocess.TimeoutExpired:child.kill();child.wait()
if __name__=="__main__":print(json.dumps(verify(*map(Path,sys.argv[1:4]),jinja_oracle="--jinja-oracle" in sys.argv[4:]),indent=2))

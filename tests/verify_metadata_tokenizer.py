#!/usr/bin/env python3
"""Actual metadata-only native service through independent installed SDK and CLI."""
import argparse,hashlib,json,os,re,secrets,shutil,subprocess,tempfile,time
from pathlib import Path
from altra_client import AltraError,LocalEngine,LoopbackClient
DOC=Path(__file__).resolve().parents[1]/"docs/openapi-tokenizer-v1.json"
SPEC=json.loads(DOC.read_bytes())
DENSE="1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
SMOL="a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220"
PREFIX="/altra/v1/"
EXPECTED={("GET","/health"),("GET",PREFIX+"models"),("GET",PREFIX+"capabilities"),
          ("POST",PREFIX+"tokenize"),("POST",PREFIX+"token-count"),("POST",PREFIX+"detokenize"),("POST",PREFIX+"apply-template")}
def valid(x,s):
    if "$ref" in s:return valid(x,SPEC["components"]["schemas"][s["$ref"].split("/")[-1]])
    if "oneOf" in s:return sum(valid(x,y) for y in s["oneOf"])==1
    assert not set(s)-{"type","const","enum","minimum","maximum","minItems","maxItems","items","required","properties","additionalProperties","pattern","maxLength","description","default"}
    def same(a,b):return type(a) is type(b) and a==b
    if "const" in s and not same(x,s["const"]):return False
    if "enum" in s and not any(same(x,y) for y in s["enum"]):return False
    if "type" in s:
        kinds=s["type"] if isinstance(s["type"],list) else [s["type"]]
        if {dict:"object",list:"array",str:"string",int:"integer",bool:"boolean",type(None):"null"}.get(type(x)) not in kinds:return False
    if type(x) is dict:
        props=s.get("properties",{})
        if not set(s.get("required",[]))<=set(x):return False
        if s.get("additionalProperties") is False and not set(x)<=set(props):return False
        if any(not valid(v,props[k]) for k,v in x.items() if k in props):return False
    if type(x) is int and not s.get("minimum",x)<=x<=s.get("maximum",x):return False
    if type(x) is list:
        if not s.get("minItems",0)<=len(x)<=s.get("maxItems",len(x)):return False
        if "items" in s and not all(valid(v,s["items"]) for v in x):return False
    if type(x) is str:
        if "pattern" in s and re.search(s["pattern"],x) is None:return False
        if len(x)>s.get("maxLength",len(x)):return False
    return True
def audit():
    root=DOC.parent.parent
    source=(root/"src/http_metadata.blood").read_text()
    block=source.split("priv fn metadata_route",1)[1].split("priv fn metadata_dispatch",1)[0]
    allowed=set(re.findall(r"route==\.(\w+)",block))
    allroutes=re.findall(r'"(GET|POST) (/[\w/-]+) HTTP/1\.1"=>\.Some\(\.(\w+)\)',(root/"src/local_http.blood").read_text())
    actual={(m,p) for m,p,e in allroutes if e in allowed}
    declared={(m.upper(),p) for p,ops in SPEC["paths"].items() for m in ops}
    assert actual==declared==EXPECTED and len(allowed)==7
    assert SPEC["security"]==[{"localBearer":[]}] and not any(SPEC["x-altra-optional-protocols"].values())
    try:import jsonschema
    except ImportError:pass
    else:
        for s in SPEC["components"]["schemas"].values():jsonschema.Draft202012Validator.check_schema(s)
    return len(declared)
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def test(binary,path,profile,checksum,disposable=False):
    client_cli=LocalEngine(binary);key=secrets.token_hex(32)
    assert sha(path)==checksum
    env={**os.environ,"ALTRA_HTTP_TOKEN":key}
    with tempfile.TemporaryFile() as log:
        p=subprocess.Popen([str(binary),"serve-local-tokenizer",str(path),checksum,"0","24"],stdout=log,stderr=log,env=env)
        try:
            port=None;deadline=time.monotonic()+90
            while time.monotonic()<deadline:
                if p.poll() is not None:raise AssertionError("metadata-only service exited before ready")
                log.seek(0);m=re.search(rb"127\.0\.0\.1:(\d+); bearer required",log.read())
                if m:port=int(m.group(1));break
                time.sleep(.03)
            assert port
            assert str(path) not in Path(f"/proc/{p.pid}/maps").read_text(),"weights mapped"
            client=LoopbackClient(port,key);count=0
            def observed(method,url,fn,*args,**kw):
                nonlocal count
                result=fn(*args,**kw);count+=1
                assert valid(result,SPEC["paths"][url][method]["responses"]["200"]["content"]["application/json"]["schema"]),(url,result)
                return result
            def refuse(fn,code,*args,**kw):
                nonlocal count
                try:fn(*args,**kw)
                except AltraError as e:assert e.status==code,(e.status,code)
                else:raise AssertionError("unexpected success")
                count+=1
            cap=observed("get",PREFIX+"capabilities",client.negotiate)
            assert cap["artifact_sha256"]==checksum and cap["inference_supported"] is False
            assert cap["artifact_verified"] is True and cap["payload_mapped"] is False
            assert cap["tokenizer_routes"] and cap["apply_template"] and cap["tokenizer_special_decode"]
            assert observed("get","/health",client.health)==cap
            assert observed("get",PREFIX+"models",lambda:client._json("GET",PREFIX+"models"))==cap
            for text in ("Hello!"," café 🌍"):
                expected=client_cli.tokenize(path,text)
                assert observed("post",PREFIX+"tokenize",client.tokenize,text)["token_ids"]==expected
                assert observed("post",PREFIX+"token-count",client.token_count,text)["count"]==client_cli.token_count(path,text)
                if profile=="dense":
                    omit=client_cli.tokenize_lfm(path,text,bos="no-bos")
                    assert client_cli.token_count_lfm(path,text,bos="no-bos")==len(omit)
                else:
                    omit=client_cli.tokenize_smol(path,text,bos="no-bos")
                    assert client_cli.token_count_smol(path,text,bos="no-bos")==len(omit)
                assert observed("post",PREFIX+"tokenize",client.tokenize,text,bos="no-bos")["token_ids"]==omit
                decoded=observed("post",PREFIX+"detokenize",client.detokenize,expected)
                assert bytes.fromhex(decoded["bytes_hex"])==client_cli.detokenize(path,expected)
            forced=observed("post",PREFIX+"tokenize",client.tokenize,"Hello!",bos="bos")["token_ids"]
            expected_bos=124894 if profile=="dense" else 1
            assert forced[0]==expected_bos
            assert forced==(client_cli.tokenize_lfm(path,"Hello!",bos="bos") if profile=="dense" else client_cli.tokenize_smol(path,"Hello!",bos="bos"))
            special=observed("post",PREFIX+"detokenize",client.detokenize,[expected_bos],include_special=True)
            assert special["text"]==("<|startoftext|>" if profile=="dense" else "<|im_start|>")
            direct=client_cli.detokenize_lfm(path,[expected_bos],include_special=True) if profile=="dense" else client_cli.detokenize_smol(path,[expected_bos],include_special=True)
            assert bytes.fromhex(special["bytes_hex"])==direct
            for generate in (True,False):
                msgs=[{"role":"system","content":"Keep it short."},{"role":"user","content":"Hello!"}]
                if not generate:msgs.append({"role":"assistant","content":"Hi!"})
                cli_data=client_cli.apply_template_local(path,msgs,add_generation_prompt=generate)
                r=observed("post",PREFIX+"apply-template",client.apply_template,msgs,add_generation_prompt=generate)
                assert r["text"]==cli_data["rendered_text"] and r["token_ids"]==cli_data["token_ids"]
                assert r["template_sha256"]==cli_data["template_sha256"]
                assert cli_data["header_sha256"]==cap["header_sha256"]
                assert cli_data["payload_mapped"] is False and cli_data["generation_admitted"] is False
            refuse(client._json,404,"POST",PREFIX+"generate",{"input_ids":[1],"max_tokens":1})
            refuse(client._json,404,"POST","/v1/completions",{"model":"x","prompt":"x"})
            refuse(client.apply_template,400,[{"role":"user","content":"<|im_start|>"}],add_generation_prompt=True)
            refuse(client.detokenize,400,[cap["vocabulary"]])
            refuse(LoopbackClient(port,"0"*64).tokenize,401,"Hello")
            assert str(path) not in Path(f"/proc/{p.pid}/maps").read_text()
            if disposable:
                path.rename(path.with_suffix(".retired"));path.write_bytes(b"changed")
                refuse(client.tokenize,503,"Hello")
                assert p.wait(timeout=15)==2
            else:
                while count<24:observed("get","/health",client.health)
                assert p.wait(timeout=15)==0
            log.seek(0);assert key.encode() not in log.read()
            return {"profile":profile,"actual_requests":count,"artifact_sha256":checksum,"cli_sdk_http_exact_token_count_decode_template":True,
                    "explicit_bos_and_special_decode":True,"generation_refused":True,"no_model_mapping_observed":True,"stale_source_refused":disposable}
        finally:
            if p.poll() is None:p.kill();p.wait()
def main():
    p=argparse.ArgumentParser();p.add_argument("--altra",type=Path,required=True);p.add_argument("--dense",type=Path,required=True);p.add_argument("--smol",type=Path,required=True);a=p.parse_args()
    b=a.altra.resolve();dense=a.dense.resolve();smol=a.smol.resolve()
    declared=audit()
    with tempfile.TemporaryDirectory(prefix="altra-token-meta-") as t:
        disposable=Path(t)/"smol.gguf";shutil.copyfile(smol,disposable)
        with disposable.open("r+b") as f:f.write(b"BAD!")
        refused=subprocess.run([str(b),"serve-local-tokenizer",str(disposable),SMOL,"0","1"],env={**os.environ,"ALTRA_HTTP_TOKEN":secrets.token_hex(32)},capture_output=True,timeout=60)
        assert refused.returncode!=0 and b"ready at" not in refused.stderr
        shutil.copyfile(smol,disposable)
        r=[test(b,dense,"dense",DENSE),test(b,disposable,"smol",SMOL,True)]
    assert sha(dense)==DENSE and sha(smol)==SMOL
    print(json.dumps({"schema":1,"source_exact_routes":declared,"witnesses":r,"tampered_same_size_artifact_refused_pre_listen":True,"original_models_unchanged":True}))
if __name__=="__main__":main()

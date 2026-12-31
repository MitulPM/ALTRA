#!/usr/bin/env python3
"""Exact pinned Qwen tool template/strict refusal, no execution or fake qualification."""
import argparse, hashlib, json, subprocess, tempfile, copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
R=json.loads((ROOT/"docs/evidence/sprint-34-tool-native-negative.json").read_text())
def verify(binary,qwen,lfm):
    for f,sha in ((qwen,R["model_sha256"]),(lfm,R["lfm_attempt"]["model_sha256"])):
        with f.open("rb") as stream:assert hashlib.file_digest(stream,"sha256").hexdigest()==sha
    def cli(*args,ok=True):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,timeout=180)
        assert (p.returncode==0)==ok,(p.returncode,p.stderr[:1000],p.stdout[:1000])
        return p.stdout
    q=json.loads(cli("tool-capabilities",qwen));l=json.loads(cli("tool-capabilities",lfm))
    assert q["native_template_tools_branch"] and l["native_template_tools_branch"]
    assert q["native_tool_format"]=="qwen-xml-json" and l["native_tool_format"]=="lfm-pythonic-list"
    assert q["template_sha256"]==R["qwen_template_sha256"] and l["template_sha256"]==R["lfm_template_sha256"]
    for x in (q,l):
        assert x["metadata_only"] and not x["artifact_payload_verified"] and not x["tool_generation_qualified"] and not x["tool_execution_supported"]
    with tempfile.TemporaryDirectory() as root:
        file=Path(root)/"typed-request.json"
        def save(obj):file.write_text(json.dumps(obj))
        strict=R["qwen_strict_clarification"]
        receipts=[]
        for case in strict:
            obj={k:v for k,v in case["request"].items() if k!="add_generation_prompt"};obj["tool_choice"]="auto"
            save(obj)
            prep=json.loads(cli("qwen-tool-prepare",qwen,file))
            assert prep["rendered"]==case["render"],(prep["rendered"],case["render"])
            assert prep["input_ids"]==case["prompt_ids"],(prep["input_ids"],case["prompt_ids"])
            assert prep["prompt_tokens"]==len(case["prompt_ids"]) and not prep["inference_run"]
            # Actual previously observed output, not an invented call. No repair.
            assert b""==cli("qwen-tool-validate",qwen,file,*case["native_ids"],ok=False)
            receipts.append(case["native_ids"])
        obj={k:v for k,v in strict[0]["request"].items() if k!="add_generation_prompt"};obj["tool_choice"]="auto"
        save(obj)
        # Synthetic positive parser unit, never model-generation proof.
        valid='\n{"name":"calculator","arguments":{"a":2,"b":3}}\n'
        tokens=list(map(int,cli("qwen-tokenize",qwen,"no-bos",valid).split()))
        synthetic=json.loads(cli("qwen-tool-validate",qwen,file,151657,*tokens,151658,151645))
        assert synthetic["validated_only"] and not synthetic["model_output_proven"] and not synthetic["tool_generation_qualified"]
        assert synthetic["tool_name"]=="calculator"
        for invalid in ['{"name":"other","arguments":{"a":2,"b":3}}','{"name":"calculator","arguments":{"a":true,"b":3}}','{"name":"calculator","arguments":{"a":2}}','{"name":"calculator","arguments":{"a":2,"b":3,"extra":4}}']:
            bad=list(map(int,cli("qwen-tokenize",qwen,"no-bos",invalid).split()))
            cli("qwen-tool-validate",qwen,file,151657,*bad,151658,151645,ok=False)
        # Native exact choice filters the only visible declared function.
        other=copy.deepcopy(obj["tools"][0]);other["function"]["name"]="other"
        named=copy.deepcopy(obj);named["tools"].append(other);named["tool_choice"]={"type":"function","function":{"name":"calculator"}}
        save(named);one=json.loads(cli("qwen-tool-prepare",qwen,file));assert '"name": "calculator"' in one["rendered"] and '"name": "other"' not in one["rendered"]
        none=copy.deepcopy(obj);none["tool_choice"]="none";save(none)
        plain=json.loads(cli("qwen-tool-prepare",qwen,file));args=[part for m in obj["messages"] for part in (m["role"],m["content"])]
        assert plain["rendered"].encode()==cli("qwen-chat-render",qwen,"generate",*args)
        assert plain["input_ids"]==list(map(int,cli("qwen-chat-tokenize",qwen,"generate",*args).split()))
        cli("qwen-tool-validate",qwen,file,151657,*tokens,151658,151645,ok=False)
        for mutation in ("wrong_type","additional","duplicate","unknown_choice"):
            bad=copy.deepcopy(obj)
            if mutation=="wrong_type":bad["tools"][0]["function"]["parameters"]["properties"]["a"]["type"]="array"
            if mutation=="additional":bad["tools"][0]["function"]["parameters"]["additionalProperties"]=True
            if mutation=="duplicate":bad["tools"].append(bad["tools"][0])
            if mutation=="unknown_choice":bad["tool_choice"]={"type":"function","function":{"name":"unlisted"}}
            save(bad);cli("qwen-tool-prepare",qwen,file,ok=False)
        # HTTP/CLI ordinary plain-chat tools remain refused; this command never runs a model.
    return {"schema":1,"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),"qwen_lfm_metadata_native_tool_formats":True,"qwen_exact_comparator_render_and_ids":len(receipts),"actual_negative_model_outputs_strictly_refused":len(receipts),"synthetic_parser_positive_only":True,"tool_choice_exact_named_none_auto":True,"strict_schema_and_argument_refusals":True,"tool_generation_qualified":False,"tools_executed":0}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--altra",type=Path,required=True);p.add_argument("--qwen",type=Path,required=True);p.add_argument("--lfm",type=Path,required=True)
    a=p.parse_args();print(json.dumps(verify(a.altra.resolve(),a.qwen.resolve(),a.lfm.resolve()),sort_keys=True))

#!/usr/bin/env python3
"""Independent actual artifact metadata + pinned llama.cpp ordinary vectors."""
import ast,hashlib,json,struct,subprocess,sys
from pathlib import Path
from verify_token_api import read_metadata,PINNED
PINNED={**PINNED,"coder":"e1a77721fa97d412f121878223eec81fb4ae6f271e18f922d746711f67b344d1"}
def verify(binary,comparator,models):
    records=[]
    for name,path in models:
        with path.open("rb") as f:identity=hashlib.file_digest(f,"sha256").hexdigest()
        assert identity==PINNED[name]
        m,rev,_=read_metadata(path);tokens=m["tokenizer.ggml.tokens"];types=[struct.unpack("<i",x)[0] for x in m["tokenizer.ggml.token_type"]]
        def u(k):
            v=m.get("tokenizer.ggml."+k)
            if v is None:return None
            n=int.from_bytes(v,"little")
            return None if n==4294967295 else n
        bos,eos,pad,unk=[u(x) for x in ("bos_token_id","eos_token_id","padding_token_id","unknown_token_id")]
        default=bool(u("add_bos_token")) if u("add_bos_token") is not None else name in ("tiny","lfm")
        inventory=[dict(id=i,type=kind,literal=tokens[i]) for i,kind in enumerate(types) if kind not in (1,6)]
        def named(*names):
            return next((x["id"] for x in inventory if x["literal"] in names),None)
        def native(action,*args,ok=True,revision=rev):
            p=subprocess.run([str(binary),"tokenizer-special-policy",str(path),revision,action,*map(str,args)],capture_output=True,timeout=90)
            assert (p.returncode==0)==ok,(name,action,args[:3],p.returncode,p.stdout[:300],p.stderr[:400])
            if not ok:assert not p.stdout;return
            d=json.loads(p.stdout)
            assert d["tokenizer_revision_sha256"]==rev and not d["model_payload_verified"] and not d["model_loaded"]
            return d["result"]
        d=native("describe")
        assert d["special_tokens"]==inventory
        assert [d[k] for k in ("bos_id","eos_id","padding_id","unknown_id")]==[bos,eos,pad,unk]
        roles={"end_of_text_id":("<|endoftext|>",),"end_of_turn_id":("<|im_end|>",),"chat_start_id":("<|im_start|>",),"fim_prefix_id":("<|fim_prefix|>","<|fim_pre|>"),"fim_middle_id":("<|fim_middle|>","<|fim_mid|>"),"fim_suffix_id":("<|fim_suffix|>","<|fim_suf|>"),"fim_pad_id":("<|fim_pad|>",)}
        for k,v in roles.items():assert d[k]==named(*v)
        assert d["default_bos"]==default and not d["default_eos"] and not d["default_padding"]
        # One actual ordinary reference vector, with and without automatic BOS.
        # Exclude literal controls in comparator: native explicitly refuses.
        text="Hello, world!"
        ids={}
        for policy in ("model","bos","no-bos"):
            row=native("encode",policy,text)
            ids[policy]=row["token_ids"]
            added=policy=="bos" or policy=="model" and default
            assert row["effective_bos"]==added
            assert all(types[t] in (1,6) for t in ids[policy][int(added):])
            if added:assert ids[policy][0]==bos
            assert not row["added_eos"] and not row["added_padding"]
        assert ids["bos"]==[bos]+ids["no-bos"]
        assert ids["model"]==ids["bos" if default else "no-bos"]
        for policy in ("model","no-bos"):
            cmd=[str(comparator),"-m",str(path),"--offline","--ids","--no-parse-special","-p",text]
            if policy=="no-bos":cmd+=["--no-bos"]
            p=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
            assert p.returncode==0,(name,p.stderr[-500:])
            expected=ast.literal_eval(p.stdout.strip());assert expected==ids[policy],(name,policy,expected,ids[policy])
        for policy in ("model","bos","no-bos"):
            e=native("encode",policy,"")
            assert e["token_ids"]==([bos] if e["effective_bos"] else [])
        # Every exact nonordinary ID included literally or explicitly skipped.
        allids=[x["id"] for x in inventory]
        ordinary=ids["no-bos"]
        args=[*ordinary,*allids,*ordinary]
        include=native("decode","include",*args);skip=native("decode","skip",*args)
        ordinary_bytes=bytes.fromhex(native("decode","include",*ordinary)["bytes_hex"])
        assert bytes.fromhex(include["bytes_hex"])==ordinary_bytes+"".join(x["literal"] for x in inventory).encode()+ordinary_bytes
        assert bytes.fromhex(skip["bytes_hex"])==ordinary_bytes*2
        assert include["special_ids"]==skip["special_ids"]==allids and not include["skipped_special_ids"] and skip["skipped_special_ids"]==allids
        rejected=[]
        # Cover all high-value roles and representative ordinary/control/unused special literals.
        sample=sorted({bos,eos,*[x for x in (pad,unk,*[named(*v) for v in roles.values()]) if x is not None],allids[0],allids[-1]})
        for i in sample:
            native("encode","no-bos","before "+tokens[i]+" after",ok=False);rejected.append(i)
        native("describe",revision="0"*64,ok=False);native("decode","include",len(tokens),ok=False)
        native("encode","unknown",text,ok=False);native("decode","unknown",bos,ok=False)
        records.append(dict(model=name,model_sha256=identity,tokenizer_revision=rev,special_ids=len(allids),literal_refusals=rejected,comparator_exact_vectors=2,policy_modes=3,empty_modes=3,include_skip_exact=True,roles={k:d[k] for k in roles},revision_refused=True))
    return dict(schema=1,actual_profiles=records,all_qualified_profiles_exercised=len(records)==5)
if __name__=="__main__":
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2]),[(name,Path(path)) for name,path in (x.split("=",1) for x in sys.argv[3:])]),indent=2))

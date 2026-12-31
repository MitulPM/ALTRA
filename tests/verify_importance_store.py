#!/usr/bin/env python3
"""Real Tiny local representative snippet calibration, independent raw moments, merge and reuse."""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
from verify_iq_model import activation_moments,importance
from verify_whole_model_quantization import TINY,sha,read,decoder,encoder,independent_logits,C,np
from verify_gguf_defensive_admission import parse
MAGIC="ALTRA_IMATRIX_V1:llama-scalar-ffn-down-squared-sum"
TEXTS=["Once upon a time, a little girl lived in a small house.","The boy found a red ball. He smiled and ran outside.","A cat sat by the door, waiting for its friend."]
def verify(binary,tiny,reference,reference_sha):
    assert sha(tiny)==TINY and sha(reference)==reference_sha
    lib=C.CDLL(str(reference));raw=tiny.read_bytes();md,ts,_,_,base,_=parse(raw)
    W={n:decoder(lib,c,dims,read(raw,ts,base,n)) for n,(dims,c,_) in ts.items()}
    roles=[f"blk.{i}.ffn_down.weight" for i in range(6)]
    def call(*args,ok=True):
        p=subprocess.run([str(binary),*map(str,args)],capture_output=True,text=True,timeout=180)
        if ok:assert p.returncode==0,(args[0],p.returncode,p.stderr[-500:],p.stdout[-200:])
        else:assert p.returncode!=0 and not p.stdout,(args[0],p.returncode,p.stdout[:100],p.stderr[-500:])
        return p.stdout
    def j(*args,ok=True):
        s=call(*args,ok=ok);return json.loads(s) if ok else None
    def inspect(path):
        rows=path.read_text().splitlines();assert rows[0]==MAGIC and rows[1]==TINY and rows[2:4]==["6","768"]
        n=int(rows[4]);assert len(rows)==6+n
        members=[(x.split(":")[0],int(x.split(":")[1])) for x in rows[5:5+n]]
        values=np.frombuffer(bytes.fromhex(rows[-1]),dtype="<f8").reshape(6,768)
        assert np.isfinite(values).all() and (values>=0).all()
        return members,values
    with tempfile.TemporaryDirectory(prefix="altra-imatrix-store-") as tmp:
        d=Path(tmp);d.chmod(0o700)
        files=[];counts=[];members=[];total=np.zeros((6,768),np.float64);native_sums=[]
        for i,text in enumerate(TEXTS):
            ids=list(map(int,call("tokenize-model",tiny,text).split()));assert 1<=len(ids)<=128
            counts.append(len(ids));expected=activation_moments(W,ids)*len(ids);total+=expected
            member=(hashlib.sha256(struct.pack("<"+"I"*len(ids),*ids)).hexdigest(),len(ids));members.append(member)
            p=d/f"{i}.altra-imatrix";files.append(p)
            receipt=j("importance-save",tiny,TINY,p,*ids)
            assert receipt["matrix_sha256"]==sha(p) and receipt["samples"]==len(ids) and receipt["durable"] and receipt["temp_clean"] and not receipt["raw_prompt_persisted"]
            assert p.stat().st_mode&0o777==0o600
            ms,values=inspect(p);assert ms==[member]
            assert np.allclose(values,expected,rtol=.003,atol=.0003),float(np.max(np.abs(values-expected)))
            native_sums.append(values.copy())
        ab=d/"ab.altra-imatrix";abc=d/"abc.altra-imatrix";ab2=d/"ab2.altra-imatrix"
        a,b,c=files
        j("importance-merge",ab,a,sha(a),b,sha(b));j("importance-merge",ab2,a,sha(a),b,sha(b));assert ab.read_bytes()==ab2.read_bytes()
        mr=j("importance-merge",abc,ab,sha(ab),c,sha(c));assert mr["samples"]==sum(counts) and mr["sequences"]==3 and mr["matrix_sha256"]==sha(abc)
        got,merged=inspect(abc);assert got==members
        assert np.array_equal(merged,(native_sums[0]+native_sums[1])+native_sums[2])
        assert np.allclose(merged,total,rtol=.003,atol=.0003)
        profile=j("importance-show",abc,sha(abc));weights=np.array(profile["weight_f32_bits"],dtype="<u4").view("<f4").reshape(6,768)
        expect=np.stack([importance(m) for m in total/sum(counts)])
        assert np.allclose(weights,expect,rtol=.003,atol=.0003)
        assert profile["samples"]==sum(counts) and profile["calibration_matrix_sha256"]==sha(abc) and "calibration_ids_sha256" not in profile
        assert profile["importance_sha256"]==hashlib.sha256(weights.tobytes()).hexdigest()
        strong=sorted(range(6),key=lambda i:(-total[i].mean(),i))[:2];assert profile["strong_q6_layers"]==strong
        model=d/"calibrated.gguf"
        conv=j("quantize-importance-matrix",tiny,model,TINY,"allow-lossy",abc,sha(abc))
        assert conv["input_sha256"]==TINY and conv["output_sha256"]==sha(model) and conv["importance_sha256"]==profile["importance_sha256"] and conv["calibration_matrix_sha256"]==sha(abc) and conv["samples"]==sum(counts)
        assert conv["changed_tensors"]==6 and conv["preserved_tensors"]==51 and conv["durable"] and not conv["quality_validated"] and not conv["origin_attestation"]
        dst=model.read_bytes();meta,dt,_,_,db,_=parse(dst);actual=W.copy()
        assert meta["altra.requant.calibration_matrix_sha256"][1][8:].decode()==sha(abc)
        assert "altra.requant.calibration_ids_sha256" not in meta
        improved=0;blocks=0
        for name,(dims,code,_) in ts.items():
            packed=read(dst,dt,db,name);target=dt[name][1];assert dt[name][0]==dims
            if name not in roles:assert target==code and packed==read(raw,ts,base,name);continue
            i=roles.index(name);assert target==(14 if i in strong else 12)
            actual[name]=decoder(lib,target,dims,packed)
            if i in strong:assert packed==encoder(lib,14,W[name]);continue
            baseline=decoder(lib,12,dims,encoder(lib,12,W[name]))
            src=W[name].astype(np.float64);w=weights[i].astype(np.float64)
            before=np.sum(((baseline.astype(np.float64)-src)**2*w).reshape(-1,256),axis=1)
            after=np.sum(((actual[name].astype(np.float64)-src)**2*w).reshape(-1,256),axis=1)
            assert np.all(after<=before+1e-10)
            improved+=int(np.sum(after<before-1e-12));blocks+=len(after)
        assert improved>0
        ids=[1,9038,2501];expected,expected_ids=independent_logits(actual,ids)
        values=np.array([float(x.split()[1]) for x in call("llama-score-ids",model,32,"scalar",*ids).splitlines()],np.float32)
        err=float(np.max(np.abs(expected-values)));assert values.shape==(32000,) and np.isfinite(values).all() and err<.003
        assert list(map(int,call("llama-run-ids",model,32,2,"scalar",*ids).split()))==expected_ids
        snapshot=[sha(p) for p in [a,b,c,ab,ab2,abc,model]]
        bad=d/"bad.altra-imatrix";badmodel=d/"bad.gguf";zero="0"*64
        checks=[
            ("importance-merge",bad,a,sha(a),a,sha(a)),
            ("importance-merge",bad,ab,sha(ab),a,sha(a)),
            ("importance-merge",ab,a,sha(a),b,sha(b)),
            ("importance-merge",bad,a,zero,b,sha(b)),
            ("importance-show",a,zero),
            ("importance-save",tiny,TINY,bad),
            ("importance-save",tiny,zero,bad,1),
            ("importance-save",tiny,TINY,bad,32000),
            ("quantize-importance-matrix",tiny,badmodel,TINY,"no",abc,sha(abc)),
            ("quantize-importance-matrix",tiny,badmodel,zero,"allow-lossy",abc,sha(abc)),
            ("quantize-importance-matrix",tiny,badmodel,TINY,"allow-lossy",abc,zero),
            ("quantize-importance-matrix",tiny,model,TINY,"allow-lossy",abc,sha(abc)),
        ]
        for args in checks:call(*args,ok=False)
        # Deliberate exact self-hashed malformed or incompatible records.
        lines=a.read_text().splitlines()
        variants=[("schema",["bad"]+lines[1:]),("mixed-source",[lines[0],zero]+lines[2:]),("zero-count",lines[:5]+[members[0][0]+":0"]+lines[6:]),("nonfinite",lines[:-1]+[struct.pack("<d",float("nan")).hex()+lines[-1][16:]]),("zero-moments",lines[:-1]+["0"*len(lines[-1])]),("truncation",lines[:-1]+[lines[-1][:-16]])]
        for name,ls in variants:
            p=d/f"{name}.altra-imatrix";p.write_text("\n".join(ls)+"\n");p.chmod(0o600)
            call("importance-merge",bad,a,sha(a),p,sha(p),ok=False)
        link=d/"link.altra-imatrix";link.symlink_to(a);call("importance-show",link,sha(a),ok=False)
        pub=d/"public";pub.mkdir(mode=0o755);call("importance-save",tiny,TINY,pub/"bad.altra-imatrix",1,ok=False)
        assert not bad.exists() and not badmodel.exists() and not list(pub.iterdir())
        assert snapshot==[sha(p) for p in [a,b,c,ab,ab2,abc,model]] and sha(tiny)==TINY
        return {"schema":1,"source_sha256":TINY,"reference_sha256":reference_sha,"sequences":3,"samples":sum(counts),"sequence_counts":counts,"matrix_sha256":sha(abc),"importance_sha256":profile["importance_sha256"],"actual_moment_columns":int(total.size),"independent_max_abs_moment_error":float(np.max(np.abs(merged-total))),"weighted_blocks":blocks,"improved_blocks":improved,"output_sha256":sha(model),"whole_model_logits":32000,"max_abs_logit_error":err,"ids":expected_ids,"refusals":len(checks)+len(variants)+2,"original_unchanged":True,"scope":"Actual local Tiny story snippets, native exact F64 sum moments and merge/reuse, independent numeric oracle; not representative held-out language quality, not external matrix attestation, no target bit optimizer."}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("altra","tiny","reference-library","output"):p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--reference-sha",required=True);a=p.parse_args();r=verify(a.altra.resolve(),a.tiny.resolve(),a.reference_library.resolve(),a.reference_sha);a.output.write_text(json.dumps(r,indent=2)+"\n");print(json.dumps(r,indent=2))

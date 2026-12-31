#!/usr/bin/env python3
"""Ordinary split model generation, strict recovery, and sparse 64-bit read witness."""
import argparse
import hashlib
import json
import os
import resource
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time

SHA="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6"
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--altra',type=Path,required=True);parser.add_argument('--tiny',type=Path,required=True);a=parser.parse_args()
    binary=a.altra.resolve(strict=True);tiny=a.tiny.resolve(strict=True);assert sha(tiny)==SHA
    def run(*args, fail=False):
        out=subprocess.run([str(binary),*[str(x) for x in args]],capture_output=True,text=True,timeout=120)
        assert (out.returncode!=0 if fail else out.returncode==0),(args,out.returncode,out.stdout[-1000:],out.stderr[-1000:])
        if fail: assert not out.stdout.strip(),out.stdout
        return out
    def run_json(*args):return json.loads(run(*args).stdout)
    def run_stage(part,stage,set_sha,budget,fail=False):
        return run('generate-split',part,stage,set_sha,budget,'--max-tokens','2','--context','16','--mode','scalar','--output','json','--ids','1','2',fail=fail)
    with tempfile.TemporaryDirectory(prefix='altra-split-generation-') as temp:
        d=Path(temp);parts=d/'parts';run('split-gguf',tiny,parts,16)
        members=sorted(parts.glob('*.gguf'));assert len(members)==4
        hashes=[sha(x) for x in members]
        identity=run_json('split-identity',members[2]);expected=hashlib.sha256(('ALTRA-SPLIT-SET-v1\n4\n'+''.join(f'{i+1}:{p.stat().st_size}:{hashes[i]}\n' for i,p in enumerate(members))).encode()).hexdigest()
        assert identity['ordered_set_sha256']==expected and [x['sha256'] for x in identity['parts']]==hashes
        size=tiny.stat().st_size
        # Ordinary loading does not silently convert a conventional shard.
        run('generate','--model',members[0],'--max-tokens','2','--context','16','--ids','1','2',fail=True)
        invalid=d/'invalid-flags';run('generate-split',members[0],invalid,expected,size,'--max-tokens','oops','--output','json','--ids','1',fail=True);assert not invalid.exists()
        direct=run_json('generate','--model',tiny,'--sha256',SHA,'--max-tokens','2','--context','16','--mode','scalar','--output','json','--ids','1','2')
        merged=d/'merged.gguf';run('merge-gguf',members[3],merged);assert sha(merged)==SHA
        direct_merged=run_json('generate','--model',merged,'--sha256',SHA,'--max-tokens','2','--context','16','--mode','scalar','--output','json','--ids','1','2')
        stage=d/'stage';first=run_stage(members[0],stage,expected,size);again=run_stage(members[3],stage,expected,size)
        # Compare output values independently of model/source path fields.
        def tokens(o):
            doc=json.loads(o) if isinstance(o,str) else o
            for key in ('token_ids','ids','tokens','generated_token_ids'):
                if key in doc:return doc[key]
            raise AssertionError(doc)
        assert tokens(direct)==tokens(direct_merged)==tokens(first.stdout)==tokens(again.stdout)
        direct_text=run_json('generate','--model',tiny,'--sha256',SHA,'--max-tokens','2','--context','16','--output','json','--prompt','Once upon')
        split_text=run_json('generate-split',members[2],stage,expected,size,'--max-tokens','2','--context','16','--output','json','--prompt','Once upon')
        assert tokens(direct_text)==tokens(split_text)
        assert sha(stage/'merged.gguf')==SHA and '"stage_reused":true' in again.stderr and '"direct_split_mapping":false' in first.stderr
        assert not (stage/'.altra-stage-incomplete').exists()
        # No stage creation on wrong identity or insufficient explicit byte budget.
        for label,key,budget in [('wrong','0'*64,size),('budget',expected,size-1)]:
            target=d/label;run_stage(members[1],target,key,budget,fail=True);assert not target.exists()
        # Actual missing member, duplicate-file identity, misordered manifest,
        # and changed payload. Repaired source must become usable again.
        p0,p1=members[:2];backup=d/'saved';p1.rename(backup)
        target=d/'missing';run_stage(p0,target,expected,size,fail=True);assert not target.exists()
        os.link(p0,p1);run_stage(p0,target,expected,size,fail=True);p1.unlink()
        shutil.copyfile(p0,p1);run_stage(p0,target,expected,size,fail=True);p1.unlink()
        backup.rename(p1)
        original=p1.read_bytes()
        # Actual contradictory split.count metadata, even when paths are present.
        key=b'split.count';prefix=struct.pack('<Q',len(key))+key+struct.pack('<I',2);where=original.index(prefix)+len(prefix)
        data=bytearray(original);struct.pack_into('<H',data,where,len(members)+1);p1.write_bytes(data)
        run_stage(p0,target,expected,size,fail=True);p1.write_bytes(original)
        data=bytearray(original);data[-1]^=1;p1.write_bytes(data)
        run_stage(p0,target,expected,size,fail=True);p1.write_bytes(original)
        # Actually kill an ordinary merge while its durable incomplete marker
        # is present. Never resume or delete the abandoned stage automatically.
        pending=d/'pending';mark=pending/'.altra-stage-incomplete'
        proc=subprocess.Popen([str(binary),'generate-split',str(p0),str(pending),expected,str(size),'--max-tokens','2','--context','16','--ids','1','2'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        deadline=time.monotonic()+60
        while (not mark.exists() or mark.stat().st_size==0) and proc.poll() is None and time.monotonic()<deadline:time.sleep(0.001)
        try:
            assert proc.poll() is None and mark.exists(),'Could not witness actual in-progress stage'
            proc.kill();proc.communicate(timeout=10)
        finally:
            if proc.poll() is None:proc.kill();proc.communicate(timeout=10)
        assert mark.exists() and proc.returncode!=0
        (pending/'unrelated-user-file').write_text('preserve')
        def inventory(folder):
            return {x.name:(x.stat().st_mode,x.stat().st_size,sha(x)) for x in folder.iterdir()}
        before=inventory(pending);run_stage(p0,pending,expected,size,fail=True)
        assert inventory(pending)==before and mark.exists() and (pending/'unrelated-user-file').read_text()=='preserve'
        # Even an unrelated private directory must receive no new lock file.
        unrelated=d/'unrelated';unrelated.mkdir(mode=0o700);(unrelated/'user.txt').write_text('preserve this')
        before=inventory(unrelated);run_stage(p0,unrelated,expected,size,fail=True);assert inventory(unrelated)==before
        recovered=run_stage(p0,d/'recovered',expected,size);assert tokens(recovered.stdout)==tokens(direct)
        # Forged staged receipt+artifact must not pass revalidation against source.
        candidate=stage/'merged.gguf';data=bytearray(candidate.read_bytes());data[-1]^=1;candidate.write_bytes(data);receipt=stage/'ALTRA-SPLIT-STAGE';receipt.write_text(f'ALTRA-SPLIT-STAGE-v1\n{expected}\n{sha(candidate)}\n{size}\n')
        run_stage(p0,stage,expected,size,fail=True)
        assert [sha(x) for x in members]==hashes and sha(tiny)==SHA
        # Genuine sparse GGUF (not executable model): a 4GiB+8 tensor ending
        # beyond u32 range, with actual positioned data before/after boundary.
        huge=d/'sparse.gguf';n=(1<<32)+8;header=b'GGUF'+struct.pack('<IQQ',3,1,0);name=b'large-f32';header+=struct.pack('<Q',len(name))+name+struct.pack('<IQIQ',1,n//4,0,0);header+=bytes((-len(header))%32);sentinel=b'BOUNDARY';
        with huge.open('wb') as f:f.write(header);f.seek(len(header)+(1<<32));f.write(sentinel)
        q=run_json('inspect-tensor-range',huge,name.decode(),1<<32,len(sentinel));assert q['tensor_bytes']==n and q['absolute_file_offset']==len(header)+(1<<32) and q['sha256']==hashlib.sha256(sentinel).hexdigest() and not q['generation_admitted']
        assert huge.stat().st_size>1<<32 and huge.stat().st_blocks*512<1024*1024
        peak_child_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        assert peak_child_kib<1024*1024,peak_child_kib  # Linux KiB; upper bound across all child runs
        run('inspect-tensor-range',huge,name.decode(),n-1,2,fail=True)
        print(json.dumps({'schema':1,'model_sha256':SHA,'ordered_set_sha256':expected,'shards':len(members),'exact_direct_merged_split_first_reuse_recovered':tokens(direct),'exact_direct_split_text_prompt':tokens(direct_text),'wrong_budget_identity_missing_duplicate_order_conflicting_count_payload_forged_stage_refused':True,'direct_split_and_invalid_flag_refused':True,'real_process_killed_incomplete_stage_preserved_fresh_recovery':True,'unrelated_directory_unchanged_including_no_lock':True,'source_unchanged':True,'huge_sparse_nonmodel_tensor_bytes':n,'largest_child_peak_rss_kib_linux':peak_child_kib,'actual_large_range':q,'direct_split_mapping':False},sort_keys=True))
if __name__=='__main__':main()

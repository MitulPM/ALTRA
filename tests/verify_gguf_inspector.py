#!/usr/bin/env python3
"""Actual native unified GGUF inspection: real single/shards, synthetic BE and errors."""
import argparse, hashlib, json, os, struct, subprocess, tempfile, resource, time
from pathlib import Path
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    a=argparse.ArgumentParser();a.add_argument("--altra",type=Path,required=True);a.add_argument("--tiny",type=Path,required=True);a=a.parse_args()
    bin=a.altra.resolve();model=a.tiny.resolve()
    def run(*args,ok=True):
        r=subprocess.run([bin,*map(str,args)],capture_output=True,timeout=90)
        assert (r.returncode==0)==ok,(args,r.returncode,r.stderr)
        return json.loads(r.stdout)
    single=run("inspect-gguf",model)
    checked=run("inspect-gguf",model,"--hash")
    assert single["container"]=="single-file"
    assert single["actual_availability"]["complete_declared_ranges"]
    assert single["actual_availability"]["file_sha256"] is None
    assert single["actual_availability"]["all_payload_bytes_read"] is False
    assert checked["actual_availability"]["file_sha256"]==sha(model)
    assert checked["actual_availability"]["family_candidate"]=="tinystories-llama-reference"
    assert checked["actual_availability"]["all_payload_bytes_read"] and not checked["generation_admitted"]
    assert checked["actual_availability"]["runtime_verified"] is False
    assert sum(checked["type_histogram"].values())==57==len(checked["tensors"])
    assert all(t["available_range"] and t["offset"]+t["bytes"]<=model.stat().st_size for t in checked["tensors"])
    assert all(t["little_endian_scalar_row_codec"] for t in checked["tensors"])
    with tempfile.TemporaryDirectory() as d:
        d=Path(d)
        split=run("split-gguf",model,d/"split",15)
        files=sorted((d/"split").glob("*.gguf"))
        assert len(files)==4
        all_shards=run("inspect-gguf",files[1],"--hash")
        assert all_shards["container"]=="split-set" and all_shards["total_tensors"]==57
        assert all_shards["type_histogram"]==checked["type_histogram"]
        assert all_shards["actual_availability"]["all_payload_bytes_read"] and not all_shards["generation_admitted"]
        for shard,path in zip(all_shards["shards"],files):
            assert shard["sha256"]==sha(path)
            assert all(t["available_range"] and t["offset"]+t["bytes"]<=path.stat().st_size for t in shard["tensors"])
        files[-1].unlink()
        missing=run("inspect-gguf",files[0],"--hash",ok=False)
        assert missing["status"]=="refused" and missing["error"]=="missing-inaccessible-or-unreadable-shard"
        # Minimal, independently constructed synthetic big-endian v3 container.
        def st(value):
            b=value.encode();return struct.pack(">Q",len(b))+b
        be=b"GGUF"+struct.pack(">IQQ",3,1,2)
        be+=st("general.architecture")+struct.pack(">I",8)+st("llama")
        be+=st("general.alignment")+struct.pack(">II",4,32)
        be+=st("weights")+struct.pack(">IQQIQ",2,32,2,8,0)
        be+=b"\0"*((-len(be))%32)+b"\0"*68
        fixture=d/"synthetic-be.gguf";fixture.write_bytes(be)
        obj=run("inspect-gguf",fixture,"--hash")
        assert obj["big_endian"] and obj["actual_availability"]["family_candidate"]=="inspection-only-big-endian"
        assert not obj["generation_admitted"] and not obj["tensors"][0]["little_endian_scalar_row_codec"]
        fixture.write_bytes(be[:-1])
        obj=run("inspect-gguf",fixture,"--hash",ok=False)
        assert obj["status"]=="refused" and obj["error"] in ("truncated","tensor-out-of-bounds")
        # Header-only inventory at independently positioned huge offsets.
        # Sparse logical extent is not an authentic model and no full digest
        # is requested: physical writes are only header plus three sentinels.
        def huge_header(offsets):
            h=b'GGUF'+struct.pack('<IQQ',3,len(offsets),0)
            for name,offset in offsets:
                b=name.encode();h+=struct.pack('<Q',len(b))+b+struct.pack('<IQIQ',1,8,0,offset)
            return h+b'\0'*(-len(h)%32)
        offsets=[('high',64<<30),('early',0),('middle',8<<30)]
        h=huge_header(offsets);large=d/'large-inventory.gguf'
        with large.open('wb') as fd:
            fd.write(h)
            for name,offset in offsets:fd.seek(len(h)+offset);fd.write(name.encode().ljust(32,b'!'))
        before=large.stat();assert before.st_size==len(h)+(64<<30)+32 and before.st_blocks*512<1024*1024
        # Measure an actual fresh process; peak RSS is a conservative cumulative
        # child bound for this test, explicitly not per-process or VRAM.
        start=time.monotonic_ns();inventory=run('inspect-gguf',large);elapsed=(time.monotonic_ns()-start)/1e6
        peak=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        assert inventory['file_bytes']==before.st_size and inventory['data_offset']==len(h) and inventory['tensor_count']==3
        assert not inventory['generation_admitted'] and not inventory['trusted_provenance']
        assert inventory['actual_availability']['complete_declared_ranges'] and not inventory['actual_availability']['all_payload_bytes_read']
        assert inventory['actual_availability']['file_sha256'] is None
        assert {t['name']:(t['offset'],t['bytes']) for t in inventory['tensors']}=={name:(len(h)+offset,32) for name,offset in offsets}
        for name,offset in offsets:
            r=run('inspect-tensor-range',large,name,0,32)
            assert r['sha256']==hashlib.sha256(name.encode().ljust(32,b'!')).hexdigest() and not r['generation_admitted']
        after=large.stat();assert (after.st_size,after.st_blocks,after.st_mtime_ns)==(before.st_size,before.st_blocks,before.st_mtime_ns)
        assert peak<1024*1024,(peak,elapsed) # Linux conservative <1 GiB child bound.
        large_refusals=[]
        link=d/'large-link.gguf';link.symlink_to(large);assert run('inspect-gguf',link,ok=False)['status']=='refused';large_refusals.append('symlink')
        with large.open('r+b') as fd:fd.truncate(before.st_size-1)
        assert run('inspect-gguf',large,ok=False)['error']=='tensor-out-of-bounds';large_refusals.append('truncated-high-span')
        overlap=d/'overlap.gguf';oh=huge_header([('first',0),('second',0)]);overlap.write_bytes(oh+bytes(32))
        assert run('inspect-gguf',overlap,ok=False)['error']=='overlapping-tensors';large_refusals.append('overlap')
        sparse_receipt={'logical_bytes':before.st_size,'allocated_bytes':before.st_blocks*512,'header_bytes':len(h),'tensor_offsets':offsets,'inventory_elapsed_ms':elapsed,'max_child_rss_kib_linux_cumulative':peak,'header_only_not_authenticated':True,'read_at_exact_three_ranges':True,'refusals':large_refusals}
        bad=d/"bad.gguf";bad.write_bytes(b"FROB"+b"\0"*64)
        assert run("inspect-gguf",bad,ok=False)["error"]=="bad-magic"
    print(json.dumps({"status":"pass","real_single_tensors":57,"real_split_shards":4,"real_payload_hashes_verified":5,"synthetic_big_endian_inspection":True,"missing_shard_and_truncation_and_bad_magic_refused":True,"runtime_not_inferred":True,"large_sparse_inventory":sparse_receipt}))
if __name__=="__main__":main()

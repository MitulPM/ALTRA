#!/usr/bin/env python3
"""Actual native LFM checkpoint lifecycle in disposable private directories."""
import argparse, hashlib, json, os, struct, subprocess, tempfile
from pathlib import Path
SHA="1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9"
def main():
    a=argparse.ArgumentParser();a.add_argument('--binary',type=Path,required=True);a.add_argument('--model',type=Path,required=True);x=a.parse_args()
    b=x.binary.resolve();m=x.model.resolve()
    with m.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==SHA
    def command(*args,ok=True):
        r=subprocess.run([str(b),*map(str,args)],capture_output=True,timeout=180)
        assert (r.returncode==0)==ok,(args,r.returncode,r.stderr.decode(errors='replace'),r.stdout)
        if not ok:assert not r.stdout
        return r
    def inv(d):return json.loads(command('checkpoint-list',d).stdout)
    with tempfile.TemporaryDirectory(prefix='altra-checkpoint-') as td:
        d=Path(td)/'session';d.mkdir(mode=0o700)
        unrelated=d/'owner-file';unrelated.write_text('untouched')
        command('lfm-checkpoint-save',m,d,8,124894)
        first=d/'context-1.altra';raw=first.read_bytes()
        assert first.stat().st_mode&0o777==0o600
        assert raw[:8]==b'ALTRCP02' and raw[40:48]==b'ALTRCP01'
        with b.open('rb') as f:assert raw[8:40]==hashlib.file_digest(f,'sha256').digest()
        assert hashlib.sha256(raw[:-32]).digest()==raw[-32:]
        state=inv(d);assert state['inventory']['highest_revision']==1
        assert state['inventory']['records'][0]['wire_version']==2
        reference=command('lfm-checkpoint-resume',m,d,1,1,124894).stdout
        assert reference.strip(),reference
        cur=inv(d);high=cur['inventory']['highest_revision'];assert high>1
        command('lfm-checkpoint-rollback',m,d,1,state['inventory_sha256'],ok=False)
        command('lfm-checkpoint-rollback',m,d,1,cur['inventory_sha256'])
        new=inv(d);rev=new['inventory']['highest_revision'];assert rev==high+1
        assert command('lfm-checkpoint-resume',m,d,rev,1,124894).stdout==reference
        after=inv(d)
        command('checkpoint-erase',d,cur['inventory_sha256'],1,ok=False)
        command('checkpoint-erase',d,after['inventory_sha256'],1)
        assert not first.exists() and (d/'invalid-1.altra').is_file()
        command('lfm-checkpoint-resume',m,d,1,1,124894,ok=False)
        # Simulate interrupted erase by putting back the exact invalidated
        # payload; admission remains denied, explicit erase cleans it again.
        first.write_bytes(raw);os.chmod(first,0o600)
        command('lfm-checkpoint-resume',m,d,1,1,124894,ok=False)
        command('checkpoint-erase',d,inv(d)['inventory_sha256'],1)
        command('checkpoint-retain',d,inv(d)['inventory_sha256'],1)
        kept=inv(d);active=[r for r in kept['inventory']['records'] if r['bytes']]
        assert len(active)==1 and unrelated.read_text()=='untouched'
        # Exact executable binding refusal: mutate only wrapper digest and
        # recalculate outer integrity, leaving inner model state unchanged.
        latest=d/f"context-{active[0]['revision']}.altra";saved=latest.read_bytes()
        bad=bytearray(saved);bad[8]^=1;bad[-32:]=hashlib.sha256(bad[:-32]).digest();latest.write_bytes(bad)
        command('lfm-checkpoint-resume',m,d,active[0]['revision'],1,124894,ok=False)
        latest.write_bytes(saved)
        # Verify admission quota independently using valid cloned state
        # wires with distinct monotonic revisions and recomputed checksums.
        quota=Path(td)/'quota';quota.mkdir(mode=0o700)
        for n in range(1,33):
            w=bytearray(raw);struct.pack_into('<Q',w,40+48,n)
            w[-64:-32]=hashlib.sha256(w[40:-64]).digest()
            w[-32:]=hashlib.sha256(w[:-32]).digest()
            p=quota/f'context-{n}.altra';p.write_bytes(w);os.chmod(p,0o600)
        q=inv(quota);assert len(q['inventory']['records'])==32
        command('lfm-checkpoint-rollback',m,quota,1,q['inventory_sha256'],ok=False)
        assert inv(quota)==q
        # Directory aliases and symlink-named artifacts fail closed.
        link=Path(td)/'alias';link.symlink_to(d,target_is_directory=True)
        command('checkpoint-list',link,ok=False)
        (d/'context-999.altra').symlink_to(unrelated)
        command('checkpoint-list',d,ok=False)
        assert unrelated.read_text()=='untouched'
        print(json.dumps({'status':'pass','model_sha256':SHA,'snapshot_wire':2,'same_engine':True,'rollback_reproduced_token':int(reference.strip()),'new_monotonic_revision':rev,'erase_and_tombstone_replay':True,'retained':1,'quota_32_refused':True,'stale_inventory_refused':True,'symlinks_refused':True,'engine_change_refused':True}))
if __name__=='__main__':main()

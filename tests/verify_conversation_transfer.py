#!/usr/bin/env python3
"""Independent native installed conversation transfer lifecycle."""
import argparse, hashlib, json, pathlib, subprocess, tempfile
p=argparse.ArgumentParser()
p.add_argument("--binary",required=True,type=pathlib.Path)
p.add_argument("--model",required=True,type=pathlib.Path)
p.add_argument("--sha",default="2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6")
a=p.parse_args()
with a.model.open("rb") as f: assert hashlib.file_digest(f,"sha256").hexdigest()==a.sha
def run(*args,ok=True):
    r=subprocess.run([str(a.binary.resolve()),*map(str,args)],capture_output=True,timeout=60)
    assert (r.returncode==0)==ok,(args[0],r.returncode,r.stderr[:200],r.stdout[:200])
    if ok: return json.loads(r.stdout)
with tempfile.TemporaryDirectory(prefix="altra-conversation-") as d:
    base=pathlib.Path(d).resolve()
    source=base/"source"; dest=base/"dest"; wrong=base/"wrong"
    for x in (source,dest,wrong):x.mkdir(mode=0o700)
    ids=source/"input.ids";ids.write_text("1");ids.chmod(0o600)
    session=source/"start.altra-session"
    first=run("private-session-start",session,a.model.resolve(),a.sha,ids,1)
    h=first["revision_sha256"];original=session.read_bytes()
    assert hashlib.sha256(original).hexdigest()==h
    transfer=dest/"copy.altra-conversation"
    e=run("private-session-export",session,h,transfer)
    x=e["export_sha256"]; exported=transfer.read_bytes()
    assert hashlib.sha256(exported).hexdigest()==x
    run("private-session-export",session,h,transfer,ok=False)
    run("private-session-export",session,"0"*64,dest/"bad.altra-conversation",ok=False)
    run("private-session-export",session,h,dest/"script.sh",ok=False)
    imported=dest/"restored.altra-session"
    i=run("private-session-import",transfer,x,imported)
    assert i["source_revision_sha256"]==h
    assert i["stored_tokens"]==first["stored_tokens"]
    run("private-session-import",transfer,x,imported,ok=False)
    clone=wrong/"copy.altra-conversation";clone.write_bytes(exported);clone.chmod(0o600)
    run("private-session-import",clone,x,wrong/"refused.altra-session",ok=False)
    # Explicit digest matches altered file, internal manifest independently rejects tampering.
    corrupt=dest/"tampered.altra-conversation";corrupt.write_bytes(exported.replace(b"1,",b"0,",1));corrupt.chmod(0o600)
    assert corrupt.read_bytes()!=exported
    run("private-session-import",corrupt,hashlib.sha256(corrupt.read_bytes()).hexdigest(),dest/"bad.altra-session",ok=False)
    link=dest/"link.altra-conversation";link.symlink_to(transfer)
    run("private-session-import",link,x,dest/"symlink.altra-session",ok=False)
    next_ids=dest/"next.ids";next_ids.write_text("1");next_ids.chmod(0o600)
    next_rev=dest/"next.altra-session"
    second=run("private-session-continue",imported,i["revision_sha256"],next_rev,a.model.resolve(),a.sha,next_ids,1)
    assert second["recovered_history_tokens"]==first["stored_tokens"]
    assert second["previous_revision_sha256"]==i["revision_sha256"]
    assert session.read_bytes()==original and transfer.read_bytes()==exported
    run("private-session-erase",imported,"0"*64,ok=False)
    assert imported.exists()
    removed=run("private-session-erase",imported,i["revision_sha256"])
    assert removed["logical_unlink"] and not removed["secure_physical_erase"] and not imported.exists()
    assert run("private-session-erase",transfer,x)["logical_unlink"] and not transfer.exists()
    assert session.read_bytes()==original and next_rev.exists()
    print(json.dumps({"schema":1,"passed":True,"model_sha256":a.sha,"actual_generated_tokens":first["output_ids"]+second["output_ids"],"source_preserved":True,"tamper_wrong_owner_and_symlink_refused":True,"logical_erase":True,"physical_erase":False,"retention_explicit":True},indent=2))

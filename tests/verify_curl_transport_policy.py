#!/usr/bin/env python3
"""Actual local version observation and authenticated refusal; no credentials/network."""
import argparse, hashlib, json, os, pathlib, re, subprocess, tempfile
p=argparse.ArgumentParser();p.add_argument('--binary',required=True,type=pathlib.Path);a=p.parse_args()
binary=a.binary.resolve();env={k:v for k,v in os.environ.items() if k not in ('ALTRA_HF_TOKEN','ALTRA_OFFLINE')}
raw=subprocess.check_output(['/usr/bin/curl','--disable','--version'],env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},timeout=5).decode()
m=re.search(r'^curl ([0-9]+\.[0-9]+\.[0-9]+) .*\blibcurl/([0-9]+\.[0-9]+\.[0-9]+)(?: |$)',raw,re.M)
assert m, 'actual curl banner not independently parseable'
client,lib=m.groups();floor=client==lib and tuple(map(int,client.split('.')))>=(8,24,0)
o=json.loads(subprocess.check_output([binary,'catalog-transport-status'],env=env,timeout=15))
assert o['minimum_reviewed_version']=='8.24.0' and o['observation']=={'client_version':client,'library_version':lib,'upstream_version_floor_met':floor}
assert o['authenticated_external_transfer_allowed_by_version_policy']==floor
assert not o['network_requests'] and not o['credentials_read'] and not o['live_advisory_scan_performed'] and not o['distribution_backports_verified']
with tempfile.TemporaryDirectory(prefix='altra-transport-policy-') as d:
    dest=pathlib.Path(d).resolve()/'never-created.gguf'
    r=subprocess.run([binary,'catalog-fetch-gated','example/model','a'*40,'model.gguf','1024','0'*64,dest,'allow-gated-network'],env=env,capture_output=True,timeout=15)
    assert r.returncode==2 and not r.stdout and not list(pathlib.Path(d).iterdir())
    expected=b'explicit valid token environment required' if floor else b'No credentials read or transfer started'
    assert expected in r.stderr,(r.returncode,r.stderr)
with binary.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
print(json.dumps({'schema':1,'status':'passed','binary_sha256':sha,'actual_curl_banner_first_two_lines':raw.splitlines()[:2],
  'transport_policy':o,'external_gated_no_token_refused_before_staging':True,'actual_old_version_gate_refusal':not floor,
  'credentials_supplied':False,'external_network_sent':False,'public_transport_exploit_tested':False}))

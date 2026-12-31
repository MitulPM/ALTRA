#!/usr/bin/env python3
"""Resolve only exact official publisher wheel versions; no install or execution."""
import concurrent.futures,hashlib,json,os,platform,sys,urllib.parse,urllib.request
from pathlib import Path
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.tags import sys_tags
from packaging.utils import canonicalize_name,parse_wheel_filename
VERSION='0.86.2'
AIDER_SHA='64f6a0c66c9f4633ad9f479bca3e64ebcba02b9da03c6b604b74a44736b2416e'
PYTHON='3.12.16'
MAX_METADATA=8*1024*1024
MAX_WHEEL=256*1024*1024
MAX_TOTAL=1024*1024*1024
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError('redirect refused')
OPEN=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def official(url,domain):
    u=urllib.parse.urlsplit(url)
    return u.scheme=='https' and u.netloc==domain and not u.query and not u.fragment and u.username is None
def get_json(url):
    assert official(url,'pypi.org')
    with OPEN.open(url,timeout=30) as r:
        assert r.status==200 and r.geturl()==url
        data=r.read(MAX_METADATA+1);assert len(data)<=MAX_METADATA
    return json.loads(data)
def selected_wheel(req,j,ranks):
    assert canonicalize_name(j['info']['name'])==canonicalize_name(req.name)
    version=str(next(iter(req.specifier)).version)
    assert j['info']['version']==version
    candidates=[]
    for f in j['urls']:
        if f['packagetype']!='bdist_wheel' or f.get('yanked') or not official(f['url'],'files.pythonhosted.org'):continue
        fn=f['filename']
        if Path(fn).name!=fn or urllib.parse.urlsplit(f['url']).path.rsplit('/',1)[-1]!=fn:continue
        try:name,v,_,tags=parse_wheel_filename(fn)
        except ValueError:continue
        if name!=canonicalize_name(req.name) or str(v)!=version:continue
        if f.get('requires_python') and not SpecifierSet(f['requires_python']).contains(PYTHON):continue
        eligible=[ranks[t] for t in tags if t in ranks]
        sha=f['digests']['sha256'];size=f['size']
        if eligible and 0<size<=MAX_WHEEL and len(sha)==64 and all(x in '0123456789abcdef' for x in sha):
            candidates.append((min(eligible),fn,{'project':canonicalize_name(req.name),'version':version,'url':f['url'],'filename':fn,'sha256':sha,'bytes':size}))
    assert candidates,('no exact non-yanked compatible official wheel',req.name,version)
    return min(candidates,key=lambda x:(x[0],x[1]))[2]
def download(row,house):
    path=house/row['filename'];assert path.parent==house and not path.exists()
    with OPEN.open(row['url'],timeout=60) as r,path.open('xb') as f:
        assert r.status==200 and r.geturl()==row['url'];h=hashlib.sha256();n=0
        while True:
            b=r.read(1024*1024)
            if not b:break
            n+=len(b);assert n<=row['bytes'];h.update(b);f.write(b)
    assert n==row['bytes'] and h.hexdigest()==row['sha256']
    return n
def main(md,house,lock,requirements):
    assert platform.system()=='Linux' and platform.machine()=='x86_64' and sys.version_info[:2]==(3,12)
    assert house.is_dir() and not list(house.iterdir()) and not lock.exists() and not requirements.exists()
    prior=json.loads(md.read_text());assert prior['project']=='aider-chat' and prior['version']==VERSION
    own=get_json('https://pypi.org/pypi/aider-chat/'+VERSION+'/json')
    assert sorted(own['info']['requires_dist'])==sorted(prior['requires_dist']),'publisher release metadata drift'
    reqs={'aider-chat':Requirement('aider-chat=='+VERSION)}
    for raw in prior['requires_dist']:
        r=Requirement(raw)
        if r.marker and not r.marker.evaluate({'extra':'','python_version':'3.12','python_full_version':PYTHON}):continue
        specs=list(r.specifier);assert len(specs)==1 and specs[0].operator=='==' and '*' not in specs[0].version and not r.url
        name=canonicalize_name(r.name);assert name not in reqs or str(reqs[name].specifier)==str(r.specifier)
        reqs[name]=r
    ranks={t:i for i,t in enumerate(sys_tags())}
    def resolve(req):
        name=canonicalize_name(req.name);v=next(iter(req.specifier)).version
        assert all(c in 'abcdefghijklmnopqrstuvwxyz0123456789-_' for c in name) and all(c in '0123456789abcdefghijklmnopqrstuvwxyz.-+' for c in v)
        j=own if name=='aider-chat' else get_json('https://pypi.org/pypi/'+name+'/'+v+'/json')
        return selected_wheel(req,j,ranks)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:rows=sorted(pool.map(resolve,reqs.values()),key=lambda r:r['project'])
    assert next(r for r in rows if r['project']=='aider-chat')['sha256']==AIDER_SHA
    assert sum(r['bytes'] for r in rows)<=MAX_TOTAL and len({r['filename'] for r in rows})==len(rows)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:actual=sum(pool.map(lambda x:download(x,house),rows))
    assert actual==sum(r['bytes'] for r in rows)
    lock.write_text(json.dumps(rows,indent=2)+'\n')
    requirements.write_text(''.join(f'{r["project"]}=={r["version"]} --hash=sha256:{r["sha256"]}\n' for r in rows))
    print(json.dumps({'status':'verified_official_wheelhouse','exact_release':VERSION,'project_count':len(rows),'bytes':actual,'wheel_lock_sha256':hashlib.sha256(lock.read_bytes()).hexdigest(),'requirements_sha256':hashlib.sha256(requirements.read_bytes()).hexdigest(),'runtime_execution':False}))
if __name__=='__main__':main(*map(Path,sys.argv[1:]))

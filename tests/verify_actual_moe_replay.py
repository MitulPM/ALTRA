#!/usr/bin/env python3
"""Real archived router demands; independently model all native replay policies."""
import hashlib,json,pathlib,re,subprocess,sys,tempfile
P=pathlib.Path
MODEL='3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20'
CAL_SHA='3a5f7439280fffe7f5db4e3ba5105bd8992f23100d7fc3ffe6300c5ccd42e1c0'
EVAL_SHA='98a77cf1f754a6b09c529e76572d42c16a58eac1ff2f1f3d5192d9e93cc5e31d'
# Fixed layer2, gate span, first12 complete positions to bound oracle; real
# 8 prefill +4 decode. Caps fixed 2 and4 gate spans before policy replay.
SPAN=2048*1792//32*34
POLICIES=('off','lru','frequency','cost','protected_cost')
def digest(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def metrics():return dict(hits=0,misses=0,modeled_ns=0,peak_bytes=0,moved_bytes=0)
def replay(cal,ev,cap,policy,times):
    # Independent Python algorithm: train only calibration; attach current
    # demand before selecting an action. Dict insertion order encodes stable tie.
    resident,cold,move=times;items={};m=metrics();used=0;protected=0
    def item(k):
        return items.setdefault(k,dict(train=[0,0],count=[0,0],recent=0,known=[False,False],cached=False,hot=False,hits=0))
    for k,ph in cal:
        a=item(k);a['train'][ph]+=1;a['known'][ph]=True
    def val(a):
        return sum(max(0,min(32,max(1,a['train'][ph]+a['count'][ph]))*max(0,cold-resident)-move)/SPAN for ph in (0,1) if a['known'][ph])
    rows=[]
    for idx,(k,ph) in enumerate(ev,1):
        a=item(k);a['count'][ph]+=1;a['known'][ph]=True;a['recent']=idx
        if a['cached']:
            m['hits']+=1;m['modeled_ns']+=resident;a['hits']+=1
            if policy=='protected_cost' and not a['hot'] and a['hits']>=2 and SPAN<=cap//2-protected:a['hot']=True;protected+=SPAN
        else:
            m['misses']+=1;promote=policy!='off' and SPAN<=cap
            if policy in ('cost','protected_cost') and val(a)<=0:promote=False
            victims=[];avail=cap-used
            while promote and avail<SPAN:
                pool=[(key,it) for key,it in items.items() if it['cached'] and key not in victims]
                if not pool:promote=False;break
                def rank(pair):
                    _,it=pair
                    if policy=='lru':return (it['recent'],)
                    if policy=='frequency':return (sum(it['count'])+sum(it['train']),it['recent'])
                    return ((it['hot'],) if policy=='protected_cost' else ())+(val(it),it['recent'])
                victim=min(pool,key=rank)[0];victims.append(victim);avail+=SPAN
            if promote and policy in ('cost','protected_cost') and victims and val(a)*SPAN<=sum(val(items[v])*SPAN for v in victims):promote=False
            if promote:
                for v in victims:
                    it=items[v];used-=SPAN
                    if it['hot']:protected-=SPAN
                    it.update(cached=False,hot=False,hits=0)
                used+=SPAN;a.update(cached=True,hot=False,hits=0)
                m['peak_bytes']=max(m['peak_bytes'],used);m['moved_bytes']+=SPAN;m['modeled_ns']+=move+resident
            else:m['modeled_ns']+=cold
        assert used<=cap and protected<=cap//2
        rows.append(dict(m))
    return rows
def oracle(ev,cap,times):
    resident,cold,move=times
    states={frozenset():0};work=0
    for k,_ in ev:
        nexts={}
        def add(keys,cost):nexts[keys]=min(nexts.get(keys,cost),cost)
        for keys,cost in states.items():
            work+=1
            if k in keys:add(keys,cost+resident);continue
            add(keys,cost+cold)
            if SPAN<=cap:
                # independently enumerate every retained subset.
                from itertools import combinations
                for size in range(len(keys)+1):
                    for retained in combinations(keys,size):
                        work+=1
                        if (size+1)*SPAN<=cap:add(frozenset((*retained,k)),cost+resident+move)
        states=nexts
    return min(states.values()),work
def csv(path,trace_id,events,times):
    scope=int(MODEL[:16],16)
    lines=[f'{scope},{trace_id}']
    for k,ph in events:lines.append(','.join(map(str,(2,k,0,8,1,0,ph,SPAN,*times))))
    path.write_text('\n'.join(lines)+'\n')
def main(b,repo,out):
    assert not out.exists()
    cp=repo/'docs/evidence/moe-role-cache-s61-hosted.json';ep=repo/'docs/evidence/moe-priority-s67-hosted.json'
    assert digest(cp)==CAL_SHA and digest(ep)==EVAL_SHA
    c=json.load(cp.open());e=json.load(ep.open());assert c['conclusion']==e['conclusion']=='success'
    probe=c['cache']['known_routed_warm_probe'];assert probe['model_sha256']==MODEL and probe['actual_routed_layer']==2 and probe['candidate_parts_examined']==1 and probe['selected_expert']==probe['actual_router_experts'][0] and probe['verified_warm_bytes']==SPAN
    assert probe['actual_repeated_demands']==16 and probe['actual_cache_reads']==15
    times=tuple(probe[x] for x in ('last_candidate_resident_ns','last_candidate_direct_ns','last_candidate_movement_ns'))
    cal=[(k,1) for _ in range(16) for k in probe['actual_router_experts']]
    both=e['actual']['actual_full_model_cases'];assert e['actual']['model_sha256']==MODEL and both[0]['step_proof']==both[1]['step_proof']
    trace=both[0]['step_proof'];assert len(trace)==16 and len(both[0]['prompt_ids'])==8
    ev=[]
    for i,row in enumerate(trace[:12]):
        assert row['position']==i and len(row['route_ids'])==88
        assert len(set(row['route_ids'][:4]))==4
        ev.extend((k,0 if i<8 else 1) for k in row['route_ids'][:4])
    assert len(ev)==48 and len({k for k,_ in ev})<=12
    report={'schema':1,'binary_sha256':digest(b),'model_sha256':MODEL,'calibration_receipt_sha256':CAL_SHA,'evaluation_receipt_sha256':EVAL_SHA,'calibration_scope':'actual native routed controlled vector in layer2, separate earlier S61 job; repeated exact route 16 times','evaluation_scope':'actual later S67 full request first12 positions (8 prefill/4 decode), layer2 gate only; oracle bounded projection, not whole model','cost_scope':'single S61 first gate-plane measured representative cost reused as fixed model for every expert/phase; not measured per-event or latency claim','fixed_cost_ns':times,'gate_plane_bytes':SPAN,'calibration_demands':cal,'evaluation_demands':ev,'calibration_run':c['run_id'],'evaluation_run':e['run_id'],'no_evaluation_fitting':True,'caps':[],'passed':False}
    def save():out.write_text(json.dumps(report,indent=2)+'\n')
    save()
    with tempfile.TemporaryDirectory() as t:
        calpath=P(t)/'cal.csv';evpath=P(t)/'eval.csv';csv(calpath,61,cal,times)
        report['calibration_csv_sha256']=digest(calpath);csv(evpath,67,ev,times);report['evaluation_full_csv_sha256']=digest(evpath)
        for cap in (2*SPAN,4*SPAN):
            entry={'capacity_bytes':cap,'prefixes':[]};report['caps'].append(entry)
            refs={p:replay(cal,ev,cap,p,times) for p in POLICIES}
            for n in range(1,len(ev)+1):
                csv(evpath,67,ev[:n],times)
                r=subprocess.run([str(b),'cache-replay','attested',str(calpath),str(evpath),str(cap)],capture_output=True,timeout=45)
                assert r.returncode==0,(n,r.stderr,r.stdout)
                raw=r.stdout.decode();assert 'provenance=attested' in raw and f'capacity_bytes={cap}' in raw
                actual={}
                for line in raw.splitlines():
                    if line.startswith('policy='):
                        vals=dict(x.split('=') for x in line.split());name=vals.pop('policy');actual[name]={k:int(v) for k,v in vals.items()}
                expect={p:refs[p][n-1] for p in POLICIES};assert actual==expect,(cap,n,actual,expect)
                m=re.search(r'oracle modeled_ns=(\d+); transitions=(\d+)',raw);assert m
                oc,work=oracle(ev[:n],cap,times);assert (int(m[1]),int(m[2]))==(oc,work)
                assert all(x['modeled_ns']>=oc and x['peak_bytes']<=cap and x['hits']+x['misses']==n for x in actual.values())
                entry['prefixes'].append({'events':n,'native_metrics':actual,'independent_oracle_ns':oc,'oracle_transitions':work})
            save();print(json.dumps({'capacity':cap,'final':entry['prefixes'][-1]}),flush=True)
        csv(evpath,61,ev,times)
        r=subprocess.run([str(b),'cache-replay','attested',str(calpath),str(evpath),str(2*SPAN)],capture_output=True,timeout=15);assert r.returncode!=0
        report['same_trace_identity_refused']=True
    report['passed']=True;report['binary_unchanged']=digest(b)==report['binary_sha256'];save()
if __name__=='__main__':main(*map(P,sys.argv[1:]))

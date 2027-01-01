#!/usr/bin/env python3
"""Read-only actual Linux kernel-visible hardware discovery witness."""
import argparse, hashlib, json, os, pathlib, subprocess
p=argparse.ArgumentParser();p.add_argument('--binary',required=True,type=pathlib.Path);a=p.parse_args()
binary=a.binary.resolve()
def read(path):
    try:return pathlib.Path(path).read_text().strip()
    except (OSError,UnicodeError):return None
def intval(path):
    t=read(path)
    try:return int(t) if t is not None else None
    except ValueError:return None
def cpus(raw):
    if raw is None:return None
    out=[]
    try:
        for term in raw.split(','):
            a,*b=map(int,term.split('-'));out+=list(range(a,b[0]+1 if b else a+1))
        return out if out and sorted(set(out))==out and out[-1]<4096 else None
    except (ValueError,IndexError):return None
def proc_pairs(ids):
    pairs={}
    for stanza in (read('/proc/cpuinfo') or '').split('\n\n'):
        kv=dict((k.strip(),v.strip()) for line in stanza.splitlines() if ':' in line for k,v in [line.split(':',1)])
        if 'processor' not in kv:continue
        try:
            n=int(kv['processor'])
            if n not in ids:continue
            assert n not in pairs
            pairs[n]=(int(kv['physical id']),int(kv['core id']))
        except (KeyError,ValueError):return None
    return len(set(pairs.values())) if set(pairs)==set(ids) else None
def mount_cgroup():
    groups=[l[3:] for l in (read('/proc/self/cgroup') or '').splitlines() if l.startswith('0::')]
    if len(groups)!=1:return None
    c=groups[0];matches=[]
    for line in (read('/proc/self/mountinfo') or '').splitlines():
        before,sep,after=line.partition(' - ')
        if not sep or after.split()[0]!='cgroup2':continue
        fields=before.split();root,mount=fields[3:5]
        if '\\' in root or '\\' in mount:continue
        if c==root or root=='/' or c.startswith(root+'/'):
            suffix=c[len(root):] if root!='/' else c[1:]
            matches.append((pathlib.Path(mount),pathlib.Path(mount)/suffix.lstrip('/')))
    return matches[0] if len(matches)==1 else None
def run(prefix,ids):
    o=json.loads(subprocess.check_output([*prefix,binary,'cpu-topology'],timeout=30))
    assert o['allowed_cpus']==ids and o['allowed_logical_cores']==len(ids)
    sys_sibs=[cpus(read(f'/sys/devices/system/cpu/cpu{x}/topology/thread_siblings_list')) for x in ids]
    sys_phys=len({tuple(v) for v in sys_sibs}) if all(v and x in v for x,v in zip(ids,sys_sibs)) else None
    proc_phys=proc_pairs(ids)
    assert o['allowed_physical_cores']==(sys_phys if sys_phys is not None else proc_phys)
    assert o['physical_core_source']==('sysfs-thread-siblings' if sys_phys is not None else 'proc-package-core-pairs' if proc_phys is not None else 'unavailable')
    assert o['online_logical_cores']==(len(v) if (v:=cpus(read('/sys/devices/system/cpu/online'))) is not None else None)
    for row in o['heterogeneous_kernel_values']:
        cpu=row['cpu'];assert cpu in ids
        assert row['kernel_core_type']==intval(f'/sys/devices/system/cpu/cpu{cpu}/topology/core_type')
        assert row['kernel_capacity']==intval(f'/sys/devices/system/cpu/cpu{cpu}/cpu_capacity')
    assert len(o['heterogeneous_kernel_values'])==len(ids)
    live_nodes=cpus(read('/sys/devices/system/node/online'))
    node_members={n:cpus(read(f'/sys/devices/system/node/node{n}/cpulist')) for n in (live_nodes or [])}
    expect_nodes=[{'node':n,'allowed_cpus':[x for x in ids if x in members]} for n,members in node_members.items()] if live_nodes and all(node_members.values()) else None
    if expect_nodes is None:
        assert o['numa_nodes'] is None
    else:
        assert [
            {k:row[k] for k in ('node','allowed_cpus')}
            for row in o['numa_nodes']
        ]==expect_nodes
        # NUMA memory totals are kernel facts, not an allocation budget.
        # MemFree can change between the native and independent reads.
        for row in o['numa_nodes']:
            n=row['node'];attrs=read(f'/sys/devices/system/node/node{n}/meminfo') or ''
            def node_bytes(field):
                prefix=f'Node {n} {field}:'
                values=[line[len(prefix):].split() for line in attrs.splitlines() if line.startswith(prefix)]
                if len(values)!=1 or len(values[0])!=2 or values[0][1]!='kB' or not values[0][0].isdigit():
                    return None
                return int(values[0][0])*1024
            total=node_bytes('MemTotal');free=node_bytes('MemFree')
            assert set(row)=={'node','allowed_cpus','kernel_memory_total_bytes','kernel_memory_free_bytes','allocation_budget_certified'}
            assert row['kernel_memory_total_bytes']==total and row['allocation_budget_certified'] is False
            observed=row['kernel_memory_free_bytes']
            if total is not None and free is not None and 0<=free<=total:
                assert type(observed) is int and 0<=observed<=total
            else:
                assert observed is None or (type(observed) is int and total is not None and 0<=observed<=total)
    status=read('/proc/self/status') or ''
    allowed_mems=next((line.split(':',1)[1].strip() for line in status.splitlines() if line.startswith('Mems_allowed_list:')),None)
    assert o['allowed_memory_nodes']==cpus(allowed_mems)
    raw=read('/proc/cpuinfo') or '';flags=next((line.split(':',1)[1].split() for line in raw.splitlines() if line.split(':',1)[0].strip()=='flags'),None)
    assert o['hypervisor_flag_observed']==('hypervisor' in flags if flags is not None else None)
    mt=next((int(l.split()[1])*1024 for l in (read('/proc/meminfo') or '').splitlines() if l.startswith('MemTotal:')),None)
    assert o['host_total_bytes']==mt
    assert o['host_available_bytes'] is None or 0<=o['host_available_bytes']<=mt
    loc=mount_cgroup()
    if loc is None:assert o['cgroup2_ancestry'] is None
    else:
        mount,leaf=loc;rows=list(o['cgroup2_ancestry']);assert rows
        while True:
            row=rows.pop(0);raw=read(leaf/'cpu.max')
            if raw is not None:
                quota,period=raw.split();assert row['quota_us']==(None if quota=='max' else int(quota));assert row['period_us']==int(period)
                assert row['quota_unlimited']==(quota=='max')
            assert row['cpuset_effective']==cpus(read(leaf/'cpuset.cpus.effective'))
            mx=read(leaf/'memory.max');assert row['memory_unlimited']==(None if mx is None else mx=='max')
            assert row['memory_limit_bytes']==(None if mx in (None,'max') else int(mx))
            if leaf==mount:break
            leaf=leaf.parent
        assert not rows
    try: entries=list(pathlib.Path('/sys/class/powercap').iterdir())
    except OSError:assert o['powercap_domains'] is None
    else:
        expected={x.name for x in entries if x.name.startswith(('intel-rapl:','amd-rapl:')) and x.name.split(':')[1].isdigit() and x.name.count(':')==1}
        if len(expected)>16:assert o['powercap_domains'] is None
        else:
            assert {x['domain'] for x in o['powercap_domains']}==expected
            for row in o['powercap_domains']:
                base=pathlib.Path('/sys/class/powercap')/row['domain']
                assert row['range_uj']==intval(base/'max_energy_range_uj')
                assert row['counter_readable']==(intval(base/'energy_uj') is not None)
    assert o['energy_uj'] is None
    return o
ids=sorted(os.sched_getaffinity(0));normal=run([],ids);limited=run(['taskset','-c',str(ids[0])],[ids[0]])
with binary.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
print(json.dumps({'schema':1,'status':'passed','binary_sha256':sha,'normal':normal,'restricted':limited,'physical_hardware_inferred':False,'cross_os_qualified':False}))

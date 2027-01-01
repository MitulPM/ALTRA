#!/usr/bin/env python3
"""Hosted disposable package-manager witness. Never run against an owner host."""
import argparse,hashlib,json,os,platform,re,shutil,subprocess,tempfile
from pathlib import Path
from verify_deb_package import exact_tar,MODEL_SHA,IDS,DOC
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def call(args,*,env,timeout=120,privilege=None):
    p=subprocess.run(list(map(str,args)),capture_output=True,timeout=timeout,env=env,preexec_fn=privilege)
    assert p.returncode==0,(args[0],p.returncode,p.stderr.decode(errors='replace')[-1200:])
    return p.stdout
def verify(a,out):
    # Guard before reading package/model or invoking a manager.
    assert os.environ.get('ALTRA_DISPOSABLE_DEB_WITNESS')=='1' and Path('/.dockerenv').is_file()
    assert os.geteuid()==0 and platform.system()=='Linux' and platform.machine()=='x86_64'
    assert sorted(p.name for p in Path('/sys/class/net').iterdir())==['lo']
    security=dict(row.split(':',1) for row in Path('/proc/self/status').read_text().splitlines() if row.startswith(('CapEff:','NoNewPrivs:')))
    expected_caps=sum(1<<x for x in (0,1,3,6,7)); assert int(security['CapEff'],16)==expected_caps and security['NoNewPrivs'].strip()=='1'
    assert not a.package.is_symlink() and not a.tiny.is_symlink()
    assert re.fullmatch('[0-9a-f]{64}',a.package_sha) and re.fullmatch('[0-9a-f]{64}',a.binary_sha)
    assert digest(a.package)==a.package_sha and digest(a.tiny)==MODEL_SHA
    out.update(container_network_loopback_only=True,container_cap_eff=security['CapEff'].strip(),no_new_privileges=True,package_sha256=a.package_sha,binary_sha256=a.binary_sha,model_sha256=MODEL_SHA)
    with tempfile.TemporaryDirectory(prefix='altra-deb-manager-',dir='/tmp') as temp:
        r=Path(temp);r.chmod(0o755);home=r/'home';home.mkdir(mode=0o700);os.chown(home,65534,65534)
        cache=home/'cache';cache.mkdir(mode=0o700);os.chown(cache,65534,65534);sentinel=cache/'preserve';sentinel.write_text('disposable owner sentinel');os.chown(sentinel,65534,65534)
        env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C','DEBIAN_FRONTEND':'noninteractive','HOME':str(r),'XDG_CACHE_HOME':str(cache)}
        def cmd(*args):return call(args,env=env)
        def inventory():
            return sorted(cmd('/usr/bin/dpkg-query','-W','-f=${binary:Package}\\t${Version}\\t${db:Status-Abbrev}\\n').decode().splitlines())
        before=inventory();assert not any(x.startswith('altra-dev\t') for x in before)
        libc=cmd('/usr/bin/dpkg-query','-W','-f=${Status}\t${Version}','libc6:amd64').decode();assert libc.startswith('install ok installed\t')
        control=exact_tar(cmd('/usr/bin/dpkg-deb','--ctrl-tarfile',a.package));assert set(control)=={'control','md5sums'}
        fields=dict(re.findall(r'^(\S+): (.+)$',control['control'].decode(),re.M));assert fields['Package']=='altra-dev' and fields['Architecture']=='amd64'
        floor=re.fullmatch(r'libc6 \(>= ([0-9.]+)\)',fields['Depends']).group(1)
        cmd('/usr/bin/dpkg','--compare-versions',libc.split('\t')[1],'ge',floor)
        data=exact_tar(cmd('/usr/bin/dpkg-deb','--fsys-tarfile',a.package));assert set(data)=={x for x in data if x=='usr/bin/altra' or x.startswith(DOC+'/')}
        assert hashlib.sha256(data['usr/bin/altra']).hexdigest()==a.binary_sha
        sums=dict((path,h) for h,path in (line.split('  ',1) for line in data[DOC+'/SHA256SUMS'].decode().splitlines()))
        assert set(data)==set(sums)|{DOC+'/SHA256SUMS'} and all(hashlib.sha256(data[p]).hexdigest()==h for p,h in sums.items())
        # apt 3.0.4 with --no-download can retain only the canonical
        # package basename unless the archive is already in its cache.
        # Seed the exact verified bytes in a private absolute archives
        # directory inside this disposable container. Keep no-download.
        assert fields['Version']=='0.0.1~dev.1' and a.package.is_absolute()
        archives=r/'apt-archives';archives.mkdir(mode=0o755)
        canonical=archives/f"{fields['Package']}_{fields['Version']}_{fields['Architecture']}.deb"
        assert canonical.is_absolute() and not canonical.exists()
        with a.package.open('rb') as src,canonical.open('xb') as dst:shutil.copyfileobj(src,dst)
        canonical.chmod(0o644);assert digest(canonical)==a.package_sha
        assert sorted(p.name for p in archives.iterdir())==[canonical.name]
        out.update(private_apt_archive_sha256=digest(canonical),private_apt_archive_name=canonical.name,apt_no_download=True)
        apt=['/usr/bin/apt-get','-y','--no-download','--no-install-recommends','-o','Acquire::Retries=0','-o','APT::Get::List-Cleanup=0','-o','Dir::Cache::archives='+str(archives)+'/']
        plan=cmd(*apt,'--no-remove','-s','install',canonical);steps=[x for x in plan.decode().splitlines() if x.startswith(('Inst ','Remv ','Conf '))]
        assert len(steps)==2 and steps[0].startswith('Inst altra-dev ') and steps[1].startswith('Conf altra-dev '),steps
        out.update(declared_libc_floor=floor,actual_installed_libc=libc,apt_plan=steps,package_version=fields['Version'],payload_count=len(data),apt_version=cmd('/usr/bin/apt-get','--version').decode().splitlines()[0],dpkg_version=cmd('/usr/bin/dpkg','--version').decode().splitlines()[0])
        assert digest(canonical)==a.package_sha and digest(a.package)==a.package_sha
        # Debian slim images intentionally exclude documentation by default.
        # Include only this package's exact docs for this disposable apt operation.
        # Keep the existing image, package checks, network and privilege boundaries.
        conf=Path('/etc/dpkg/dpkg.cfg.d/docker')
        rules=conf.read_text().splitlines() if conf.is_file() else []
        out['slim_document_path_exclusions']=[v for v in rules if v.strip().startswith('path-exclude=') and '/usr/share/doc/' in v]
        include=['-o','DPkg::Options::=--path-include=/usr/share/doc/altra-dev','-o','DPkg::Options::=--path-include=/usr/share/doc/altra-dev/*']
        cmd(*apt,*include,'--no-remove','install',canonical);installed=inventory();delta=set(installed)-set(before)
        assert not(set(before)-set(installed)) and len(delta)==1 and next(iter(delta)).startswith('altra-dev\t') and '\tii ' in next(iter(delta)),delta
        state=cmd('/usr/bin/dpkg-query','-W','-f=${Status}\t${Version}','altra-dev').decode();assert state=='install ok installed\t'+fields['Version']
        exe=Path('/usr/bin/altra');assert exe.stat().st_uid==0 and exe.stat().st_mode&0o777==0o755 and digest(exe)==a.binary_sha
        out.update(dpkg_configured_status=state,actual_apt_install_completed=True,installed_executable_sha256_verified=True)
        for path,raw in data.items():assert Path('/'+path).is_file() and digest(Path('/'+path))==hashlib.sha256(raw).hexdigest(),path
        out.update(dpkg_configured_status=state,installed_payload_files_verified=len(data),actual_full_manager_install=True)
        def drop():os.setgroups([]);os.setgid(65534);os.setuid(65534);os.umask(0o077)
        def native(*args):return call(args,env={**env,'HOME':str(home)},privilege=drop)
        assert native('/usr/bin/id','-u').strip()==b'65534'
        doctor=json.loads(native(exe,'doctor','--json'));assert doctor['build']['sha256']==a.binary_sha and not doctor['model']['loaded']
        ids=list(map(int,native(exe,'run-ids',a.tiny,'8','1','9038','2501').split()));assert ids==IDS
        out.update(native_unprivileged_uid=65534,native_output_ids=ids,doctor_build_sha256=doctor['build']['sha256'])
        cmd(*apt,'purge','altra-dev');assert inventory()==before
        assert not exe.exists() and not Path('/'+DOC).exists() and not any(Path('/'+p).exists() for p in data)
        assert sentinel.read_text()=='disposable owner sentinel' and digest(a.package)==a.package_sha and digest(a.tiny)==MODEL_SHA
        out.update(actual_full_manager_purge=True,installed_package_inventory_restored=True,model_archive_cache_unchanged=True)
    out.update(passed=True,scope='actual disposable pinned Debian apt/dpkg install/configure/native CPU/purge',host_system_install=False,network_downloads_from_apt=False,signed=False,published=False,oldest_os_qualified=False)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('package','tiny','output'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--package-sha',required=True);p.add_argument('--binary-sha',required=True);a=p.parse_args()
    out={'schema':1,'kind':'actual-disposable-debian-manager','passed':False}
    try:verify(a,out)
    except BaseException as e:out.update(error_type=type(e).__name__,error=str(e)[:1300]);raise
    finally:
        with a.output.open('x') as f:json.dump(out,f,sort_keys=True,indent=2);f.write('\n')
        print(json.dumps(out,sort_keys=True))

"""Pure fixture checks for the narrowly admitted metadata operation."""
from contextlib import ExitStack
import importlib.util
import os
from pathlib import Path
import stat
import types
import unittest
from unittest.mock import patch

SPEC=importlib.util.spec_from_file_location('aider_guard',Path(__file__).with_name('qualify_aider_local.py'))
guard=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(guard)

class GitMetadataTests(unittest.TestCase):
    def setUp(self):
        self.root=Path('/tmp/case')
        self.cwd=self.root/'fixture'
        self.env={'PATH':'/usr/bin:/bin','PYTHONPATH':'/runtime/packages','HOME':str(self.root/'home'),'XDG_CONFIG_HOME':str(self.root/'home'),'XDG_CACHE_HOME':str(self.root/'home'),'TMPDIR':str(self.root),'AIDER_FIXTURE_ROOT':str(self.root)}
    def gate(self,exe='git',argv=None,cwd=None,env=None,event='subprocess.Popen',file_mode=stat.S_IFREG|0o755,uid=0,which='/usr/bin/git',missing=False,root_ro=True,process_uid=65534,actual_env=None):
        if argv is None:argv=[exe,'version']
        def lstat(path):
            if path=='/usr/bin/git' and missing:raise FileNotFoundError
            return types.SimpleNamespace(st_mode=file_mode if path=='/usr/bin/git' else stat.S_IFDIR|0o755,st_uid=uid if path=='/usr/bin/git' else 0)
        with ExitStack() as stack:
            stack.enter_context(patch.object(guard.os,'geteuid',return_value=process_uid));stack.enter_context(patch.object(guard.Path,'is_file',return_value=True))
            stack.enter_context(patch.object(guard.Path,'read_text',return_value='CapEff:\t0000000000000000\nNoNewPrivs:\t1\n'))
            stack.enter_context(patch.object(guard.socket,'if_nameindex',return_value=[(1,'lo')]))
            stack.enter_context(patch.object(guard.os,'statvfs',return_value=types.SimpleNamespace(f_flag=os.ST_RDONLY if root_ro else 0)))
            stack.enter_context(patch.object(guard.Path,'cwd',return_value=self.cwd));stack.enter_context(patch.object(guard.Path,'resolve',lambda self,**kw:self))
            stack.enter_context(patch.object(guard.os,'lstat',side_effect=lstat));stack.enter_context(patch.object(guard.shutil,'which',return_value=which))
            stack.enter_context(patch.dict(guard.os.environ,self.env if actual_env is None else actual_env,clear=True))
            return guard.git_metadata_gate(event,(exe,argv,cwd,env),self.env,self.cwd,self.root)
    def test_exact_version_metadata(self):
        self.assertEqual(self.gate(),'allowed-exact-git-version')
        self.assertEqual(self.gate(exe='/usr/bin/git',env={**self.env,'LANGUAGE':'C','LC_ALL':'C'},cwd=str(self.cwd)),'allowed-exact-git-version')
    def test_no_other_shapes(self):
        for exe,argv,event in [('/bin/git',['/bin/git','version'],'subprocess.Popen'),('git',['git','--version'],'subprocess.Popen'),('git',['git','version','--build-options'],'subprocess.Popen'),('git',['git','-c','version'],'subprocess.Popen'),('git','git version','subprocess.Popen'),('/bin/sh',['/bin/sh','-c','git version'],'subprocess.Popen'),('git',['git','version'],'os.exec')]:
            self.assertEqual(self.gate(exe=exe,argv=argv,event=event),'not-reviewed-shape')
    def test_identity_and_environment_fail_closed(self):
        for kwargs,reason in [
            ({'missing':True},'git-missing'),({'file_mode':stat.S_IFLNK|0o777},'git-identity-refused'),({'uid':65534},'git-identity-refused'),({'file_mode':stat.S_IFREG|0o775},'git-identity-refused'),({'which':'/bin/git'},'git-identity-refused'),({'env':{**self.env,'GIT_CONFIG_SYSTEM':'/bad'}},'environment-refused'),({'env':{**self.env,'PATH':'/tmp:/usr/bin:/bin'}},'environment-refused'),({'actual_env':{**self.env,'LD_PRELOAD':'/tmp/bad.so'}},'environment-refused'),({'cwd':'/tmp/case/other'},'cwd-refused'),({'cwd':'/tmp/case/fixture/.'},'cwd-refused'),({'process_uid':0},'isolation-refused'),({'root_ro':False},'isolation-refused')]:
            self.assertEqual(self.gate(**kwargs),reason,kwargs)
    def test_unclassified_process_remains_redacted(self):
        self.assertEqual(guard.process_denial_diagnostic('subprocess.Popen',('/usr/bin/uname',['uname','secret'],'/secret',{}))['executable_category'],'system-uname-literal')
        self.assertEqual(guard.process_denial_diagnostic('subprocess.Popen',('/tmp/secret',['secret'],'/secret',{}))['executable_category'],'unclassified')

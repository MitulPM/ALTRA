"""Pure fixture checks for exact pinned image metadata preflight."""
from contextlib import ExitStack
import importlib.util
from pathlib import Path
import stat
import types
import unittest
from unittest.mock import patch
SPEC=importlib.util.spec_from_file_location('aider_docker',Path(__file__).with_name('verify_aider_docker.py'))
host=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(host)

class MetadataTests(unittest.TestCase):
    def inspect(self,uid=0,mode=stat.S_IFREG|0o755,missing=False,which_mismatch=False,abi='cpython-312-x86_64-linux-gnu',release='ID=debian\nVERSION_CODENAME=trixie\n'):
        def info(path):
            path=str(path)
            if missing and path=='/usr/bin/git':raise FileNotFoundError
            return types.SimpleNamespace(st_mode=stat.S_IFDIR|0o755 if path in ('/usr','/usr/bin') else mode,st_uid=0 if path in ('/usr','/usr/bin') else uid,st_size=100)
        with ExitStack() as stack:
            stack.enter_context(patch.object(host.sys,'version_info',(3,12,16)))
            stack.enter_context(patch.object(host.os,'uname',return_value=types.SimpleNamespace(machine='x86_64')))
            stack.enter_context(patch.object(host.sysconfig,'get_config_var',return_value=abi))
            stack.enter_context(patch.object(host.Path,'read_text',return_value=release))
            stack.enter_context(patch.object(host.os,'lstat',side_effect=info))
            stack.enter_context(patch.object(host.Path,'resolve',lambda self,**kw:self))
            stack.enter_context(patch.object(host.shutil,'which',side_effect=lambda name,**kw:'/bin/'+name if which_mismatch else '/usr/bin/'+name))
            stack.enter_context(patch.object(host,'sha',return_value='a'*64))
            return host.official_host_metadata()
    def test_exact_tool_and_python_identity(self):
        r=self.inspect()
        self.assertEqual(r['python_soabi'],'cpython-312-x86_64-linux-gnu')
        self.assertEqual(set(r['tool_identities']),{'git','uname'})
        self.assertEqual(r['tool_identities']['git']['path'],'/usr/bin/git')
        self.assertFalse(r['tools_executed_by_preflight'])
    def test_missing_or_wrong_tools_and_abi_fail_closed(self):
        for kwargs in ({'uid':65534},{'mode':stat.S_IFLNK|0o777},{'mode':stat.S_IFREG|0o775},{'mode':stat.S_IFREG|0o4755},{'which_mismatch':True},{'abi':'other'},{'release':'ID=debian\nVERSION_CODENAME=bookworm'}):
            with self.subTest(kwargs=kwargs),self.assertRaises(AssertionError):self.inspect(**kwargs)
        with self.assertRaises(FileNotFoundError):self.inspect(missing=True)

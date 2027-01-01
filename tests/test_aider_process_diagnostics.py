"""Receipts describe only finite public categories; all processes stay denied."""
import importlib.util
import json
from pathlib import Path
import unittest

SPEC=importlib.util.spec_from_file_location('aider_guard',Path(__file__).with_name('qualify_aider_local.py'))
guard=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(guard)

class ProcessDiagnosticTests(unittest.TestCase):
    def test_exact_known_shapes(self):
        for exe,argv,shape,flag in [
            ('git',['git','version'],'git-version-command','no-options'),
            ('/usr/bin/git',[b'/usr/bin/git',b'--version'],'git-version-flag','version-flag'),
            ('/bin/git',['/bin/git','rev-parse','--git-dir'],'git-rev-parse-git-dir','known-probe-option')]:
            r=guard.process_denial_diagnostic('subprocess.Popen',(exe,argv,'/secret-cwd',{'CREDENTIAL':'secret-environment'}))
            self.assertEqual(r,{'event':'subprocess-popen','executable_category':'system-git-literal','argv_shape':shape,'flag_category':flag})
    def test_unknown_argv_no_disclosures(self):
        for exe,argv in [('/tmp/secret/git',['/tmp/secret/git','version']),('git',['git','version','secret-arg']),('git',['git','--config-env=secret-argument','version']),('git',['git','config','secret-arg']),('git','git version secret'),('git',[4]),('git',['/tmp/secret', 'version'])]:
            r=guard.process_denial_diagnostic('subprocess.Popen',(exe,argv,'/secret-cwd',{'CREDENTIAL':'secret-environment'}))
            self.assertEqual(r['argv_shape'],'unclassified')
            self.assertNotIn('secret',json.dumps(r))
        r=guard.process_denial_diagnostic('os.exec',('/secret-path',['secret-arg'],{'SECRET':'secret-env'}))
        self.assertEqual(r['event'],'exec')
        self.assertNotIn('secret',json.dumps(r))
    def test_existing_denial_policy_unchanged(self):
        # Guard body still raises unconditional process denial; diagnostics
        # are not permission rules and cannot alter acceptance checks.
        source=Path(guard.__file__).read_text()
        self.assertIn("raise RuntimeError('agent command execution refused')",source)
        self.assertIn('and denial=={}',source)

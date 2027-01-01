#!/usr/bin/env python3
"""Independent policy fixtures: never invoke a local brew or modify its state."""
import hashlib,json,os,pathlib,subprocess,sys,tempfile,unittest
from unittest.mock import patch
import verify_homebrew_local as m
class Cleanup(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name);self.keg=self.root/m.NAME;self.opt=self.root/'opt'
        self.exe=self.keg/'0.0.1/bin/altra';self.exe.parent.mkdir(parents=True);self.exe.write_bytes(b'own exact fixture')
        (self.keg/'0.0.1/INSTALL_RECEIPT.json').write_text('{}')
        self.sha=hashlib.sha256(self.exe.read_bytes()).hexdigest();self.tap='altra-local/proof';self.fq=self.tap+'/'+m.NAME
        self.old=['other-formula 1.2'];self.oldt=['other/tap'];self.inventory=self.old+[m.NAME+' 0.0.1'];self.taps=self.oldt+[self.tap]
        self.commands=[];self.mode='ok'
    def text(self,args,env):
        if args[1]=='list':return '\n'.join(self.inventory)
        if args[1]=='tap':return '\n'.join(self.taps)
        raise AssertionError(args)
    def call(self,args,env,timeout=0):
        self.commands.append(args)
        if args[1]=='search':
            assert args==[m.BREW,'search','--formula','/^zlib$/'] and 'HOMEBREW_NO_INSTALL_FROM_API' not in env and env['HOMEBREW_NO_AUTOREMOVE']=='1' and 'HOMEBREW_NO_INSTALL_FROM_API' not in env
            if self.mode=='metadata-timeout':raise subprocess.TimeoutExpired(args,timeout)
            return subprocess.CompletedProcess(args,0,b'zlib\n',b'')
        if args[1]=='uninstall':
            assert args==[m.BREW,'uninstall','--formula','--ignore-dependencies','--verbose',self.fq] and env['HOMEBREW_NO_AUTOREMOVE']=='1' and 'HOMEBREW_NO_INSTALL_FROM_API' not in env
            if self.mode=='timeout':raise subprocess.TimeoutExpired(args,timeout)
            import shutil;shutil.rmtree(self.keg);self.inventory=self.old[:]
        elif args[1]=='untap':
            assert args==[m.BREW,'untap',self.tap] and not self.keg.exists()
            self.taps=self.oldt[:]
        else:raise AssertionError(args)
    def uninstall(self,args,env,keg,opt):
        assert keg==self.keg and opt==self.opt
        self.call(args,env,timeout=300)
        return {"type":"completed"}
    def cleanup(self):
        with patch.object(m,'text',self.text),patch.object(m,'call',self.call),patch.object(m,'uninstall_observed',self.uninstall):
            m.cleanup_owned(self.keg,self.opt,self.fq,self.tap,self.old,self.oldt,self.sha,{'HOMEBREW_NO_INSTALL_FROM_API':'1','HOMEBREW_NO_AUTO_UPDATE':'1'})
    def test_own_only(self):
        self.cleanup();self.assertEqual([x[1] for x in self.commands],['search','uninstall','untap'])
    def test_timeout_no_untap(self):
        self.mode='timeout'
        with self.assertRaises(subprocess.TimeoutExpired):self.cleanup()
        self.assertEqual([x[1] for x in self.commands],['search','uninstall']);self.assertTrue(self.keg.exists())
    def test_metadata_timeout_no_uninstall(self):
        self.mode='metadata-timeout'
        with self.assertRaises(subprocess.TimeoutExpired):self.cleanup()
        self.assertEqual([x[1] for x in self.commands],['search'])
        self.assertTrue(self.keg.exists())
    def test_other_inventory_refused(self):
        self.inventory.append('unexpected 1')
        with self.assertRaises(AssertionError):self.cleanup()
        self.assertEqual(self.commands,[])
    def test_hash_refused(self):
        self.exe.write_bytes(b'tampered')
        with self.assertRaises(AssertionError):self.cleanup()
        self.assertEqual(self.commands,[])
    def test_foreign_opt_refused(self):
        alien=self.root/'other';alien.mkdir();self.opt.symlink_to(alien)
        with self.assertRaises(AssertionError):self.cleanup()
        self.assertEqual(self.commands,[])
    def test_stale_opt_no_untap(self):
        self.opt.symlink_to(self.keg/'0.0.1')
        with self.assertRaises(AssertionError):self.cleanup()
        self.assertEqual([x[1] for x in self.commands],['search','uninstall'])
    def test_floor_observation_no_execution_below(self):
        model=self.root/'model';model.write_bytes(b'123')
        floor=m.native_admission_floor(model.stat().st_size);self.assertEqual(floor,3+272*1024**2)
        p={'status':'observed','runtime_admitted':False,'reservation_guaranteed':False,'admission_upper_bound_bytes':floor-1,'available_bytes':floor-1,'total_bytes':floor*2}
        attempts=[]
        with patch.object(m,'text',return_value=json.dumps(p)),patch.object(m,'call') as run:
            with self.assertRaises(AssertionError):m.wait_native(self.exe,model,{},attempts,deadline_seconds=0)
            run.assert_not_called()
        self.assertEqual(len(attempts),1);self.assertFalse(attempts[0]['executed'])
    def test_observed_command_output_privacy(self):
        payload=b"SECRET-NOT-FOR-RECEIPT unlink warning "+b"x"*90000
        code="import sys;sys.stdout.buffer.write("+repr(payload)+")"
        # Avoid excessive argv; pass a small script file as an independent
        # actual process, not a fake Homebrew acceptance.
        script=self.root/'normal.py';script.write_text(code)
        row=m.uninstall_observed([sys.executable,script],dict(os.environ),self.keg,self.opt,timeout=4,interval=.1)
        self.assertEqual(row['type'],'completed');self.assertEqual(row['stdout']['bytes'],len(payload))
        self.assertEqual(row['stdout']['sha256'],hashlib.sha256(payload).hexdigest())
        self.assertIn('link',row['stdout']['categories']);self.assertNotIn('SECRET-NOT-FOR-RECEIPT',json.dumps(row))
    def test_actual_owned_process_timeout(self):
        script=self.root/'wait.py';script.write_text("import subprocess,sys,time;subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']);print('uninstall started',flush=True);time.sleep(60)")
        with self.assertRaises(m.UninstallHeld) as caught:
            m.uninstall_observed([sys.executable,script],dict(os.environ),self.keg,self.opt,timeout=.65,interval=.2)
        row=caught.exception.receipt;self.assertTrue(row['timed_out']);self.assertTrue(row['own_group_termination_sent'])
        self.assertIn('uninstall',row['stdout']['categories']);self.assertTrue(self.keg.exists())
if __name__=='__main__':unittest.main()

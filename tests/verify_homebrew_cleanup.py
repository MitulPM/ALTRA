#!/usr/bin/env python3
"""Independent policy fixtures: never invoke a local brew or modify its state."""
import hashlib,json,pathlib,subprocess,tempfile,unittest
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
        if args[1]=='uninstall':
            assert args==[m.BREW,'uninstall','--formula','--ignore-dependencies','--verbose',self.fq] and env['HOMEBREW_NO_AUTOREMOVE']=='1'
            if self.mode=='timeout':raise subprocess.TimeoutExpired(args,timeout)
            import shutil;shutil.rmtree(self.keg);self.inventory=self.old[:]
        elif args[1]=='untap':
            assert args==[m.BREW,'untap',self.tap] and not self.keg.exists()
            self.taps=self.oldt[:]
        else:raise AssertionError(args)
    def cleanup(self):
        with patch.object(m,'text',self.text),patch.object(m,'call',self.call):
            m.cleanup_owned(self.keg,self.opt,self.fq,self.tap,self.old,self.oldt,self.sha,{})
    def test_own_only(self):
        self.cleanup();self.assertEqual([x[1] for x in self.commands],['uninstall','untap'])
    def test_timeout_no_untap(self):
        self.mode='timeout'
        with self.assertRaises(subprocess.TimeoutExpired):self.cleanup()
        self.assertEqual([x[1] for x in self.commands],['uninstall']);self.assertTrue(self.keg.exists())
    def test_other_inventory_refused(self):
        self.inventory.append('unexpected 1')
        with self.assertRaises(AssertionError):self.cleanup()
        self.assertEqual(self.commands,[])
    def test_hash_refused(self):
        self.exe.write_bytes(b'tampered')
        with self.assertRaises(AssertionError):self.cleanup()
        self.assertEqual(self.commands,[])
    def test_stale_opt_no_untap(self):
        self.opt.symlink_to(self.keg/'0.0.1')
        with self.assertRaises(AssertionError):self.cleanup()
        self.assertEqual([x[1] for x in self.commands],['uninstall'])
    def test_floor_observation_no_execution_below(self):
        model=self.root/'model';model.write_bytes(b'123')
        floor=m.native_admission_floor(model.stat().st_size);self.assertEqual(floor,3+272*1024**2)
        p={'status':'observed','runtime_admitted':False,'reservation_guaranteed':False,'admission_upper_bound_bytes':floor-1,'available_bytes':floor-1,'total_bytes':floor*2}
        attempts=[]
        with patch.object(m,'text',return_value=json.dumps(p)),patch.object(m,'call') as run:
            with self.assertRaises(AssertionError):m.wait_native(self.exe,model,{},attempts,deadline_seconds=0)
            run.assert_not_called()
        self.assertEqual(len(attempts),1);self.assertFalse(attempts[0]['executed'])
if __name__=='__main__':unittest.main()

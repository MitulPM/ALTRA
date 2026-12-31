#!/usr/bin/env python3
"""Independent shell policy tests; fake Nix commands only, not an installed proof."""
import pathlib,shlex,subprocess,tempfile,unittest
from verify_nix_local import nix_cleanup_script
OUT='/nix/store/'+'0'*32+'-altra-local-dev-proof-0.0.1'
class Policy(unittest.TestCase):
    def test_exact_path_and_bash_syntax(self):
        script=nix_cleanup_script(OUT)
        subprocess.run(['bash','-n'],input=script,text=True,check=True)
        self.assertLess(script.index('delete_exact "$old_env"'),script.index('delete_exact "$old_drv"'))
        self.assertLess(script.index('delete_exact "$old_drv"'),script.index('delete_exact "$old_manifest"'))
        self.assertIn('test "$(nix-store --query --outputs "$old_drv")" = "$old_env"',script)
        self.assertIn('nix-store --query --references "$old_drv" | grep -Fx "$old_manifest"',script)
        self.assertLess(script.index('delete_exact "$old_manifest"'),script.index('delete_exact "'+OUT+'"'))
        for fake in (OUT+'; rm -rf /', '/nix/store/'+'e'*32+'-altra-local-dev-proof-0.0.1','/tmp/altra'):
            with self.assertRaises(AssertionError):nix_cleanup_script(fake)
    def fixture(self,roots,refs,which='old'):
        src=nix_cleanup_script(OUT)
        function=src[src.index('delete_exact() {'):src.index('\ndelete_exact "$old_env"')]
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);old=root/'old';manifest=root/'manifest';new=root/'new';drv=root/'old-drv';newdrv=root/'new-drv';other=root/'other';log=root/'commands'
            for p in (old,manifest,new,drv,newdrv,other):p.write_text('fixture')
            shell='set -euo pipefail\n'+f'old_env={shlex.quote(str(old))}\nold_manifest={shlex.quote(str(manifest))}\nnew_env={shlex.quote(str(new))}\nold_drv={shlex.quote(str(drv))}\nnew_drv={shlex.quote(str(newdrv))}\n'
            shell+=f'log={shlex.quote(str(log))}\nmock_roots={shlex.quote(roots)}\nmock_refs={shlex.quote(str(old) if refs=="self" else refs)}\n'
            shell+='''
nix-store() {
    printf '%s\n' "$*" >>"$log"
    case "$1 $2" in
        "--query --roots") printf '%s' "$mock_roots";;
        "--query --referrers") printf '%s' "$mock_refs";;
        "--option keep-outputs") test "$3" = false && test "$4" = --delete && { test "$5" = "$old_env" || test "$5" = "$old_drv"; } && rm -- "$5";;
        *) exit 99;;
    esac
}
'''
            shell+=function+'\ndelete_exact '+shlex.quote(str({'old':old,'drv':drv,'newdrv':newdrv,'other':other}[which]))+'\n'
            r=subprocess.run(['bash','-c',shell],capture_output=True,text=True)
            calls=log.read_text().splitlines() if log.exists() else []
            return r.returncode,calls,(drv if which=='drv' else old).exists(),other.exists()
    def test_root_refusal(self):
        rc,calls,old,other=self.fixture('/some/root -> /some/path','')
        self.assertNotEqual(rc,0);self.assertEqual(len(calls),2);self.assertTrue(old and other)
    def test_foreign_referrer_refusal(self):
        rc,calls,old,other=self.fixture('','/nix/store/foreign')
        self.assertNotEqual(rc,0);self.assertEqual(len(calls),2);self.assertTrue(old and other)
    def test_self_reference_exact_delete(self):
        rc,calls,old,other=self.fixture('','self')
        self.assertEqual(rc,0);self.assertEqual(len(calls),3);self.assertFalse(old);self.assertTrue(other)
    def test_unowned_path_refusal(self):
        rc,calls,old,other=self.fixture('','','other')
        self.assertNotEqual(rc,0);self.assertFalse(calls);self.assertTrue(old and other)
    def test_exact_old_deriver_delete(self):
        rc,calls,old,other=self.fixture('','','drv')
        self.assertEqual(rc,0);self.assertEqual(len(calls),3);self.assertFalse(old);self.assertTrue(other)
    def test_current_deriver_refusal(self):
        rc,calls,old,other=self.fixture('','','newdrv')
        self.assertNotEqual(rc,0);self.assertFalse(calls);self.assertTrue(old and other)
if __name__=='__main__':unittest.main()

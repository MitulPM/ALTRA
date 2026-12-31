"""Independent observer tests: real disposable subprocesses, not OpenCode acceptance."""
import hashlib,importlib.util,json,os,pathlib,signal,subprocess,sys,time,unittest
path=pathlib.Path(__file__).with_name('verify_opencode_hosted.py')
spec=importlib.util.spec_from_file_location('isolated_opencode_native',path)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class NativeDiagnostics(unittest.TestCase):
    def test_full_concurrent_pipe_drain_and_redaction(self):
        stdout=b'PRIVATE_PROMPT:'+b'x'*180000+b'\nlast'
        stderr=b'ALTRA native local HTTP ready at http://127.0.0.1:43210; bearer required; capped serial sessions.\nALTRA SSE result=peer-unavailable complete=false requested=32 generated=0 PRIVATE_BEARER\n'+b'PRIVATE_SECRET:'+b'x'*180000+b'\ninvalid UTF8:\xff\nallocation failed PRIVATE_PATH\n'
        # Write both streams beyond pipe capacity and force fragmented startup
        # line; bounded readers must avoid deadlock and preserve hashes.
        # Avoid exceeding platform per-argv cap: the fixture constructs the
        # long payload in the child, not an oversized command argument.
        code="import os,time\na=b'PRIVATE_PROMPT:'+b'x'*180000+b'\\nlast'\nb=b'ALTRA native local HTTP ready at http://127.0.0.1:43210; bearer required; capped serial sessions.\\nALTRA SSE result=peer-unavailable complete=false requested=32 generated=0 PRIVATE_BEARER\\n'+b'PRIVATE_SECRET:'+b'x'*180000+b'\\ninvalid UTF8:\\xff\\nallocation failed PRIVATE_PATH\\n'\nos.write(1,a);os.write(2,b[:25]);time.sleep(.02);os.write(2,b[25:])"
        with subprocess.Popen([sys.executable,'-c',code],stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:
            o=m.NativePipe(p.stdout);e=m.NativePipe(p.stderr,stderr=True)
            try:
                self.assertEqual(m.native_ready(p,e,3),43210);self.assertEqual(p.wait(timeout=3),0);o.join();e.join()
                r=m.native_snapshot(p,e,o);self.assertEqual(r['exit_code'],0);self.assertIsNone(r['terminating_signal']);self.assertFalse(r['running'])
                for k,expected in [('stdout',stdout),('stderr',stderr)]:
                    self.assertEqual(r[k]['sha256'],hashlib.sha256(expected).hexdigest());self.assertEqual(r[k]['observed_bytes'],len(expected));self.assertTrue(r[k]['eof']);self.assertFalse(r[k]['read_error']);self.assertEqual(r[k]['overlong_lines'],1)
                self.assertEqual(r['stderr']['fixed_category_counts'],{'native_ready':1,'sse_peer-unavailable':1,'overlong_line':1,'unclassified':1,'allocation_failure':1})
                self.assertNotIn('PRIVATE',json.dumps(r));self.assertNotIn('http://127.0.0.1:',json.dumps(r));self.assertNotIn('invalid UTF8',json.dumps(r))
            finally:
                if p.poll() is None:p.kill();p.wait()
    def test_readiness_line_partial_and_signal_are_distinct(self):
        code="import os,time\nos.write(2,b'ALTRA native local HTTP ready at http://127.0.0.1:12345');time.sleep(5)"
        with subprocess.Popen([sys.executable,'-c',code],stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:
            o=m.NativePipe(p.stdout);e=m.NativePipe(p.stderr,stderr=True)
            try:
                self.assertIsNone(m.native_ready(p,e,.2));before=m.native_snapshot(p,e,o);self.assertTrue(before['running']);self.assertIsNone(before['exit_code']);self.assertIsNone(before['terminating_signal'])
                p.kill();p.wait(timeout=3);o.join();e.join();after=m.native_snapshot(p,e,o)
                self.assertFalse(after['running']);self.assertEqual(after['terminating_signal'],signal.SIGKILL);self.assertIsNone(after['exit_code']);self.assertEqual(after['stderr']['fixed_category_counts'],{'unclassified':1});self.assertTrue(after['stderr']['eof'])
            finally:
                if p.poll() is None:p.kill();p.wait()
    def test_early_exit_without_ready_preserves_bounded_category(self):
        with subprocess.Popen([sys.executable,'-c',"import os;os.write(2,b'Qwen configured context exceeds observed host admission budget; no listener.\\n');raise SystemExit(2)"],stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:
            o=m.NativePipe(p.stdout);e=m.NativePipe(p.stderr,stderr=True)
            try:
                self.assertIsNone(m.native_ready(p,e,3));self.assertEqual(p.wait(timeout=3),2);o.join();e.join();r=m.native_snapshot(p,e,o)
                self.assertEqual(r['stderr']['fixed_category_counts'],{'host_admission_refused':1});self.assertEqual(r['exit_code'],2);self.assertIsNone(r['terminating_signal'])
            finally:
                if p.poll() is None:p.kill();p.wait()
if __name__=='__main__':unittest.main()

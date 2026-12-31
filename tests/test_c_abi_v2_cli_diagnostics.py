"""Retry policy unit contracts, not a native ABI or macOS qualification."""
import contextlib,importlib.util,io,json,pathlib,subprocess,tempfile,unittest
from unittest.mock import patch
p=pathlib.Path(__file__).with_name('verify_c_abi_v2.py');spec=importlib.util.spec_from_file_location('abi_cli',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def result(rc,out=b'',err=b''):return subprocess.CompletedProcess([],rc,out,err)
def plan(size,fit):
    total=313653472;return result(0 if fit else 2,json.dumps({'schema':1,'estimate':True,'family_candidate':'tinystories-llama-reference','context':5,'weights_bytes':size,'headroom_bytes':256*1024*1024,'estimated_total_bytes':total,'observed_available_upper_bound_bytes':total if fit else total-1,'estimated_fit':fit,'runtime_validated':False,'backend':'cpu'}).encode())
GREEDY=result(0,b'{"token_ids":[2501,263,931]}\n');SAMPLE=result(0,b'{"type":"token","id":1}\n{"type":"token","id":2}\n{"type":"token","id":3}\n');ADMISSION=result(2,err=b'\n'.join(m._ADMISSION_LINES)+b'\n')
class NativeOraclePolicy(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.model=pathlib.Path(self.tmp.name)/'model';self.model.write_bytes(b'fixture')
    def tearDown(self):self.tmp.cleanup()
    def test_exact_pressure_recovery_single_retry(self):
        fit=plan(7,True);low=plan(7,False)
        with patch.object(m.subprocess,'run',side_effect=[low,fit,ADMISSION,fit,GREEDY,fit,SAMPLE,fit,SAMPLE]) as run,patch.object(m.time,'sleep'):
            greedy,a,b,e=m.cli_oracles(pathlib.Path('native'),self.model,'Darwin')
        self.assertEqual(greedy,[2501,263,931]);self.assertEqual(run.call_count,9);self.assertEqual(e['native_comparisons'][0]['admission_retries'],1);self.assertEqual(len(e['native_comparisons'][0]['actual_plan_observations']),3);self.assertEqual(len(e['native_comparisons'][0]['actual_native_attempts']),2);self.assertFalse(e['memory_policy_relaxed']);self.assertFalse(e['fallback_reference_used'])
    def test_nonexact_refusal_or_partial_output_never_retried(self):
        for rejected in [result(2,err=b'Conservative memory admission refused.\nextra error\n'),result(2,b'partial',ADMISSION.stderr),result(1,err=b'blood failure: altra.policy.AdmissionError\n')]:
            diag=io.StringIO()
            with patch.object(m.subprocess,'run',side_effect=[plan(7,True),rejected]) as run,contextlib.redirect_stderr(diag):
                with self.assertRaises(AssertionError):m.cli_oracles(pathlib.Path('native'),self.model,'Darwin')
            self.assertEqual(run.call_count,2);self.assertIn('native_cli_qualification_failed',diag.getvalue());self.assertIn('stderr_sha256',diag.getvalue())
        self.assertFalse(m.exact_cli_admission_refusal(result(2,b'partial',ADMISSION.stderr)))
    def test_sampler_generic_failure_no_retry_and_redaction(self):
        diag=io.StringIO();rejected=result(1,err=b'blood failure: altra.policy.AdmissionError\nPRIVATE_API_KEY=secret\n')
        with patch.object(m.subprocess,'run',side_effect=[plan(7,True),GREEDY,plan(7,True),rejected]) as run,contextlib.redirect_stderr(diag):
            with self.assertRaises(AssertionError):m.cli_oracles(pathlib.Path('native'),self.model,'Darwin')
        self.assertEqual(run.call_count,4);self.assertIn('blood failure: altra.policy.AdmissionError',diag.getvalue());self.assertNotIn('PRIVATE_API_KEY',diag.getvalue());self.assertNotIn('secret',diag.getvalue())
    def test_second_exact_refusal_is_final(self):
        diag=io.StringIO()
        with patch.object(m.subprocess,'run',side_effect=[plan(7,True),ADMISSION,plan(7,True),ADMISSION]) as run,contextlib.redirect_stderr(diag):
            with self.assertRaises(AssertionError):m.cli_oracles(pathlib.Path('native'),self.model,'Darwin')
        self.assertEqual(run.call_count,4);self.assertEqual(json.loads(diag.getvalue())['native_comparisons'][0]['admission_retries'],1)
if __name__=='__main__':unittest.main()

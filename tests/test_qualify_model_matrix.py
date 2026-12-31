import json
from pathlib import Path
import tempfile
import unittest
import qualify_model_matrix as matrix
BASE=Path(__file__).with_name("benchmark_profiles.json")

class MatrixTest(unittest.TestCase):
    def test_frozen_profiles(self):
        for name in matrix.PROFILE_COMMANDS:
            p,h=matrix.load_profile(BASE,name)
            self.assertEqual(len(h),64)
            self.assertTrue(p["cases"])
    def test_alternate_arithmetic_identity_and_unchanged_manifest(self):
        original=BASE.read_bytes()
        p,h=matrix.load_profile(BASE,"stories15m-q8")
        base=matrix.run(Path("/missing/bin"),Path("/missing/server"),Path("/missing/model"),p,h,
                        "stories15m-q8","strict",1,5,False,10)
        alternate=matrix.run(Path("/missing/bin"),Path("/missing/server"),Path("/missing/model"),p,h,
                             "stories15m-q8","strict",1,5,False,10,"x86-q8-activation")
        self.assertEqual(alternate["status"],"blocked_model_missing")
        self.assertEqual(alternate["profile"]["strict_command"],"run-ids-fast")
        self.assertEqual(alternate["manifest_sha256"],base["manifest_sha256"])
        self.assertEqual(alternate["manifest_altra_command"],"run-ids-fast")
        self.assertEqual(alternate["effective_altra_command"],"run-ids-q8a")
        self.assertEqual(alternate["summary"]["arithmetic_mode"],"x86-q8-activation")
        self.assertEqual(alternate["summary"]["effective_altra_command"],"run-ids-q8a")
        self.assertNotEqual(alternate["execution_contract_sha256"],base["execution_contract_sha256"])
        self.assertEqual(base["effective_altra_command"],"run-ids-fast")
        self.assertEqual(BASE.read_bytes(),original)
        self.assertFalse(alternate["summary"]["quality_gate_passed"])
    def test_dense_lanes_preserve_frozen_profile(self):
        p,h=matrix.load_profile(BASE,"lfm25-dense-q8")
        r=matrix.run(Path("/missing/bin"),Path("/missing/server"),Path("/missing/model"),p,h,
                     "lfm25-dense-q8","strict",1,5,False,10,"x86-q8-activation-lanes")
        self.assertEqual(r["status"],"blocked_model_missing")
        self.assertEqual(r["manifest_altra_command"],"lfm-run-ids-fast")
        self.assertEqual(r["effective_altra_command"],"lfm-run-ids-compat")
        with self.assertRaises(ValueError):
            matrix.resolve_command(p,"lfm25-dense-q8","strict",2,"x86-q8-activation-lanes")
        with self.assertRaises(ValueError):
            matrix.resolve_command(p,"lfm25-dense-q8","best_supported",1,"x86-q8-activation-lanes")
    def test_moe_comparator_registered_only_for_strict_single_worker(self):
        original=BASE.read_bytes()
        p,h=matrix.load_profile(BASE,"lfm2-moe-q8")
        default=matrix.resolve_command(p,"lfm2-moe-q8","strict",1,"manifest")
        alternate=matrix.run(Path("/missing/bin"),Path("/missing/server"),Path("/missing/model"),p,h,
                             "lfm2-moe-q8","strict",1,5,False,10,"x86-q8-moe-comparator")
        self.assertEqual(default,"moe-run-ids")
        self.assertEqual(alternate["effective_altra_command"],"moe-run-ids-compat")
        self.assertEqual(alternate["manifest_altra_command"],default)
        self.assertEqual(alternate["status"],"blocked_model_missing")
        self.assertFalse(alternate["summary"]["quality_gate_passed"])
        for profile,track,workers in [("lfm2-moe-q8","strict",2),("lfm2-moe-q8","best_supported",1),("lfm25-dense-q8","strict",1)]:
            candidate,_=matrix.load_profile(BASE,profile)
            with self.assertRaises(ValueError):
                matrix.resolve_command(candidate,profile,track,workers,"x86-q8-moe-comparator")
        self.assertEqual(BASE.read_bytes(),original)
    def test_alternate_arithmetic_rejects_unregistered_cells_before_io(self):
        for profile,track,workers in [
            ("lfm25-dense-q8","strict",1),("lfm2-moe-q8","strict",1),
            ("stories15m-q8","best_supported",1),("stories15m-q8","strict",2),
        ]:
            p,h=matrix.load_profile(BASE,profile)
            r=matrix.run(Path("/missing/bin"),Path("/missing/server"),Path("/missing/model"),p,h,
                         profile,track,workers,5,False,10,"x86-q8-activation")
            self.assertEqual(r["status"],"unsupported_arithmetic")
            self.assertIsNone(r["effective_altra_command"])
            self.assertFalse(r["summary"]["quality_gate_passed"])
            self.assertEqual(r["pairs"],[])
        p,h=matrix.load_profile(BASE,"stories15m-q8")
        altered=dict(p,strict_command="run-ids-q8a")
        r=matrix.run(Path("/missing/bin"),Path("/missing/server"),Path("/missing/model"),altered,h,
                     "stories15m-q8","strict",1,5,False,10,"x86-q8-activation")
        self.assertEqual(r["status"],"unsupported_arithmetic")
    def test_reject_changed_official_hash(self):
        with tempfile.TemporaryDirectory() as t:
            data=json.loads(BASE.read_text()); data["profiles"]["lfm25-dense-q8"]["model_sha256"]="0"*64
            path=Path(t)/"manifest.json";path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,"artifact hash changed"):matrix.load_profile(path,"lfm25-dense-q8")
    def test_moe_missing_file_blocked(self):
        p,h=matrix.load_profile(BASE,"lfm2-moe-q8")
        r=matrix.run(Path("/missing/bin"),Path("/missing/server"),Path("/missing/model"),p,h,"lfm2-moe-q8","strict",1,5,False,10)
        self.assertEqual(r["status"],"blocked_model_missing")
        self.assertFalse(r["summary"]["quality_gate_passed"])
    def test_dense_vocab_and_cache(self):
        p,_=matrix.load_profile(BASE,"lfm25-dense-q8");c=p["cases"][0]
        obj={"tokens":[124894,72,585],"truncated":False,"tokens_evaluated":1,"tokens_predicted":3,"stop_type":"limit",
             "timings":{"cache_n":0,"prompt_n":1,"predicted_n":3,"prompt_ms":1.0,"predicted_ms":1.0},
             "generation_settings":{"seed":1,"temperature":0,"top_k":0,"top_p":1,"min_p":0,"repeat_penalty":1,"n_predict":3,
             "stream":False,"ignore_eos":False,"presence_penalty":0,"frequency_penalty":0,"dry_multiplier":0,"speculative.types":"none"}}
        self.assertEqual(matrix.qualify_server(obj,c,p),"success")
        obj["timings"]["cache_n"]=1
        self.assertEqual(matrix.qualify_server(obj,c,p),"cache_or_prompt_mismatch")
    def test_smoke_cannot_pass_gate(self):
        p,_=matrix.load_profile(BASE,"lfm25-dense-q8")
        rows=[]
        for case in p["cases"]:
            for i in (0,1):
                a={"tokens":[1,2,3],"process_ns":10}
                l={"tokens":[1,2,3],"request_ns":5,"response":{"timings":{"prompt_ms":1,"predicted_ms":2}}}
                rows.append({"case_id":case["id"],"phase":"warmup" if not i else "measured","quality":"exact_tokens","altra":a,"llama":l})
        r=matrix.summarize(p,rows,1,True,True,"strict")
        self.assertTrue(r["exact_token_quality_observed"])
        self.assertFalse(r["quality_gate_passed"])
        self.assertFalse(r["matched_speed_comparison"])
    def test_unsupported_tuning_is_explicit(self):
        p,h=matrix.load_profile(BASE,"stories15m-q8")
        r=matrix.run(Path("/missing/bin"),Path("/missing/server"),Path("/missing/model"),p,h,"stories15m-q8","best_supported",4,5,False,10)
        self.assertEqual(r["status"],"unsupported_tuned_profile")
if __name__=="__main__":unittest.main()

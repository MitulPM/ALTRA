"""Independent regression tests for the matched short resident witness."""
import copy
import unittest
from pathlib import Path
from qualify_model_matrix import load_profile
from qualify_resident_cpu import PROFILE, qualify_altra, summarize

class MatchedQualificationTests(unittest.TestCase):
    def setUp(self):
        self.profile,_=load_profile(Path(__file__).with_name("benchmark_profiles.json"),PROFILE)
        self.rows=[]
        for case in self.profile["cases"]:
            tokens=[3]*case["output_count"]
            for i in range(6):
                self.rows.append({"case_id":case["id"],"pair":i,"phase":"warmup" if i==0 else "measured",
                    "quality":"exact_tokens","altra":{"tokens":tokens,"completed_request_ns":42},
                    "llama":{"tokens":tokens,"completed_request_ns":21}})
    def summary(self,rows=None,stable=True,startup=True,clean=True):
        return summarize(self.profile,self.rows if rows is None else rows,5,stable,startup,clean,"x86-q8-activation")
    def test_complete_is_observed_but_not_entire_gate(self):
        s=self.summary()
        self.assertTrue(s["matched_short_resident_task_observed"])
        self.assertFalse(s["v8_performance_gate_passed"])
        self.assertFalse(s["matched_engine_phase_comparison"])
        self.assertEqual(len(s["cases"][0]["pair_samples_ns"]),5)
        self.assertEqual(s["cases"][0]["altra"]["median_ns"],42)
    def test_missing_last_pair_is_refused(self):
        self.assertFalse(self.summary(self.rows[:-1])["matched_short_resident_task_observed"])
    def test_warmup_mismatch_refuses_even_valid_measured(self):
        rows=copy.deepcopy(self.rows);rows[0]["quality"]="mismatch"
        self.assertFalse(self.summary(rows)["matched_short_resident_task_observed"])
    def test_mismatch_and_zero_timing_refuse(self):
        rows=copy.deepcopy(self.rows)
        rows[3]["llama"]["tokens"]=[4]*8
        self.assertFalse(self.summary(rows)["matched_short_resident_task_observed"])
        rows=copy.deepcopy(self.rows);rows[3]["altra"]["completed_request_ns"]=0
        self.assertFalse(self.summary(rows)["matched_short_resident_task_observed"])
    def test_hash_startup_cleanup_required(self):
        self.assertFalse(self.summary(stable=False)["matched_short_resident_task_observed"])
        self.assertFalse(self.summary(startup=False)["matched_short_resident_task_observed"])
        self.assertFalse(self.summary(clean=False)["matched_short_resident_task_observed"])
    def test_model_identity_output_length_eos_explicit(self):
        case=self.profile["cases"][0]
        response={"schema":1,"model":"tinystories-llama-reference","sha256":self.profile["model_sha256"],
                  "finish_reason":"length","token_ids":[3]*8}
        self.assertEqual(qualify_altra(response,case,self.profile),"success")
        response["sha256"]="0"*64
        self.assertEqual(qualify_altra(response,case,self.profile),"model_identity_mismatch")
        response["sha256"]=self.profile["model_sha256"];response["token_ids"]=[2]+[3]*7
        self.assertEqual(qualify_altra(response,case,self.profile),"incomplete_or_eos_not_matched")
        response["token_ids"]=[3]*7
        self.assertEqual(qualify_altra(response,case,self.profile),"incomplete_or_eos_not_matched")


class MoeResidentWitnessTests(unittest.TestCase):
    def setUp(self):
        from qualify_resident_cpu import PROFILE_MOE
        self.p,_=load_profile(Path(__file__).with_name("benchmark_profiles.json"),PROFILE_MOE)
    def test_model_identity_and_eos_bounds_separate(self):
        case=self.p["cases"][0]
        response={"schema":1,"model":"lfm2-moe-pinned-q8","sha256":self.p["model_sha256"],
                  "finish_reason":"length","token_ids":[37009,535,835]}
        self.assertEqual(qualify_altra(response,case,self.p),"success")
        response["model"]="tinystories-llama-reference"
        self.assertEqual(qualify_altra(response,case,self.p),"model_identity_mismatch")
        response["model"]="lfm2-moe-pinned-q8";response["token_ids"]=[37009,65536,835]
        self.assertEqual(qualify_altra(response,case,self.p),"invalid_tokens")
        response["token_ids"]=[7,535,835]
        self.assertEqual(qualify_altra(response,case,self.p),"incomplete_or_eos_not_matched")
    def test_mode_profile_mismatch_refuses_before_io(self):
        from qualify_resident_cpu import run,PROFILE_MOE
        with self.assertRaisesRegex(ValueError,"invalid benchmark configuration"):
            run(Path("/missing"),Path("/missing"),Path("/missing"),self.p,"hash",5,"scalar",30,PROFILE_MOE)

class QwenResidentWitnessTests(unittest.TestCase):
    def test_exploratory_manifest_and_mode_separation(self):
        from qualify_resident_cpu import PROFILE_QWEN,load_qwen,run
        p,_=load_qwen(Path(__file__).with_name("qwen_resident_exploratory.json"))
        self.assertEqual(p["scope"],"exploratory-not-frozen-v8")
        self.assertEqual(p["llama_effective_context"],256)
        with self.assertRaisesRegex(ValueError,"invalid benchmark configuration"):
            run(Path("/missing"),Path("/missing"),Path("/missing"),p,"hash",5,"scalar",30,PROFILE_QWEN)
        case=p["cases"][0]
        answer={"schema":1,"model":"qwen25-pinned-q8","sha256":p["model_sha256"],"finish_reason":"length","token_ids":[271,40,1079]}
        self.assertEqual(qualify_altra(answer,case,p),"success")
        answer["token_ids"]=[271,40,151936]
        self.assertEqual(qualify_altra(answer,case,p),"invalid_tokens")

if __name__=="__main__":unittest.main()

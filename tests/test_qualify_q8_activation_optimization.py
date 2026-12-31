import copy
from pathlib import Path
import unittest
from qualify_model_matrix import load_profile
from qualify_q8_activation_optimization import summarize, ENGINES, PROFILE

class TripleGateTests(unittest.TestCase):
    def setUp(self):
        self.p,_=load_profile(Path(__file__).with_name("benchmark_profiles.json"),PROFILE)
        self.rows=[]
        for c in self.p["cases"]:
            for i in range(6):
                row={"case_id":c["id"],"pair":i,"phase":"warmup" if i==0 else "measured","quality":"exact_tokens"}
                for e,n in zip(ENGINES,(100,20,15)):
                    row[e]={"tokens":[3]*c["output_count"],"status":"success","completed_request_ns":n}
                self.rows.append(row)
    def test_pass_is_local_only(self):
        r=summarize(self.p,self.rows,5,True,True)
        self.assertTrue(r["local_optimization_gate_passed"])
        self.assertFalse(r["v8_performance_gate_passed"])
        self.assertEqual(r["cases"][0]["paired_baseline_latency_reduction_median"],.8)
    def test_zero_timer_and_wrong_tokens_refuse(self):
        rows=copy.deepcopy(self.rows);rows[-1]["candidate"]["completed_request_ns"]=0
        self.assertFalse(summarize(self.p,rows,5,True,True)["local_optimization_gate_passed"])
        rows=copy.deepcopy(self.rows);rows[2]["llama"]["tokens"]=[4]*8
        self.assertFalse(summarize(self.p,rows,5,True,True)["local_optimization_gate_passed"])
    def test_mismatch_regression_and_missing_pair_refuse(self):
        for i in range(1,6):self.rows[i]["candidate"]["completed_request_ns"]=97
        self.assertFalse(summarize(self.p,self.rows,5,True,True)["local_optimization_gate_passed"])
        self.assertFalse(summarize(self.p,self.rows[:-1],5,True,True)["matched_short_resident_task_observed"])
        self.assertFalse(summarize(self.p,self.rows,5,False,True)["matched_short_resident_task_observed"])
        self.assertFalse(summarize(self.p,self.rows,5,True,False)["matched_short_resident_task_observed"])

if __name__=="__main__":unittest.main()

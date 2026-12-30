import unittest
import qualify_sustained as q

FIXTURE=b"""ALTRA phase-profile schema=2 model=tinystories-q8 mode=cpu-simd setup_ns=10 prefill_ns=20 first_token_ready_ns=31 end_to_end_in_process_ns=46 prompt_count=1 output_count=3 worker_cap=1
memory rss_bytes=4096 peak_rss_bytes=8192 pss_bytes=unknown
decode_token_index=1 elapsed_ns=5
decode_token_index=2 elapsed_ns=10
committed_token=9
committed_token=8
committed_token=7
"""
class ProfileTest(unittest.TestCase):
    def test_exact_profile(self):
        result=q.parse_profile(FIXTURE,"fast",[9,8,7])
        self.assertEqual(result["tokens"],[9,8,7])
        self.assertIsNone(result["memory"]["pss_bytes"])
        self.assertEqual(result["decode_inter_token_ns"],[5,10])
    def test_reject_quality_mismatch(self):
        with self.assertRaisesRegex(ValueError,"quality mismatch"):
            q.parse_profile(FIXTURE,"fast",[9,8,6])
    def test_reject_bad_time(self):
        with self.assertRaisesRegex(ValueError,"invalid chronology"):
            q.parse_profile(FIXTURE.replace(b"first_token_ready_ns=31",b"first_token_ready_ns=21"),"fast",[9,8,7])
    def test_reject_mode_mismatch(self):
        with self.assertRaisesRegex(ValueError,"wrong phase"):
            q.parse_profile(FIXTURE,"scalar",[9,8,7])
    def test_reject_decode_gap(self):
        with self.assertRaisesRegex(ValueError,"invalid decode sequence"):
            q.parse_profile(FIXTURE.replace(b"decode_token_index=2",b"decode_token_index=3"),"fast",[9,8,7])

if __name__=="__main__": unittest.main()

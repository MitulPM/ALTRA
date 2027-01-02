import unittest
from verify_qwen3_reasoning import matched_verb
class MatchedPolicy(unittest.TestCase):
    def test_exact_provenance_only(self):
        p={"mapping_observed":True,"mapping_identity_verified":True,"server_sha256":"83e9fb9dc312deff07f9fc13b8d1d1bba6c0f4831e0120f48ce020832ab2b006"}
        for name,digest,verb in [
          ("libggml-cpu-zen4.so","fcb1eb0149f3f6c1b603ecfb9a6a504564c953ffb913e876805cbcce073854eb","qwen3-reasoning"),
          ("libggml-cpu-haswell.so","7ab1392367056d0cedb1295921cc2ede1008a1a09e737c9145587a2387d4b225","qwen3-reasoning-avx2")]:
            row={"name":name,"sha256":digest}
            q={**p,"mapped_cpu_dsos":[row]}
            self.assertEqual(matched_verb(q),verb)
            for bad in ({**q,"mapping_observed":False},{**q,"mapping_identity_verified":False},{**q,"server_sha256":"0"*64},{**q,"mapped_cpu_dsos":[]},
                        {**q,"mapped_cpu_dsos":[row,row]},{**q,"mapped_cpu_dsos":[{**row,"sha256":"0"*64}]}):
                with self.assertRaises(AssertionError):matched_verb(bad)

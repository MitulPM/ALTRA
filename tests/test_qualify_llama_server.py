import unittest
import qualify_llama_server as witness

class WitnessTest(unittest.TestCase):
    def response(self):
        settings={"seed":1,"temperature":0,"top_k":0,"top_p":1,"min_p":0,
            "repeat_penalty":1,"n_predict":8,"stream":False,"ignore_eos":False,
            "presence_penalty":0,"frequency_penalty":0,"dry_multiplier":0,"speculative.types":"none"}
        return {"tokens":[9]*8,"truncated":False,"tokens_evaluated":3,
            "timings":{"cache_n":0,"prompt_n":3,"prompt_ms":1,"predicted_n":8,"predicted_ms":1},
            "generation_settings":settings,"tokens_predicted":8,"stop_type":"limit"}
    def test_full_match(self):
        self.assertEqual(witness.qualify_server(self.response(),[1,2,3]),"success")
    def test_cache_hit_invalidates(self):
        data=self.response()
        data["timings"]["cache_n"]=1
        self.assertEqual(witness.qualify_server(data,[1,2,3]),"cache_or_prompt_mismatch")
    def test_wrong_temperature_invalidates(self):
        data=self.response()
        data["generation_settings"]["temperature"]=.8
        self.assertEqual(witness.qualify_server(data,[1,2,3]),"sampling_mismatch")
    def test_early_eos_not_matched(self):
        data=self.response()
        data["tokens"]=[2]
        self.assertEqual(witness.qualify_server(data,[1,2,3]),"incomplete_or_eos_not_matched")
    def test_bool_token_invalid(self):
        data=self.response()
        data["tokens"][0]=True
        self.assertEqual(witness.qualify_server(data,[1,2,3]),"invalid_tokens")

if __name__=="__main__": unittest.main()

"""Independent reproducibility contract; original v8 matrix remains byte frozen."""
import hashlib
import json
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parent.parent

class CorpusInventory(unittest.TestCase):
    def test_exact_versioned_artifacts_and_negative_receipt(self):
        doc=json.loads((ROOT/"tests/corpus_inventory.json").read_text())
        self.assertEqual(doc["schema"],1)
        self.assertEqual(doc["revision"],"altra-native-token-corpus-v1")
        self.assertEqual(doc["comparator"],{"version":"b13368","source_commit":"7b923e60a"})
        self.assertEqual(doc["deterministic_sampling"]["seed"],1)
        paths=set()
        for row in doc["artifacts"]:
            f=ROOT/row["file"]
            self.assertTrue(f.resolve().is_relative_to(ROOT))
            self.assertNotIn(row["file"],paths);paths.add(row["file"])
            self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(),row["sha256"],row["file"])
        self.assertIn("docs/evidence/sprint-19-rejected-f16.json",paths)
        self.assertEqual(hashlib.sha256((ROOT/"tests/benchmark_profiles.json").read_bytes()).hexdigest(),"64f49f81923fd66982c11cb3c810e6493d2edda9b46f52e21e2a655ccfac7449")
    def test_all_raw_corpora_have_exact_ids_and_model_identity(self):
        for filename in ("benchmark_profiles.json","altra-prefill-exploratory-manifest.json","qwen_resident_exploratory.json"):
            manifest=json.loads((ROOT/"tests"/filename).read_text())
            self.assertEqual(manifest["llama_cpp"],{"build_number":13368,"commit":"7b923e60a"})
            for name,p in manifest["profiles"].items():
                self.assertRegex(p["model_sha256"],r"^[0-9a-f]{64}$")
                cases=set()
                for c in p["cases"]:
                    self.assertNotIn(c["id"],cases);cases.add(c["id"])
                    self.assertTrue(c["prompt"] and all(type(i) is int and 0<=i<p["vocab"] for i in c["prompt"]))
                    self.assertGreater(c["output_count"],0)
                    self.assertLessEqual(len(c["prompt"])+c["output_count"],p["context"])

class ComparatorSettings(unittest.TestCase):
    def test_harness_controls_agree_with_corpus(self):
        import qualify_model_matrix as matrix
        import qualify_llama_server as tiny
        d=json.loads((ROOT/"tests/corpus_inventory.json").read_text())
        raw={"id":"case","prompt":[1,306,1724],"output_count":8}
        a,b=matrix.payload(raw),tiny.payload(raw["prompt"])
        for key,value in d["deterministic_sampling"].items():
            if key=="no_prompt_kv_reuse":continue
            self.assertEqual(a[key],value);self.assertEqual(b[key],value)
        self.assertEqual(a,b)
        self.assertEqual(a["cache_prompt"],False)
        args=matrix.server_args("server","model",12345,{"context":128},1)
        for key,value in (("-t","1"),("-tb","1"),("-ngl","0"),("-c","128"),("-ctk","f32"),("-ctv","f32"),("-fa","off"),("--cache-reuse","0")):
            self.assertEqual(args[args.index(key)+1],value)
        for flag in ("--offline","--no-cache-prompt","--no-cache-idle-slots","--no-context-shift"):
            self.assertIn(flag,args)

if __name__=="__main__":unittest.main()

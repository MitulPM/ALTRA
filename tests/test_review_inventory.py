"""Independent repository tooling tests; not inference qualification."""
import importlib.util, pathlib, shutil, tempfile, unittest, json
ROOT=pathlib.Path(__file__).resolve().parents[1]
def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/"tools"/(name+".py"))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
dep=load("dependency_inventory")
up=load("upstream_inventory")
class InventoryTests(unittest.TestCase):
    def test_lock(self):
        expected=json.loads((ROOT/"docs/dependencies.lock.json").read_text())
        self.assertEqual(dep.inventory(ROOT),expected)
        self.assertEqual(expected["runtime"]["sdk_runtime_dependencies"],[])
        self.assertFalse(expected["review"]["model_weights_bundled"])
    def test_mutations(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)
            for file in [*dep.LICENSES,"package.blood","sdk/python/pyproject.toml","sdk/python/build-requirements.lock","tests/reference-oracle-requirements.lock","tests/unigram-reference-requirements.lock","tests/jsonschema-requirements.lock","tests/upstream-sdk-requirements.lock","docs/upstream-sdk-wheel-lock.json"]:
                f=p/file;f.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/file,f)
            shutil.copytree(ROOT/".github/workflows",p/".github/workflows")
            f=p/".github/workflows/native-ci.yml"
            old=f.read_text()
            for changed in [old.replace("actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683","actions/checkout@v4"),
                            old.replace("6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b","0"*64),
                            old+'\n# https://github.com/foo/bar/releases/download/latest/binary.zip\n']:
                f.write_text(changed)
                with self.assertRaises(ValueError):dep.inventory(p)
            f.write_text(old)
            lock=p/"sdk/python/build-requirements.lock";original=lock.read_text()
            mutated=original.replace("84.1.0","84.1.1")
            self.assertNotEqual(mutated,original)
            lock.write_text(mutated)
            with self.assertRaises(ValueError):dep.inventory(p)
            lock.write_text(original)
            oracle=p/"tests/reference-oracle-requirements.lock"; oracle_original=oracle.read_text()
            oracle.write_text(oracle_original.replace("2.3.5","2.3.6"))
            with self.assertRaises(ValueError):dep.inventory(p)
            oracle.write_text(oracle_original)
            unigram=p/"tests/unigram-reference-requirements.lock"; unigram_original=unigram.read_text()
            unigram.write_text(unigram_original.replace("0.2.1","0.2.2"))
            with self.assertRaises(ValueError):dep.inventory(p)
            unigram.write_text(unigram_original)
            schema=p/"tests/jsonschema-requirements.lock"; schema_original=schema.read_text()
            schema.write_text(schema_original.replace("jsonschema==4.26.0","jsonschema==4.26.1"))
            with self.assertRaises(ValueError):dep.inventory(p)
            schema.write_text(schema_original)
            upstream=p/"tests/upstream-sdk-requirements.lock"; upstream_original=upstream.read_text()
            upstream.write_text(upstream_original.replace("openai==3.77.0","openai==3.77.1"))
            with self.assertRaises(ValueError):dep.inventory(p)
            upstream.write_text(upstream_original)
            f=p/"sdk/python/pyproject.toml";f.write_text(f.read_text().replace("dependencies = []",'dependencies = ["torch"]'))
            with self.assertRaises(ValueError):dep.inventory(p)
    def test_metadata(self):
        a="a"*40;b="b"*40;c="c"*40
        def mock(repo,suffix):
            if suffix.startswith("commits/"):return {"sha":a,"commit":{"tree":{"sha":b}}}
            return {"sha":b,"truncated":False,"tree":[
              {"path":"src/models/foo.cpp","type":"blob","sha":c},
              {"path":"ggml/src/ggml-vulkan","type":"tree","sha":c},
              {"path":"ggml/include/gguf.h","type":"blob","sha":c},
              {"path":"models/ignore.gguf","type":"blob","sha":c}]}
        before=up.snapshot("ggml-org/llama.cpp","old",mock)
        self.assertEqual(len(before["records"]),3)
        self.assertNotIn("models/ignore.gguf",before["records"])
        after={"records":dict(before["records"])}
        after["records"]["src/models/foo.cpp"]={"kind":"architecture","git_object_sha":a}
        del after["records"]["ggml/include/gguf.h"]
        after["records"]["src/models/new.cpp"]={"kind":"architecture","git_object_sha":a}
        self.assertEqual({x["change"] for x in up.changes(before,after)},{"modified","removed","added"})
        with self.assertRaises(ValueError):
            up.snapshot("ggml-org/llama.cpp","old",lambda r,s:{"sha":b,"truncated":True} if s.startswith("git/") else mock(r,s))
        with self.assertRaises(ValueError):up.fetch("untrusted/repo","commits/main")
if __name__=="__main__":unittest.main()

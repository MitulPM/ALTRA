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
    def test_qwen_extracted_shell_preserves_reviewed_artifacts(self):
        shell=ROOT/"scripts/qualify-qwen.sh"
        with tempfile.TemporaryDirectory() as td:
            d=pathlib.Path(td)/"repo";shutil.copytree(ROOT,d,ignore=shutil.ignore_patterns(".git","__pycache__"))
            script=d/"scripts/qualify-qwen.sh"
            original=script.read_text()
            digest="ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e"
            self.assertIn(digest,original)
            script.write_text(original.replace(digest,"0"*64))
            with self.assertRaisesRegex(ValueError,"Missing reviewed digest"):dep.inventory(d)
            script.write_text(original)
            workflow=d/".github/workflows/qwen-qualification.yml"
            workflow.write_text(workflow.read_text().replace("bash scripts/qualify-qwen.sh qwen3-auto","echo skipped"))
            with self.assertRaisesRegex(ValueError,"Missing Qwen qualification lane"):dep.inventory(d)
    def test_reviewed_scoop_git_source(self):
        src=dep.reviewed_git_sources(ROOT)[0]
        self.assertEqual(src["git_commit"],"b588a06e41d920d2123ec70aee682bae14935939")
        self.assertEqual(src["license"],"Unlicense OR MIT")
        self.assertIsNone(src["archive_sha256"])
        self.assertFalse(src["advisory_coverage_guaranteed"])
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)
            for name in [src["script"],*src["workflows"],*([src["cpu_artifact_script"],src["cpu_artifact_workflow"]] if "cpu_artifact_script" in src else [])]:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,p)
            self.assertEqual(dep.reviewed_git_sources(root),[src])
            p=root/src["script"];original=p.read_text()
            p.write_text(original.replace(src["git_commit"],"0"*40))
            with self.assertRaises(ValueError):dep.reviewed_git_sources(root)
            p.write_text(original)
            p=root/src["workflows"][0];p.write_text(p.read_text().replace("python tests/verify_scoop_local.py --packager","python tests/other.py --packager"))
            with self.assertRaises(ValueError):dep.reviewed_git_sources(root)
    def test_reviewed_arch_oci_pin(self):
        images=dep.reviewed_oci_images(ROOT)
        self.assertEqual(len(images),12)
        for src in images:
            self.assertTrue(src["image"].endswith(src["manifest_sha256"]))
            self.assertIsNone(src["archive_sha256"])
            self.assertIsNone(src["advisory_coordinate"])
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)
            for src in images:
                for name in [src["script"],*src["workflows"],*([src["cpu_artifact_script"],src["cpu_artifact_workflow"]] if "cpu_artifact_script" in src else [])]:
                    dst=root/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
            self.assertEqual(dep.reviewed_oci_images(root),images)
            for src in images:
                p=root/(src["workflows"][0] if src.get("pin_location")=="workflow" else src["script"]);old=p.read_text()
                p.write_text(old.replace(src["manifest_sha256"],"0"*64))
                with self.assertRaises(ValueError):dep.reviewed_oci_images(root)
                p.write_text(old)
    def test_reviewed_debian_floor_matrix(self):
        images=dep.reviewed_debian_floor_oci(ROOT);self.assertEqual(len(images),4)
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)
            for name in (images[0]["script"],*images[0]["workflows"]):
                dst=root/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
            for workflow in images[0]["workflows"]:
                f=root/workflow;original=f.read_text()
                for old,new in [("linux-x64","linux-arm64"),("ubuntu-24.04-arm","ubuntu-24.04"),("generic","native"),("matrix.compiler_sha","matrix.compiler_url"),("--network none","--network host"),("--read-only --cap-drop ALL","--cap-add ALL"),("362aa3ebc3336239c844bb33a137240ce164844f65d8eb37d07be8a4e5618482","0"*64)]:
                    altered=original.replace(old,new,1);self.assertNotEqual(altered,original);f.write_text(altered)
                    with self.assertRaises(ValueError):dep.reviewed_debian_floor_oci(root)
                f.write_text(original);self.assertEqual(dep.reviewed_debian_floor_oci(root),images)
    def test_reviewed_fedora_direct_tool_pin(self):
        src=dep.reviewed_fedora_oci(ROOT)
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)
            for name in [src["script"],*src["workflows"],*([src["cpu_artifact_script"],src["cpu_artifact_workflow"]] if "cpu_artifact_script" in src else [])]:
                dst=root/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
            self.assertEqual(dep.reviewed_fedora_oci(root),src)
            p=root/src["script"];p.write_text(p.read_text().replace(src["provisioned_direct_nevras"][0],"rpm-build-latest"))
            with self.assertRaises(ValueError):dep.reviewed_fedora_oci(root)
    def test_reviewed_aider_release_metadata(self):
        release,metadata=dep.reviewed_aider_release(ROOT)
        self.assertEqual(release["requirement"],"aider-chat==0.86.2")
        self.assertFalse(metadata["transitive_wheel_hashes_pre_reviewed"])
        self.assertFalse(metadata["advisory_coverage_guaranteed"])
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)
            for name in (metadata["file"],"tests/prepare_aider_wheelhouse.py",dep.AIDER_OCI["workflows"][0]):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,p)
            self.assertEqual(dep.reviewed_aider_release(root),(release,metadata))
            p=root/metadata["file"];p.write_bytes(p.read_bytes()+b" ")
            with self.assertRaises(ValueError):dep.reviewed_aider_release(root)
    def test_reviewed_bnb_cpu_oracle(self):
        pins,cpu=dep.reviewed_bnb_cpu(ROOT)
        self.assertEqual(len(pins),12)
        self.assertEqual(cpu["version"],"2.16.0+cpu")
        self.assertIsNone(cpu["advisory_coordinate"])
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)
            for name in ("tests/bnb-cpu-oracle-requirements.lock",".github/workflows/bnb-nf4-qualification.yml",".github/workflows/bnb-nf4-full-qualification.yml"):
                dst=root/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
            self.assertEqual(dep.reviewed_bnb_cpu(root),(pins,cpu))
            lock=root/"tests/bnb-cpu-oracle-requirements.lock";original=lock.read_text();lock.write_text(original.replace("filelock==4.7.0","filelock==3.20.0"))
            with self.assertRaises(ValueError):dep.reviewed_bnb_cpu(root)
            lock.write_text(original)
            flow=root/".github/workflows/bnb-nf4-qualification.yml";flow.write_text(flow.read_text().replace("--require-hashes",""))
            with self.assertRaises(ValueError):dep.reviewed_bnb_cpu(root)
    def test_mutations(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)
            for file in [*dep.LICENSES,"package.blood","sdk/python/pyproject.toml","sdk/python/build-requirements.lock","tests/reference-oracle-requirements.lock","tests/unigram-reference-requirements.lock","tests/jsonschema-requirements.lock","tests/upstream-sdk-requirements.lock","docs/upstream-sdk-wheel-lock.json"]:
                f=p/file;f.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/file,f)
            shutil.copytree(ROOT/".github/workflows",p/".github/workflows")
            for name in [dep.SCOOP_GIT["script"],dep.ARCH_OCI["script"],dep.OPENCODE_OCI["script"],dep.FEDORA_OCI["script"],dep.CODEX_OCI["script"],dep.NIX_OCI["script"],dep.FEDORA_OCI["cpu_artifact_script"]]:
                dst=p/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dst)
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

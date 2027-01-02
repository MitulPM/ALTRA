"""Static regression for the mandatory one-build native CI integrity contract.

Plain text only: no new CI parser dependency. Full YAML and shell syntax are
separately checked during workflow changes.
"""
from pathlib import Path
import re
import os
import itertools
import subprocess
import textwrap
import hashlib
import json
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FLOW = ROOT / ".github/workflows/native-ci.yml"

def jobs(source):
    start=source.split("\njobs:\n",1)[1]
    rows=re.split(r"(?m)^  ([a-z][a-z0-9-]*):\n",start)
    return dict(zip(rows[1::2],rows[2::2]))

class NativeCIContract(unittest.TestCase):
    def test_required_status_and_all_lanes(self):
        source=FLOW.read_text()
        self.assertIn("name: Native Linux reference CI\n",source)
        j=jobs(source)
        self.assertEqual(set(j),{"native-build","native-core","native-aux","native-cpu","software-icd","linux-x64"})
        self.assertIn("    needs: native-build\n",j["native-core"])
        self.assertIn("    needs: native-build\n",j["native-aux"])
        self.assertIn("    name: native-cpu\n",j["native-cpu"])
        self.assertIn("    needs: [native-build, native-core, native-aux]\n",j["native-cpu"])
        self.assertIn("    if: ${{ always() }}\n",j["native-cpu"])
        self.assertIn("    needs: native-build\n",j["software-icd"])
        self.assertIn("    name: linux-x64\n",j["linux-x64"])
        self.assertIn("    needs: [native-build, native-cpu, software-icd]\n",j["linux-x64"])
        self.assertIn("    if: ${{ always() }}\n",j["linux-x64"])
        for key in ("BUILD_RESULT","CPU_RESULT","ICD_RESULT"):
            self.assertIn('test "$'+key+'" = success', j["linux-x64"])
        self.assertNotIn("continue-on-error",source)
        self.assertIn("permissions:\n  contents: read\n",source)
    def test_one_engine_build_and_same_run_identity(self):
        j=jobs(FLOW.read_text())
        self.assertEqual(sum(v.count('blood build -o "$RUNNER_TEMP/altra"') for v in j.values()),1)
        b=j["native-build"]
        self.assertIn('blood test --engine native\n',b)
        self.assertIn('blood test --engine native --guard=underflow',b)
        self.assertIn('python3 -m unittest discover -s tests',b)
        self.assertIn('test "$source_sha" = "$GITHUB_SHA"',b)
        self.assertIn('native-candidate-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT',b)
        self.assertIn('path: ${{ runner.temp }}/${{ steps.candidate.outputs.artifact_name }}/',b)
        self.assertNotIn(".gguf",b)
        self.assertIn('artifact_digest: ${{ steps.upload.outputs.artifact-digest }}',b)
        for lane in ("native-core","native-aux","software-icd"):
            body=j[lane]
            self.assertIn("actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093",body)
            self.assertIn("name: ${{ needs.native-build.outputs.artifact_name }}",body)
            self.assertIn('test "$(git rev-parse HEAD)" = "$GITHUB_SHA"',body)
            self.assertIn('test "$EXPECTED_SOURCE_SHA" = "$GITHUB_SHA"',body)
            self.assertIn('printf \'%s  altra\\n\' "$EXPECTED_BINARY_SHA" | cmp - "$d/SHA256SUMS"',body)
            self.assertIn('(cd "$d" && sha256sum -c SHA256SUMS)',body)
            self.assertIn('test "$(sha256sum "$RUNNER_TEMP/altra" | cut -d\' \' -f1)" = "$EXPECTED_BINARY_SHA"',body)
            self.assertIn("native-candidate-identity.json",body)
    def test_isolated_positive_icd_and_pre_post_refusal(self):
        j=jobs(FLOW.read_text())
        for lane in ("native-core","native-aux"):
            self.assertNotIn("pocl-opencl-icd",j[lane])
        body=j["software-icd"]
        install=body.index("sudo apt-get install")
        positive=body.index("tests/verify_opencl_cpu_icd.py")
        self.assertGreater(positive,install)
        self.assertLess(body.index("hybrid-generate-before-icd.json"),install)
        self.assertLess(body.index("hybrid-bench-before-icd.json"),install)
        self.assertGreater(body.index("hybrid-generate-after-icd.json"),positive)
        self.assertGreater(body.index("hybrid-bench-after-icd.json"),positive)
        for pin in ("pocl-opencl-icd=5.0-2.1build3","libpocl2t64=5.0-2.1build3","libpocl2-common=5.0-2.1build3","ocl-icd-libopencl1=2.3.2-1build1"):
            self.assertIn(pin,body)

    def test_parallel_lanes_retain_distinct_responsibilities(self):
        j=jobs(FLOW.read_text())
        core,aux=j["native-core"],j["native-aux"]
        self.assertNotIn("sudo apt-get",core)
        self.assertNotIn("blood build",core)
        self.assertNotIn("Pinned compiler and toolchain",core)
        self.assertIn("Pinned compiler and toolchain",aux)
        for command in ("verify_sdk_compatibility.sh", "verify_causal_key_mask.py",
                        "verify_hybrid_generate_refusals.py", "verify_lfm_hybrid_bench.py",
                        "verify_installed_platform_smoke.py"):
            self.assertIn(command,core)
            self.assertNotIn(command,aux)
        for command in ("verify_context_shrink.py","verify_minilm_encoder.py",
                        "verify_unigram.py","verify_installed_resource_cycle.py",
                        "build-c-abi-linux.sh","build-c-abi-v2-linux.sh",
                        "verify_provider_abi.py"):
            self.assertIn(command,aux)
            self.assertNotIn(command,core)
        for body in (core,aux):
            self.assertIn("2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6",body)
            self.assertIn("--require-hashes -r tests/reference-oracle-requirements.lock",body)
            self.assertIn("--require-hashes -r sdk/python/build-requirements.lock",body)
        self.assertIn("exact-tiny-runtime-witnesses",core)
        self.assertIn("exact-extended-cpu-witnesses",aux)

    def test_fault_and_benchmark_receipts_are_retained_even_on_failure(self):
        core=jobs(FLOW.read_text())["native-core"]
        commands,retention=core.split("      - name: Retain causal mask, draft and target witnesses",1)
        self.assertIn("set -euo pipefail",commands)
        self.assertIn("if: always()",retention)
        for script,receipt in (
            ("verify_benchmark_telemetry.py","native-benchmark-telemetry.json"),
            ("verify_gguf_endian_conversion.py","gguf-endian.json"),
            ("verify_session_map_fault.py","session-map-fault.json"),
            ("verify_cancel.py","cancel.json"),
        ):
            lines=[line for line in commands.splitlines() if script in line]
            self.assertEqual(len(lines),1,script)
            self.assertIn(receipt,lines[0])
            self.assertIn("${{ runner.temp }}/"+receipt,retention)
        self.assertIn("${{ runner.temp }}/native-candidate-identity.json",retention)

    def test_identical_candidate_gate_accepts_only_bound_artifact(self):
        j=jobs(FLOW.read_text())
        scripts=[]
        for lane in ("native-core","native-aux","software-icd"):
            segment=j[lane].split("      - name: Independently verify candidate source, binary and artifact identity\n",1)[1]
            script=textwrap.dedent(segment.split("        run: |\n",1)[1].split("      - name:",1)[0])
            scripts.append(script)
        self.assertEqual(scripts,[scripts[0]]*3)
        # This is a fixture for the provenance gate, not a model or engine.
        # A real git commit pins the source identity; no native binary is executed.
        sha=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
        data=b"bound candidate fixture"
        binary_sha=hashlib.sha256(data).hexdigest()
        for mutation in ("none","wrong-source","wrong-sha","wrong-binary",
                         "unexpected-entry","symlink","wrong-artifact-id","wrong-artifact-digest"):
            with tempfile.TemporaryDirectory() as tmp:
                d=Path(tmp)/"native-candidate"; d.mkdir()
                (d/"altra").write_bytes(data)
                (d/"source.sha").write_text(sha+"\n")
                (d/"SHA256SUMS").write_text(binary_sha+"  altra\n")
                env={**os.environ,"RUNNER_TEMP":tmp,"GITHUB_SHA":sha,
                     "EXPECTED_SOURCE_SHA":sha,"EXPECTED_BINARY_SHA":binary_sha,
                     "EXPECTED_ARTIFACT_ID":"123","EXPECTED_ARTIFACT_DIGEST":"a"*64}
                if mutation=="wrong-source": env["EXPECTED_SOURCE_SHA"]="0"*40
                elif mutation=="wrong-sha": (d/"SHA256SUMS").write_text("0"*64+"  altra\n")
                elif mutation=="wrong-binary": (d/"altra").write_bytes(b"mutated")
                elif mutation=="unexpected-entry": (d/"extra").touch()
                elif mutation=="symlink":
                    (d/"altra").unlink()
                    target=Path(tmp)/"target"; target.write_bytes(data)
                    (d/"altra").symlink_to(target)
                elif mutation=="wrong-artifact-id": env["EXPECTED_ARTIFACT_ID"]="unbound"
                elif mutation=="wrong-artifact-digest": env["EXPECTED_ARTIFACT_DIGEST"]="unbound"
                proc=subprocess.run(["bash","-c",scripts[0]],env=env,cwd=ROOT,capture_output=True,timeout=5)
                self.assertEqual(proc.returncode==0,mutation=="none",(mutation,proc.stderr))
                receipt=Path(tmp)/"native-candidate-identity.json"
                if mutation=="none":
                    self.assertEqual((Path(tmp)/"altra").read_bytes(),data)
                    self.assertEqual(json.loads(receipt.read_text())["binary_sha256"],binary_sha)
                else:
                    self.assertFalse(receipt.exists(),mutation)

    def test_aggregate_gates_fail_closed_for_every_non_success_result(self):
        j=jobs(FLOW.read_text())
        for lane,keys in (("native-cpu",("BUILD_RESULT","CORE_RESULT","AUX_RESULT")),
                          ("linux-x64",("BUILD_RESULT","CPU_RESULT","ICD_RESULT"))):
            script=textwrap.dedent(j[lane].split("        run: |\n",1)[1]).strip()
            for results in itertools.product(("success","failure","cancelled","skipped",""),repeat=3):
                env={**os.environ,**dict(zip(keys,results))}
                proc=subprocess.run(["bash","-c",script],env=env,capture_output=True,timeout=5)
                self.assertEqual(proc.returncode==0,all(r=="success" for r in results),
                                 (lane,results,proc.stdout,proc.stderr))

if __name__=="__main__":unittest.main()

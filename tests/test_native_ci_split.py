"""Static regression for the mandatory one-build native CI integrity contract.

Plain text only: no new CI parser dependency. Full YAML and shell syntax are
separately checked during workflow changes.
"""
from pathlib import Path
import re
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
        self.assertEqual(set(j),{"native-build","native-cpu","software-icd","linux-x64"})
        self.assertIn("    needs: native-build\n",j["native-cpu"])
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
        for lane in ("native-cpu","software-icd"):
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
        self.assertNotIn("pocl-opencl-icd",j["native-cpu"])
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

if __name__=="__main__":unittest.main()

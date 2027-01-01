"""Pure receipt-policy tests only; no OS, emulation, GPU or model execution."""
import copy, json, unittest
from pathlib import Path
from verify_c10r6_lane import TARGETS, smoke_gate, floor_gate, isa_gate
ROOT=Path(__file__).resolve().parents[1]
def receipt_fixture(name):
    # Historical real receipt used only as parser regression input; no
    # current qualification inferred from this test.
    return json.loads((ROOT/'docs'/'evidence'/name).read_text())
class Gates(unittest.TestCase):
    def setUp(self):
        self.smoke=receipt_fixture('sparse-s68-linux-regression.json')
        self.isa=receipt_fixture('qemu-isa-s66-hosted.json')['actual']
        # New lane uses only generic build. Simulate absence of separate
        # optimized build for this receipt policy test, not runtime proof.
        for row in self.isa['actual_runs']:row['optimized_launched']=False
    def test_historical_format(self):
        self.assertTrue(smoke_gate(self.smoke,self.smoke['binary_sha256'],'linux-x64')['installed_receipt_verified'])
        self.assertTrue(isa_gate(self.isa,self.isa['binary_sha256'])['controlled_unsupported_isa_refused'])
    def test_wrong_binary(self):
        with self.assertRaises(ValueError):smoke_gate(self.smoke,'0'*64,'linux-x64')
        with self.assertRaises(ValueError):isa_gate(self.isa,'0'*64)
    def test_wrong_target(self):
        with self.assertRaises(ValueError):smoke_gate(self.smoke,self.smoke['binary_sha256'],'linux-arm64')
    def test_tamper_sparse_ranges(self):
        self.smoke['actual_range_probes'][1]['sha256']='0'*64
        with self.assertRaises(ValueError):smoke_gate(self.smoke,self.smoke['binary_sha256'],'linux-x64')
    def test_overclaim_hardware(self):
        self.smoke['physical_gpu_driver_absence_qualified']=True
        self.isa['physical_hardware_qualified']=True
        with self.assertRaises(ValueError):smoke_gate(self.smoke,self.smoke['binary_sha256'],'linux-x64')
        with self.assertRaises(ValueError):isa_gate(self.isa,self.isa['binary_sha256'])
    def test_failed_emulation(self):
        self.isa['all_qualified']=False
        with self.assertRaises(ValueError):isa_gate(self.isa,self.isa['binary_sha256'])
if __name__=='__main__':unittest.main()

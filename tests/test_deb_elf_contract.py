"""Contract parser fixtures, not an installed package qualification."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("deb_contract",ROOT/"scripts/package-deb.py")
deb=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(deb)

def report(arch="x86_64",math=False,math_name="GLIBC_2.2.5",extra=None,relr=True):
    _,_,machine,interp=deb.ARCH[arch]
    needed=(["libm.so.6"] if math else [])+["libc.so.6"]+([extra] if extra else [])
    versions=["GLIBC_2.2.5" if arch=="x86_64" else "GLIBC_2.17","GLIBC_2.34"]+(["GLIBC_ABI_DT_RELR"] if relr else [])
    blocks=[]
    if math:blocks.append("  000000: Version: 1 File: libm.so.6 Cnt: 1\n  0x0010: Name: "+math_name+" Flags: none Version: 4")
    blocks.append("  0x0020: Version: 1 File: libc.so.6 Cnt: "+str(len(versions))+"\n"+"\n".join(f"  0x{i+48:04x}: Name: {v} Flags: none Version: {i+5}" for i,v in enumerate(versions)))
    return ("Class: ELF64\nData: 2's complement, little endian\nMachine: "+machine+"\n[Requesting program interpreter: "+interp+"]\n"+"\n".join("(NEEDED) Shared library: ["+l+"]" for l in needed)+"\n"+("(RELR)\n" if relr else "")+"Version needs section '.gnu.version_r' contains "+str(len(blocks))+" entries:\n"+"\n".join(blocks)+"\nDisplaying notes\n")

class ContractTests(unittest.TestCase):
    def inspect(self,raw,arch="x86_64"):
        _,_,machine,interp=deb.ARCH[arch]
        with patch.object(deb,"call",return_value=raw.encode("ascii")):
            return deb.elf_contract(Path("unused"),machine,interp)
    def test_legacy_libc_contract(self):
        r=self.inspect(report())
        self.assertEqual(r["elf_required_libraries"],["libc.so.6"])
        self.assertEqual(r["required_libc6_minimum"],"2.36")
        self.assertNotIn("elf_library_version_needs",r)
    def test_observed_dual_dso(self):
        r=self.inspect(report(math=True))
        self.assertEqual(r["elf_library_version_needs"]["libm.so.6"],["GLIBC_2.2.5"])
        self.assertEqual(r["required_libc6_minimum"],"2.36")
        self.assertFalse(r["driver_floor_qualified"])
    def test_arm_numeric_floor(self):
        r=self.inspect(report(arch="aarch64",relr=False),"aarch64")
        self.assertEqual(r["required_libc6_minimum"],"2.34")
        self.assertFalse(r["relr"])
    def test_unknown_dependency_fail_closed(self):
        for raw,arch in [(report(extra="libcuda.so.1"),"x86_64"),(report(math=True,math_name="GLIBC_2.29"),"x86_64"),(report(math=True,arch="aarch64"),"aarch64"),(report(math=True).replace("File: libm.so.6","File: libc.so.6"),"x86_64"),(report(math=True).replace("Cnt: 1","Cnt: 2"),"x86_64"),(report(math=True).replace("Name: GLIBC_2.34","Name: GLIBC_PRIVATE"),"x86_64"),(report(math=True).replace("(RELR)\n",""),"x86_64")]:
            with self.subTest(arch=arch,raw=raw),self.assertRaises(ValueError):self.inspect(raw,arch)

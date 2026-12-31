"""Independent maintainer tooling tests; no extension is declared supported."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("extension_scaffold",ROOT/"scripts/extension-scaffold.py")
tool=importlib.util.module_from_spec(spec);spec.loader.exec_module(tool)

class ScaffoldTests(unittest.TestCase):
    def test_deterministic_generation_and_unqualified_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            for kind in tool.KINDS:
                a=Path(tmp)/(kind+"-a");b=Path(tmp)/(kind+"-b")
                tool.create(kind,"example",a);tool.create(kind,"example",b)
                self.assertEqual((a/"manifest.json").read_bytes(),(b/"manifest.json").read_bytes())
                m=tool.validate(a)
                self.assertFalse(m["qualified"]);self.assertFalse(m["engine_registration"])
                self.assertTrue(all(x["status"]=="unqualified" and x["evidence"] is None for x in m["acceptance_contract"]))
                for path in m["files"]:
                    self.assertEqual((a/path).read_bytes(),(b/path).read_bytes())
    def test_refuse_mutated_artifacts_and_qualification_forgery(self):
        with tempfile.TemporaryDirectory() as tmp:
            for kind in tool.KINDS:
                a=Path(tmp)/kind;tool.create(kind,"example",a)
                m=tool.validate(a)
                for rel in m["files"]:
                    p=a/rel;original=p.read_bytes();p.write_bytes(original+b"\n")
                    with self.assertRaises(ValueError):tool.validate(a)
                    p.write_bytes(original)
                mp=a/"manifest.json"
                for forged in [dict(m,qualified=True),dict(m,engine_registration=True),dict(m,status="supported")]:
                    mp.write_text(json.dumps(forged))
                    with self.assertRaises(ValueError):tool.validate(a)
                mp.write_text('{"schema":2,'+json.dumps(m)[1:])
                with self.assertRaises(ValueError):tool.validate(a)
    def test_existing_directory_bad_name_and_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/"existing";tool.create("family","example",a)
            with self.assertRaises(FileExistsError):tool.create("family","example",a)
            for name in ["../escape","UPPER","a/b","a"*49]:
                with self.assertRaises(ValueError):tool.create("family",name,Path(tmp)/"bad")
            f=a/"reference.json";target=Path(tmp)/"linktarget";f.rename(target);f.symlink_to(target)
            with self.assertRaises(ValueError):tool.validate(a)
if __name__=="__main__":unittest.main()

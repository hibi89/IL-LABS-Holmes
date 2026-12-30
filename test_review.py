import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from review import pin, package, encode


class Review(unittest.TestCase):
    def setUp(self):
        self.plan = Path("examples/rows-plan.json").read_bytes()
        self.anchor = pin(self.plan)
        self.run = json.loads(Path("examples/rows-run.json").read_bytes())

    def submit(self):
        return package(self.plan,encode(self.run),self.anchor)

    def test_changed_reference_and_output(self):
        plan = json.loads(self.plan)
        plan["reference"][0][2] = 999
        self.run["after"]["data"] = plan["reference"]
        self.plan = encode(plan)
        with self.assertRaisesRegex(ValueError,"reference or scope"):
            self.submit()

    def test_scope(self):
        for key,val in [("permission","execute"),("case_id","other"),("kind","events")]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                package(self.plan,encode(dict(self.run,**{key:val})),self.anchor)

    def test_shared_ancestor(self):
        self.run["before"]["lineage"].append(" Ｏracle ")
        status,files = self.submit()
        self.assertEqual(status,2)
        self.assertEqual(json.loads(files["report.json"])["shared"]["before"],["oracle"])
        self.assertIn("미확인 · 공통 출처",files["report.html"].decode())

    def test_unfixed(self):
        self.run["after"]["data"] = self.run["before"]["data"]
        self.assertEqual(self.submit()[0],1)

    def test_duplicate_key(self):
        with self.assertRaises(ValueError):
            pin(b'{"kind":"rows",'+self.plan[1:])

    def test_interrupted_publish(self):
        def call(*args):
            return subprocess.run([sys.executable,"-B",*args],capture_output=True,timeout=20)

        for kind in ("rows","events"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as d:
                plan,run = [f"examples/{kind}-{k}.json" for k in ("plan","run")]
                anchor = call("review.py","pin",plan).stdout.decode().strip()
                # Terminate the actual writer between its first and second atomic saves.
                script = """
import audit, os, review
old = audit.NamedTemporaryFile
def cut(*args, **kwargs):
    if (kwargs["dir"]/"report.json").exists():
        os._exit(71)
    return old(*args, **kwargs)
audit.NamedTemporaryFile = cut
review.main()
"""
                args = [plan,run,d,"--anchor",anchor]
                self.assertEqual(call("-c",script,"compare",*args).returncode,71)
                self.assertFalse((Path(d)/"manifest.json").exists())
                first = (Path(d)/"report.json").stat().st_mtime_ns
                result = call("review.py","compare",*args)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual((Path(d)/"report.json").stat().st_mtime_ns,first)
                receipt = json.loads(result.stdout)["receipt"]
                verify = ["review.py","verify",*args,"--receipt",receipt]
                self.assertEqual(call(*verify).returncode,0)
                self.assertEqual(call(*verify[:-1],"wrong").returncode,2)
                html = Path(d)/"report.html"
                html.write_text("replaced")
                self.assertEqual(call(*verify).returncode,2)
                self.assertEqual(call("review.py","compare",*args).returncode,2)
                self.assertEqual(html.read_text(),"replaced")

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import external_tasks
import receipts
from check_lab import read


class Evidence(unittest.TestCase):
    def test_transfer_gate(self):
        good={"120":{"selected":3,"original":1}}
        same={"120":{"selected":1,"original":1}}
        self.assertTrue(external_tasks.evaluate({"a":good,"b":good}))
        self.assertFalse(external_tasks.evaluate({"a":good,"b":same}))

    def test_changed_record(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            x=receipts.recreate(root,"h016",0,[])
            proof=receipts.proof(root,"h016",x)
            proof["record"]="changed"
            parts={"h016":dict(protocol=dict(gap=900,start=0,end=900),scheduled=1,
                                rows=[dict(start=5,elapsed=.4,proof=proof)])}
            with self.assertRaisesRegex(ValueError,"changed"):
                receipts.verify(parts,["h016"])

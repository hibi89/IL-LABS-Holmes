import unittest
import tempfile
from pathlib import Path
import json
import laboratory as lab
import check_lab as check
import invariant as law


class Questions(unittest.TestCase):
    def test_guard(self):
        a,b=[[0]],[[1]]
        x,y=law.context_test([(a,b,False)])
        self.assertEqual(max(x),max(y))
        self.assertNotEqual(sum(r[0] for r in x),sum(r[0] for r in y))
        self.assertIsNone(law.context_test([(a,b,True)]))

    def test_gate(self):
        s={f:{m:dict(right=10,wrong=1) for m in ("a","b")} for f in lab.FAMILIES}
        s["eq"]["b"]["right"]+=1
        self.assertFalse(lab.gate(s,"a","b","sum")[0])
        self.assertTrue(lab.gate(s,"a","b","eq")[0])
        s["ordered"]["b"]["wrong"]+=1
        self.assertFalse(lab.gate(s,"a","b","eq")[0])

    def test_split(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            lab.cycle(folder,0,[])
            p=folder/"000.json"
            check.verify(p,[],(0,10**11))
            x=json.loads(p.read_bytes())
            x["changed"]=not x["changed"]
            p.write_text(json.dumps(x))
            with self.assertRaisesRegex(ValueError,"decision"):
                check.verify(p,[],(0,10**11))

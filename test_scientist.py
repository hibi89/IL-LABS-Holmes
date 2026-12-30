import unittest
import tempfile
from pathlib import Path
import scientist as s


class Loop(unittest.TestCase):
    def test_input(self):
        for blocks in [["a","a","bcde"],["a","ab","cd"],["a*","b","cd"],["a","b"]]:
            with self.assertRaises(ValueError):
                s.task(blocks)

    def test_decision(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            args=[root,["a","bc","bd","cca","dba"],270713,[40,80,160]]
            plan,result=s.study(*args)
            self.assertEqual(plan["base"],"table")
            self.assertTrue(result["accepted"])
            self.assertEqual(result["impact"],dict(before=5,after=12,gain=7,loss=0))
            self.assertEqual((plan,result),s.study(*args))
            with self.assertRaises(ValueError):
                s.study(*args,base="history")
            (root/"decision.json").write_text("{}")
            with self.assertRaises(ValueError):
                s.study(*args)

    def test_hold(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            plan,result=s.study(root,["a","bc","bd","cca","dba"],270713,[40,80,160],"history")
            self.assertFalse(result["accepted"])
            self.assertEqual(result["retained"],"history")
            self.assertNotEqual(result["example"]["predicted"],result["example"]["expected"])
            (root/"STOP").touch()
            with self.assertRaises(RuntimeError):
                s.study(root,["a","b","c","d"],0,[40,80,160])

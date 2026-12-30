from pathlib import Path
import tempfile
import unittest
import time
import progress
import search_policy as s


class Records(unittest.TestCase):
    def test_slots(self):
        cfg=dict(gap=10,start=0,end=25)
        records=[dict(plan=dict(index=1),started=10)]
        self.assertEqual(progress.slots(cfg,records,24),(3,[0]))
        self.assertEqual(progress.slots(cfg,records,25),(3,[0,2]))
        with self.assertRaises(ValueError):
            progress.slots(cfg,records*2,25)

    def test_search(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            now=int(time.time())
            s.run(folder,now,now+60,300)
            self.assertEqual(len(progress.verify_search(folder,True)),1)
            (folder/"000.trials").write_text("[]")
            with self.assertRaises(ValueError):
                progress.verify_search(folder)

    def test_reject(self):
        self.assertFalse(s.accept(dict(base={"boundary120":2,"boundary160":3},
                                       candidate={"boundary120":3,"boundary160":2})))

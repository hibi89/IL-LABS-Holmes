from collections import Counter
from pathlib import Path
import tempfile
import unittest

import campaign as c
import factorial as f
import inquiry as q


class Methods(unittest.TestCase):
    def test_balance(self):
        cases=f.cases()
        self.assertEqual(len({i for ref,_ in cases for i,_ in ref}),48)
        self.assertEqual(Counter((a[0][0]==b[0][0],sorted(a)==sorted(b)) for a,b in cases),
                         Counter({(r,v):6 for r in (False,True) for v in (False,True)}))
        requests=list(f.requests())
        self.assertEqual(len(requests),96)
        for offset in range(4):
            self.assertEqual(Counter(a for _,a,_ in requests[offset::4]),{k:6 for k in f.ARMS})
        with self.assertRaises(ValueError):
            f.score([])

    def test_equivalence(self):
        for h in q.hypotheses(3):
            for _,a,b in q.probes(123,50):
                self.assertEqual(q.predict(h,a,b),q.device(h,a,b))

    def test_questions_depend_on_reply(self):
        examples=q.probes(872,48)
        outcomes=set()
        for target in q.hypotheses(3):
            trace, guesses=q.infer(examples,q.probes(874,6),lambda a,b:q.device(target,a,b),
                                   3,"split",4,6)
            outcomes.add(tuple(r["probe"] for r in trace))
            self.assertEqual(len(trace),6)
            self.assertEqual(len(set(r["probe"] for r in trace)),6)
            for rec in trace:
                key="accept" if rec["answer"] else "reject"
                self.assertIn(target,rec["forecasts"][key])
            for predicted,(_,a,b) in zip(guesses,q.probes(874,6)):
                if predicted is not None:
                    self.assertEqual(predicted,q.device(target,a,b))
        self.assertGreater(len(outcomes),1)

    def test_false_confidence(self):
        current=dict(split=dict(right=1,wrong=0,unknown=3))
        tempting=dict(split=dict(right=2,wrong=1,unknown=1))
        self.assertFalse(c.transition(current,tempting)[0])
        self.assertFalse(c.transition(current,current)[0])

    def test_can_refute(self):
        # A full-record-only swap while preserving singleton distributions.
        src=[[1,2,3],[4,5,6]]
        dst=[[1,5,3],[4,2,6]]
        training=[("duplicate", src, src+src),("swap",src,dst)]
        trace,labels=q.infer(training,training,lambda a,b:q.device(("set",(0,1)),a,b),
                             1,"split",0,2)
        self.assertEqual(trace[-1]["remaining"],0)
        self.assertEqual(labels,[None,None])

    def test_freeze(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"plan"
            c.save(path,{"value":1})
            c.save(path,{"value":1})
            with self.assertRaises(ValueError):
                c.save(path,{"value":2})

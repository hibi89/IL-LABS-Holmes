import unittest
from itertools import product
import branch
import distinguish as d
import capacity
import transfer_question as t
import sequence as seq
import continuations
import rivals


class Capacity(unittest.TestCase):
    def test_policy_budget(self):
        for method in [rivals.Rivals("votes"),continuations.Questions(["yes","short",1,2])]:
            calls=[]
            def oracle(w):
                calls.append(w)
                return t.oracle(w)
            result=branch.train(6,oracle,160,42,method)
            self.assertEqual(len(set(calls)),160)
            self.assertEqual(len(calls),result["calls"])

    def test_number(self):
        m=t.reference()
        for n in range(5):
            for w in product(range(6),repeat=n):
                self.assertEqual(seq.predict(m,w),t.oracle(w))
        report=capacity.inspect(m)
        self.assertEqual((report["states"],report["minimum_suffixes"],report["leaves"],
                          report["guaranteed_distinct"]),(12,7,61,439))

    def test_tree(self):
        ref=t.reference()
        trace=[]
        def aid(m):
            trace.append(d.witness(m,ref))
            return trace[-1]
        x=branch.train(6,t.oracle,320,0,None,aid)
        self.assertIsNone(d.witness(x["machine"],ref))
        self.assertEqual(len(trace),12)
        self.assertLessEqual(x["calls"],320)
        self.assertEqual(x["calls"],len(dict(x["answers"])))
        with self.assertRaises(ValueError):
            branch.train(6,t.oracle,320,0,None,lambda m:())

    def test_no_teacher(self):
        for width in (2,3):
            x=branch.train(width,lambda w:sum(w)%2==0,120,14,"random")
            self.assertIsNone(x["unresolved"])
            self.assertEqual(x["calls"],120)
            for n in range(6):
                for w in product(range(width),repeat=n):
                    self.assertEqual(seq.predict(x["machine"],w),sum(w)%2==0)

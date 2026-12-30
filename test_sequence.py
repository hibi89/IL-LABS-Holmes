import unittest
from itertools import product
import sequence as s
import permutation as p
import distinguish as d
import compose as c
from random import Random


class ObservationTable(unittest.TestCase):
    def test_shortest(self):
        left=d.spec([(1,0)],2)
        right=d.spec([(1,1,0)],2)
        self.assertEqual(d.witness(left,right),(1,0))
        self.assertIsNone(d.witness(left,left))

    def test_dictionary(self):
        for k,blocks in d.BLOCKS.items():
            width,fn=s.tasks()[k]
            ref=d.spec(blocks,width)
            for n in range(5):
                for w in product(range(width),repeat=n):
                    self.assertEqual(fn(w),s.predict(ref,w))

    def test_budget_and_challenge(self):
        ref,fn=p.permuted("boundary",(3,2,0,4,1,5))
        for policy in p.METHODS.values():
            used=[]
            def oracle(w):
                used.append(w)
                return fn(w)
            x=s.train(6,oracle,160,7,policy)
            self.assertEqual(len(used),len(set(used)))
            self.assertEqual(len(used),x["calls"])
            self.assertLessEqual(x["calls"],160)
            for step in x["changes"]:
                self.assertNotEqual(fn(step["left"]+step["suffix"]),fn(step["right"]+step["suffix"]))
                self.assertNotEqual(fn(step["witness"]),step["forecast"])
            p.judge(ref,fn,x)

    def test_expr(self):
        grammar=list(c.expressions())
        self.assertEqual(len(set(grammar)),len(grammar))
        for seed in range(4):
            p=c.build(Random(seed),6)
            for h in grammar:
                self.assertIsInstance(c.ask(h,p),bool)

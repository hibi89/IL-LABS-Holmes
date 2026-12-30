from random import Random
import unittest
import frontier as f
import synthesize as s


class HeldOut(unittest.TestCase):
    def test_probe_limit(self):
        rows=f.paired(1772,5,8,"mix",2)
        for row in rows:
            data=row["answers"]
            first=data["plain"]["trace"]
            extended=data["mix"]["trace"]
            self.assertEqual(first,extended[:len(first)])
            self.assertLessEqual(len(extended),8)
            for name,run in data.items():
                self.assertEqual(sum(run["metrics"].values()),40)
                if row["target"][0] in ("eq","sum"):
                    self.assertEqual(run["metrics"].get("wrong",0),0)

    def test_counterfactual_changes_probe(self):
        pool=list(s.samples(Random(777),5,40,False))
        masks={h:s.vector(h,pool) for h in s.library(5)}
        groups=set()
        for hidden in [("eq",0,1,0),("sum",1,2,1),("eq",2,0,3)]:
            live,trace=f.probe(pool,masks,lambda a,b:f.instrument(hidden,a,b),"mix",8,5,1)
            self.assertTrue(live)
            groups.add(tuple(x["index"] for x in trace))
        self.assertGreater(len(groups),1)

    def test_ambiguous_expansion(self):
        rule=(2,1,1)
        for op in f.FIELDS[1:]:
            for a,b in f.challenge(rule,5,op,Random(0)):
                self.assertEqual(f.instrument(("eq",2,1,1),a,b),
                                 s.signature(rule,a)==s.signature(rule,b))

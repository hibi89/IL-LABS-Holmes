from pathlib import Path
import json
import unittest

import discovery as d
import factorial as f
import inquiry as q
import stress as s


class Research(unittest.TestCase):
    def test_real_records(self):
        data=json.loads(Path("H003.json").read_text())
        self.assertEqual(f.protocol(),data["plan"])
        self.assertEqual(len(data["results"]),96)
        records=[dict(meta=[i,arm,f.digest(p)],result=v)
                 for (i,arm,p),v in zip(f.requests(),data["results"])]
        self.assertEqual(f.score(records),data["score"])

    def test_combined_mask_matches_simulation(self):
        inputs=q.probes(357,20)
        values=d.combine(d.encode(inputs),d.SINGLE+d.SPLIT)
        for rule,mask in values.items():
            for idx,(_,a,b) in enumerate(inputs):
                self.assertEqual((mask>>idx)&1,d.simulate(rule,a,b))

    def test_no_unrequested_evidence(self):
        data=s.interventions(44,32)
        mapping=s.signatures(data)
        history=[]
        def observed(a,b):
            history.append((a,b))
            return d.simulate("total",a,b)
        live,trace=s.probe(data,mapping,observed,9,"challenge")
        self.assertIn((("sum",(2,)),),live)
        self.assertEqual(len(history),len(trace))
        self.assertEqual(len({x["probe"] for x in trace}),len(trace))
        self.assertTrue(all(((mapping[h]>>t["probe"])&1)==t["vote"]
                            for t in trace for h in live))

    def test_outside(self):
        a=[[0,0,1],[2,1,3]]
        b=[[0,0,2],[2,1,2]]
        self.assertTrue(d.simulate("total",a,b))
        self.assertFalse(q.device(("bag",(2,)),a,b))

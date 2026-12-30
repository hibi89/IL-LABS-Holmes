"""H024. Challenge rejection by grafting successful endings between accepted prefixes."""
from pathlib import Path
from itertools import product
from collections import Counter
import argparse
import json
import branch
import continuations as c
import sequence as seq
from campaign import save
import permutation as perm
import transfer_question as t


class Analogy:
    def __init__(self,mode):
        self.mode=mode

    def hypothesize(self,m,prefixes,suffixes,answers):
        alphabet=range(len(m["edges"][0]))
        positive=[p for p in prefixes if seq.predict(m,p)]
        pool=c.Questions(["yes","short",2,2])
        if self.mode=="base":
            yield from pool.hypothesize(m,prefixes,suffixes,answers)
            return
        if self.mode in ("observed","history","minimal","switch"):
            endings=Counter(w[i:] for w,val in answers.items() if val
                for i in range(1,len(w)) if answers.get(w[:i]))
        else:
            endings=Counter(ext for n in (1,2,3) for ext in product(alphabet,repeat=n)
                for p in positive if seq.predict(m,p+ext))
        candidates={}
        if self.mode in ("history","minimal","switch"):
            positive=sorted(w for w,v in answers.items() if v and len(w)<=4)
        for ext,count in endings.items():
            for p in positive:
                if p+ext in answers or seq.predict(m,p+ext):
                    continue
                # Disagreement between accepted states. Prefer shortest distinguishing endings.
                key=(len(ext),-count,len(p),p,ext)
                if self.mode=="minimal":
                    key=(len(p+ext),len(ext),-count,p,ext)
                elif self.mode=="switch":
                    key=(p not in prefixes,len(p+ext),len(ext),-count,p,ext)
                candidates[p+ext]=key
        extra=sorted(candidates,key=candidates.get)
        if self.mode=="late":
            if len(prefixes)>=8:
                yield from extra[:12]
        elif self.mode=="alternate":
            for w in pool.hypothesize(m,prefixes,suffixes,answers):
                if extra:
                    yield extra.pop(0)
                yield w
            return
        else:
            yield from extra[:10]
        yield from pool.hypothesize(m,prefixes,suffixes,answers)


def experiment(folder,orders,budgets,modes):
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/"plan",dict(orders=orders,budgets=budgets,modes=modes,
        goal="Find an exact unassisted model within 320 calls. Exploratory on previously seen permutations."))
    ref=t.reference()
    for name in modes:
        for b in budgets:
            rows=[]
            for i,order in enumerate(orders):
                def fn(w):
                    return t.oracle(tuple(order[j] for j in w))
                model=dict(accept=ref["accept"],edges=[[x[j] for j in order] for x in ref["edges"]])
                x=branch.train(6,fn,b,48011,Analogy(name))
                result=perm.judge(model,fn,x)
                rows.append(dict(order=order,states=len(x["machine"]["edges"]),steps=x["changes"],**result))
            save(folder/f"{name}-{b}.json",rows)
            print(name,b,sum(r["equal"] for r in rows),Counter(r["states"] for r in rows),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--history",action="store_true")
    a=p.parse_args()
    orders=json.loads(Path(__file__).with_name("H018-plan.json").read_bytes())["orders"]
    modes=("history","minimal","switch") if a.history else ("base","observed","late","alternate","early")
    experiment(a.folder,orders,(320,640),modes)

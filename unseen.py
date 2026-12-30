"""H026. Once-only assessment on new permutations of the same numeric parser."""
from random import Random
from itertools import permutations
from pathlib import Path
import argparse
import json
import analogy
from campaign import save


def orders():
    path=Path(__file__).with_name("H018-plan.json")
    used={tuple(p) for p in json.loads(path.read_bytes())["orders"]}
    used.add(tuple(range(6)))
    for i in range(27):
        rng=Random(231700+i)
        group=set()
        while len(group)<8:
            group.add(tuple(rng.sample(range(6),6)))
        used.update(group)
    unused=sorted(set(permutations(range(6)))-used)
    return Random(261592).sample(unused,96)


def assess(folder):
    data={}
    for b in (320,640):
        rows=[json.loads((folder/f"{m}-{b}.json").read_bytes()) for m in ("base","minimal")]
        if any([tuple(x["order"]) for x in r]!=orders() for r in rows):
            raise ValueError("permutations changed")
        if any(x["calls"]>b for r in rows for x in r):
            raise ValueError("call cap")
        left,right=rows
        data[str(b)]=dict(base=sum(x["equal"] for x in left),candidate=sum(x["equal"] for x in right),
             gains=sum(y["equal"] and not x["equal"] for x,y in zip(left,right)),
             losses=sum(x["equal"] and not y["equal"] for x,y in zip(left,right)))
    data["passed"]=data["320"]["gains"]>0 and all(x["losses"]==0 for x in data.values())
    return data


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--prepare",action="store_true")
    a=p.parse_args()
    a.folder.mkdir(exist_ok=True,parents=True)
    save(a.folder/"design",dict(orders=orders(),decision="Require at least one gain at 320 and zero losses at both budgets.",
         limits="Same six symbols and language. New permutations only. No evidence of transfer to other problems."))
    if not a.prepare:
        analogy.experiment(a.folder,orders(),(320,640),("base","minimal"))
        data=assess(a.folder)
        save(a.folder/"result",data)
        print(data)

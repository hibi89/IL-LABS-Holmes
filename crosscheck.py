"""Reproduce H026. Verify equivalence by partition refinement, not witness search."""
from collections import Counter
from pathlib import Path
import argparse
import json
import analogy
import branch
import transfer_question as num
import unseen


def equivalent(left,right):
    offset=len(left["edges"])
    edges=left["edges"]+[[i+offset for i in row] for row in right["edges"]]
    classes=[int(y) for y in left["accept"]+right["accept"]]
    while True:
        codes={}
        updated=[]
        for i,row in enumerate(edges):
            key=(classes[i],tuple(classes[t] for t in row))
            updated.append(codes.setdefault(key,len(codes)))
        if updated[0]!=updated[offset]:
            return False
        if len(set(classes))==len(codes):
            return True
        classes=updated


def replay(order,budget,name,model):
    def oracle(w):
        return num.oracle(tuple(order[i] for i in w))
    x=branch.train(6,oracle,budget,48011,analogy.Analogy(name))
    if x["calls"]!=len(dict(x["answers"])) or x["calls"]>budget:
        raise ValueError("budget")
    remap=[order.index(j) for j in range(6)]
    learned=dict(accept=x["machine"]["accept"],
                 edges=[[row[j] for j in remap] for row in x["machine"]["edges"]])
    result=equivalent(learned,model)
    if result and x["unresolved"] is not None:
        raise ValueError("contradicted")
    return result,x


def reproduce(folder=None,limit=96):
    ref=num.reference()
    orders=unseen.orders()
    if len(set(orders))!=96 or not 1<=limit<=96:
        raise ValueError("units")
    totals={}
    for budget in (320,640):
        verdicts=[]
        for name in ("base","minimal"):
            original=None
            if folder:
                original=json.loads((folder/f"{name}-{budget}.json").read_bytes())
                if len(original)!=96:
                    raise ValueError("record length")
            matches=[]
            for i,order in enumerate(orders[:limit]):
                ok,x=replay(order,budget,name,ref)
                if original:
                    old=original[i]
                    trace=json.loads(json.dumps(x["changes"]))
                    if (old["order"],old["equal"],old["steps"],old["calls"])!=(list(order),ok,trace,x["calls"]):
                        raise ValueError("changed result")
                matches.append(ok)
            verdicts.append(matches)
        counts=Counter(zip(*verdicts))
        totals[str(budget)]=dict(base=sum(verdicts[0]),candidate=sum(verdicts[1]),
                                  gains=counts[False,True],losses=counts[True,False])
        print(budget,totals[str(budget)],flush=True)
    if limit==96:
        expected=json.loads(Path(__file__).with_name("H026.json").read_bytes())
        if any(expected[b]!=row for b,row in totals.items()):
            raise ValueError("does not reproduce H026")
    return totals


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--records",type=Path)
    p.add_argument("--limit",type=int,default=96)
    args=p.parse_args()
    reproduce(args.records,args.limit)

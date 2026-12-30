"""H009. Reopen an explanation after refutation using only observed probe results."""
from collections import Counter
from itertools import permutations
from random import Random
from time import monotonic
from pathlib import Path
import argparse
import json

import synthesize as syn
import frontier as front
from campaign import save


def grammar(size):
    terms=[("sum",c,None,None) for c in range(3)]
    for c,k in permutations(range(3),2):
        terms.extend(("eq",c,k,v) for v in range(size))
        terms.extend(("le",c,k,v) for v in range(size-1))
        terms.extend(("pair",c,k,v) for v in range(size-1))
    return terms


def output(rule,rows):
    op,c,k,v=rule
    if op=="sum":
        return sum(r[c] for r in rows)
    if op=="eq":
        return sum(r[c] for r in rows if r[k]==v)
    if op=="le":
        return sum(r[c] for r in rows if r[k]<=v)
    if op=="pair":
        return sum(r[c] for r in rows if r[k] in (v,v+1))
    raise ValueError(op)


def answers(rule,item):
    _,a,b=item
    return output(rule,a)==output(rule,b)


def invent(size):
    # Shift one field alone under each possible context; others take two distinct defaults.
    for col,context in permutations(range(3),2):
        for value in range(size):
            for default in (0,size-1):
                a=[default]*3
                a[context]=value
                a[col]=0
                b=a.copy()
                b[col]=1
                yield "context",[a],[b]


def train(seed,size,budget,observe):
    rng=Random(seed)
    pool=list(syn.samples(rng,size,40,False))
    masks={h:syn.vector(h,pool) for h in syn.library(size)}
    limited,initial=front.probe(pool,masks,observe,"mix",budget,size,seed)
    first=[(None,a,b) for _,a,b in pool]
    evidence=[]
    for step in initial:
        ex=first[step["index"]] if step["index"] is not None else (None,step["left"],step["right"])
        evidence.append((ex,step["answer"]))
    rescue=[]
    if limited:
        return initial,rescue,limited,[("sum" if k is None else "eq",c,k,v) for c,k,v in limited]
    live=[h for h in grammar(size) if all(answers(h,e)==vote for e,vote in evidence)]
    library=list(invent(size))
    for _ in range(budget-len(initial)):
        if len(live)<2:
            break
        def divide(item):
            yes=sum(answers(h,item) for h in live)
            return min(yes,len(live)-yes)
        candidate=max(library,key=divide)
        if divide(candidate)==0:
            break
        yes=[h for h in live if answers(h,candidate)]
        no=[h for h in live if not answers(h,candidate)]
        step=dict(left=candidate[1],right=candidate[2],if_yes=yes[0],if_no=no[0],
                  prior=len(live))
        rescue.append(step)
        step["observed"]=observe(*candidate[1:])
        live=yes if step["observed"] else no
        step["remaining"]=len(live)
    return initial,rescue,limited,live


def predict(live,inputs,fn):
    result=[]
    for _,a,b in inputs:
        possible={fn(h,a)==fn(h,b) for h in live}
        result.append(possible.pop() if len(possible)==1 else None)
    return result


def evaluate(kind,seed,size,budget):
    rng=Random(seed)
    rule=syn.environment(rng,size,kind)
    if kind=="range":
        rule=(*rule[:3],rng.randrange(size-1))
    internal_seed=rng.randrange(2**47)
    used=[]
    def observe(a,b):
        used.append(1)
        if len(used)>budget:
            raise ValueError("budget exceeded")
        return front.instrument(rule,a,b)
    initial,rescue,simple,revised=train(internal_seed,size,budget,observe)
    unseen=list(syn.samples(rng,size,40,True))
    pred={"abstain":predict(simple,unseen,syn.signature),
          "reopen":predict(revised,unseen,output)}
    truth=[front.instrument(rule,a,b) for _,a,b in unseen]
    metrics={}
    for key,row in pred.items():
        metrics[key]=dict(Counter("defer" if x is None else "right" if x==y else "wrong" for x,y in zip(row,truth)))
    return dict(seed=seed,target=rule,size=size,budget=budget,initial=initial,rescue=rescue,
                simple=simple,revised=revised,predictions=pred,truth=truth,metrics=metrics)


def study(seed,size,budget,n):
    rng=Random(seed)
    for kind in front.FAMILIES:
        for _ in range(n):
            yield evaluate(kind,rng.randrange(2**48),size,budget)


def tally(results):
    out={}
    for row in results:
        for key,counts in row["metrics"].items():
            t=out.setdefault(row["target"][0],{}).setdefault(key,Counter())
            t.update(counts)
            t["calls"]+=len(row["initial"])+(len(row["rescue"]) if key=="reopen" else 0)
            t["refuted"]+=int(not row["simple"])
    return out


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("--seed",type=int,required=True)
    args=ap.parse_args()
    args.folder.mkdir(exist_ok=True,parents=True)
    save(args.folder/"plan.json",dict(seed=args.seed,size=6,budget=10,targets_per_group=20,
          hypothesis="recover correct decisions on new threshold and range tasks at no extra errors",
          reject="any additional errors on any family including held-out maximum"))
    start=monotonic()
    rows=list(study(args.seed,6,10,20))
    save(args.folder/"trials.json",rows)
    print(json.dumps(tally(rows),indent=2))
    print("seconds",monotonic()-start)

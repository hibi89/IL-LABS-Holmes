"""H010. Attempt to disprove additivity before using an additive explanation."""
from collections import Counter
from pathlib import Path
from random import Random
import argparse
import json

import frontier as f
import revision as r
import synthesize as s
from campaign import save


def context_test(examples):
    for a,b,accepted in examples:
        if not accepted:
            context=a+b
            return (a+context,b+context)
    return None


def unknown(kind,rule,a,b):
    if kind in f.FAMILIES:
        return f.instrument(rule,a,b)
    def measure(t):
        values=[row[rule[1]] for row in t]
        return {"minimum":min(values),"distinct":len(set(values)),
                "nonlinear":sum(x*x for x in values),
                "rounded":sum(values)//3}[kind]
    return measure(a)==measure(b)


def experiment(seed,kind,size=6,budget=10):
    rng=Random(seed)
    target=s.environment(rng,size,kind)
    if kind=="range":
        target=(*target[:3],rng.randrange(size-1))
    internal=rng.randrange(1<<47)
    observations=[]
    def view(a,b):
        if len(observations)>=budget:
            raise ValueError("calls over budget")
        answer=unknown(kind,target,a,b)
        observations.append((a,b,answer))
        return answer
    full=r.train(internal,size,budget,view)[-1]
    calls_full=len(observations)
    observations.clear()
    limited=r.train(internal,size,budget-1,view)[-1]
    witness=context_test(observations)
    calls_short=len(observations)
    kept=[]
    state="no evidence"
    if witness and limited:
        if view(*witness):
            state="refuted"
        else:
            state="survived"
            kept=limited
    counts={"full":calls_full,"short":calls_short,"guard":len(observations)}
    tests=list(s.samples(rng,size,40,True))
    estimates={name:r.predict(live,tests,r.output) for name,live in
               (("full",full),("short",limited),("guard",kept))}
    actual=[unknown(kind,target,a,b) for _,a,b in tests]
    results={}
    for name,guesses in estimates.items():
        results[name]=dict(Counter("defer" if guess is None else "right" if guess==value else "wrong"
                       for guess,value in zip(guesses,actual)))
        results[name]["calls"]=counts[name]
    return dict(seed=seed,target=target,size=size,budget=budget,state=state,metrics=results,
                witness=witness if state=="refuted" else None)


def study(seed, n, size=6,budget=10):
    rng=Random(seed)
    for kind in (*f.FAMILIES,"minimum","distinct","nonlinear","rounded"):
        for _ in range(n):
            yield experiment(rng.randrange(1<<46),kind,size,budget)


def totals(records):
    out={}
    for row in records:
        group=out.setdefault(row["target"][0],{})
        for mode,counts in row["metrics"].items():
            total=group.setdefault(mode,Counter())
            total.update(counts)
    return out


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("--seed",type=int,required=True)
    args=ap.parse_args()
    args.folder.mkdir(exist_ok=True,parents=True)
    save(args.folder/"plan.json",dict(seed=args.seed,budget=10,n=25,
         claim="no incorrect verdict on max and min when guard fires; no additional errors in family",
         controls="compare to plain nine and ten calls, probe negative controls nonlinear and rounded",
         limitation="guard is necessary but not sufficient for generalization"))
    rows=list(study(args.seed,25))
    save(args.folder/"records.json",rows)
    for kind,result in totals(rows).items():
        print(kind,[(r["right"],r["wrong"],r["defer"]) for r in result.values()])

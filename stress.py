"""H006: test a unanimous committee with alternatives outside its current family."""
from itertools import combinations
from collections import Counter
from pathlib import Path
from random import Random
from time import monotonic
import argparse

import inquiry as q
import discovery as d
from campaign import save


def interventions(seed, count, large=False):
    base=q.probes(seed,count,large)
    rng=Random(seed+81113)
    for idx in range(0,count,4):
        _,src,_=base[idx]
        src=[r[:] for r in src]
        c=rng.randrange(3)
        src[0][c]+=2
        dest=[r[:] for r in src]
        dest[0][c]-=1
        dest[1][c]+=1
        base[idx]=("compensate",src,dest)
    return base


def signatures(samples):
    singles=d.encode(samples)
    values=d.combine(singles,d.SINGLE+d.SPLIT)
    for col in range(3):
        values[(("sum",(col,)),)]=sum(
            int(sum(r[col] for r in a)==sum(r[col] for r in b))<<i
            for i,(_,a,b) in enumerate(samples))
    return values


def choose(ids, versions):
    def score(i):
        passes=sum((value>>i)&1 for value in versions)
        return min(passes,len(versions)-passes)
    return max(ids,key=score)


def probe(samples, candidates, oracle, budget, policy):
    base={rule:value for rule,value in candidates.items() if rule in d.SINGLE}
    live=candidates.copy()
    available=list(range(len(samples)))
    trace=[]
    for _ in range(budget):
        active=base if base and policy!="wide" else live
        if not active:
            break
        idx=choose(available,list(active.values()))
        divided=len({(n>>idx)&1 for n in active.values()})==2
        challenge=not divided and policy=="challenge"
        if challenge:
            idx=choose(available,list(live.values()))
        available.remove(idx)
        op,a,b=samples[idx]
        pair=[next((r for r,v in live.items() if v>>idx&1==k),None) for k in (0,1)]
        record=dict(probe=idx,op=op,challenge=challenge,opposing=pair,
                    count=len(active),external=len(live))
        trace.append(record)
        vote=int(oracle(a,b))
        live={r:v for r,v in live.items() if (v>>idx)&1==vote}
        base={r:v for r,v in base.items() if (v>>idx)&1==vote}
        record.update(vote=vote,remaining=len(live),simple=len(base))
    return list(base if policy=="repair" and base else live),trace


def assess(seed, target, budget, family):
    train=interventions(seed,64)
    test=interventions(seed+79199,40,True)
    def oracle(a,b):
        if family=="unseen":
            return sum(r[2] for r in a if r[1]==0)==sum(r[2] for r in b if r[1]==0)
        return d.simulate(target,a,b)
    candidates=signatures(train)
    future=signatures(test)
    records={}
    for mode in ("repair","wide","challenge"):
        active,trace=probe(train,candidates,oracle,budget,mode)
        answers=[]
        for idx in range(len(test)):
            values={(future[h]>>idx)&1 for h in active}
            answers.append(values.pop() if len(values)==1 else None)
        records[mode]=dict(trace=trace,predictions=answers)
    truth=[int(oracle(a,b)) for _,a,b in test]
    for mode,record in records.items():
        record["counts"]=dict(Counter("defer" if p is None else "wrong" if p!=y else "right"
                                      for p,y in zip(record["predictions"],truth)))
    return dict(family=family,target=target,seed=seed,truth=truth,records=records)


def series(seed,budget=9,n=10):
    rng=Random(seed)
    for family,targets in [("single",rng.sample(d.SINGLE,n)),("joint",rng.sample(d.SPLIT,n)),
                           ("sum",["total"]*n),("unseen",["conditional"]*n)]:
        for target in targets:
            yield assess(rng.randrange(1<<45),target,budget,family)


def summary(records):
    totals={}
    for sample in records:
        for mode,r in sample["records"].items():
            counts=totals.setdefault(sample["family"],{}).setdefault(mode,Counter())
            counts.update(r["counts"])
            counts["calls"]+=len(r["trace"])
            counts["challenges"]+=sum(int(t["challenge"]) for t in r["trace"])
    return totals


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("--seed",type=int,required=True)
    args=ap.parse_args()
    args.folder.mkdir(exist_ok=True,parents=True)
    save(args.folder/"plan.json",dict(seed=args.seed,budget=9,n=10,
        hypothesis="challenge lowers joint wrong without reducing correct versus wide",
        negative_control="unseen conditional totals must not be treated as solved"))
    start=monotonic()
    rows=list(series(args.seed))
    save(args.folder/"evidence.json",rows)
    print(summary(rows))
    print("seconds",monotonic()-start)

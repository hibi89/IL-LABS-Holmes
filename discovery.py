"""H005. Can a failed single-rule explanation be repaired by joining two rules?"""
from collections import Counter
from itertools import combinations
from pathlib import Path
import argparse
import json
import random
import time

import inquiry as q
from campaign import save

BASE = q.hypotheses(3)
SINGLE = [(h,) for h in BASE]
SPLIT = list(combinations(BASE,2))
MODES = ("single","repair","wide","repair-random")


def simulate(target, a, b):
    if target == "total":
        return sum(r[2] for r in a)==sum(r[2] for r in b)
    return all(q.device(h,a,b) for h in target)


def encode(probes):
    return {rule:sum(int(q.predict(rule,a,b))<<i for i,(_,a,b) in enumerate(probes))
            for rule in BASE}


def combine(mapping, rules):
    return {rule:mapping[rule[0]] & mapping[rule[-1]] for rule in rules}


def search(probes, oracle, mode, seed, budget=9):
    if mode not in MODES:
        raise ValueError(mode)
    mapping=encode(probes)
    candidates=combine(mapping,SINGLE)
    if mode=="wide":
        candidates.update(combine(mapping,SPLIT))
    asked=answers=0
    trace=[]
    expanded=False
    rng=random.Random(seed)
    for _ in range(budget):
        if not candidates:
            break
        options=[i for i in range(len(probes)) if not asked>>i&1]
        def partition(i):
            yes=sum((bits>>i)&1 for bits in candidates.values())
            return min(yes,len(candidates)-yes)
        if not options:
            break
        idx=rng.choice(options) if mode=="repair-random" else max(options,key=partition)
        outcome={str(v):next((rule for rule,bits in candidates.items() if ((bits>>idx)&1)==v),None)
                 for v in (0,1)}
        op,a,b=probes[idx]
        step=dict(index=idx,transformation=op,competing_predictions=outcome,
                  live_before=len(candidates))
        trace.append(step)
        answer=oracle(a,b)
        asked |= 1<<idx
        answers |= int(answer)<<idx
        def keep(rules):
            return {r:v for r,v in rules.items() if v&asked==answers}
        candidates=keep(candidates)
        step.update(answer=answer,after=len(candidates))
        if not candidates and not expanded and mode.startswith("repair"):
            expanded=True
            # Recheck all evidence, including the failure, without querying the device again.
            candidates=keep(combine(mapping,SPLIT))
            step["reopened"]=len(candidates)
    return list(candidates),trace


def forecast(rules, sample):
    if not rules:
        return [None]*len(sample)
    values=combine(encode(sample),rules)
    bits=set(values.values())
    votes=[]
    for i in range(len(sample)):
        options={(v>>i)&1 for v in bits}
        votes.append(bool(options.pop()) if len(options)==1 else None)
    return votes


def evaluate(target,seed):
    probes=q.probes(seed,64)
    unseen=q.probes(seed+9000000,40,True)
    decisions={}
    for mode in MODES:
        rules,trace=search(probes,lambda a,b:simulate(target,a,b),mode,seed)
        decisions[mode]=dict(trace=trace,rules=rules,votes=forecast(rules,unseen))
    truth=[simulate(target,a,b) for _,a,b in unseen]
    for item in decisions.values():
        item["scores"]=dict(Counter("unknown" if p is None else "right" if p==y else "wrong"
                                    for p,y in zip(item["votes"],truth)))
    return dict(seed=seed,target=target,truth=truth,decisions=decisions)


def experiment(seed,n=10):
    rng=random.Random(seed)
    families={"single":rng.sample(SINGLE,n),"joint":rng.sample(SPLIT,n),"outside":["total"]*n}
    for group,targets in families.items():
        for target in targets:
            yield group,evaluate(target,rng.randrange(2**45))


def summarize(records):
    counts={}
    for group,r in records:
        for mode,res in r["decisions"].items():
            totals=counts.setdefault(group,{}).setdefault(mode,Counter())
            totals.update(res["scores"])
            totals["calls"]+=len(res["trace"])
            totals["expanded"]+=int(any("reopened" in s for s in res["trace"]))
    return counts


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("--seed",required=True,type=int)
    args=parser.parse_args()
    args.folder.mkdir(exist_ok=True,parents=True)
    plan=dict(seed=args.seed,devices_per_group=10,budget=9,heldout_per_device=40,
              prediction="repair increases correct answers vs single on joint rules without increasing wrong answers",
              reject="wrong answers rise or correct answers do not rise; outside errors block generalization")
    save(args.folder/"plan.json",plan)
    start=time.monotonic()
    records=list(experiment(args.seed))
    save(args.folder/"evidence.json",records)
    print(json.dumps(summarize(records),indent=2))
    print("seconds",time.monotonic()-start)

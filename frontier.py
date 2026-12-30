"""H008 | allocate scarce probes to falsifying a surviving explanation.
No models, files, or services are accessible to the simulated comparators.
"""
from collections import Counter
from pathlib import Path
from random import Random
import argparse
import json
import time

import synthesize as syn
from campaign import save, freeze
from hashlib import sha256

FAMILIES=("eq","sum","le","range","maximum")
FIELDS=("plain","compensation","membership","extreme")
POLICIES=("plain","compensation","membership","extreme","mix")


def instrument(rule,a,b):
    kind,c,k,v=rule
    if kind in ("eq","sum","le"):
        return syn.instrument(rule,a,b)
    if kind=="range":
        return sum(r[c] for r in a if v<=r[k]<=v+1)==sum(r[c] for r in b if v<=r[k]<=v+1)
    if kind=="maximum":
        return max((r[c] for r in a),default=0)==max((r[c] for r in b),default=0)
    raise ValueError(kind)


def challenge(rule,size,kind,rng):
    c,k,v=rule
    row=[rng.randrange(size) for _ in range(3)]
    if k is not None:
        row[k]=v
    if kind=="membership":
        condition=(c+1)%3 if k is None else k
        values=[i for i in range(size) if i!=v]
        # Intervene on the predicted irrelevant values.
        for value in values:
            left=row.copy()
            left[condition]=value
            right=left.copy()
            right[c]+=1
            yield [left],[right]
    elif kind=="compensation":
        other=row.copy()
        other[k if k is not None else (c+1)%3]+=1
        first,second=row.copy(),other.copy()
        first[c]+=1
        other[c]+=1
        yield [row,other],[first,second]
    elif kind=="extreme":
        maximum=row.copy()
        maximum[c]+=2
        other=row.copy()
        other[c]+=1
        yield [row,maximum],[other,maximum]
    else:
        raise ValueError(kind)


def probe(pool,masks,oracle,policy,budget,size,seed):
    live=list(masks)
    seen=set()
    history=[]
    rng=Random(seed)
    generated=[]
    for turn in range(budget):
        if not live:
            break
        if len(live)==1:
            if policy=="plain":
                break
            if not generated:
                kinds=list(FIELDS[1:]) if policy=="mix" else [policy]
                candidates={k:list(challenge(live[0],size,k,rng)) for k in kinds}
                for idx in range(max(map(len,candidates.values()))):
                    for k in kinds:
                        if idx<len(candidates[k]):
                            generated.append((k,*candidates[k][idx]))
            if not generated:
                break
            kind,a,b=generated.pop(0)
            answers=[syn.signature(h,a)==syn.signature(h,b) for h in live]
            index=None
        else:
            def score(i):
                n=sum((masks[h]>>i)&1 for h in live)
                return min(n,len(live)-n)
            index=max((j for j in range(len(pool)) if j not in seen),key=score)
            seen.add(index)
            if score(index)==0:
                break
            kind,a,b=pool[index]
            answers=[bool((masks[h]>>index)&1) for h in live]
        event=dict(index=index,kind=kind,n=len(live),accept=sum(answers))
        if index is None:
            event.update(left=a,right=b,hypothesis=live[0])
        history.append(event)
        event["answer"]=oracle(a,b)
        live=[h for h,value in zip(live,answers) if value==event["answer"]]
    return live, history


def paired(seed,size,budget,policy,repeats=6):
    rng=Random(seed)
    samples=[]
    for kind in FAMILIES:
        for _ in range(repeats):
            value=rng.randrange(2**48)
            r=Random(value)
            target=syn.environment(r,size,kind)
            if kind=="range":
                target=(*target[:3],r.randrange(size-1))
            pool=list(syn.samples(r,size,40,False))
            masks={h:syn.vector(h,pool) for h in syn.library(size)}
            def observe(a,b):
                return instrument(target,a,b)
            runs={p:probe(pool,masks,observe,p,budget,size,value)
                  for p in ("plain",policy)}
            tests=list(syn.samples(r,size,40,True))
            answers={}
            for p,(live,trace) in runs.items():
                preds=[]
                for _,a,b in tests:
                    votes={syn.signature(h,a)==syn.signature(h,b) for h in live}
                    preds.append(next(iter(votes)) if len(votes)==1 else None)
                answers[p]=dict(preds=preds,trace=trace)
            truth=[observe(a,b) for _,a,b in tests]
            for record in answers.values():
                record["metrics"]=dict(Counter("defer" if g is None else "right" if g==y else "wrong"
                                               for g,y in zip(record["preds"],truth)))
            samples.append(dict(seed=value,target=target,truth=truth,answers=answers))
    return samples


def summarize(samples):
    out={}
    for item in samples:
        for policy,row in item["answers"].items():
            counts=out.setdefault(item["target"][0],{}).setdefault(policy,Counter())
            counts.update(row["metrics"])
            counts["calls"]+=len(row["trace"])
            counts["challenged"]+=int(any(s["index"] is None for s in row["trace"]))
            counts["refuted"]+=int(any(s["index"] is None and s["answer"]!=bool(s["accept"])
                                      for s in row["trace"]))
    return out


def effect(scores,policy):
    return {family:{k:pair[policy].get(k,0)-pair["plain"].get(k,0)
                    for k in ("wrong","defer","calls","right")} for family,pair in scores.items()}


def select(history):
    # Each block covers every intervention once. Largest unexplained error comes first.
    available=set(POLICIES[1:])-set(h["plan"]["policy"] for h in history[len(history)//4*4:])
    if not history:
        return "membership","le"
    last=history[-1]
    target=max(FAMILIES,key=lambda k:last["scores"][k][last["plan"]["policy"]].get("wrong",0))
    def quality(p):
        seen=[s["effect"][target] for s in history if s["plan"]["policy"]==p]
        return sum(-x["wrong"]-.2*x["defer"] for x in seen)/len(seen) if seen else 0
    return max(sorted(available),key=quality),target


def schedule(folder,start,end,interval):
    folder.mkdir(exist_ok=True,parents=True)
    sources={name:sha256(Path(__file__).with_name(name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
             for name in ("frontier.py","synthesize.py","campaign.py")}
    save(folder/"protocol",dict(start=start,end=end,interval=interval,sources=sources,
        premise="Each rejected false explanation costs abstentions. Count these separately.",
        rejection="Any additional wrong answer or loss of correct cases blocks adoption.",
        boundaries="Adaptive exploration only. Do not count this as independent confirmation."))
    prior=[]
    for i,due in enumerate(range(start,end,interval)):
        path=folder/f"{i:03d}.json"
        if path.exists():
            prior.append(json.loads(path.read_bytes()))
            continue
        while time.time()<due and not (folder/"STOP").exists():
            time.sleep(min(5,max(0,due-time.time())))
        if time.time()>=end or (folder/"STOP").exists():
            break
        if time.time()>=due+interval:
            continue
        policy,target=select(prior)
        plan=dict(index=i,seed=471000+i,policy=policy,focus=target,size=(4,6,8)[(i//4)%3],
                  budget=(8,10,12)[(i//12)%3],repeats=8,
                  previous=sha256(freeze(prior[-1])).hexdigest() if prior else None,
                  prediction="fewer wrong answers in focus family while retaining all correct answers")
        save(path.with_suffix(".plan"),plan)
        began=time.time()
        rows=paired(plan["seed"],plan["size"],plan["budget"],policy,plan["repeats"])
        scores=summarize(rows)
        save(path.with_suffix(".trials"),rows)
        delta=effect(scores,policy)
        outcome="candidate" if (delta[target]["wrong"]<0 and all(
            d["wrong"]<=0 and d["right"]>=0 for d in delta.values())) else "reject"
        report=dict(plan=plan,scores=scores,effect=delta,decision=outcome,started=began,
                    seconds=time.time()-began,trial_digest=sha256(freeze(rows)).hexdigest())
        save(path,report)
        prior.append(report)
        print(i,policy,target,outcome,delta[target],flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("--start",type=int,required=True)
    ap.add_argument("--end",type=int,required=True)
    ap.add_argument("--interval",type=int,default=300)
    args=ap.parse_args()
    if not (0<args.end-args.start<=21600 and args.interval>=120):
        ap.error("invalid range")
    schedule(args.folder,args.start,args.end,args.interval)

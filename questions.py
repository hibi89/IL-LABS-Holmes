"""H017. Generate conditional questions from a matched factorial experiment.

No semantics of the columns are needed by discover(). Exact within-unit
matches only. Re-analysis of already seen observations is exploratory.
"""
from collections import defaultdict
from itertools import combinations,product
from pathlib import Path
import argparse
import json
from random import Random
import factorial as f
from campaign import save


def cube(rows):
    data={}
    names=sorted(rows[0]["factors"])
    for row in rows:
        if sorted(row["factors"])!=names:
            raise ValueError("different factors")
        key=(row["unit"],tuple(row["factors"][k] for k in names))
        if key in data:
            raise ValueError("duplicate condition")
        if row["value"] not in (-1,0,1):
            raise ValueError("value")
        data[key]=row["value"]
    return names,data


def differences(rows,question):
    names,data=cube(rows)
    i=names.index(question["change"])
    j=names.index(question["context"])
    a,b=question["levels"]
    c,d=question["contexts"]
    result=[]
    for (unit,cell),y in sorted(data.items()):
        if cell[i]!=a or cell[j]!=c:
            continue
        def lookup(u,v):
            t=list(cell)
            t[i],t[j]=u,v
            return data.get((unit,tuple(t)))
        values=[y,lookup(b,c),lookup(a,d),lookup(b,d)]
        if None in values:
            continue
        before=values[1]-values[0]
        after=values[3]-values[2]
        result.append(dict(unit=unit,cell=cell,values=values,before=before,after=after,
                           delta=after-before))
    return result


def describe(rows,q):
    effects=differences(rows,q)
    by_unit=defaultdict(list)
    for x in effects:
        by_unit[x["unit"]].append(x)
    def mean(key):
        return sum(sum(x[key] for x in group)/len(group) for group in by_unit.values())/len(by_unit)
    if not effects:
        return None
    return dict(units=len(by_unit),sets=len(effects),before=mean("before"),after=mean("after"),
                delta=mean("delta"))


def discover(rows,min_units=4):
    names,_=cube(rows)
    best=None
    for i,j in combinations(names,2):
        def pairs(k):
            return combinations(sorted({r["factors"][k] for r in rows}),2)
        for levels,contexts in product(pairs(i),pairs(j)):
            q=dict(change=i,context=j,levels=levels,contexts=contexts)
            s=describe(rows,q)
            if not s or s["units"]<min_units or s["delta"]==0:
                continue
            rank=(abs(s["delta"]),s["units"])
            if best is None or rank>best[0]:
                best=(rank,q,s)
    if not best:
        return None
    _,q,s=best
    a,b=q["levels"]
    c,d=q["contexts"]
    text=f"Does the effect of {q['change']} ({a} to {b}) differ when {q['context']} changes from {c} to {d}?"
    return dict(question=q,text=text,training=s,constant=0,conditional=s["delta"])


def evaluate(rows,plan):
    q=plan["question"]
    s=describe(rows,q)
    if not s or s["units"]<4:
        return dict(status="insufficient")
    delta=s["delta"]
    distance=abs(delta-plan["conditional"])
    status="supports conditional" if delta*plan["conditional"]>0 and distance<abs(delta) else "withhold"
    effects=differences(rows,q)
    return dict(status=status,observed=s,constant_error=abs(delta),conditional_error=distance,
                aligned=sum(x["delta"]*plan["conditional"]>0 for x in effects),
                opposed=sum(x["delta"]*plan["conditional"]<0 for x in effects),
                unchanged=sum(x["delta"]==0 for x in effects),
                weakest_example=min(effects,key=lambda x:x["delta"]*plan["conditional"]))


def model(metric="utility"):
    data=json.loads(Path(__file__).with_name("H003.json").read_bytes())
    if data["plan"]!=f.protocol():
        raise ValueError("protocol")
    cases=f.cases()
    rows=[]
    for (i,arm,_),v in zip(f.requests(),data["results"],strict=True):
        ref,obs=cases[i]
        correct="PASS" if sorted(ref)==sorted(obs) else "FAIL"
        layout,wording=arm.split("-")
        if v["vote"] not in ("PASS","FAIL","UNKNOWN"):
            raise ValueError("missing response")
        value=0 if v["vote"]=="UNKNOWN" else 1 if v["vote"]==correct else -1
        if metric=="correct":
            value=int(value==1)
        elif metric=="errors":
            value=int(value==-1)
        elif metric=="defer":
            value=int(value==0)
        elif metric!="utility":
            raise ValueError("metric")
        rows.append(dict(unit=i,factors=dict(layout=layout,wording=wording),value=value))
    return rows


def decoder(folder):
    rows=[]
    for b in (80,160,320):
        for row in json.loads((folder/f"boundary-{b}.json").read_bytes()):
            for method,r in row["scores"].items():
                rows.append(dict(unit=tuple(row["order"]),factors=dict(budget=b,method=method),
                                 value=int(r["equal"])))
    return rows


def run(folder,rows,seed):
    folder.mkdir(exist_ok=True,parents=True)
    units=sorted({x["unit"] for x in rows})
    Random(seed).shuffle(units)
    train=set(units[:len(units)//2])
    plan=discover([x for x in rows if x["unit"] in train])
    save(folder/"plan",dict(seed=seed,train=sorted(train),plan=plan))
    if plan:
        print(plan["text"],plan["training"])
        result=evaluate([x for x in rows if x["unit"] not in train],plan)
        save(folder/"result",result)
        print(result)
        return plan


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--decoder",type=Path)
    a=p.parse_args()
    plan=run(a.folder/"model",model(),177131)
    if plan:
        checks={m:describe(model(m),plan["question"]) for m in ("correct","errors","defer")}
        save(a.folder/"model"/"sensitivity",checks)
        print(checks)
    if a.decoder:
        run(a.folder/"decoder",decoder(a.decoder),177131)

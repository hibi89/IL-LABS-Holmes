"""H011. Select, test and reject changes to the questions themselves.
A closed synthetic domain: policies only receive integer tables and oracle replies.
"""
from collections import Counter
from pathlib import Path
import argparse
import json
from random import Random
from hashlib import sha256
import time

import synthesize as syn
import revision as rev
import invariant as law
from campaign import freeze,save

FAMILIES=("eq","sum","le","range","maximum","minimum","distinct","nonlinear","rounded","parity","ordered")
METHODS=("pool","context","joint","repeat","power","all")


def hidden(kind,rule,a,b):
    if kind=="parity":
        return (sum(x[rule[1]] for x in a)-sum(x[rule[1]] for x in b))%2==0
    if kind=="ordered":
        return [x[rule[1]] for x in a]==[x[rule[1]] for x in b]
    return law.unknown(kind,rule,a,b)


def expand(size):
    return rev.grammar(size)+[(op,c,None,v) for op,values in (
        ("max",[0]),("min",[0]),("n",[0]),("pow",[2,3]),("round",[2,3,4]))
        for c in range(3) for v in values]


def measure(rule,rows):
    op,c,k,v=rule
    if op in ("eq","sum","le","pair"):
        return rev.output(rule,rows)
    xs=[x[c] for x in rows]
    if op=="max":
        return max(xs)
    if op=="min":
        return min(xs)
    if op=="n":
        return len(set(xs))
    if op=="pow":
        return sum(x**v for x in xs)
    if op=="round":
        return sum(xs)//v
    raise ValueError(op)


def probes(seed,size):
    pool=list(syn.samples(Random(seed),size,32,False))
    for k in range(3):
        def row(x):
            a=[1,1,1]
            a[k]=x
            return a
        for a,b in (([0],[1]),([1],[2]),([0,2],[1,1]),([2,2],[1,3]),([2],[2,2])):
            left,right=list(map(row,a)),list(map(row,b))
            common=left+right
            pool.extend([("context",left+common,right+common),("power",left,right),
                         ("repeat",left*2,right*2)])
        for value in range(size):
            for other in range(3):
                if other==k:
                    continue
                u=row(0)
                u[other]=value
                v=u.copy()
                v[k]=1
                pool.append(("joint",[u],[v]))
    return pool


def maps(size):
    # Prediction masks for invariant diagnostic probes are independent of the target.
    grammar=expand(size)
    suffix=probes(0,size)[32:]
    return grammar,[mask(item,grammar) for item in suffix]


def mask(item,grammar):
    _,a,b=item
    return sum((measure(h,a)==measure(h,b))<<i for i,h in enumerate(grammar))


def train(method,pool,masks,width,budget,query):
    active=(1<<width)-1
    remaining=[i for i,p in enumerate(pool) if i<32 or method=="all" or p[0]==method]
    trace=[]
    for _ in range(budget):
        n=active.bit_count()
        if n<2 or not remaining:
            break
        def merit(i):
            count=(active&masks[i]).bit_count()
            return min(count,n-count)
        index=max(remaining,key=merit)
        if not merit(index):
            break
        remaining.remove(index)
        yes=active&masks[index]
        no=active^yes
        op,a,b=pool[index]
        step=dict(index=index,op=op,n=n,yes=(yes&-yes).bit_length()-1,
                  no=(no&-no).bit_length()-1)
        trace.append(step)
        step["answer"]=query(a,b)
        active=yes if step["answer"] else no
        step["left"]=active.bit_count()
    return active,trace


def classify(active,test,grammar):
    live=[g for i,g in enumerate(grammar) if active>>i&1]
    return rev.predict(live,test,measure)


def trial(seed,size,budget,n,methods):
    grammar,suffix=maps(size)
    rng=Random(seed)
    rows=[]
    for kind in FAMILIES:
        for _ in range(n):
            trialseed=rng.randrange(2**48)
            r=Random(trialseed)
            target=syn.environment(r,size,kind)
            if kind=="range":
                target=(*target[:3],r.randrange(size-1))
            pool=probes(trialseed,size)
            matrices=[mask(x,grammar) for x in pool[:32]]+suffix
            def observe(a,b):
                return hidden(kind,target,a,b)
            forecasts={m:train(m,pool,matrices,len(grammar),budget,observe)
                       for m in sorted(set(methods))}
            # Holdout is generated after all probes have stopped.
            test=list(syn.samples(r,size,40,True))
            predicted={m:classify(live,test,grammar) for m,(live,_) in forecasts.items()}
            truth=[observe(a,b) for _,a,b in test]
            row=dict(target=target,seed=trialseed,truth=truth,outputs={})
            for m,(_,steps) in forecasts.items():
                row["outputs"][m]=dict(steps=steps,predicted=predicted[m])
            rows.append(row)
    return rows


def score(rows):
    report={}
    for row in rows:
        group=report.setdefault(row["target"][0],{})
        for method,result in row["outputs"].items():
            counts=group.setdefault(method,Counter(right=0,wrong=0,defer=0,calls=0))
            counts.update("defer" if p is None else "right" if p==y else "wrong"
                          for p,y in zip(result["predicted"],row["truth"],strict=True))
            counts["calls"]+=len(result["steps"])
    return report


def propose(prior):
    incumbent=prior[-1]["retained"] if prior else "pool"
    focus="maximum"
    if prior:
        latest=prior[-1]["validation"]
        focus=max(FAMILIES,key=lambda k:latest[k][incumbent]["wrong"]*3+
                  latest[k][incumbent]["defer"])
    # Visit unfamiliar questions before revisiting the ones with evidence of benefit.
    options=[m for m in METHODS if m!=incumbent]
    def value(m):
        records=[x["validation"][focus][m] for x in prior if m in x["validation"][focus]]
        if not records:
            return (1,0)
        penalty=sum(r["wrong"]*3+r["defer"] for r in records)/len(records)
        age=next(i for i,x in enumerate(reversed(prior)) if m in x["validation"][focus])
        return (0,age*20-penalty)
    return incumbent,max(options,key=value),focus


def gate(scores,base,new,focus):
    # No family may trade a new mistake or lost correct answer for a gain elsewhere.
    for family in FAMILIES:
        old,s=scores[family][base],scores[family][new]
        if s["wrong"]>old["wrong"] or s["right"]<old["right"]:
            return False,family
    if scores[focus][new]["right"]<=scores[focus][base]["right"]:
        return False,"no gain"
    return True,"improved"


def cycle(folder,index,history):
    anchor=folder/f"{index:03d}"
    base,new,target=propose(history)
    config=dict(index=index,base=base,new=new,focus=target,
                question=f"Will {new} increase correct answers without extra errors in {target}?",
                seed=801554+index*2,size=(4,6,8,5,7)[index%5],budget=(7,10,13)[(index//5)%3],
                n=4,parent=sha256(freeze(history[-1])).hexdigest() if history else None)
    save(anchor.with_suffix(".plan"),config)
    t=time.time()
    def group(seed):
        return trial(seed,config["size"],config["budget"],config["n"],[base,new,"pool"])
    first=group(config["seed"])
    discovery=score(first)
    ok,initial=gate(discovery,base,new,target)
    save(anchor.with_suffix(".decision"),dict(passed=ok,reason=initial))
    # Confirmation runs even for rejected methods to quantify selection bias.
    control=group(config["seed"]+1)
    second=score(control)
    again,reason=gate(second,base,new,target)
    passed=ok and again
    record=dict(config=config,started=t,development=discovery,validation=second,
                initial=initial,reason=reason,retained=new if passed else base,
                changed=passed,seconds=time.time()-t)
    for ext,rows in [(".train",first),(".test",control)]:
        save(anchor.with_suffix(ext),rows)
        record[ext]=sha256(freeze(rows)).hexdigest()
    save(anchor.with_suffix(".json"),record)
    return record


def run(folder,start,end,gap):
    folder.mkdir(exist_ok=True,parents=True)
    sources={n:sha256(Path(__file__).with_name(n+".py").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
             for n in ("laboratory","frontier","revision","synthesize","invariant","campaign")}
    save(folder/"protocol",dict(start=start,end=end,gap=gap,sources=sources,
        claim="Require a gain in focus and no family loses correct predictions or gains errors in either fold.",
        disclosure="Closed synthetic study; no hidden labels are sent to the policy. Repeated selection consumes validation data."))
    history=[]
    for index,due in enumerate(range(start,end,gap)):
        path=folder/f"{index:03d}.json"
        if path.exists():
            history.append(json.loads(path.read_bytes()))
            continue
        while time.time()<due and not (folder/"STOP").exists():
            time.sleep(min(5,max(0,due-time.time())))
        if time.time()>=end or (folder/"STOP").exists():
            break
        if time.time()>=due+gap:
            continue
        record=cycle(folder,index,history)
        history.append(record)
        print(index,record["config"]["focus"],record["config"]["new"],record["initial"],
              record["reason"],record["retained"],round(record["seconds"],2),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--start",type=int,required=True)
    p.add_argument("--end",type=int,required=True)
    p.add_argument("--gap",type=int,default=600)
    a=p.parse_args()
    if not (0<a.end-a.start<=21600 and a.gap>=180):
        p.error("invalid range")
    run(a.folder,a.start,a.end,a.gap)

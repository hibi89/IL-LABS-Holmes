"""H012. Search for rivals assembled from column transforms, reducers and output maps."""
from collections import Counter
from itertools import product
from random import Random
from pathlib import Path
import argparse
import json
import laboratory as lab
import synthesize as syn
from campaign import save

EXTRA=("mod3","bag","first","odd_count","span","weighted")
ARMS=("old","expanded","built")


def expressions():
    for c in range(3):
        for pre,reducer,post in product(("raw","bit"),
                ("series","sort","sum","first","last","distinct","min","max"),
                ("raw","mod2","mod3","mod4","div2","div3")):
            if reducer in ("series","sort","distinct","min","max","first","last") and post!="raw":
                continue
            if pre!="raw" and post!="raw":
                continue
            if pre=="raw" and reducer=="sum" and post in ("raw","div2","div3"):
                continue
            elif pre=="raw" and reducer in ("min","max","distinct"):
                continue
            else:
                yield ("expr",c,pre,(reducer,post))


def measure(h,t):
    if h[0]!="expr":
        return lab.measure(h,t)
    _,c,pre,(red,post)=h
    seq=tuple(row[c] if pre=="raw" else row[c]%2 for row in t)
    if red=="series":
        return seq
    if red=="sort":
        return tuple(sorted(seq))
    if red=="first":
        return seq[0]
    if red=="last":
        return seq[-1]
    if red=="distinct":
        return len(set(seq))
    if red=="min":
        return min(seq)
    if red=="max":
        return max(seq)
    v=sum(seq)
    if post=="raw":
        return v
    return v%int(post[-1]) if post.startswith("mod") else v//int(post[-1])


def observe(rule,a,b):
    op,c,_,_=rule
    if op not in EXTRA:
        return lab.hidden(op,rule,a,b)
    def y(table):
        xs=[r[c] for r in table]
        return {"mod3":sum(xs)%3,"bag":sorted(xs),"first":xs[0],
                "odd_count":sum(x&1 for x in xs),"span":max(xs)-min(xs),
                "weighted":sum((j+1)*x for j,x in enumerate(xs))}[op]
    return y(a)==y(b)


def build(rng,size):
    # Compose independent edits on a shared starting table. No oracle in proposal generation.
    t=[[rng.randrange(size) for _ in range(3)] for _ in range(rng.randrange(2,6))]
    a=[x[:] for x in t]
    b=[x[:] for x in t]
    for _ in range(rng.randrange(1,5)):
        side=rng.choice((a,b))
        i,j=rng.sample(range(len(side)),2)
        c=rng.randrange(3)
        k=rng.randrange(5)
        if k==0:
            side.append(side[i][:])
        elif k==1:
            side.reverse()
        elif k==2:
            side[i][c],side[j][c]=side[j][c],side[i][c]
        else:
            side[i][c]=rng.randrange(size)
    return "compose",a,b


def ask(h,p):
    return measure(h,p[1])==measure(h,p[2])


def learn(grammar,pool,query,budget,seed=None,size=None):
    live=grammar[:]
    rng=Random(seed) if seed is not None else None
    log=[]
    for _ in range(budget):
        if len(live)<2:
            break
        choices=pool+([build(rng,size) for _ in range(16)] if rng else [])
        best=0
        for p in choices:
            flags=[ask(h,p) for h in live]
            score=min(sum(flags),len(live)-sum(flags))
            if score>best:
                best=score
                chosen=p
                forecasts=flags
                if best==len(live)//2:
                    break
        if not best:
            break
        event=dict(probe=chosen,yes=live[forecasts.index(True)],no=live[forecasts.index(False)],
                   before=len(live))
        log.append(event)
        ans=query(*chosen[1:])
        live=[h for h,y in zip(live,forecasts) if y==ans]
        event.update(answer=ans,after=len(live))
    return live,log


def run(seed,size,budget,kind):
    rng=Random(seed)
    target=syn.environment(rng,size,kind)
    if kind=="range":
        target=(*target[:3],rng.randrange(size-1))
    pool=lab.probes(seed,size)[:32]
    grammar=lab.expand(size)
    arms={}
    def query(a,b):
        return observe(target,a,b)
    for arm in ARMS:
        g=grammar if arm=="old" else grammar+list(expressions())
        arms[arm]=learn(g,pool,query,budget,seed if arm=="built" else None,size)
    test=list(syn.samples(rng,size,40,True))
    forecasts={arm:lab.rev.predict(live,test,measure) for arm,(live,_) in arms.items()}
    truth=[query(a,b) for _,a,b in test]
    return dict(seed=seed,target=target,truth=truth,forecasts=forecasts,arms=arms)


def score(rows):
    data={}
    for row in rows:
        group=data.setdefault(row["target"][0],{})
        for arm,values in row["forecasts"].items():
            counts=group.setdefault(arm,Counter(right=0,wrong=0,defer=0,calls=0))
            counts.update("defer" if y is None else "right" if y==t else "wrong"
                          for y,t in zip(values,row["truth"],strict=True))
            counts["calls"]+=len(row["arms"][arm][1])
    return data


def study(folder,seed,n,size,budget):
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/"plan",dict(seed=seed,n=n,size=size,budget=budget,
         criterion="More right for parity and ordered, no extra wrong or lost right for any family.",
         limits="Generated from human primitives after inspecting H011. Span and weighted not covered."))
    rng=Random(seed)
    for kind in (*lab.FAMILIES,*EXTRA):
        rows=[run(rng.randrange(2**48),size,budget,kind) for _ in range(n)]
        save(folder/(kind+".trials"),rows)
        print(kind,[tuple(x.values()) for x in score(rows)[kind].values()],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--seed",type=int,required=True)
    p.add_argument("--n",type=int,default=12)
    p.add_argument("--size",type=int,default=6)
    p.add_argument("--budget",type=int,default=10)
    a=p.parse_args()
    study(a.folder,a.seed,a.n,a.size,a.budget)

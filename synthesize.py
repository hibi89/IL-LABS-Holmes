"""H007 | build a diagnostic example from columns on which rival rules disagree."""
from collections import Counter
from itertools import permutations
from random import Random
import json

from stress import interventions


def library(size):
    # Rule: sum one field over all rows, or where another field equals a value.
    return [(c,None,None) for c in range(3)]+[
        (c,k,v) for c,k in permutations(range(3),2) for v in range(size)]


def signature(rule,rows):
    value,key,selector=rule
    return sum(row[value] for row in rows if key is None or row[key]==selector)


def vector(rule,probes):
    return sum(int(signature(rule,a)==signature(rule,b))<<i
               for i,(_,a,b) in enumerate(probes))


def instrument(hidden,a,b):
    typ,value,key,selector=hidden
    def calculate(rows):
        numbers=[]
        for row in rows:
            if typ=="sum" or (typ=="eq" and row[key]==selector) or (typ=="le" and row[key]<=selector):
                numbers.append(row[value])
        return sum(numbers)
    return calculate(a)==calculate(b)


def environment(rng,size,kind):
    value,key=rng.sample(range(3),2)
    selector=rng.randrange(1,size-1) if kind=="le" else rng.randrange(size)
    return (kind,value,key,selector)


def samples(rng,size,count,large):
    # Fresh tables varying a single cell, membership, multiplicity, and compensated totals.
    for n in range(count):
        rows=rng.randint(7,15) if large else rng.randint(2,5)
        a=[[rng.randrange(size) for _ in range(3)] for _ in range(rows)]
        b=[r.copy() for r in a]
        i,j=rng.sample(range(rows),2)
        col=rng.randrange(3)
        op=n%5
        if op==0:
            b[i][col]+=1
        elif op==1:
            a[j][col]+=1
            b[i][col]+=1
        elif op==2:
            b.append(a[i].copy())
        elif op==3:
            b[i][col],b[j][col]=b[j][col],b[i][col]
        else:
            b.pop(i)
        yield ("edit","compensate","repeat","exchange","remove")[op],a,b


def synthesize(live,size,rng):
    # A witness for a candidate selects a row in its own domain.
    for value,key,selector in live:
        row=[rng.randrange(size) for _ in range(3)]
        if key is not None:
            row[key]=selector
        other=row.copy()
        other[value]+=1
        yield "select", [row], [other]


def infer(pool,base_masks,oracle,mode,budget,size,seed):
    rng=Random(seed)
    live=list(base_masks)
    steps=[]
    seen=set()
    for turn in range(budget):
        if len(live)<2:
            break
        available=[(p,[bool(base_masks[r]>>i&1) for r in live])
                   for i,p in enumerate(pool) if i not in seen]
        if mode=="generate":
            for p in synthesize(live,size,rng):
                available.append((p,[signature(r,p[1])==signature(r,p[2]) for r in live]))
        def balance(pair):
            yes=sum(pair[1])
            return min(yes,len(live)-yes)
        pair=rng.choice(available) if mode=="random" else max(available,key=balance)
        probe,votes=pair
        if probe[0]!="select":
            seen.add(pool.index(probe))
        op,a,b=probe
        step=dict(operation=op,left=a,right=b,alternatives=len(live),
                  yes=next((h for h,v in zip(live,votes) if v),None),
                  no=next((h for h,v in zip(live,votes) if not v),None))
        steps.append(step)
        step["observed"]=oracle(a,b)
        live=[h for h,v in zip(live,votes) if v==step["observed"]]
        step["remaining"]=len(live)
    return live,steps


def evaluate(seed,size,kind,budget):
    rng=Random(seed)
    hidden=environment(rng,size,kind)
    pool=list(samples(rng,size,32,False))
    rules=library(size)
    masks={r:vector(r,pool) for r in rules}
    trained={}
    for mode in ("random","split","generate"):
        trained[mode]=infer(pool,masks,lambda a,b:instrument(hidden,a,b),mode,budget,size,seed)
    # Only now create the test set.
    unseen=list(samples(rng,size,40,True))
    predictions={}
    for mode,(live,trace) in trained.items():
        guesses=[]
        for _,a,b in unseen:
            s={signature(h,a)==signature(h,b) for h in live}
            guesses.append(next(iter(s)) if len(s)==1 else None)
        predictions[mode]=dict(trace=trace,live=live,guesses=guesses)
    truth=[instrument(hidden,a,b) for _,a,b in unseen]
    for m,row in predictions.items():
        row["counts"]=dict(Counter("defer" if g is None else "right" if g==y else "wrong"
                                   for g,y in zip(row["guesses"],truth)))
    return dict(seed=seed,hidden=hidden,size=size,budget=budget,methods=predictions,truth=truth)


def batch(seed,size,budget,n):
    rng=Random(seed)
    for kind in ("eq","sum","le"):
        for _ in range(n):
            yield evaluate(rng.randrange(1<<47),size,kind,budget)


def totals(samples):
    out={}
    for item in samples:
        for method,row in item["methods"].items():
            total=out.setdefault(item["hidden"][0],{}).setdefault(method,Counter())
            total.update(row["counts"])
            total["calls"]+=len(row["trace"])
            total["built"]+=sum(t["operation"]=="select" for t in row["trace"])
    return out


if __name__=="__main__":
    print(json.dumps(totals(batch(235701,5,6,10)),indent=2))

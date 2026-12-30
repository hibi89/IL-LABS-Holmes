"""H014. Compare learned acceptors against a finite dictionary of valid blocks.
The dictionary is an independently written check for the two restricted alphabets.
It is not a validator for arbitrary byte strings.
"""
from collections import deque,Counter
from pathlib import Path
from itertools import product
import argparse
from sequence import tasks,predict,train
from campaign import save

# Token numbers correspond to the alphabet order in sequence.tasks().
BLOCKS={"utf8":((0,),(1,2),(3,2,2)),
        "boundary":((0,),(5,2),(5,3),(1,3,2),(1,3,3),(4,2,2),(4,2,3))}


def spec(blocks,width):
    prefixes=sorted({b[:i] for b in blocks for i in range(len(b))})
    assert prefixes[0]==() and not set(prefixes).intersection(blocks)
    sink=len(prefixes)
    def edge(p,a):
        w=p+(a,)
        return 0 if w in blocks else prefixes.index(w) if w in prefixes else sink
    return dict(accept=[True]+[False]*sink,edges=[
        [edge(p,a) for a in range(width)] for p in prefixes]+[[sink]*width])


def witness(left,right):
    todo=deque([(0,0,())])
    seen={(0,0)}
    while todo:
        a,b,w=todo.popleft()
        if left["accept"][a]!=right["accept"][b]:
            return w
        for token,pair in enumerate(zip(left["edges"][a],right["edges"][b],strict=True)):
            if pair not in seen:
                seen.add(pair)
                todo.append((*pair,w+(token,)))
    return None


def study(folder,seed,n):
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/"plan",dict(seed=seed,n=n,checks="Test blocks vs decoder on all words through length six.",
        goal="No unresolved model or distinguishing word in either restricted alphabet.",
        warning="Repeated deterministic runs are not independent. Do not infer full UTF-8 compliance."))
    for k,blocks in BLOCKS.items():
        width,fn=tasks()[k]
        reference=spec(blocks,width)
        samples=0
        for size in range(7):
            for w in product(range(width),repeat=size):
                if predict(reference,w)!=fn(w):
                    raise ValueError("invalid reference")
                samples+=1
        print(k,samples)
        for budget in (40,80,160,320):
            results=[]
            for method in ("stop","random","target"):
                counts=Counter()
                for i in range(n if method=="random" else 1):
                    x=train(width,fn,budget,seed+i,method)
                    diff=witness(reference,x["machine"])
                    if diff is not None and fn(diff)==predict(x["machine"],diff):
                        raise ValueError("decoder disagrees with reference")
                    outcome="unresolved" if x["unresolved"] is not None else "counterexample" if diff is not None else "equal"
                    counts[outcome]+=1
                    results.append(dict(method=method,seed=seed+i,outcome=outcome,witness=diff,record=x))
                print(budget,method,dict(counts))
            save(folder/f"{k}-{budget}.json",results)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--seed",type=int,required=True)
    a=p.parse_args()
    study(a.folder,a.seed,12)

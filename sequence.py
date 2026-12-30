"""H013. Learn a finite predictor with membership queries and suffix counterexamples.

The decision procedure sees an alphabet and a Boolean function. This is an
observation-table learner in the L* tradition, with finite tests instead of
an equivalence oracle. No exact identification claim follows from passing.
"""
from itertools import product
from random import Random
from pathlib import Path
import argparse
from campaign import save


def predict(machine,word):
    state=0
    for token in word:
        state=machine["edges"][state][token]
    return machine["accept"][state]


def train(width,oracle,limit,seed,method):
    alphabet=range(width)
    cache={}
    tests=[()]
    prefixes=[()]
    rng=Random(seed)
    changes=[]
    machine=None
    class Exhausted(Exception):
        pass
    def query(w):
        if w not in cache:
            if len(cache)>=limit:
                raise Exhausted
            cache[w]=bool(oracle(w))
        return cache[w]
    def row(w):
        return tuple(query(w+s) for s in tests)
    def close():
        rows=[row(w) for w in prefixes]
        edges=[]
        for w in prefixes:
            outgoing=[]
            for a in alphabet:
                word=w+(a,)
                r=row(word)
                if r not in rows:
                    prefixes.append(word)
                    rows.append(r)
                outgoing.append(rows.index(r))
            edges.append(outgoing)
        return dict(edges=edges,accept=[v[0] for v in rows])
    def challenges():
        yield from list(cache)
        if callable(method):
            yield from method(tuple(alphabet),tuple(tests),tuple(prefixes),dict(cache))
        if method=="target":
            # Explore indistinguishable histories with new continuations.
            for depth in (2,3,4):
                for suffix in tests:
                    for extension in product(alphabet,repeat=depth):
                        for p in prefixes:
                            yield p+extension+suffix
        while True:
            yield tuple(rng.choices(alphabet,k=rng.randrange(1,11)))
    try:
        while True:
            machine=close()
            if method=="stop":
                break
            for witness in challenges():
                forecast=predict(machine,witness)
                if query(witness)!=forecast:
                    break
            # Compare successive substitutions by their representative prefixes.
            state=0
            for i,a in enumerate(witness):
                next_state=machine["edges"][state][a]
                s=witness[i+1:]
                u=prefixes[state]+(a,)
                v=prefixes[next_state]
                if query(u+s)!=query(v+s):
                    assert s and s not in tests
                    tests.append(s)
                    changes.append(dict(witness=witness,forecast=forecast,
                        left=u,right=v,suffix=s,calls=len(cache)))
                    break
                state=next_state
            else:
                raise AssertionError("no separating suffix")
    except Exhausted:
        pass
    if machine is None:
        raise ValueError("insufficient budget for initial table")
    contradicted=next((w for w,y in cache.items() if predict(machine,w)!=y),None)
    return dict(machine=machine,changes=changes,calls=len(cache),unresolved=contradicted,
                answers=list(cache.items()))


def strict(word):
    try:
        bytes(word).decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def tasks():
    return {
        "five":(3,lambda w:sum(w)%5==0),
        "sequence":(3,lambda w:bytes((2,1,0)) in bytes(w)),
        "utf8":(4,lambda w:strict([0x41,0xc2,0x80,0xe2][i] for i in w)),
        "boundary":(6,lambda w:strict([0x41,0xe0,0x80,0xa0,0xed,0xc2][i] for i in w)),
        "balance":(2,lambda w:2*sum(w)==len(w)),
    }


def study(folder,budget,n,seed):
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/"plan",dict(seed=seed,n=n,budget=budget,
        question="Does a separating suffix improve on stopping and random counterexamples?",
        rejection="Require more correct in at least one task and no loss on any versus random. Treat unresolved as deferred.",
        control="Unbounded equal counts cannot be recognized exactly by a finite-state machine."))
    for k,(width,fn) in tasks().items():
        reports=[]
        for i in range(n):
            r=Random(seed+i)
            models={m:train(width,fn,budget,seed+i,m) for m in ("stop","random","target")}
            used={w for x in models.values() for w,_ in x["answers"]}
            tests=set()
            while len(tests)<400:
                word=tuple(r.choices(range(width),k=r.randint(11,22)))
                if word not in used:
                    tests.add(word)
            truth={w:fn(w) for w in sorted(tests)}
            for m,x in models.items():
                x["right"]=sum(predict(x["machine"],w)==y for w,y in truth.items())
                x["accepted"]=x["right"] if x["unresolved"] is None else 0
            reports.append(dict(models=models,positive=sum(truth.values()),test=list(truth.items())))
        save(folder/(k+".json"),reports)
        print(k,"positive",sum(x["positive"] for x in reports))
        for m in models:
            arm=[x["models"][m] for x in reports]
            print(m,*(sum(x[key] for x in arm) for key in ("calls","right","accepted")),
                  "states",sorted({len(x["machine"]["edges"]) for x in arm}))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--budget",type=int,default=320)
    p.add_argument("--n",type=int,default=12)
    p.add_argument("--seed",type=int,required=True)
    a=p.parse_args()
    study(a.folder,a.budget,a.n,a.seed)

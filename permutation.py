"""H015. Blindly relabel the alphabet to test query-order effects on actual decoders."""
from collections import Counter
from itertools import product,permutations
from pathlib import Path
from random import Random
import argparse
import sequence as seq
import distinguish as d
from campaign import save


def variants(alphabet,tests,prefixes,answers):
    # Mutate short accepted and rejected observations, not the hidden token values.
    for depth in range(2,5):
        for ext in product(alphabet,repeat=depth):
            yield ext
        for p in prefixes[1:]:
            for ext in product(alphabet,repeat=depth):
                yield p+ext


def recombine(alphabet,tests,prefixes,answers):
    # Composite proposals from successful suffixes and single-token changes.
    useful=sorted((w for w,y in answers.items() if y and len(w)>1),key=lambda x:(len(x),x))
    for w in useful[:4]:
        for i in range(len(w)):
            for a in alphabet:
                yield w[:i]+(a,)+w[i+1:]
                yield w[:i]+(a,)+w[i:]
    for w in useful[:4]:
        for a,b in product(alphabet,repeat=2):
            yield (a,b,w[-1])
    for n in (2,3,4):
        yield from product(alphabet,repeat=n)


def breadth(alphabet,tests,prefixes,answers):
    for n in (2,3,4):
        yield from product(alphabet,repeat=n)


METHODS={"target":"target","random":"random","recombine":recombine,"breadth":breadth,"variants":variants}


def permuted(k,order):
    width,fn=seq.tasks()[k]
    reference=d.spec(d.BLOCKS[k],width)
    reference["edges"]=[[row[i] for i in order] for row in reference["edges"]]
    def oracle(w):
        return fn(tuple(order[i] for i in w))
    return reference,oracle


def judge(reference,fn,model):
    w=d.witness(reference,model["machine"])
    if w is not None and seq.predict(model["machine"],w)==fn(w):
        raise ValueError("reference mismatch")
    return dict(witness=w,calls=model["calls"],changes=len(model["changes"]),
                equal=w is None and model["unresolved"] is None)


def study(folder,seed):
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/"plan",dict(seed=seed,methods=list(METHODS),budgets=[80,160,320],
         premise="Shuffling the same alphabet can expose apparent breakthroughs due to enumeration order.",
         decision="Reject any loss of exact matches for either alphabet at any budget versus target. Require at least one gain.",
         limits="Paired relabelings are not novel languages. Unresolved predictions count as failures."))
    rng=Random(seed)
    for k in d.BLOCKS:
        width,_=seq.tasks()[k]
        orders=rng.sample(list(permutations(range(width))),24)
        for b in (80,160,320):
            results=[]
            for i,order in enumerate(orders):
                ref,fn=permuted(k,order)
                row={m:judge(ref,fn,seq.train(width,fn,b,seed+i,method)) for m,method in METHODS.items()}
                results.append(dict(order=order,seed=seed+i,scores=row))
            save(folder/f"{k}-{b}.json",results)
            print(k,b,{m:sum(x["scores"][m]["equal"] for x in results) for m in METHODS})


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--seed",type=int,required=True)
    a=p.parse_args()
    study(a.folder,a.seed)

"""H020. A discrimination tree for local suffix tests, without a rectangular table."""
from itertools import product
from random import Random
from pathlib import Path
import json
import argparse
import sequence as seq
import permutation as perm
from transfer_question import oracle,reference
from campaign import save


def train(width,oracle,limit,seed,method,teacher=None):
    cache={}
    nodes=[dict(rep=())]
    edits=[]
    rng=Random(seed)
    machine=None
    class Exhausted(Exception):
        pass
    def query(w):
        if w not in cache:
            if len(cache)>=limit:
                raise Exhausted
            cache[w]=bool(oracle(w))
        return cache[w]
    def sift(word):
        i=0
        while "rep" not in nodes[i]:
            node=nodes[i]
            i=node["branches"][int(query(word+node["suffix"]))]
        return i
    def close():
        leaves=[i for i,x in enumerate(nodes) if "rep" in x]
        leaves.sort(key=lambda i:(len(nodes[i]["rep"]),nodes[i]["rep"]))
        ids={leaf:i for i,leaf in enumerate(leaves)}
        prefixes=[nodes[i]["rep"] for i in leaves]
        assert prefixes[0]==()
        edges=[[ids[sift(p+(a,))] for a in range(width)] for p in prefixes]
        return dict(edges=edges,accept=[query(p) for p in prefixes]),prefixes,leaves
    def challenges():
        yield from list(cache)
        if hasattr(method,"hypothesize"):
            yield from method.hypothesize(machine,prefixes,[n["suffix"] for n in nodes if "suffix" in n],dict(cache))
        if callable(method):
            yield from method(tuple(range(width)),(),tuple(prefixes),dict(cache))
        while True:
            yield tuple(rng.choices(range(width),k=rng.randrange(1,11)))
    def split(index,word,suffix):
        previous=nodes[index]["rep"]
        assert query(previous+suffix)!=query(word+suffix)
        children=[len(nodes),len(nodes)+1]
        nodes.extend([dict(rep=previous),dict(rep=word)])
        if query(previous+suffix):
            children.reverse()
        nodes[index]=dict(suffix=suffix,branches=children)
    try:
        while True:
            machine,prefixes,leaves=close()
            if teacher is None:
                for word in challenges():
                    if query(word)!=seq.predict(machine,word):
                        break
            else:
                word=teacher(machine)
                if word is None:
                    break
                if query(word)==seq.predict(machine,word):
                    raise ValueError("teacher did not refute")
            if len(leaves)==1:
                # First distinguish acceptance; preserve the empty word at state zero.
                split(0,word,())
                edits.append(dict(witness=word,suffix=(),calls=len(cache)))
                continue
            state=0
            for i,a in enumerate(word):
                dest=machine["edges"][state][a]
                s=word[i+1:]
                u=prefixes[state]+(a,)
                if query(u+s)!=query(prefixes[dest]+s):
                    split(leaves[dest],u,s)
                    edits.append(dict(witness=word,suffix=s,calls=len(cache)))
                    break
                state=dest
            else:
                raise AssertionError("missing split")
    except Exhausted:
        pass
    if machine is None:
        raise ValueError("not enough observations")
    return dict(calls=len(cache),machine=machine,changes=edits,answers=list(cache.items()),
                unresolved=next((w for w,y in cache.items() if seq.predict(machine,w)!=y),None))


def compare(folder,plan):
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/"plan",dict(orders=plan["orders"],seed=plan["seed"],budgets=[160,320,640],
        decision="Require a strict gain at 320 and no loss at 160 or 640 for both methods.",
        limits="Numeric problem already inspected. Extra budget is a diagnostic control only."))
    ref=reference()
    for method in ("breadth","random"):
        for b in (160,320,640):
            rows=[]
            for i,order in enumerate(plan["orders"]):
                target=dict(edges=[[row[j] for j in order] for row in ref["edges"]],accept=ref["accept"])
                def fn(word):
                    return oracle(tuple(order[t] for t in word))
                for name,learn in [("table",seq.train),("tree",train)]:
                    x=learn(6,fn,b,plan["seed"]+i,perm.METHODS[method])
                    if any(seq.predict(target,w)!=y for w,y in x["answers"]):
                        raise ValueError("reference mismatch in training")
                    verdict=perm.judge(target,fn,x)
                    rows.append(dict(i=i,learner=name,states=len(x["machine"]["edges"]),**verdict))
            save(folder/f"{method}-{b}.json",rows)
            print(method,b,[(k,sum(r["equal"] for r in rows if r["learner"]==k),
                  max(r["states"] for r in rows if r["learner"]==k)) for k in ("table","tree")])


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    args=p.parse_args()
    compare(args.folder,json.loads(Path(__file__).with_name("H018-plan.json").read_bytes()))

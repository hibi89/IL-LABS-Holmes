"""H022. Propose a competing transition and ask for a witness separating it.
Only the learned model, representative inputs and past Boolean replies are visible.
"""
from collections import deque
from pathlib import Path
import argparse
import json
from itertools import product
from campaign import save
import branch
import sequence as seq
import permutation as perm
import transfer_question as num


def separate(model,a,b):
    queue=deque([(a,b,())])
    seen={(a,b)}
    while queue:
        a,b,w=queue.popleft()
        if model["accept"][a]!=model["accept"][b]:
            return w
        for i,pair in enumerate(zip(model["edges"][a],model["edges"][b])):
            if pair not in seen:
                seen.add(pair)
                queue.append((*pair,w+(i,)))
    return None


def advance(m,i,w):
    for a in w:
        i=m["edges"][i][a]
    return i


class Rivals:
    def __init__(self,mode):
        self.mode=mode

    def hypothesize(self,m,prefixes,suffixes,answers):
        n=len(prefixes)
        width=len(m["edges"][0])
        # Each hypothetical change agrees with all observed continuations
        # of this prefix. This local test is not global model consistency.
        context={}
        for w,y in answers.items():
            for i in range(1,len(w)+1):
                context.setdefault(w[:i],[]).append((w[i:],y))
        pairs={(i,j):separate(m,i,j) for i,j in product(range(n),repeat=2) if i!=j}
        probes={}
        for i,p in enumerate(prefixes):
            for a,dest in enumerate(m["edges"][i]):
                u=p+(a,)
                if u in prefixes:
                    continue
                for j in range(n):
                    if j==dest:
                        continue
                    s=pairs[dest,j]
                    if s is None or u+s in answers:
                        continue
                    if any(m["accept"][advance(m,j,t)]!=y for t,y in context.get(u,())):
                        continue
                    probes[u+s]=probes.get(u+s,0)+1
        def rank(w):
            approved=seq.predict(m,w)
            if self.mode=="accept":
                return (not approved,len(w),-probes[w],w)
            if self.mode=="reject":
                return (approved,len(w),-probes[w],w)
            if self.mode=="votes":
                return (-probes[w],len(w),w)
            return (len(w),-probes[w],w)
        yield from sorted(probes,key=rank)
        # Seek accepting continuations where all known states predict rejection.
        for depth in (1,2,3):
            for ext in product(range(width),repeat=depth):
                for p in prefixes:
                    for s in [()]+suffixes:
                        yield p+ext+s


def compare(folder,budgets=(320,640,1024)):
    folder.mkdir(exist_ok=True,parents=True)
    plan=json.loads(Path(__file__).with_name("H018-plan.json").read_bytes())
    modes=("short","votes","accept","reject")
    save(folder/"plan",dict(orders=plan["orders"],budgets=budgets,modes=modes,
        objective="Seek an exact model with no teacher in 320 calls. Report larger diagnostic budgets separately."))
    ref=num.reference()
    for mode in modes:
        for b in budgets:
            rows=[]
            for i,order in enumerate(plan["orders"]):
                target=dict(edges=[[row[j] for j in order] for row in ref["edges"]],accept=ref["accept"])
                def fn(word):
                    return num.oracle(tuple(order[t] for t in word))
                x=branch.train(6,fn,b,plan["seed"]+i,Rivals(mode))
                verdict=perm.judge(target,fn,x)
                rows.append(dict(i=i,states=len(x["machine"]["edges"]),changes_log=x["changes"],**verdict))
            save(folder/f"{mode}-{b}.json",rows)
            print(mode,b,sum(r["equal"] for r in rows),min(r["states"] for r in rows),
                  max(r["states"] for r in rows),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    compare(p.parse_args().folder)

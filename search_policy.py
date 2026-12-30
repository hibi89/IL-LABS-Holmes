"""H016. Evolve bounded programs that generate new decoder questions.
Only the alphabet size, accepted inputs, and earlier prefix probes reach a program.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product,permutations
from pathlib import Path
from random import Random
import time
import json

import sequence as seq
import permutation as perm
from campaign import freeze,save


def questions(program):
    def generate(alphabet,tests,prefixes,answers):
        useful=sorted((w for w,y in answers.items() if y and len(w)>1),key=lambda w:(len(w),w))
        good={w[0] for w,y in answers.items() if y and len(w)==1}
        reduced=tuple(a for a in alphabet if a not in good)
        ends=tuple(dict.fromkeys(w[-1] for w in useful))
        starts=tuple(dict.fromkeys(w[0] for w in useful))
        for op in program:
            if op=="pair":
                yield from product(reduced,repeat=2)
            if op=="reuse":
                yield from product(reduced,reduced,ends)
            if op=="mix":
                yield from product(reduced,ends,ends)
            if op=="new":
                unknown=[x for x in reduced if x not in ends and x not in starts]
                yield from product(unknown,reduced,ends)
            if op=="last":
                yield from product(starts,reduced)
            if op=="extend":
                for w in useful[:3]:
                    for a in reduced:
                        for i in range(len(w)):
                            yield w[:i]+(a,)+w[i+1:]
                            yield w[:i]+(a,)+w[i:]
            if op=="short":
                yield from product(alphabet,repeat=2)
            if op=="long":
                yield from product(reduced,repeat=3)
        yield from perm.breadth(alphabet,tests,prefixes,answers)
    return generate


OPS=("pair","reuse","mix","new","last","extend","short","long")
BASE="recombine"


def propose(prior,seed):
    rng=Random(seed)
    parent=prior[-1]["retained"] if prior else BASE
    if parent==BASE and prior:
        parent=max(prior,key=lambda x:x["train"]["candidate"]["boundary160"])["plan"]["candidate"]
    origin=list(parent) if parent!=BASE else ["pair","new","reuse"]
    seen=[x["plan"]["candidate"] for x in prior]
    for _ in range(256):
        new=origin[:]
        if prior:
            idx=rng.randrange(len(new))
            action=rng.randrange(4)
            if action==0 and len(new)>1:
                new.pop(idx)
            elif action==1:
                rng.shuffle(new)
            elif action==2 and len(new)<6:
                new.insert(idx,rng.choice(OPS))
            else:
                new[idx]=rng.choice(OPS)
            new=list(dict.fromkeys(new))
        if new not in seen:
            return new
    raise ValueError("candidate exhausted")


def compare(seed,old,new):
    rng=Random(seed)
    groups={"base":old,"candidate":new,"original":BASE}
    scores={k:Counter() for k in groups}
    traces=[]
    for task,budgets in [("utf8",(80,)),("boundary",(120,160,320))]:
        width,_=seq.tasks()[task]
        orders=rng.sample(list(permutations(range(width))),6)
        for order in orders:
            ref,fn=perm.permuted(task,order)
            for budget in budgets:
                cache={}
                key=task+str(budget)
                for k,program in groups.items():
                    tag=tuple(program)
                    if tag not in cache:
                        method=perm.recombine if program==BASE else questions(program)
                        x=seq.train(width,fn,budget,seed,method)
                        cache[tag]=perm.judge(ref,fn,x)
                    scores[k][key]+=int(cache[tag]["equal"])
                traces.append(dict(task=task,budget=budget,order=order,
                              scores={k:cache[tuple(program)] for k,program in groups.items()}))
    return scores,traces


def accept(scores):
    a,b=scores["base"],scores["candidate"]
    return all(b[k]>=a[k] for k in a) and any(b[k]>a[k] for k in ("boundary120","boundary160"))


def cycle(folder,i,prior):
    path=folder/f"{i:03d}.json"
    t=time.time()
    seed=161284+i*3
    new=propose(prior,seed)
    old=prior[-1]["retained"] if prior else BASE
    plan=dict(index=i,seed=seed,base=old,candidate=new,
              parent=sha256(freeze(prior[-1])).hexdigest() if prior else None)
    save(path.with_suffix(".plan"),plan)
    train,left=compare(seed+1,old,new)
    keep=accept(train)
    save(path.with_suffix(".decision"),dict(scores=train,advance=keep))
    test,right=compare(seed+2,old,new)
    ok=keep and accept(test)
    traces=dict(train=left,test=right)
    save(path.with_suffix(".trials"),traces)
    data=dict(plan=plan,started=t,seconds=time.time()-t,train=train,test=test,
              changed=ok,retained=new if ok else old,digest=sha256(freeze(traces)).hexdigest())
    save(path,data)
    return data


def run(folder,start,end,gap):
    folder.mkdir(exist_ok=True,parents=True)
    source={k:sha256(Path(__file__).with_name(k+".py").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
            for k in ("search_policy","sequence","permutation","distinguish","campaign")}
    save(folder/"protocol",dict(start=start,end=end,gap=gap,source=source,
        rule="Both draws must improve boundary 120 or 160 without any loss in any tested condition.",
        limit="Adaptive draws can overlap. Hold out separate alphabets for final assessment."))
    prior=[]
    for i,t in enumerate(range(start,end,gap)):
        path=folder/f"{i:03d}.json"
        if path.exists():
            prior.append(json.loads(path.read_bytes()))
            continue
        while time.time()<t and not (folder/"STOP").exists():
            time.sleep(min(5,max(0,t-time.time())))
        if time.time()>=end or (folder/"STOP").exists():
            break
        if time.time()>=t+gap:
            continue
        x=cycle(folder,i,prior)
        prior.append(x)
        print(i,x["changed"],x["retained"],dict(x["test"]["candidate"]),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--start",type=int,required=True)
    p.add_argument("--end",type=int,required=True)
    p.add_argument("--gap",type=int,default=900)
    a=p.parse_args()
    if not (0<a.end-a.start<=21600 and a.gap>=300):
        p.error("range")
    run(a.folder,a.start,a.end,a.gap)

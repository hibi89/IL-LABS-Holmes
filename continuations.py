"""H023. Question the assumption that inputs assigned to the same state stay alike."""
from collections import Counter,deque
from itertools import product
from pathlib import Path
from random import Random
import argparse
import json
import time
from hashlib import sha256
import branch
from campaign import save,freeze
import permutation as perm
import transfer_question as num
import sequence as seq


def endings(m,start,limit=3):
    q=deque([(start,())])
    found=0
    while q and found<limit:
        state,s=q.popleft()
        if m["accept"][state]:
            found+=1
            yield s
        if len(s)<3:
            for a,dest in enumerate(m["edges"][state]):
                q.append((dest,s+(a,)))


class Questions:
    def __init__(self,config):
        self.config=config

    def hypothesize(self,m,prefixes,suffixes,answers):
        mode,order,depth,count=self.config
        alphabet=range(len(m["edges"][0]))
        paths=[list(endings(m,i,count)) for i in range(len(prefixes))]
        suffixes=list(dict.fromkeys([()]+list(suffixes)+[s for group in paths for s in group]))
        options={}
        contexts=Counter()
        for w in answers:
            for i in range(1,len(w)+1):
                contexts[w[:i]]+=1
        for state,p in enumerate(prefixes):
            for a,dest in enumerate(m["edges"][state]):
                u=p+(a,)
                if u in prefixes:
                    continue
                ext=list(suffixes)
                for k in range(1,depth+1):
                    for middle in product(alphabet,repeat=k):
                        v=dest
                        for symbol in middle:
                            v=m["edges"][v][symbol]
                        ext.extend(middle+s for s in paths[v])
                        ext.append(middle)
                for suffix in ext:
                    w=u+suffix
                    if w in answers or w in options:
                        continue
                    y=seq.predict(m,w)
                    score={"yes":int(not y),"no":int(y),"both":0}[mode]
                    weight={"rare":contexts[u],"deep":-len(p),"short":len(w),
                            "local":len(suffix),"common":-contexts[u]}[order]
                    options[w]=(score,weight,len(w),w)
        yield from sorted(options,key=options.get)


def trial(config,orders,budget):
    ref=num.reference()
    results=[]
    for order in orders:
        def fn(w):
            return num.oracle(tuple(order[j] for j in w))
        model=dict(accept=ref["accept"],edges=[[x[j] for j in order] for x in ref["edges"]])
        x=branch.train(6,fn,budget,48011,Questions(config))
        data=perm.judge(model,fn,x)
        results.append(dict(states=len(x["machine"]["edges"]),**data))
    return results


def summarize(rows):
    return [sum(r["equal"] for r in rows),sum(r["states"] for r in rows)]


def choose(history,seed):
    rng=Random(seed)
    same=[x for x in history if x["plan"]["budget"]==(320,640,1024)[(seed-231700)%3]]
    current=same[-1]["retained"] if same else ["yes","short",1,2]
    configs=list(product(("yes","both","no"),("rare","deep","short","local","common"),(1,2),(1,2,4)))
    seen=[x["plan"]["candidate"] for x in history]
    # Use development states to steer search only. Promotion requires more exact matches.
    anchor=max(same,key=lambda x:x["development"]["candidate"])["plan"]["candidate"] if same else current
    unused=[list(t) for t in configs if list(t) not in seen and list(t)!=current]
    rng.shuffle(unused)
    return current,min(unused,key=lambda t:sum(a!=b for a,b in zip(t,anchor)))


def cycle(folder,i,history):
    path=folder/f"{i:03d}.json"
    seed=231700+i
    base,new=choose(history,seed)
    rng=Random(seed)
    orders=[]
    while len(orders)<8:
        p=rng.sample(range(6),6)
        if p not in orders:
            orders.append(p)
    budget=(320,640,1024)[i%3]
    plan=dict(index=i,base=base,candidate=new,orders=orders,budget=budget,
              parent=sha256(freeze(history[-1])).hexdigest() if history else None)
    save(path.with_suffix(".plan"),plan)
    record=dict(plan=plan,started=time.time())
    ok=True
    for key,group in [("development",orders[:4]),("validation",orders[4:])]:
        raw={name:trial(config,group,budget) for name,config in (("base",base),("candidate",new))}
        save(path.with_suffix("."+key),raw)
        record[key]={k:summarize(rows) for k,rows in raw.items()}
        ok=ok and record[key]["candidate"][0]>record[key]["base"][0]
    record.update(retained=new if ok else base,changed=ok,seconds=time.time()-record["started"])
    save(path,record)
    return record


def run(folder,start,end,gap):
    folder.mkdir(exist_ok=True,parents=True)
    sources={n:sha256(Path(__file__).with_name(n+".py").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
        for n in ("continuations","branch","sequence","transfer_question","permutation","distinguish","campaign")}
    save(folder/"protocol",dict(start=start,end=end,gap=gap,sources=sources,
         note="Exploratory permutations of one parser. Report each budget separately. No exact gain, no change."))
    history=[]
    for i,due in enumerate(range(start,end,gap)):
        path=folder/f"{i:03d}.json"
        if path.exists():
            history.append(json.loads(path.read_bytes()))
            continue
        while time.time()<due and not (folder/"STOP").exists():
            time.sleep(min(5,max(0,due-time.time())))
        if time.time()>=end or (folder/"STOP").exists():
            break
        if time.time()>=due+gap:
            continue
        x=cycle(folder,i,history)
        history.append(x)
        print(i,x["plan"]["budget"],x["plan"]["candidate"],x["validation"],x["changed"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--start",type=int,required=True)
    p.add_argument("--end",type=int,required=True)
    p.add_argument("--gap",type=int,default=600)
    a=p.parse_args()
    if not (0<a.end-a.start<=21600 and a.gap>=300):
        p.error("range")
    run(a.folder,a.start,a.end,a.gap)

"""H028. Carry the question-generation loop to altered block languages.
Choose a neighbouring task based on the most recent observed failure.
No external inputs, models, credentials, network, or durable scheduler.
"""
from pathlib import Path
import argparse
from itertools import product
import json
from random import Random
import time
from hashlib import sha256
import scientist as s
from campaign import freeze,save


def digest(record):
    return sha256(freeze(record)).hexdigest()


def choose(history,seed):
    if not history:
        return ["a","ba","bc","cda","dbc"],"initial"
    last=history[-1]
    rng=Random(seed)
    blocks=last["blocks"]
    alpha=sorted(set("".join(blocks)))
    past={tuple(row["blocks"]) for row in history}
    if last["success"]<.20:
        mode="simplify"
    elif last["success"]>.80:
        mode="extend"
    else:
        mode="nearby"
    candidates=[]
    for old in blocks:
        others=[w for w in blocks if w!=old]
        for size in range(1,5):
            for letters in product(alpha,repeat=size):
                new="".join(letters)
                if new==old or any(w.startswith(new) or new.startswith(w) for w in others):
                    continue
                updated=sorted(others+[new])
                if tuple(updated) in past or sorted(set("".join(updated)))!=alpha:
                    continue
                change=len(new)-len(old)
                distance=abs(change-{"extend":1,"simplify":-1,"nearby":0}[mode])
                difference=sum(a!=b for a,b in zip(old,new))
                candidates.append((distance,difference,rng.random(),updated))
    return min(candidates)[-1],mode


def cycle(folder,i,history):
    seed=280517+i
    blocks,mode=choose(history,seed)
    root=folder/f"run-{i:03d}"
    plan=dict(index=i,blocks=blocks,mode=mode,seed=seed,parent=digest(history[-1]) if history else None)
    save(folder/f"{i:03d}.plan",plan)
    start=time.time()
    hypothesis,decision=s.study(root,blocks,seed,[40,80,160],"table")
    observed=json.loads((root/"observed.json").read_bytes())
    success=sum(x["value"] for x in observed)/len(observed)
    record=dict(plan=plan,blocks=blocks,started=start,seconds=time.time()-start,
                success=success,question=hypothesis,decision=decision)
    save(folder/f"{i:03d}.json",record)
    return record


def run(folder,start,end,gap):
    folder.mkdir(exist_ok=True,parents=True)
    source=sha256(Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    save(folder/"protocol",dict(source=source,start=start,end=end,gap=gap,
         rule="Fixed table baseline on each language. Decisions remain local to one budget and task.",
         limitation="Adaptive tasks, related languages. Not independent discoveries or external validation."))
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
        print(i,x["plan"]["mode"],x["blocks"],round(x["success"],3),
              x["decision"]["accepted"],x["decision"].get("impact"),flush=True)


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

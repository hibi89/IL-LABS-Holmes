"""Bounded, resumable comparison of adaptive vs random probe selection."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random
import time
import inquiry as q


def freeze(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":")).encode()


def save(path, data):
    raw = freeze(data)
    if path.exists():
        if path.read_bytes()!=raw:
            raise ValueError("conflicting record")
        return
    temp = path.with_suffix(".tmp")
    temp.write_bytes(raw)
    temp.replace(path)


def fingerprints():
    return {n:sha256(Path(__file__).with_name(n).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
            for n in ("campaign.py","inquiry.py")}


def proposal(last):
    if not last:
        return 1,"Can single-column rules explain the comparator?"
    if last["split"]["contradictions"] or last["split"]["wrong"]:
        if last["width"]<3:
            return last["width"]+1,"Do joint columns resolve the prior contradiction or error?"
    if last["split"]["unknown"] and last["width"]>1 and not last["split"]["wrong"]:
        return last["width"]-1,"Can a smaller library resolve ambiguity without introducing errors?"
    return last["width"],"Does the rule retain its advantage on fresh devices and larger tables?"


def study(seed, width, repeats, budget):
    # Same number of possible queries. Unused calls are not padded after contradiction.
    targets = q.hypotheses(3)
    counts = {p:Counter(right=0,wrong=0,unknown=0,calls=0,contradictions=0)
              for p in ("split","random")}
    rows = []
    rng = random.Random(seed)
    for _ in range(repeats):
        rng.shuffle(targets)
        for target in targets:
            value = rng.randrange(1<<45)
            results=q.compare(value,width,target,budget)
            record = dict(seed=value,target=target)
            for policy,res in results.items():
                counts[policy].update(res["tally"])
                counts[policy]["calls"]+=res["calls"]
                counts[policy]["contradictions"]+=int(res["contradicted"])
                record[policy]=dict(scores=res["tally"],probes=[p["probe"] for p in res["trace"]])
            rows.append(record)
    return dict(width=width,**counts), rows


def transition(current, candidate):
    a,b = current["split"],candidate["split"]
    if b["wrong"]>a["wrong"]:
        return False,"more wrong predictions"
    if b["right"]<=a["right"]:
        return False,"no increase in correct predictions"
    if b["unknown"]>a["unknown"]:
        return False,"more deferrals"
    return True,"more correct, no more errors or deferrals"


def execute(folder, index, config, prior):
    seed = config["seed"]+index*2
    base = prior["retained"] if prior else 1
    width,question=proposal(prior["observation"] if prior else None)
    budget=config["budgets"][index%len(config["budgets"])]
    prefix=folder/f"{index:03d}"
    plan=dict(index=index,seed=seed,base=base,candidate=width,question=question,budget=budget,
              hypothesis="split yields more correct than random without more wrong predictions",
              control="random order without replacement",
              decision="more correct, no more errors or deferrals on fresh matched targets",
              parent=sha256(freeze(prior)).hexdigest() if prior else None)
    save(prefix.with_suffix(".plan"),plan)
    began=time.time()
    candidate,rows=study(seed,width,config["repeats"],budget)
    selected = base
    result="same library"
    if base!=width:
        old,old_rows=study(seed,base,config["repeats"],budget)
        ok,result=transition(old,candidate)
        if ok:
            selected=width
        save(prefix.with_suffix(".control"),old_rows)
    else:
        old=candidate
    # Separate confirmation set, never used to revise the already fixed comparison.
    save(prefix.with_suffix(".selection"),dict(selected=selected,result=result))
    confirm,confirm_rows=study(seed+1,selected,config["repeats"],budget)
    if selected!=base:
        reference,ref_rows=study(seed+1,base,config["repeats"],budget)
        save(prefix.with_suffix(".baseline"),ref_rows)
        ok,why=transition(reference,confirm)
    else:
        ok,why,reference=False,"no challenger",confirm
    retained = selected if ok else base
    save(prefix.with_suffix(".trials"),rows)
    save(prefix.with_suffix(".holdout"),confirm_rows)
    report=dict(plan=plan,started=began,finished=time.time(),observation=candidate,
                baseline=old,selection=result,selected=selected,confirmation=confirm,
                confirm_base=reference,verdict=why,retained=retained)
    save(prefix.with_suffix(".json"),report)
    return report


def launch(args):
    folder=args.folder
    folder.mkdir(exist_ok=True,parents=True)
    config=dict(seed=args.seed,interval=args.interval,start=args.start,deadline=args.deadline,
                repeats=args.repeats,budgets=[4,6,8],source=fingerprints())
    save(folder/"protocol",config)
    prior=None
    for index in range(1000):
        due=args.start+args.interval*index
        if due>=args.deadline:
            break
        path=folder/f"{index:03d}.json"
        if path.exists():
            prior=json.loads(path.read_bytes())
            continue
        while time.time()<due and not (folder/"STOP").exists():
            time.sleep(min(5,max(0,due-time.time())))
        if time.time()>=args.deadline or (folder/"STOP").exists():
            break
        if time.time()>=due+args.interval:
            print(index,"missed slot",flush=True)
            continue
        prior=execute(folder,index,config,prior)
        print(index,prior["retained"],prior["verdict"],round(prior["finished"]-prior["started"],2),flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("--start",type=int,required=True)
    ap.add_argument("--deadline",type=int,required=True)
    ap.add_argument("--interval",type=int,default=300)
    ap.add_argument("--seed",type=int,default=417157)
    ap.add_argument("--repeats",type=int,default=2)
    opts=ap.parse_args()
    if not (1<=opts.repeats<=10 and opts.interval>=30 and 0<opts.deadline-opts.start<=21600):
        ap.error("invalid limits")
    launch(opts)

"""Compact replay ledger for six bounded HOLMES studies.
Recorded wall times are observations, never recreated or used as proof of duration.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import campaign
import frontier
import laboratory
import search_policy
import continuations
import fieldwork
import progress
from check_lab import digest,read
from method_report import require

NAMES=("h004","h008","h011","h016","h023","h028")


def normalized(record):
    row={k:v for k,v in record.items() if k not in ("started","finished","seconds")}
    key="config" if "config" in row else "plan"
    row[key]={k:v for k,v in row[key].items() if k not in ("parent","previous")}
    return row


def proof(folder,name,record):
    i=record.get("config",record.get("plan"))["index"]
    anchor=folder/f"{i:03d}"
    details={}
    for p in sorted(folder.glob(anchor.name+".*")):
        if p.suffix not in (".json",".plan"):
            details[p.suffix]=digest(read(p))
    if name=="h028":
        for p in sorted((folder/f"run-{i:03d}").glob("*.json")):
            details[p.name]=digest(read(p))
    return dict(i=i,record=digest(normalized(record)),raw=details)


def export(root):
    validators=[progress.method_report.inspect,progress.inspect,progress.inspect,progress.verify_search,
                progress.verify_history,progress.verify_tasks]
    parts={}
    for name,inspect in zip(NAMES,validators):
        folder=root/name
        rows=inspect(folder)
        cfg=read(folder/"protocol")
        n,_=progress.slots(cfg,rows,0)
        parts[name]=dict(protocol=cfg,scheduled=n,rows=[dict(start=x["started"],
            elapsed=x["seconds"] if "seconds" in x else x["finished"]-x["started"],
            proof=proof(folder,name,x)) for x in rows])
    return parts


def recreate(folder,name,i,history):
    if name=="h004":
        return campaign.execute(folder,i,dict(seed=417157,repeats=2,budgets=[4,6,8]),
                                history[-1] if history else None)
    if name=="h008":
        method,focus=frontier.select(history)
        size=(4,6,8)[i//4%3]
        budget=(8,10,12)[i//12%3]
        plan=dict(index=i,seed=471000+i,policy=method,focus=focus,size=size,
                  budget=budget,repeats=8,
                  prediction="fewer wrong answers in focus family while retaining all correct answers")
        trials=frontier.paired(471000+i,size,budget,method,8)
        campaign.save(folder/f"{i:03d}.trials",trials)
        scores=frontier.summarize(trials)
        impact=frontier.effect(scores,method)
        ok=impact[focus]["wrong"]<0 and all(r["wrong"]<=0 and r["right"]>=0 for r in impact.values())
        return dict(plan=plan,scores=scores,effect=impact,decision="candidate" if ok else "reject",
                    trial_digest=digest(trials))
    fn={"h011":laboratory.cycle,"h016":search_policy.cycle,
        "h023":continuations.cycle,"h028":fieldwork.cycle}[name]
    return fn(folder,i,history)


def verify(parts,names=NAMES,limit=None):
    for name in names:
        if name not in NAMES:
            raise ValueError("study")
        bundle=parts[name]
        cfg=bundle["protocol"]
        gap=cfg.get("gap",cfg.get("interval"))
        end=cfg.get("deadline",cfg.get("end"))
        require(300<=gap<=900 and 0<end-cfg["start"]<=21600,"schedule")
        slots=range(cfg["start"],end,gap)
        require(len(slots)==bundle["scheduled"],"slot count")
        history=[]
        last=-1
        with TemporaryDirectory() as root:
            folder=Path(root)
            for item in bundle["rows"][:limit]:
                i=item["proof"]["i"]
                require(last<i<len(slots) and slots[i]<=item["start"]<min(end,slots[i]+gap),"slot")
                require(item["elapsed"]>=0,"elapsed")
                x=recreate(folder,name,i,history)
                require(proof(folder,name,x)==item["proof"],f"{name} {i} changed")
                history.append(x)
                last=i
        print(name,"matched",len(history),"scheduled",len(slots),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("ledger",type=Path)
    p.add_argument("--from-root",type=Path)
    p.add_argument("--study",choices=NAMES,nargs="+")
    p.add_argument("--limit",type=int)
    a=p.parse_args()
    if a.from_root:
        campaign.save(a.ledger,export(a.from_root))
    else:
        verify(read(a.ledger),a.study or NAMES,a.limit)

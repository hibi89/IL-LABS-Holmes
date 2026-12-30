"""Audit an ongoing synthetic campaign. Never fill missing rounds."""
from collections import Counter
import argparse
from hashlib import sha256
import json
from pathlib import Path

import campaign as c


def require(condition, label):
    if not condition:
        raise ValueError(label)


def inspect(folder, replay=False):
    cfg=json.loads((folder/"protocol").read_bytes())
    require(cfg["source"]==c.fingerprints(),"protocol changed")
    prior=None
    reports=[]
    for path in sorted(folder.glob("[0-9][0-9][0-9].json")):
        row=json.loads(path.read_bytes())
        plan=row["plan"]
        i=int(path.stem)
        parent=sha256(c.freeze(prior)).hexdigest() if prior else None
        width,question=c.proposal(prior["observation"] if prior else None)
        require(plan["index"]==i and plan["parent"]==parent,"broken parent")
        require(plan["base"]==(prior["retained"] if prior else 1),"wrong base")
        require((plan["candidate"],plan["question"])==(width,question),"wrong intervention")
        require(plan["seed"]==cfg["seed"]+2*i and plan["budget"]==cfg["budgets"][i%3],"wrong inputs")
        require(path.with_suffix(".plan").read_bytes()==c.freeze(plan),"plan record")
        require(cfg["start"]+i*cfg["interval"]<=row["started"]<=row["finished"],"clock")
        require(row["started"]<cfg["deadline"],"started after deadline")
        for stage,suffix,offset in [("observation","trials",0),("confirmation","holdout",1),
                                    ("baseline","control",0),("confirm_base","baseline",1)]:
            if stage=="baseline" and plan["base"]==width:
                require(row[stage]==row["observation"],stage)
                continue
            if stage=="confirm_base" and plan["base"]==row["selected"]:
                require(row[stage]==row["confirmation"],stage)
                continue
            trials=json.loads(path.with_suffix("."+suffix).read_bytes())
            require(len(trials)==21*cfg["repeats"],"count")
            for arm in ("split","random"):
                totals=Counter()
                for trial in trials:
                    t=trial[arm]
                    require(len(t["probes"])==len(set(t["probes"]))<=plan["budget"],"cap")
                    require(sum(t["scores"].values())==32,"denominator")
                    totals.update(t["scores"])
                    totals["calls"]+=len(t["probes"])
                for k in ("right","wrong","unknown","calls"):
                    require(totals[k]==row[stage][arm][k],k)
            if replay:
                totals,items=c.study(plan["seed"]+offset,row[stage]["width"],cfg["repeats"],plan["budget"])
                require(c.freeze(items)==c.freeze(trials) and totals==row[stage],"replay")
        chosen=width if c.transition(row["baseline"],row["observation"])[0] else plan["base"]
        final=chosen if c.transition(row["confirm_base"],row["confirmation"])[0] else plan["base"]
        require(chosen==row["selected"] and final==row["retained"],"transition")
        reports.append(row)
        prior=row
    return reports


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("--replay",action="store_true")
    args=ap.parse_args()
    for item in inspect(args.folder,args.replay):
        print(item["plan"]["index"],item["plan"]["base"],"->",item["retained"],
              *(tuple(item["confirmation"][arm][key] for key in ("right","wrong","unknown"))
                for arm in ("split","random")))

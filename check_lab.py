"""Audit H008/H011 immutable records in place. With --replay regenerate every trial."""
import argparse
from collections import Counter
from pathlib import Path
import json
from hashlib import sha256
import frontier as f
import laboratory as lab
from campaign import freeze
from method_report import require


def digest(value):
    return sha256(freeze(value)).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def verify(path,history,interval,replay=False):
    data=read(path)
    p=read(path.with_suffix(".plan"))
    idx=int(path.stem)
    require(idx==p["index"],"index")
    parent=digest(history[-1]) if history else None
    seed,size,budget=p["seed"],p["size"],p["budget"]
    if "policy" in p:
        policy,target=f.select(history)
        require(data["plan"]==p and p["previous"]==parent,"frontier chain")
        require((seed,size,budget,p["policy"],p["focus"],p["repeats"])==
                (471000+idx,(4,6,8)[idx//4%3],(8,10,12)[idx//12%3],policy,target,8),"plan")
        rows=read(path.with_suffix(".trials"))
        require(len(rows)==40 and digest(rows)==data["trial_digest"],"trials")
        for row in rows:
            require(set(row["answers"])=={"plain",policy} and len(row["truth"])==40,"arms")
            for arm in row["answers"].values():
                counts=Counter("defer" if v is None else "right" if v==y else "wrong"
                               for v,y in zip(arm["preds"],row["truth"],strict=True))
                require(counts==arm["metrics"] and len(arm["trace"])<=budget,"counts")
        scores=f.summarize(rows)
        delta=f.effect(scores,policy)
        ok=delta[target]["wrong"]<0 and all(
            d["wrong"]<=0 and d["right"]>=0 for d in delta.values())
        require(scores==data["scores"] and delta==data["effect"],"scores")
        require(data["decision"]==("candidate" if ok else "reject"),"decision")
        if replay:
            require(digest(f.paired(seed,size,budget,policy,8))==digest(rows),"replay")
    else:
        base,new,focus=lab.propose(history)
        require(data["config"]==p and p["parent"]==parent,"lab chain")
        require((seed,size,budget,p["base"],p["new"],p["focus"],p["n"])==
                (801554+idx*2,(4,6,8,5,7)[idx%5],(7,10,13)[idx//5%3],base,new,focus,4),"plan")
        passed=True
        for offset,(suffix,key,why) in enumerate([(".train","development","initial"),
                                                    (".test","validation","reason")]):
            rows=read(path.with_suffix(suffix))
            require(digest(rows)==data[suffix] and len(rows)==44,"trials")
            for row in rows:
                require(len(row["truth"])==40 and set(row["outputs"])=={base,new,"pool"},"arms")
                for arm in row["outputs"].values():
                    ids=[s["index"] for s in arm["steps"]]
                    require(len(ids)==len(set(ids))<=budget,"budget")
            scores=lab.score(rows)
            good,reason=lab.gate(scores,base,new,focus)
            require(data[key]==scores and data[why]==reason,"scores")
            if not offset:
                require(read(path.with_suffix(".decision"))==dict(passed=good,reason=reason),"split")
            passed=passed and good
            if replay:
                require(digest(lab.trial(seed+offset,size,budget,4,[base,new,"pool"]))==digest(rows),"replay")
        require(data["changed"]==passed and data["retained"]==(new if passed else base),"decision")
    require(interval[0]<=data["started"]<interval[1] and data["seconds"]>=0,"time")
    return data


def inspect(folder,replay=False):
    cfg=read(folder/"protocol")
    for name,expected in cfg["sources"].items():
        filename=Path(__file__).with_name(name.removesuffix(".py")+".py")
        require(sha256(filename.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==expected,"source")
    gap=cfg.get("interval",cfg.get("gap"))
    history=[]
    for path in sorted(folder.glob("[0-9][0-9][0-9].json")):
        t=cfg["start"]+int(path.stem)*gap
        history.append(verify(path,history,(t,min(t+gap,cfg["end"])),replay))
    return history


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--replay",action="store_true")
    args=p.parse_args()
    records=inspect(args.folder,args.replay)
    print(len(records),Counter(x.get("decision",x.get("retained")) for x in records))

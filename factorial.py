"""H003. Frozen paired experiment. No customer inputs; no remote endpoint."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random
import argparse
import json
import time

from panel import ask, LIMIT, MODEL

SEED = 660013
PROMPTS = (
    "Look up each order ID separately in both lists. Compare the letters assigned to that ID. If a letter differs for the same ID, return FAIL. If all match, return PASS. Missing ID: UNKNOWN. ",
    "Compare team assignments by order ID. Row order is irrelevant. PASS means identical assignments. FAIL means at least one team differs for the same ID. UNKNOWN means an ID is missing. ",
)
ARMS = ("list-original", "list-neutral", "paired-original", "paired-neutral")


def cases():
    rng = Random(SEED)
    samples = []
    for fault in (False, True):
        for reverse in (False, True):
            for _ in range(6):
                a,b = rng.sample(range(10000,99999),2)
                x,y = rng.sample("RSTUVWZ",2)
                ref = [(a,x),(b,y)]
                obs = [(a,y),(b,x)] if fault else ref.copy()
                if reverse:
                    obs.reverse()
                samples.append((ref,obs))
    rng.shuffle(samples)
    return samples


def requests():
    for i,(ref,obs) in enumerate(cases()):
        raw = f"Original order=team {ref}. Output order=team {obs}."
        pairs = [(key,dict(ref)[key],team) for key,team in obs]
        joined = f"Rows (order ID, original team, output team): {pairs}."
        for k in range(4):
            arm = (i+k)%4
            yield i, ARMS[arm], PROMPTS[arm%2] + (joined if arm>=2 else raw)


def digest(data):
    return sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()


def protocol():
    return dict(model=MODEL, seed=SEED, timeout=LIMIT, requests=digest(list(requests())),
                source=[sha256(Path(__file__).with_name(n).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                        for n in ("factorial.py","panel.py")])


def run(folder, cap, stop):
    folder.mkdir(parents=True, exist_ok=True)
    plan = protocol()
    path = folder/"protocol.json"
    if not path.exists():
        path.write_text(json.dumps(plan))
    if json.loads(path.read_text()) != plan:
        raise ValueError("changed plan")
    records = []
    for i,arm,prompt in requests():
        path = folder / f"{i:02}-{arm}.json"
        meta = [i,arm,digest(prompt)]
        if not path.exists():
            if cap<=0 or (stop and time.time()+LIMIT>stop):
                return None
            pending = path.with_suffix(".pending")
            if pending.exists():
                raise ValueError("interrupted call; inspect before resuming")
            with pending.open("x") as f:
                json.dump(meta,f)
            start = time.monotonic()
            try:
                result = ask(prompt, SEED)
            except Exception as e:
                result = dict(vote="ERROR",error=type(e).__name__,
                              seconds=round(time.monotonic()-start,3))
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(meta=meta,result=result)))
            tmp.replace(path)
            pending.unlink()
            cap-=1
            print(i,arm,result["seconds"],flush=True)
        row = json.loads(path.read_text())
        if row["meta"]!=meta:
            raise ValueError("record mismatch")
        records.append(row)
        if len(records)>=2 and all(r["result"]["vote"]=="ERROR" for r in records[-2:]):
            raise RuntimeError("two consecutive errors")
    return records


def score(records):
    expected = list(requests())
    if len(records)!=len(expected):
        raise ValueError("incomplete")
    tests = cases()
    scores = {a:Counter() for a in ARMS}
    for (i,arm,prompt),row in zip(expected,records):
        if row["meta"] != [i,arm,digest(prompt)]:
            raise ValueError("record mismatch")
        ref,obs = tests[i]
        fault = sorted(ref)!=sorted(obs)
        label = "fault" if fault else "normal"
        r = row["result"]
        outcome = {"FAIL":"detected" if fault else "false_alarm",
                   "PASS":"miss" if fault else "correct_normal",
                   "UNKNOWN":"defer_"+label,"ERROR":"error_"+label}[r["vote"]]
        scores[arm][outcome]+=1
        scores[arm]["ms"]+=round(1000*r["seconds"])
        scores[arm]["tokens"]+=r.get("tokens",0)+r.get("prompt_tokens",0)
    return scores


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("--cap",type=int,default=0)
    ap.add_argument("--stop",type=float)
    args=ap.parse_args()
    rows = run(args.folder,args.cap,args.stop)
    if rows:
        print(json.dumps(score(rows),indent=2))
    else:
        print("incomplete, no score")

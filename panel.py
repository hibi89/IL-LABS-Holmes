"""Paired evidence experiment. Only generated examples reach localhost."""
import argparse
import hashlib
import http.client
import json
from pathlib import Path
import random
import time

MODEL = "qwen3:4b-instruct"
LIMIT = 240
ARMS = ("summary", "split")


def cases(seed):
    rng = random.Random(seed)
    samples = []
    for bad in (True, False):
        for i in range(4):
            a, b = rng.sample(range(101, 999), 2)
            x, y = rng.sample("ABCDE", 2)
            amount = rng.randrange(10, 90)
            left = [f"{a}={x}", f"{b}={y}"]
            right = [f"{a}={y}", f"{b}={x}"] if bad else left.copy()
            if i % 2:
                right.reverse()
            summary = f"Both lists have 2 orders. In both, teams {x} and {y} each receive {amount}."
            detail = f"Original order=team {left}. Output order=team {right}."
            samples.append((summary, detail, bad))
    rng.shuffle(samples)
    return samples


def ask(prompt, seed):
    conn = http.client.HTTPConnection("127.0.0.1", 17457, timeout=LIMIT)
    body = dict(model=MODEL, prompt=prompt, stream=False, keep_alive="8m",
                options=dict(temperature=0, seed=seed, num_predict=8, num_ctx=1024, num_thread=3),
                format={"type":"string", "enum":["PASS", "FAIL", "UNKNOWN"]})
    start = time.monotonic()
    try:
        conn.request("POST", "/api/generate", json.dumps(body), {"Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"HTTP {response.status}")
        data = json.loads(response.read())
        vote = json.loads(data["response"])
        if vote not in ("PASS", "FAIL", "UNKNOWN") or not data["done"]:
            raise ValueError("bad vote")
        return dict(vote=vote, tokens=data.get("eval_count"), prompt_tokens=data.get("prompt_eval_count"),
                    seconds=round(time.monotonic()-start, 3))
    finally:
        conn.close()


def run(folder, seed, cap):
    folder.mkdir(exist_ok=True, parents=True)
    samples = cases(seed)
    records = []
    calls = 0
    for i, (summary, detail, _) in enumerate(samples):
        for arm in ARMS[::1 if i%2 == 0 else -1]:
            for j, role in enumerate(("accountant", "auditor")):
                evidence = detail if arm == "split" and j else summary
                prompt = (f"You are an {role}. Check whether every order kept its original team. "
                          "Ignore row order. PASS if proven unchanged, FAIL if any moved, UNKNOWN if insufficient. "
                          + evidence)
                key = f"{i}-{arm}-{j}"
                meta = dict(id=key, model=MODEL, seed=seed, prompt=prompt, limit=LIMIT,
                            protocol=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
                path = folder / (key+".json")
                if path.exists():
                    row = json.loads(path.read_text())
                    if row["meta"] != meta:
                        raise ValueError("different protocol or seed: use a fresh folder")
                else:
                    if calls >= cap:
                        return
                    try:
                        result = ask(prompt, seed+j)
                    except Exception as exc:
                        result = dict(vote="ERROR", error=type(exc).__name__, message=str(exc)[:80])
                    row = dict(meta=meta, result=result)
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(row))
                    tmp.replace(path)
                    calls += 1
                    print(key, result, flush=True)
                    if result["vote"] == "ERROR":
                        return
                records.append(row)
    totals = {}
    for arm in ARMS:
        scores = dict(unanimous_wrong=0, false_alarm=0, missed=0, deferred=0,
                      correct=0, errors=0, faults=0, normal=0, calls=0, seconds=0)
        for i, (_, _, bad) in enumerate(samples):
            pair = [r["result"] for r in records if r["meta"]["id"].startswith(f"{i}-{arm}-")]
            votes = [p["vote"] for p in pair]
            scores["faults" if bad else "normal"] += 1
            scores["calls"] += len(pair)
            scores["seconds"] += sum(p.get("seconds", 0) for p in pair)
            scores["errors"] += votes.count("ERROR")
            scores["unanimous_wrong"] += votes == (["PASS"]*2 if bad else ["FAIL"]*2)
            if "ERROR" in votes or ("PASS" in votes and "FAIL" in votes) or votes == ["UNKNOWN"]*2:
                scores["deferred"] += 1
            elif ("FAIL" in votes) == bad:
                scores["correct"] += 1
            else:
                scores["missed" if bad else "false_alarm"] += 1
        scores["seconds"] = round(scores["seconds"], 3)
        totals[arm] = scores
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--cap", type=int, default=32)
    args = ap.parse_args()
    run(args.folder, args.seed, args.cap)

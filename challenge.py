"""New, balanced cases. Change prompt only, keeping evidence identical."""
import hashlib
import json
from pathlib import Path
import random
import sys
from panel import ask, MODEL, LIMIT


def build(seed):
    rng = random.Random(seed)
    tests = []
    for moved in (True, False):
        for rev in (True, False):
            for _ in range(3):
                a,b = rng.sample(range(1000,9999), 2)
                x,y = rng.sample("KLMNP", 2)
                ref = [(a,x),(b,y)]
                obs = [(a,y),(b,x)] if moved else ref.copy()
                if rev:
                    obs.reverse()
                tests.append((ref,obs))
    rng.shuffle(tests)
    return tests


def main(folder, seed):
    folder.mkdir(exist_ok=True, parents=True)
    tests = build(seed)
    scores = []
    for i,(ref,obs) in enumerate(tests):
        evidence = f"Original order=team {ref}. Output order=team {obs}."
        prompts = [
            "You are an auditor. Check whether every order kept its original team. Ignore row order. PASS if proven unchanged, FAIL if any moved, UNKNOWN if insufficient. ",
            "Look up each order ID separately in both lists. Compare the letters assigned to that ID. If a letter differs for the same ID, return FAIL. If all match, return PASS. Missing ID: UNKNOWN. "]
        for arm in (i%2,1-i%2):
            path = folder / f"{i}-{arm}.json"
            meta = dict(prompt=prompts[arm]+evidence, model=MODEL, seed=seed, limit=LIMIT,
                        protocol=[hashlib.sha256(Path(f).read_bytes()).hexdigest()
                                  for f in ("panel.py","challenge.py")])
            if not path.exists():
                try:
                    result = ask(meta["prompt"], seed)
                except Exception as e:
                    result = dict(vote="ERROR", error=type(e).__name__)
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(dict(meta=meta, result=result)))
                tmp.replace(path)
            row = json.loads(path.read_text())
            if row["meta"] != meta:
                raise ValueError("protocol changed")
        scores.append([json.loads((folder/f"{i}-{arm}.json").read_text())["result"]["vote"]
                       for arm in (0,1)])
    for i, (ref,obs) in enumerate(tests):
        print(i, *scores[i], "PASS" if sorted(ref)==sorted(obs) else "FAIL")


if __name__ == "__main__":
    main(Path(sys.argv[1]),int(sys.argv[2]))

"""Fresh synthetic labels held back from the audit API. Not third-party review."""
import json
import random
import sys
from audit import audit


def evaluate(seed):
    rng = random.Random(seed)
    tasks = []
    for kind in ("rows", "events"):
        for _ in range(16):
            ids = rng.sample(range(10000, 99999), rng.randint(3,19))
            base = [[str(key), str(i%2), rng.randint(1,9999)] for i,key in enumerate(ids)]
            i,j = rng.sample(range(len(ids)),2)
            swapped = base.copy()
            swapped[i],swapped[j] = swapped[j],swapped[i]
            replaced = [r.copy() for r in base]
            replaced[i][0],replaced[j][0] = replaced[j][0],replaced[i][0]
            for observed, defect in [(base,False), (swapped,kind=="events"),
                                     (replaced,True), (base[:i]+base[i+1:],True)]:
                if observed is replaced and base[i][1:]==base[j][1:]:
                    replaced[i][2] += 1
                case = dict(permission="compare-only",kind=kind,reference=base,before=base,
                            after=observed,sources=dict(reference="ref",before="old",after="new"))
                tasks.append((json.dumps(case).encode(),defect))
    rng.shuffle(tasks)
    predictions = [audit(raw)["after"] for raw,_ in tasks]
    scores = dict(n=len(tasks),faults=0,normal=0,misses=0,false_alarms=0,unknown=0,summary_misses=0)
    for pred,(_,bad) in zip(predictions,tasks):
        scores["faults" if bad else "normal"] += 1
        scores["misses"] += bad and pred["status"]=="범위 내 일치"
        scores["false_alarms"] += not bad and pred["status"]=="반례 확인"
        scores["unknown"] += pred["status"]=="미확인"
        scores["summary_misses"] += bad and all(pred["summary_checks"])
    return scores


if __name__=="__main__":
    print(json.dumps(evaluate(int(sys.argv[1]))))

"""Replay public, synthetic model votes without calling a model."""
import json
from pathlib import Path
from collections import Counter
import panel
from challenge import build
from audit import audit, html


def compare_votes(data):
    records = data["votes"]
    for group in ("C","D"):
        n, arms = (8,["summary","split"]) if group == "C" else (12,["base","lookup"])
        width = 2 if group=="C" else 1
        seed = data[group]["seed"]
        tests = panel.cases(seed) if group=="C" else build(seed)
        for arm in arms:
            results = Counter()
            for i in range(n):
                votes = [records[f"{group}-{i}-{arm}-{j}"]["vote"] for j in range(width)]
                case = tests[i]
                bad = case[-1] if group=="C" else sorted(case[0]) != sorted(case[1])
                if "ERROR" in votes:
                    results["error"] += 1
                elif len(set(votes)-{"UNKNOWN"})!=1:
                    results["defer"] += 1
                elif bad:
                    results["miss" if "PASS" in votes else "detected"] += 1
                else:
                    results["false_alarm" if "FAIL" in votes else "normal"] += 1
            yield group,arm,dict(results)


def example(data, index):
    ref, obs = build(data["D"]["seed"])[index]
    def rows(entries):
        return [[str(k),v,1] for k,v in entries]
    case = dict(kind="rows",permission="compare-only",reference=rows(ref),
                before=rows(obs),after=rows(ref),
                sources=dict(reference="plan",before="observed",after="normal control"))
    result = audit(json.dumps(case).encode())
    votes = [data["votes"][f"D-{index}-{a}-0"]["vote"] for a in ("base","lookup")]
    result["model_votes"] = votes
    result["model_case"] = index
    return result


if __name__=="__main__":
    data = json.loads(Path("votes.json").read_text())
    for group,arm,counts in compare_votes(data):
        print(group,arm,counts)
    for i in range(12):
        result = example(data,i)
        if result["before"]["first"] and result["model_votes"]==["PASS","PASS"]:
            print("joint miss", i, result["before"]["first"])

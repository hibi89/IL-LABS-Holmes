"""H018. Carry a question from decoder records to a numeric parser before seeing its answers."""
from pathlib import Path
from itertools import product,permutations
from random import Random
import argparse
import json
import sequence as seq
import permutation as perm
import questions as q
from campaign import save
from check_lab import digest

SYMBOLS="0+.e_ "


def reference():
    # States: start, sign, integer, leading dot, decimal point, fraction,
    # exponent marker, exponent sign, exponent, trailing space, and three separators.
    transitions=[
        {0:2,1:1,2:3,5:0},{0:2,2:3},{0:2,2:4,3:6,4:10,5:9},
        {0:5},{0:5,3:6,5:9},{0:5,3:6,4:11,5:9},{0:8,1:7},{0:8},
        {0:8,4:12,5:9},{5:9},{0:2},{0:5},{0:8},{}]
    return dict(edges=[[row.get(i,13) for i in range(6)] for row in transitions],
                accept=[j in (2,4,5,8,9) for j in range(14)])


def oracle(w):
    try:
        float("".join(SYMBOLS[i] for i in w))
        return True
    except ValueError:
        return False


def prepare(folder,source):
    folder.mkdir(exist_ok=True,parents=True)
    rows=q.decoder(source)
    units=sorted({r["unit"] for r in rows})
    Random(177131).shuffle(units)
    plan=q.discover([r for r in rows if r["unit"] in units[:12]])
    if not plan:
        raise ValueError("no research question")
    save(folder/"plan",dict(derived=plan,source=digest(rows),seed=188327,
        orders=Random(188327).sample(list(permutations(range(6))),24),
        target="Python float accepts a word over 0+.e_ and space.",
        decision="Use original signed difference prediction. Require same sign and lower absolute error than zero.",
        limitation="Only a six-character alphabet. Exact comparison is against an independent finite model."))


def execute(folder):
    plan=json.loads((folder/"plan").read_bytes())
    hypothesis=plan["derived"]
    question=hypothesis["question"]
    if (question["change"],question["context"])!=("budget","method"):
        raise ValueError("unsupported factors")
    ref=reference()
    for n in range(7):
        for w in product(range(6),repeat=n):
            if seq.predict(ref,w)!=oracle(w):
                raise ValueError("reference mismatch")
    rows=[]
    for i,order in enumerate(plan["orders"]):
        model=dict(edges=[[r[j] for j in order] for r in ref["edges"]],accept=ref["accept"])
        def fn(word):
            return oracle(tuple(order[j] for j in word))
        for budget,method in product(question["levels"],question["contexts"]):
            record=seq.train(6,fn,budget,plan["seed"]+i,perm.METHODS[method])
            observed=perm.judge(model,fn,record)
            rows.append(dict(unit=i,factors=dict(budget=budget,method=method),
                             value=int(observed["equal"]),observed=observed))
    save(folder/"trials",rows)
    verdict=q.evaluate(rows,hypothesis)
    save(folder/"result",verdict)
    print(verdict)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--derive",type=Path)
    args=p.parse_args()
    if args.derive:
        prepare(args.folder,args.derive)
    else:
        execute(args.folder)

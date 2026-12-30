"""H029. Fixed, one-use transfer assessment of the final H016 policy."""
from itertools import permutations,product
from pathlib import Path
from random import Random
import argparse
from collections import Counter
import re
import json

import sequence as seq
import permutation as perm
import search_policy as policy
import distinguish as d
import progress
from check_lab import read,digest
from campaign import save
from crosscheck import equivalent


def tasks():
    codes=[0x41,0xf0,0x90,0x80,0xc2]
    blocks=[(0,),(4,2),(4,3)]+[(1,2,a,b) for a,b in product((2,3),repeat=2)]
    yield "four-byte",d.spec(blocks,5),lambda w:seq.strict(codes[i] for i in w)
    units=("ab","ac","bde","cbb","d","ee")
    model=d.spec([tuple("abcde".index(c) for c in x) for x in units],5)
    def accepts(w):
        return re.fullmatch("(?:ab|ac|bde|cbb|d|ee)*","".join("abcde"[i] for i in w)) is not None
    yield "blocks",model,accepts


def compare(rows):
    old=sum(r["old"]["equal"] for r in rows)
    new=sum(r["new"]["equal"] for r in rows)
    lost=sum(r["old"]["equal"] and not r["new"]["equal"] for r in rows)
    return dict(original=old,selected=new,lost=lost,added=new-old+lost)


def evaluate(summary):
    return all(all(impact["selected"]>=impact["original"] for impact in task.values()) and
               any(impact["selected"]>impact["original"] for impact in task.values())
               for task in summary.values())


def design():
    rng=Random(290401)
    return dict(budgets=[120,160,320],orders={k:rng.sample(list(permutations(range(5))),24)
                for k in ("four-byte","blocks")},
                decision="Require no drop in total exact matches at any budget and some gain for each task.",
                limit="A fresh restricted byte alphabet and a regular language. Both judged by finite models.")


def study(folder,history):
    data=design()
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/"design",data)
    if history is None:
        return
    records=progress.verify_search(history,True)
    cfg=read(history/"protocol")
    if len(records)!=len(range(cfg["start"],cfg["end"],cfg["gap"])):
        raise ValueError("H016 incomplete")
    selection=records[-1]["retained"]
    save(folder/"selection",dict(program=selection,parent=digest(records[-1])))
    method=perm.recombine if selection==policy.BASE else policy.questions(selection)
    outcomes={}
    for task,reference,observe in tasks():
        for n in range(7):
            for word in product(range(5),repeat=n):
                if seq.predict(reference,word)!=observe(word):
                    raise ValueError("reference")
        out=outcomes.setdefault(task,{})
        for b in data["budgets"]:
            rows=[]
            for i,order in enumerate(data["orders"][task]):
                target=dict(accept=reference["accept"],edges=[[row[j] for j in order] for row in reference["edges"]])
                def fn(w):
                    return observe(tuple(order[j] for j in w))
                result=dict(order=order)
                for arm,program in (("old",perm.recombine),("new",method)):
                    record=seq.train(5,fn,b,290401+i,program)
                    if any(seq.predict(target,w)!=v for w,v in record["answers"]):
                        raise ValueError("unexpected label")
                    verdict=perm.judge(target,fn,record)
                    if equivalent(target,record["machine"])!=verdict["equal"]:
                        raise ValueError("assessment mismatch")
                    result[arm]=verdict
                rows.append(result)
            save(folder/f"{task}-{b}.json",rows)
            out[str(b)]=compare(rows)
    result=dict(summary=outcomes,passed=evaluate(outcomes))
    save(folder/"result",result)
    print(result)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--history",type=Path)
    a=p.parse_args()
    study(a.folder,a.history)

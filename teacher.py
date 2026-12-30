"""H021. Diagnostic only. Supply exact counterexamples, counting teacher calls separately."""
from pathlib import Path
import argparse
import json
import branch
import distinguish as d
import transfer_question as t
from campaign import save


def study(folder):
    folder.mkdir(exist_ok=True,parents=True)
    orders=json.loads(Path(__file__).with_name("H018-plan.json").read_bytes())["orders"]
    save(folder/"plan",dict(assisted=True,orders=orders,budget=1024,
        hypothesis="Shortest counterexamples enable a tree to close within 320 membership calls.",
        warning="Teacher calls expose reference information unavailable in H020. Never pool scores."))
    ref=t.reference()
    outputs=[]
    for order in orders:
        model=dict(accept=ref["accept"],edges=[[row[i] for i in order] for row in ref["edges"]])
        def oracle(w):
            return t.oracle(tuple(order[i] for i in w))
        log=[]
        def teacher(machine):
            w=d.witness(model,machine)
            log.append(w)
            return w
        record=branch.train(6,oracle,1024,0,None,teacher=teacher)
        outputs.append(dict(order=order,questions=record["calls"],teacher=log,
                       equal=d.witness(model,record["machine"]) is None,changes=record["changes"]))
    save(folder/"records",outputs)
    print("exact",sum(x["equal"] for x in outputs))
    print("within 320",sum(x["equal"] and x["questions"]<=320 for x in outputs))
    print("questions",sorted(x["questions"] for x in outputs))
    print("teacher calls",sorted({len(x["teacher"]) for x in outputs}))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    study(p.parse_args().folder)

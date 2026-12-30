"""H004: learn which distinctions an opaque comparator ignores, by interventions.
Only synthetic order tables and bounded, in-process hypotheses are used.
"""
from collections import Counter
from itertools import combinations
from random import Random


def hypotheses(width):
    return [(mode, cols) for mode in ("set","bag","sequence")
            for n in range(1,width+1) for cols in combinations(range(3), n)]


def predict(rule, a, b):
    mode, cols = rule
    def project(table):
        rows = [tuple(r[i] for i in cols) for r in table]
        return {"set":set,"bag":Counter,"sequence":list}[mode](rows)
    return project(a) == project(b)


def device(rule, a, b):
    # Independent implementation of the simulated instrument.
    mode, cols = rule
    def read(table):
        result = []
        for row in table:
            record = [v for index,v in enumerate(row) if index in cols]
            if mode!="set" or record not in result:
                result.append(record)
        return result if mode=="sequence" else sorted(result)
    return read(a)==read(b)


def probes(seed, count, large=False):
    rng = Random(seed)
    tables = []
    for _ in range(count):
        n = rng.randint(7,12) if large else rng.randint(2,5)
        src = [[rng.randrange(4),rng.randrange(3),rng.randrange(3)] for _ in range(n)]
        dst = [r.copy() for r in src]
        op = rng.choice(("edit","exchange","duplicate","delete","reverse","joint","identity"))
        i,j = rng.sample(range(n),2)
        c = rng.randrange(3)
        if op=="edit":
            dst[i][c]+=1
        elif op=="exchange":
            dst[i][c], dst[j][c] = dst[j][c],dst[i][c]
        elif op=="duplicate":
            dst.insert(i,dst[i].copy())
        elif op=="delete":
            dst.pop(i)
        elif op=="reverse":
            dst.reverse()
        elif op=="joint":
            for k in rng.sample(range(3),2):
                dst[i][k], dst[j][k] = dst[j][k],dst[i][k]
        tables.append((op,src,dst))
    return tables


def question(pool, live, used, policy, rng):
    available = [i for i in range(len(pool)) if i not in used]
    if not available or not live:
        return None
    if policy=="random":
        return rng.choice(available)
    if policy!="split":
        raise ValueError(policy)
    def gain(i):
        accepts = sum(pool[i][j] for j in live)
        return min(accepts,len(live)-accepts)
    return max(available,key=gain)


def infer(training, holdout, observe, width, policy, seed, budget=6):
    # observe is callable only on requested training examples.
    candidates = hypotheses(width)
    live = list(range(len(candidates)))
    pool = [[predict(h,a,b) for h in candidates] for _,a,b in training]
    rng = Random(seed)
    used,trace = set(),[]
    while len(trace)<budget:
        i = question(pool,live,used,policy,rng)
        if i is None:
            break
        op,a,b = training[i]
        used.add(i)
        forecasts = {label:[candidates[j] for j in live if pool[i][j]==value]
                     for label,value in (("accept",True),("reject",False))}
        # Commit predictions in memory before consulting the device.
        record = dict(probe=i,operation=op,source=a,observed=b,forecasts=forecasts)
        trace.append(record)
        answer = observe(a,b)
        live = [j for j in live if pool[i][j]==answer]
        record.update(answer=answer,remaining=len(live))
    def classify(a,b):
        values = {predict(candidates[j],a,b) for j in live}
        return values.pop() if len(values)==1 else None
    return trace,[classify(a,b) for _,a,b in holdout]


def compare(seed, width, device_rule, budget=6):
    train = probes(seed,48)
    new = probes(seed+1000000,32,True)
    def observe(a,b):
        return device(device_rule,a,b)
    runs = {policy:infer(train,new,observe,width,policy,seed,budget)
            for policy in ("split","random")}
    # Score both policies only after their predictions are final.
    labels = [observe(a,b) for _,a,b in new]
    results = {}
    for policy,(trace,preds) in runs.items():
        tally = Counter("unknown" if p is None else "right" if p==y else "wrong"
                        for p,y in zip(preds,labels))
        results[policy]=dict(trace=trace,tally=dict(tally),calls=len(trace),
                             contradicted=bool(trace and not trace[-1]["remaining"]))
    return results

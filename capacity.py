"""H019. Diagnose observation-table capacity after a failed transfer.
The target description is used only for retrospective accounting.
"""
from collections import deque
from itertools import combinations
from pathlib import Path
import argparse
import json
from campaign import save
from transfer_question import reference,oracle
from distinguish import BLOCKS,spec
from sequence import predict


def columns(machine):
    # Each suffix denotes the subset of states from which it reaches acceptance.
    base=tuple(machine["accept"])
    q=deque([base])
    suffixes={base:()}
    while q:
        column=q.popleft()
        for i in range(len(machine["edges"][0])):
            other=tuple(column[row[i]] for row in machine["edges"])
            if other not in suffixes:
                suffixes[other]=(i,)+suffixes[column]
                q.append(other)
    return suffixes


def inspect(machine):
    words=columns(machine)
    states={0:()}
    q=deque([0])
    while q:
        state=q.popleft()
        for a,dest in enumerate(machine["edges"][state]):
            if dest not in states:
                states[dest]=states[state]+(a,)
                q.append(dest)
    reps={}
    for i in states:
        reps.setdefault(tuple(col[i] for col in words),i)
    indices=list(reps.values())
    n=len(indices)
    useful=[col for col in words if len({col[i] for i in indices})>1]
    width=len(machine["edges"][0])
    # The implementation starts with the empty suffix. All other columns must
    # collectively separate every distinguishable pair of reachable states.
    base=tuple(machine["accept"])
    options=[col for col in useful if col!=base]
    for size in range(len(options)+1):
        for extra in combinations(options,size):
            chosen=(base,)+extra
            if len({tuple(col[i] for col in chosen) for i in indices})==n:
                # Counts for one possible table, NOT a lower bound on distinct words.
                # One representative per state, plus all one-step successors.
                prefixes={states[i] for i in indices}
                boundary=prefixes|{p+(a,) for p in prefixes for a in range(width)}
                probes={p+words[col] for p in boundary for col in chosen}
                # train() maintains a prefix-closed set P. The unused children
                # of P are prefix-free, so all leaf+suffix words are distinct.
                # Empty-suffix observations of P are additional distinct words.
                leaves=1+(width-1)*n
                return dict(states=n,width=width,columns=len(words),minimum_suffixes=len(chosen),
                            example_suffixes=[words[col] for col in chosen],rows=len(boundary),
                            cells=len(boundary)*len(chosen),example_calls=len(probes),
                            leaves=leaves,guaranteed_distinct=leaves*len(chosen)+n)
    raise ValueError("impossible")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    a=p.parse_args()
    a.folder.mkdir(exist_ok=True,parents=True)
    for k,model in [("number",reference()),("utf8",spec(BLOCKS["utf8"],4)),
                    ("boundary",spec(BLOCKS["boundary"],6))]:
        print(k,len(columns(model)),flush=True)
        result=inspect(model)
        print(result)
        save(a.folder/(k+".json"),result)

"""A bounded end-to-end research loop on prefix-free token blocks.

The evaluator knows the block dictionary. The learner gets only a symbol count
and a membership callback. The controller sees paired outcomes, not the grammar.
No user code, arbitrary regular expressions, network or model endpoint.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import permutations,product
import json
from pathlib import Path
from random import Random
import re

import analogy
import branch
from campaign import save,freeze
from crosscheck import equivalent
import distinguish as d
import questions as q
import sequence as seq


def task(blocks):
    if not isinstance(blocks,list) or not 1<=len(blocks)<=8:
        raise ValueError("expected one to eight blocks")
    if not all(isinstance(b,str) and re.fullmatch("[a-z]{1,4}",b) for b in blocks):
        raise ValueError("use one to four lowercase letters per block")
    if len(set(blocks))!=len(blocks) or any(x.startswith(y) for x,y in permutations(blocks,2)):
        raise ValueError("duplicate or overlapping block")
    alphabet=sorted(set("".join(blocks)))
    if not 4<=len(alphabet)<=6:
        raise ValueError("need four to six symbols for disjoint permutations")
    ref=d.spec([tuple(alphabet.index(ch) for ch in b) for b in blocks],len(alphabet))
    pattern=re.compile("(?:"+"|".join(re.escape(b) for b in blocks)+")*")
    def observe(word):
        return pattern.fullmatch("".join(alphabet[i] for i in word)) is not None
    for size in range(5):
        for word in product(range(len(alphabet)),repeat=size):
            if observe(word)!=seq.predict(ref,word):
                raise ValueError("reference failed")
    return alphabet,observe,ref


def learn(name,alphabet_size,query,budget,seed):
    if name=="table":
        return seq.train(alphabet_size,query,budget,seed,"target")
    if name=="branch":
        return branch.train(alphabet_size,query,budget,seed,"random")
    if name=="history":
        return branch.train(alphabet_size,query,budget,seed,analogy.Analogy("minimal"))
    raise ValueError(name)


def measure(taskinfo,orders,budgets,methods,seed):
    alphabet,observe,ref=taskinfo
    data=[]
    for i,order in enumerate(orders):
        def fn(w):
            return observe(tuple(order[j] for j in w))
        indices=[order.index(j) for j in range(len(order))]
        for name,b in product(methods,budgets):
            x=learn(name,len(alphabet),fn,b,seed+i)
            if x["calls"]>b or x["calls"]!=len(dict(x["answers"])):
                raise ValueError("budget violation")
            if any(seq.predict(ref,tuple(order[j] for j in w))!=y for w,y in x["answers"]):
                raise ValueError("inconsistent observation")
            m=x["machine"]
            learned=dict(accept=m["accept"],edges=[[row[j] for j in indices] for row in m["edges"]])
            diff=d.witness(ref,learned)
            if equivalent(ref,learned)!=(diff is None):
                raise ValueError("judges disagree")
            if diff is not None and seq.predict(learned,diff)==observe(diff):
                raise ValueError("false witness")
            if diff is None and x["unresolved"] is not None:
                raise ValueError("unresolved")
            witness=None if diff is None else dict(word="".join(alphabet[j] for j in diff),
                         expected=observe(diff),predicted=seq.predict(learned,diff))
            data.append(dict(unit=i,order=order,factors=dict(method=name,budget=b),
                value=int(diff is None),calls=x["calls"],witness=witness,machine=learned))
    return data


def wins(data,b,m):
    return {r["unit"] for r in data if r["factors"]==dict(budget=b,method=m) and r["value"]}


def compare(data,b,base,new):
    old,after=wins(data,b,base),wins(data,b,new)
    return dict(before=len(old),after=len(after),gain=len(after-old),loss=len(old-after))


def propose(data,base="table"):
    p=q.discover(data)
    if p is None:
        return None
    spec=p["question"]
    candidates=[]
    for b in spec["levels"]:
        for c in spec["contexts"]:
            if c==base:
                continue
            impact=compare(data,b,base,c)
            candidates.append((impact["gain"]-impact["loss"],-b,base,c))
    gain,neg,base,new=max(candidates)
    return dict(hypothesis=p,budget=-neg,base=base,new=new,
                discovery=compare(data,-neg,base,new),
                criterion="Closer than zero, same sign, at least one gain and no paired losses in either group.")


def decide(plan,rows):
    methods=plan["hypothesis"]["question"]["contexts"]
    check=q.evaluate([r for r in rows if r["factors"]["method"] in methods],plan["hypothesis"])
    impact=compare(rows,plan["budget"],plan["base"],plan["new"])
    accept=check["status"]=="supports conditional" and all(
        v["gain"]>0 and not v["loss"] for v in (plan["discovery"],impact))
    failures=[row["witness"] for row in rows if row["factors"]==dict(
        budget=plan["budget"],method=plan["new"]) and row["witness"] is not None]
    witness=min(failures,key=lambda w:(len(w["word"]),w["word"]),default=None)
    return dict(check=check,impact=impact,accepted=accept,example=witness,
                retained=plan["new"] if accept else plan["base"])


def study(folder,blocks,seed,budgets,base="table"):
    info=task(blocks)
    if len(budgets)!=3 or len(set(budgets))!=3 or not all(20<=b<=640 for b in budgets):
        raise ValueError("three different budgets between 20 and 640")
    folder.mkdir(parents=True,exist_ok=True)
    if (folder/"STOP").exists():
        raise RuntimeError("stopped")
    choices=Random(seed).sample(list(permutations(range(len(info[0])))),24)
    methods=["table","branch","history"]
    if base not in methods:
        raise ValueError("unknown baseline")
    versions={n:sha256(Path(__file__).with_name(n+".py").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
              for n in ("scientist","questions","sequence","branch","analogy","continuations","distinguish","crosscheck","campaign")}
    setup=dict(blocks=blocks,seed=seed,budgets=budgets,methods=methods,orders=choices,sources=versions,
               base=base,unit="one symbol relabeling",train=12,confirmation=12)
    save(folder/"protocol.json",setup)
    data=measure(info,choices[:12],budgets,methods,seed)
    save(folder/"observed.json",data)
    plan=propose(data,base)
    save(folder/"question.json",dict(plan=plan,observations=sha256(freeze(data)).hexdigest()))
    if plan is None:
        result=dict(status="no interaction",accepted=False)
    else:
        if (folder/"STOP").exists():
            raise RuntimeError("stopped before confirmation")
        spec=plan["hypothesis"]["question"]
        check=measure(info,choices[12:],spec["levels"],sorted(set(spec["contexts"])|{base}),seed+12)
        save(folder/"confirmation.json",check)
        result=decide(plan,check)
        result["digest"]=sha256(freeze(check)).hexdigest()
    save(folder/"decision.json",result)
    return plan,result


def report(plan,result):
    if plan is None:
        return "# HOLMES · 보류\n\n현재 조건에서 시험할 효과 차이를 찾지 못했다.\n"
    question=plan["hypothesis"]["question"]
    first,next_=question["levels"]
    m,n=question["contexts"]
    impact=result["impact"]
    q1=plan["hypothesis"]["conditional"]
    q2=result["check"]["observed"]["delta"]
    title="조건부 채택" if result["accepted"] else "교체 보류"
    names={"branch":"무작위 분기 탐색","history":"성공 이력 활용","table":"관측표"}
    outcome="조건에 따라 차이가 난다는 예측이 더 가까웠다." if result["check"]["status"]=="supports conditional" else "조건에 따라 차이가 난다는 예측을 지지할 수 없었다."
    initial=plan["discovery"]
    lines=[f"# HOLMES · {title}","",
        f"질문을 {first}회에서 {next_}회로 늘리면 두 방식의 성공률은 얼마나 다르게 변할까?",
        f"효과 차이는 ‘{names[n]}’의 성공률 증가폭에서 ‘{names[m]}’의 증가폭을 뺀 값이다.","",
        f"기존 자료로 예측한 효과 차이는 {q1*100:+.1f}%p였다. 새 순열에서 {q2*100:+.1f}%p를 관측했다.",
        f"비교 기준은 두 방식의 효과가 같다는 예측(0%p)이다. {outcome}","",
        f"교체 기준은 실험 전에 고정했다. {plan['budget']}회 한도에서 기존 방식은 ‘{names[plan['base']]}’, 후보는 ‘{names[plan['new']]}’이다.",
        f"개발용 12건에서 각각 {initial['before']}건, {initial['after']}건 성공했다. 기존 성공 중 {initial['loss']}건을 놓쳤다.",
        f"확인용 12건에서 각각 {impact['before']}건, {impact['after']}건 성공했다. 새로 성공한 건은 {impact['gain']}개, 놓친 건은 {impact['loss']}개다.",
        "조건부 예측이 지지되고 두 묶음 모두 기존 성공을 잃지 않으면서 새로운 성공이 있어야 교체한다.",
        f"이 조건에서 유지할 방식은 ‘{names[result['retained']]}’이다.",""]
    w=result["example"]
    if w:
        lines.append(f"다음에 확인할 입력은 `{w['word']}`이다. 실제 판정은 {'허용' if w['expected'] else '거부'}, 후보 예측은 {'허용' if w['predicted'] else '거부'}였다.")
    else:
        lines.append("후보에서 반례가 발견되지 않았다. 다른 문법에서도 유지되는지는 확인하지 않았다.")
    lines+=["","같은 블록 규칙에서 기호 번호를 바꾼 결과다. 학습기는 정답 규칙을 볼 수 없고, 실험을 설계한 사람이 평가 기준을 정했다."]
    return "\n".join(lines)+"\n"


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--blocks",nargs="+",required=True)
    p.add_argument("--seed",type=int,default=270713)
    p.add_argument("--base",choices=["table","branch","history"],default="table")
    p.add_argument("--budgets",nargs=3,type=int,default=[40,80,160])
    a=p.parse_args()
    output=report(*study(a.folder,a.blocks,a.seed,a.budgets,a.base))
    target=a.folder/"REPORT.md"
    raw=output.encode()
    if target.exists() and target.read_bytes()!=raw:
        raise ValueError("report changed")
    if not target.exists():
        with target.open("xb") as stream:
            stream.write(raw)
    print(output)

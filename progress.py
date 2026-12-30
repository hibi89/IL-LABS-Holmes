"""Report only observed slots. Never convert downtime or incomplete trials into results."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
from hashlib import sha256
import argparse
import time
import method_report
from method_report import require
from check_lab import digest,read,inspect
import search_policy as search
import continuations as cont
import fieldwork
import scientist
from tempfile import TemporaryDirectory


def verify_tasks(folder,replay=False):
    cfg=read(folder/"protocol")
    source=Path(fieldwork.__file__).read_bytes().replace(b"\r\n",b"\n")
    require(sha256(source).hexdigest()==cfg["source"],"field source")
    prior=[]
    for path in sorted(folder.glob("[0-9][0-9][0-9].json")):
        x=read(path)
        i=int(path.stem)
        seed=280517+i
        blocks,mode=fieldwork.choose(prior,seed)
        parent=digest(prior[-1]) if prior else None
        require(x["plan"]==read(path.with_suffix(".plan"))==dict(index=i,blocks=blocks,mode=mode,
                seed=seed,parent=parent) and x["blocks"]==blocks,"field plan")
        root=folder/f"run-{i:03d}"
        rows=read(root/"observed.json")
        require(len(rows)==108 and sum(r["value"] for r in rows)/108==x["success"],"field observation")
        plan=scientist.propose(rows)
        require(digest(plan)==digest(x["question"]),"question")
        require(digest(dict(plan=plan,observations=digest(rows)))==digest(read(root/"question.json")),"question receipt")
        if plan:
            data=read(root/"confirmation.json")
            verdict=scientist.decide(plan,data)
            verdict["digest"]=digest(data)
            require(not {tuple(r["order"]) for r in data}.intersection(tuple(r["order"]) for r in rows),"overlap")
        else:
            verdict=dict(status="no interaction",accepted=False)
        require(digest(verdict)==digest(x["decision"])==digest(read(root/"decision.json")),"field decision")
        if replay:
            with TemporaryDirectory() as tmp:
                scientist.study(Path(tmp),blocks,seed,[40,80,160])
                for item in Path(tmp).glob("*.json"):
                    require(item.read_bytes()==(root/item.name).read_bytes(),"field replay")
        prior.append(x)
    return prior


def verify_history(folder,replay=False):
    cfg=read(folder/"protocol")
    for name,h in cfg["sources"].items():
        data=Path(__file__).with_name(name+".py").read_bytes().replace(b"\r\n",b"\n")
        require(sha256(data).hexdigest()==h,"history source")
    prior=[]
    for path in sorted(folder.glob("[0-9][0-9][0-9].json")):
        x=read(path)
        i=int(path.stem)
        seed=231700+i
        rng=cont.Random(seed)
        orders=[]
        while len(orders)<8:
            order=rng.sample(range(6),6)
            if order not in orders:
                orders.append(order)
        base,new=cont.choose(prior,seed)
        b=(320,640,1024)[i%3]
        parent=digest(prior[-1]) if prior else None
        require(x["plan"]==read(path.with_suffix(".plan"))==dict(index=i,base=base,candidate=new,
                orders=orders,budget=b,parent=parent),"history plan")
        keep=True
        for k,group in (("development",orders[:4]),("validation",orders[4:])):
            rows=read(path.with_suffix("."+k))
            for name,config in (("base",base),("candidate",new)):
                samples=rows[name]
                require(len(samples)==4 and all(item["calls"]<=b for item in samples),"history budget")
                require(cont.summarize(samples)==x[k][name],"history score")
                if replay:
                    require(digest(cont.trial(config,group,b))==digest(samples),"history replay")
            keep=keep and x[k]["candidate"][0]>x[k]["base"][0]
        require(x["changed"]==keep and x["retained"]==(new if keep else base),"history decision")
        prior.append(x)
    return prior


def verify_search(folder,replay=False):
    cfg=read(folder/"protocol")
    for name,h in cfg["source"].items():
        data=Path(__file__).with_name(name+".py").read_bytes().replace(b"\r\n",b"\n")
        require(sha256(data).hexdigest()==h,"policy source")
    prior=[]
    for path in sorted(folder.glob("[0-9][0-9][0-9].json")):
        item=read(path)
        i=int(path.stem)
        p=item["plan"]
        parent=digest(prior[-1]) if prior else None
        old=prior[-1]["retained"] if prior else search.BASE
        seed=161284+3*i
        new=search.propose(prior,seed)
        require(p==read(path.with_suffix(".plan"))==dict(index=i,seed=seed,base=old,
                 candidate=new,parent=parent),"policy plan")
        trials=read(path.with_suffix(".trials"))
        require(digest(trials)==item["digest"],"policy trials")
        for step,part in enumerate(("train","test"),1):
            counts={k:Counter() for k in ("base","candidate","original")}
            require(len(trials[part])==24,"policy size")
            for row in trials[part]:
                key=row["task"]+str(row["budget"])
                for arm,s in row["scores"].items():
                    require(s["calls"]<=row["budget"] and not(s["equal"] and s["witness"] is not None),"policy budget")
                    counts[arm][key]+=int(s["equal"])
            require(counts==item[part],"policy scoring")
            if replay:
                scores,details=search.compare(seed+step,old,new)
                require(scores==counts and digest(details)==digest(trials[part]),"policy replay")
        first=search.accept(item["train"])
        require(read(path.with_suffix(".decision"))==dict(scores=item["train"],advance=first),"policy selection")
        change=first and search.accept(item["test"])
        require(item["changed"]==change and item["retained"]==(new if change else old),"policy promotion")
        prior.append(item)
    return prior


def slots(cfg,rows,now):
    interval=cfg.get("gap",cfg.get("interval"))
    end=cfg.get("deadline",cfg.get("end"))
    due=list(range(cfg["start"],end,interval))
    seen=set()
    for row in rows:
        i=row.get("plan",row.get("config"))["index"]
        require(0<=i<len(due) and i not in seen,"slot")
        require(due[i]<=row["started"]<min(end,due[i]+interval),"start")
        seen.add(i)
    return len(due),[i for i,t in enumerate(due) if min(t+interval,end)<=now and i not in seen]


def report(root,replay=False):
    now=time.time()
    lines=["# HOLMES · 연구 기록 대조", "",
           "대조 시작 "+datetime.fromtimestamp(now,timezone.utc).isoformat(timespec="seconds"),
           "", "완료 기록의 계획, 원자료 집계, 판단과 실행 구간을 대조했다."+
           (" 모든 표시 회차의 원자료를 다시 생성했다." if replay else " 재실행은 별도다."),
           "", "| 실험 | 완료 / 예정 | 지난 구간 중 빠진 번호 | 채택 또는 후보 횟수 |",
           "|---|---:|---|---:|"]
    sets={}
    studies=[("h004",method_report.inspect),("h008",inspect),("h011",inspect),("h016",verify_search)]
    if (root/"h023").is_dir():
        studies.append(("h023",verify_history))
    if (root/"h028").is_dir():
        studies.append(("h028",verify_tasks))
    for k,fn in studies:
        folder=root/k
        x=fn(folder,replay)
        cfg=read(folder/"protocol")
        total,gaps=slots(cfg,x,now)
        sets[k]=x
        count=sum(row["plan"]["base"]!=row["retained"] if k=="h004" else
                  row["decision"]=="candidate" if k=="h008" else
                  row["decision"]["accepted"] if k=="h028" else row["changed"] for row in x)
        lines.append(f"| {k.upper()} | {len(x)} / {total} | {gaps or '없음'} | {count} |")
    lines+=["","## H004 · 확인 자료의 정답 / 오답 / 보류", "",
            "| 질문 한도 | 가설을 구분하는 질문 | 무작위 |","|---|---:|---:|"]
    for b in (4,6,8):
        values=[]
        for arm in ("split","random"):
            totals=Counter()
            for x in sets["h004"]:
                if x["plan"]["budget"]==b:
                    totals.update(x["confirmation"][arm])
            values.append(" / ".join(str(totals[k]) for k in ("right","wrong","unknown")))
        lines.append(f"| {b} | "+" | ".join(values)+" |")
    lines+=["","## H016 · 같은 문자 집합의 순열에서 대조 모형과 동등한 횟수","",
            "| 질문 한도 | 초기 방식 | 회차 시작 시 선택된 방식 | 시험한 순열 수 |","|---|---:|---:|---:|"]
    for key in ("boundary120","boundary160","boundary320"):
        rows=sets["h016"]
        counts=[sum(x["test"][m][key] for x in rows) for m in ("original","base")]
        lines.append(f"| {key[8:]} | {counts[0]} | {counts[1]} | {6*len(rows)} |")
    if "h028" in sets:
        studies=sets["h028"]
        questions=sum(bool(x["question"]) for x in studies)
        decisions=[x["decision"] for x in studies if x["decision"]["accepted"]]
        lines+=["","## H028 · 블록 규칙을 바꾼 시험","",
                f"{len(studies)}개 과제 중 {questions}개에서 질문을 골랐다. {len(decisions)}개에서 해당 한도에 한해 후보를 추천했다. "
                f"그중 {sum(x['example'] is not None for x in decisions)}개에는 여전히 확인된 반례가 있다."]
    lines+=["","각 회차의 확인 결과는 뒤의 질문을 고르는 데 쓰인다. 같은 순열이 다시 나올 수 있다. "
            "H008은 후보 수, H028은 해당 조건에서의 추천 수다. 나머지는 방식 변경 횟수다. 대조용 자료에 맞춰 고른 결과를 외부 검증으로 간주하지 않는다."]
    return "\n".join(lines)+"\n"


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("--replay",action="store_true")
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    text=report(args.root,args.replay)
    if args.output:
        args.output.write_text(text,encoding="utf8")
    print(text)

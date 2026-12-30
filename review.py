"""Pin an independent plan, compare two observations, verify portable reports."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import sys

from audit import audit, html, identity, publish, unique, validate

PLAN = {"kind", "reference", "lineage", "permission", "claim", "case_id"}
RUN = {"case_id", "kind", "before", "after", "permission"}
LIMIT = 2_000_000


def read(path):
    with path.open("rb") as handle:
        data = handle.read(LIMIT+1)
    if len(data) > LIMIT:
        raise ValueError("input exceeds 2 MB")
    return data


def parse(data, keys):
    obj = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(obj, dict) or set(obj) != keys:
        raise ValueError("unexpected fields")
    return obj


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2).encode()


def roots(values):
    if not isinstance(values, list) or not values or len(values)>128:
        raise ValueError("missing or oversized lineage")
    if not all(isinstance(x,str) and identity(x) for x in values):
        raise ValueError("invalid lineage")
    return set(map(identity, values))


def pin(data):
    plan = parse(data, PLAN)
    roots(plan["lineage"])
    for name in ("claim","case_id"):
        if not isinstance(plan[name],str) or not plan[name].strip():
            raise ValueError("missing claim or id")
    validate(dict(kind=plan["kind"],reference=plan["reference"],before=[],after=[],
                  permission=plan["permission"],sources=dict(reference="ref",before="a",after="b")))
    return sha256(data).hexdigest()


def package(plan_raw, run_raw, anchor):
    if pin(plan_raw) != anchor:
        raise ValueError("reference or scope changed")
    p = parse(plan_raw, PLAN)
    r = parse(run_raw, RUN)
    if any(r[k] != p[k] for k in ("case_id","permission","kind")):
        raise ValueError("scope mismatch")
    case = dict(kind=p["kind"],reference=p["reference"],permission=p["permission"],
                sources=dict(reference=p["lineage"][0]))
    common = {}
    for side in ("before","after"):
        obs = r[side]
        if not isinstance(obs,dict) or set(obs)!={"lineage","data","revision"}:
            raise ValueError("bad observation")
        common[side] = sorted(roots(obs["lineage"]) & roots(p["lineage"]))
        if not isinstance(obs["revision"],str) or not obs["revision"].strip():
            raise ValueError("missing revision")
        case[side] = obs["data"]
        case["sources"][side] = obs["lineage"][0]
    if identity(r["before"]["revision"]) == identity(r["after"]["revision"]):
        raise ValueError("identical revision labels")
    result = audit(json.dumps(case,ensure_ascii=False,separators=(",",":")).encode())
    result.update(anchor=anchor, observation_sha256=sha256(run_raw).hexdigest(),
                  case_id=p["case_id"], claim=p["claim"], shared=common,
                  revisions={s:r[s]["revision"] for s in common})
    for side in common:
        if common[side]:
            result[side].update(status="미확인",same_source=True)
    status = 2 if any(common.values()) else int(result["after"]["first"] is not None)
    result["exit"] = status
    files = {"report.json":encode(result),"report.html":html(result).encode()}
    files["manifest.json"] = encode({k:sha256(v).hexdigest() for k,v in files.items()})
    return status, files


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action",required=True)
    sub.add_parser("pin").add_argument("plan",type=Path)
    for action in ("compare","verify"):
        cmd = sub.add_parser(action)
        cmd.add_argument("plan",type=Path)
        cmd.add_argument("run",type=Path)
        cmd.add_argument("folder",type=Path)
        cmd.add_argument("--anchor",required=True)
        if action=="verify":
            cmd.add_argument("--receipt",required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.action=="pin":
        print(pin(plan))
        return 0
    status, files = package(plan,read(args.run),args.anchor)
    receipt = sha256(files["manifest.json"]).hexdigest()
    if args.action=="compare":
        publish(args.folder,files)
    elif receipt != args.receipt:
        raise ValueError("receipt mismatch")
    for name, data in files.items():
        with (args.folder/name).open("rb") as f:
            if f.read(len(data)+1) != data:
                raise ValueError("reproduction failed: "+name)
    print(json.dumps({"receipt":receipt,"exit":status,"reproduced":args.action=="verify"}))
    return status


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError,OSError,RecursionError) as e:
        print(str(e),file=sys.stderr)
        sys.exit(2)

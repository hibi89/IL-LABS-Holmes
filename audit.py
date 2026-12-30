"""Read-only comparison of externally provided evidence. No code execution."""
import argparse
from collections import Counter
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

VERSION = "0.2"
FIELDS = {"kind", "reference", "before", "after", "sources", "permission"}
SIDES = ("reference", "before", "after")


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def validate(case):
    if not isinstance(case, dict) or set(case) != FIELDS:
        raise ValueError("unexpected fields")
    if case["permission"] != "compare-only":
        raise ValueError("comparison not authorized")
    if case["kind"] not in ("rows", "events"):
        raise ValueError("unknown kind")
    origins = case["sources"]
    if not isinstance(origins, dict) or set(origins) != set(SIDES):
        raise ValueError("source labels required")
    for name in SIDES:
        if not isinstance(origins[name], str) or not origins[name].strip():
            raise ValueError("invalid source")
        rows = case[name]
        if not isinstance(rows, list) or len(rows) > 10000:
            raise ValueError("expected up to 10000 entries")
        for row in rows:
            if (not isinstance(row, list) or len(row) != 3 or
                    not all(isinstance(x, str) and x.strip() for x in row[:2]) or
                    type(row[2]) is not int or row[2] < 0):
                raise ValueError("expected [id, label, nonnegative integer]")
    if not case["reference"]:
        raise ValueError("empty reference")


def compare(case, side):
    ref, obs = case["reference"], case[side]
    row_mode = case["kind"] == "rows"
    if row_mode:
        ref, obs = sorted(ref), sorted(obs)
    def summary(seq):
        if not row_mode:
            return [len(seq), len({r[0] for r in seq}), sorted(set(r[1] for r in seq))]
        sums = Counter()
        for _, team, amount in seq:
            sums[team] += amount
        return [len(seq), sum(sums.values()), dict(sums)]
    votes = [a == b for a, b in zip(summary(ref), summary(obs))]
    mismatch = next((i for i in range(max(len(ref), len(obs)))
                     if ref[i:i+1] != obs[i:i+1]), None)
    shared = case["sources"]["reference"].strip() == case["sources"][side].strip()
    return dict(status="미확인" if shared else ("반례 확인" if mismatch is not None else "범위 내 일치"),
                same_source=shared, summary_checks=votes,
                missed_by_all=all(votes) and mismatch is not None,
                first=None if mismatch is None else dict(position=mismatch+1,
                    expected=ref[mismatch:mismatch+1], observed=obs[mismatch:mismatch+1]))


def audit(raw, expected=None):
    digest = sha256(raw).hexdigest()
    if expected and digest != expected:
        raise ValueError("input changed")
    if len(raw) > 2_000_000:
        raise ValueError("oversized case")
    case = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    validate(case)
    return dict(version=VERSION, sha256=digest, kind=case["kind"], sources=case["sources"],
                before=compare(case,"before"), after=compare(case,"after"))


def html(result):
    panel_note = ""
    if "model_votes" in result:
        panel_note = (f'<p>합성 사례 D{int(result["model_case"])} · Qwen3 4B 기존 질문 / ID 대조 질문 '
                      f'→ {escape(" / ".join(result["model_votes"]))} · 수정 후는 정상 대조군입니다.</p>')
    cards = []
    for key, title in (("before","수정 전"),("after","수정 후")):
        r = result[key]
        facts = " · ".join("일치" if v else "불일치" for v in r["summary_checks"])
        detail = r["first"]
        diff = "차이 없음"
        if detail:
            diff = (f'첫 차이 {detail["position"]}번째\n기준 {detail["expected"]}\n관찰 {detail["observed"]}')
        alert = "요약 검사 세 개가 모두 놓침" if r["missed_by_all"] else ""
        cards.append(f'<section>{title}<h2>{r["status"]}</h2>{facts}<p>{alert}</p><pre>{escape(diff)}</pre></section>')
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>HOLMES · 두 판본 비교</title>
<style>body{{max-width:960px;margin:7vh auto;padding:24px;background:#102334;color:#eef9ff;font:17px/1.6 system-ui;overflow-wrap:anywhere}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:20px}}
section{{background:#193649;padding:24px;border-top:4px solid #62dccb}}h2{{color:#62dccb}}p{{color:#ffce83}}pre{{white-space:pre-wrap}}</style>
<strong>HOLMES / {result['kind']}</strong><h1>두 판본의 근거 대조</h1>
{panel_note}<main>{''.join(cards)}</main>
<p>출처 이름이 같으면 미확인입니다. 이름이 달라도 독립성이 보장되지는 않습니다.</p>
<details><summary>검증 기록과 입력 지문</summary><pre>{escape(json.dumps(result,ensure_ascii=False,indent=2))}</pre></details></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("--expect", help="previous input SHA256")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    with args.file.open("rb") as f:
        result = audit(f.read(2_000_001), args.expect)
    if args.out:
        folder = args.out / result["sha256"]
        folder.mkdir(exist_ok=True, parents=True)
        for name, data in (("report.json",json.dumps(result,ensure_ascii=False,indent=2)),
                           ("report.html",html(result))):
            target = folder/name
            if target.exists():
                if target.read_bytes() != data.encode():
                    raise ValueError("conflicting report, choose another output folder")
                continue
            with NamedTemporaryFile(dir=folder,delete=False) as f:
                f.write(data.encode())
            tmp = Path(f.name)
            try:
                if sys.platform == "win32":
                    tmp.rename(target)
                else:
                    target.hardlink_to(tmp)
            finally:
                tmp.unlink(missing_ok=True)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 2 if result["after"]["same_source"] else int(result["after"]["first"] is not None)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, RecursionError) as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)

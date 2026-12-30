"""HOLMES vertical prototype. All inputs and reviewers are synthetic."""
from itertools import combinations
import json

from holmes import checks, trials


def rows_case():
    original, swapped = next(trials())[1:]
    names = ("건수", "총액", "팀별 합계")

    def inspect(ids, fixed):
        before = [original[i] for i in ids]
        after = [swapped[i] for i in ids]
        if fixed:
            # Independent fixture rule: odd IDs belong to A, even IDs to B.
            after = [(key, "A" if int(key[1:]) % 2 else "B", amount)
                     for key, _, amount in after]
        *votes, _ = checks(before, after)
        return compare(names, votes, "주문별 배정", sorted(before), sorted(after))
    return inspect


def history_case():
    initial = [f"A{i:02}" for i in range(1, 15)]
    events = [("해결", "A12"), ("추가", "B01")]

    def inspect(indices, fixed):
        plan = [events[i] for i in indices]
        # Freeze the first query, then mutate the live list between pages.
        frozen = initial.copy()
        first = frozen[:10]
        live, log = initial.copy(), []
        for action, key in plan:
            if action == "해결":
                live.remove(key)
            else:
                live.append(key)
            if fixed or action != "해결":
                log.append((action, key))
        snapshot = first + frozen[10:]
        restored = json.loads(json.dumps(live))
        expected = (set(initial) - {k for op, k in plan if op == "해결"})
        expected.update(k for op, k in plan if op == "추가")
        votes = [snapshot == initial, len(restored) == len(expected),
                 set(restored) == expected]
        result = compare(("최초 목록", "복원 건수", "복원 ID"), votes,
                         "변경 이력", plan, log)
        result["복원 목록"] = restored
        return result
    return inspect


def compare(names, votes, claim, expected, observed):
    return {"검사": dict(zip(names, votes)), "검증 대상": claim,
            "기대": expected, "관찰": observed,
            "만장일치 오답": all(votes) and expected != observed}


def smallest(inspect, size):
    for n in range(1, size + 1):
        for subset in combinations(range(size), n):
            if inspect(subset, False)["만장일치 오답"]:
                return subset
    return None


def run():
    cases = {}
    for label, make, size in [("H001", rows_case, 14), ("H002", history_case, 2)]:
        inspect = make()
        subset = smallest(inspect, size)
        if subset is None:
            raise RuntimeError(f"{label}: expected failure was not reproduced")
        cases[label] = {"수정 전": inspect(range(size), False),
                        "최소 입력 위치(1부터)": [i+1 for i in subset],
                        "축소 재현": inspect(subset, False),
                        "수정 후": inspect(range(size), True),
                        "축소 재검사": inspect(subset, True)}
    return cases


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    for case in report.values():
        for name, data in case.items():
            if not isinstance(data, dict):
                continue
            if not all(data["검사"].values()) or data["만장일치 오답"] != (
                    name in ("수정 전", "축소 재현")):
                raise SystemExit(1)

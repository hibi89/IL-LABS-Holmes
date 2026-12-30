"""H001: compare summaries with an independent, pre-recorded case manifest."""
from collections import Counter
from itertools import combinations


def checks(expected, observed):
    """Each row is (order ID, team, amount). Order of rows is irrelevant."""
    def totals(rows):
        result = Counter()
        for _, team, amount in rows:
            result[team] += amount
        return result

    return (
        len(expected) == len(observed),
        sum(r[2] for r in expected) == sum(r[2] for r in observed),
        totals(expected) == totals(observed),
        Counter(expected) == Counter(observed),
    )


def trials():
    # 14 unique IDs, two teams, two price points. No external data.
    rows = [(f"A{i+1:02}", "AB"[i % 2], 100 if i < 8 else 200)
            for i in range(14)]
    for i, j in combinations(range(len(rows)), 2):
        a, b = rows[i], rows[j]
        if a[1] == b[1]:
            continue
        out = rows.copy()
        out[i], out[j] = (a[0], b[1], a[2]), (b[0], a[1], b[2])
        yield "equal" if a[2] == b[2] else "unequal", rows, out
    for shift in range(len(rows)):
        yield "control", rows, rows[shift:] + rows[:shift]


def report():
    counts = Counter()
    for label, original, result in trials():
        *summary, exact = checks(original, result)
        counts[label, "n"] += 1
        counts[label, "summary"] += all(summary)
        counts[label, "exact"] += exact
    print("case,n,unanimous_summary_pass,row_pass")
    for label in ("equal", "unequal", "control"):
        print(label, *(counts[label, k] for k in ("n", "summary", "exact")), sep=",")


if __name__ == "__main__":
    report()

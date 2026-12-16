"""Summarize externally recorded benchmark results; never execute model output."""
import argparse
import json
from pathlib import Path


def summarize_tests(records, *, expected_count):
    if type(expected_count) is not int or not 1 <= expected_count <= 10000:
        raise ValueError("Expected a fixed benchmark size")
    seen = set()
    groups = {}
    passed = 0
    for row in records:
        if not isinstance(row, dict):
            raise ValueError("Invalid record")
        if row.get("event") != "TEST":
            continue
        index = row.get("index")
        group = row.get("group")
        outcome = row.get("pass")
        if (type(index) is not int or not 1 <= index <= expected_count
                or index in seen or not isinstance(group, str)
                or not group.strip() or len(group) > 80 or type(outcome) is not bool):
            raise ValueError("Invalid or duplicate test case")
        seen.add(index)
        bucket = groups.setdefault(group, {"passed": 0, "observed": 0})
        bucket["observed"] += 1
        bucket["passed"] += int(outcome)
        passed += int(outcome)
    observed = len(seen)
    return {"status": "complete" if observed == expected_count else "partial",
            "planned": expected_count, "observed": observed, "passed": passed,
            "failed": observed - passed, "missing": expected_count - observed,
            "groups": groups, "evidence": "reported outcomes; not independently authenticated"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--expected", type=int, required=True)
    args = parser.parse_args()
    if args.report.stat().st_size > 10_000_000:
        parser.error("Report exceeds size limit")
    with args.report.open(encoding="utf-8-sig") as source:
        result = summarize_tests((json.loads(line) for line in source if line.strip()),
                                 expected_count=args.expected)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

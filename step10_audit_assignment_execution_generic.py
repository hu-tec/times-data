#!/usr/bin/env python3
"""
Audit generic assignment execution results.

Checks:
- Whether target files exist.
- Whether original relative paths still remain.
- Duplicate target collisions by intended target path.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def count_files(root: Path) -> int:
    total = 0
    for _, _, filenames in os.walk(root):
        total += len(filenames)
    return total


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit a generic assignment execution.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--working-root", required=True)
    parser.add_argument("--execution-root", required=True)
    parser.add_argument("--assignment", required=True)
    parser.add_argument("--report-prefix", default="generic_audit")
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    sort_root = workspace / "Sort_Complete"
    reports_dir = sort_root / "_System" / "Reports"
    logs_dir = sort_root / "_System" / "Logs"
    working_root = Path(args.working_root).resolve()
    execution_root = Path(args.execution_root).resolve()
    assignment_path = Path(args.assignment).resolve()
    timestamp = now_stamp()

    assignments = load_rows(assignment_path)
    issues: list[dict[str, str]] = []
    target_counter: Counter[str] = Counter()
    final_presence = 0
    original_presence = 0

    for row in assignments:
        source = working_root / row["relative_path"]
        target = working_root / row["target_relative_path"]
        target_counter[row["target_relative_path"]] += 1
        if source.exists():
            original_presence += 1
            issues.append({"severity": "WARN", "type": "ORIGINAL_PATH_REMAINS", "relative_path": row["relative_path"], "detail": str(source)})
        if target.exists():
            final_presence += 1
        else:
            parent = target.parent
            stem = target.stem
            suffix = target.suffix
            dup_matches = list(parent.glob(f"{stem}__dup*{suffix}")) if parent.exists() else []
            if dup_matches:
                final_presence += 1
            else:
                issues.append({"severity": "ERROR", "type": "TARGET_NOT_FOUND", "relative_path": row["relative_path"], "detail": str(target)})

    duplicate_target_groups = sum(1 for count in target_counter.values() if count > 1)
    duplicate_target_rows = sum(count for count in target_counter.values() if count > 1)

    summary = {
        "timestamp": datetime.now().isoformat(),
        "mode": "AUDIT_READ_ONLY",
        "original_mutation": "none",
        "working_root": str(working_root),
        "execution_root": str(execution_root),
        "assignment_csv": str(assignment_path),
        "assigned_count": len(assignments),
        "execution_files": count_files(execution_root),
        "working_files": count_files(working_root),
        "original_path_remaining_count": original_presence,
        "target_presence_count": final_presence,
        "duplicate_target_groups": duplicate_target_groups,
        "duplicate_target_rows": duplicate_target_rows,
        "issue_count": len(issues),
        "error_count": sum(1 for issue in issues if issue["severity"] == "ERROR"),
        "warn_count": sum(1 for issue in issues if issue["severity"] == "WARN"),
    }

    report_md = reports_dir / f"{args.report_prefix}_{timestamp}.md"
    summary_json = reports_dir / f"{args.report_prefix}_{timestamp}.json"
    issue_csv = reports_dir / f"{args.report_prefix}_issues_{timestamp}.csv"
    run_log = logs_dir / f"step10_generic_audit_{args.report_prefix}_{timestamp}.log"

    summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(issue_csv, issues, ["severity", "type", "relative_path", "detail"])
    report_md.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    run_log.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Report MD: {report_md}")
    print(f"Summary JSON: {summary_json}")
    print(f"Issue CSV: {issue_csv}")
    print(f"Run Log: {run_log}")
    print(f"Issues: {len(issues)}")
    return 0 if summary["error_count"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())

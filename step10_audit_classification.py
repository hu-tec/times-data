#!/usr/bin/env python3
"""
Audit Proposal 4 classification results under Sort_Complete/_Working.

This script is read-only for classified files. It writes timestamped audit
reports under Sort_Complete/_System/Reports and logs under _System/Logs.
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
    if not root.exists():
        return 0
    total = 0
    for _, _, filenames in os.walk(root):
        total += len(filenames)
    return total


def count_dirs(root: Path) -> int:
    if not root.exists():
        return 0
    total = 0
    for _, dirnames, _ in os.walk(root):
        total += len(dirnames)
    return total


def relative(path: Path, root: Path) -> str:
    return str(path.relative_to(root)).replace("/", "\\")


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit current Proposal 4 classification results.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--assignment", required=True)
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    sort_root = workspace / "Sort_Complete"
    working_root = sort_root / "_Working"
    execution_root = working_root / "제안4_실행"
    auto_root = execution_root / "AUTO"
    review_root = execution_root / "REVIEW"
    reports_dir = sort_root / "_System" / "Reports"
    logs_dir = sort_root / "_System" / "Logs"

    timestamp = now_stamp()
    assignment_path = Path(args.assignment).resolve()
    report_md = reports_dir / f"step10_classification_audit_{timestamp}.md"
    summary_json = reports_dir / f"step10_classification_audit_{timestamp}.json"
    issue_csv = reports_dir / f"step10_classification_audit_issues_{timestamp}.csv"
    run_log = logs_dir / f"step10_classification_audit_{timestamp}.log"

    assignments = load_rows(assignment_path)
    assigned_count = len(assignments)
    decision_counts = Counter(row["decision"] for row in assignments)
    assignment_major_counts = Counter(row["major"] for row in assignments)

    auto_files = count_files(auto_root)
    review_files = count_files(review_root)
    execution_files = count_files(execution_root)
    working_files = count_files(working_root)
    execution_dirs = count_dirs(execution_root)

    issues: list[dict[str, str]] = []
    target_counter: Counter[str] = Counter()
    final_presence = 0
    original_presence = 0

    for row in assignments:
        original_path = working_root / row["relative_path"]
        target_path = working_root / row["target_relative_path"]
        target_counter[row["target_relative_path"]] += 1
        if original_path.exists():
            original_presence += 1
            issues.append({
                "severity": "WARN",
                "type": "ORIGINAL_PATH_REMAINS",
                "relative_path": row["relative_path"],
                "detail": str(original_path),
            })
        if target_path.exists():
            final_presence += 1
        else:
            parent = target_path.parent
            stem = target_path.stem
            suffix = target_path.suffix
            dup_matches = list(parent.glob(f"{stem}__dup*{suffix}")) if parent.exists() else []
            if dup_matches:
                final_presence += 1
            else:
                issues.append({
                    "severity": "ERROR",
                    "type": "TARGET_NOT_FOUND",
                    "relative_path": row["relative_path"],
                    "detail": str(target_path),
                })

    duplicate_target_groups = sum(1 for count in target_counter.values() if count > 1)
    duplicate_target_rows = sum(count for count in target_counter.values() if count > 1)

    top_actual_rows: list[dict[str, str]] = []
    for decision_root in [auto_root, review_root]:
        if not decision_root.exists():
            continue
        decision = decision_root.name
        for major_dir in sorted([p for p in decision_root.iterdir() if p.is_dir()], key=lambda p: p.name):
            file_count = count_files(major_dir)
            top_actual_rows.append({
                "decision": decision,
                "major": major_dir.name,
                "file_count": str(file_count),
            })

    top_actual_rows.sort(key=lambda row: int(row["file_count"]), reverse=True)

    summary = {
        "timestamp": datetime.now().isoformat(),
        "mode": "AUDIT_READ_ONLY",
        "original_mutation": "none",
        "workspace": str(workspace),
        "working_root": str(working_root),
        "execution_root": str(execution_root),
        "assignment_csv": str(assignment_path),
        "assigned_count": assigned_count,
        "assignment_auto_count": decision_counts.get("AUTO", 0),
        "assignment_review_count": decision_counts.get("REVIEW", 0),
        "auto_files": auto_files,
        "review_files": review_files,
        "execution_files": execution_files,
        "working_files": working_files,
        "execution_dirs": execution_dirs,
        "original_path_remaining_count": original_presence,
        "target_presence_count": final_presence,
        "duplicate_target_groups": duplicate_target_groups,
        "duplicate_target_rows": duplicate_target_rows,
        "issue_count": len(issues),
        "error_count": sum(1 for issue in issues if issue["severity"] == "ERROR"),
        "warn_count": sum(1 for issue in issues if issue["severity"] == "WARN"),
    }
    summary_json.parent.mkdir(parents=True, exist_ok=True)
    summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    write_csv(issue_csv, issues, ["severity", "type", "relative_path", "detail"])

    md_lines = [
        "# STEP 10 Classification Audit",
        "",
        "## Summary",
        "",
        "| Item | Value |",
        "|---|---:|",
        f"| Assigned files | {assigned_count} |",
        f"| AUTO assignment files | {decision_counts.get('AUTO', 0)} |",
        f"| REVIEW assignment files | {decision_counts.get('REVIEW', 0)} |",
        f"| AUTO actual files | {auto_files} |",
        f"| REVIEW actual files | {review_files} |",
        f"| Execution actual files | {execution_files} |",
        f"| Working total files | {working_files} |",
        f"| Target presence verified | {final_presence} |",
        f"| Original relative paths remaining | {original_presence} |",
        f"| Duplicate target groups | {duplicate_target_groups} |",
        f"| Duplicate target rows | {duplicate_target_rows} |",
        f"| Issues | {len(issues)} |",
        f"| Errors | {summary['error_count']} |",
        f"| Warnings | {summary['warn_count']} |",
        "",
        "## Top Actual Buckets",
        "",
        "| Decision | Major | Files |",
        "|---|---|---:|",
    ]
    for row in top_actual_rows[:25]:
        md_lines.append(f"| {row['decision']} | {row['major']} | {row['file_count']} |")

    md_lines.extend([
        "",
        "## Assignment Major Counts",
        "",
        "| Major | Files |",
        "|---|---:|",
    ])
    for major, count in assignment_major_counts.most_common():
        md_lines.append(f"| {major} | {count} |")

    md_lines.extend([
        "",
        "## Files",
        "",
        f"- Assignment CSV: `{assignment_path}`",
        f"- Summary JSON: `{summary_json}`",
        f"- Issue CSV: `{issue_csv}`",
        f"- Run Log: `{run_log}`",
    ])
    report_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    log_lines = [
        "STEP 10 Classification Audit",
        f"Timestamp: {datetime.now().isoformat()}",
        "Mode: AUDIT_READ_ONLY",
        "OriginalMutation: none",
        f"AssignmentCsv: {assignment_path}",
        f"ReportMd: {report_md}",
        f"SummaryJson: {summary_json}",
        f"IssueCsv: {issue_csv}",
        f"AssignedCount: {assigned_count}",
        f"ExecutionFiles: {execution_files}",
        f"OriginalPathRemainingCount: {original_presence}",
        f"TargetPresenceCount: {final_presence}",
        f"IssueCount: {len(issues)}",
        f"ErrorCount: {summary['error_count']}",
        f"WarnCount: {summary['warn_count']}",
    ]
    run_log.parent.mkdir(parents=True, exist_ok=True)
    run_log.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    print(f"Report MD: {report_md}")
    print(f"Summary JSON: {summary_json}")
    print(f"Issue CSV: {issue_csv}")
    print(f"Run Log: {run_log}")
    print(f"Assigned: {assigned_count}")
    print(f"Execution Files: {execution_files}")
    print(f"Issues: {len(issues)}")
    print(f"Errors: {summary['error_count']}")
    return 0 if summary["error_count"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())

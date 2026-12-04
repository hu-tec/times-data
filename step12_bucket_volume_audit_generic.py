#!/usr/bin/env python3
"""
Audit bucket volume balance for a generic 3-level folder tree.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class BucketRow:
    level: str
    path: str
    file_count: int
    flag: str


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def count_files(root: Path) -> int:
    total = 0
    for _, _, filenames in os.walk(root):
        total += len(filenames)
    return total


def direct_file_count(root: Path) -> int:
    return len([p for p in root.iterdir() if p.is_file()]) if root.exists() else 0


def classify_flag(level: str, count: int, thresholds: dict[str, tuple[int, int, int]]) -> str:
    too_large, too_small, small = thresholds[level]
    if level == "subminor" and count == 0:
        return "EMPTY"
    if count >= too_large:
        return "TOO_LARGE"
    if count <= too_small:
        return "TOO_SMALL"
    if count <= small:
        return "SMALL"
    return "OK"


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit bucket volume balance for a generic 3-level tree.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--root", required=True)
    parser.add_argument("--report-prefix", default="bucket_volume_audit_generic")
    parser.add_argument("--major-too-large", type=int, default=1500)
    parser.add_argument("--major-too-small", type=int, default=10)
    parser.add_argument("--major-small", type=int, default=30)
    parser.add_argument("--middle-too-large", type=int, default=700)
    parser.add_argument("--middle-too-small", type=int, default=5)
    parser.add_argument("--middle-small", type=int, default=20)
    parser.add_argument("--subminor-too-large", type=int, default=500)
    parser.add_argument("--subminor-too-small", type=int, default=3)
    parser.add_argument("--subminor-small", type=int, default=10)
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    root = Path(args.root).resolve()
    reports_dir = workspace / "Sort_Complete" / "_System" / "Reports"
    logs_dir = workspace / "Sort_Complete" / "_System" / "Logs"
    timestamp = now_stamp()

    thresholds = {
        "major": (args.major_too_large, args.major_too_small, args.major_small),
        "middle": (args.middle_too_large, args.middle_too_small, args.middle_small),
        "subminor": (args.subminor_too_large, args.subminor_too_small, args.subminor_small),
    }

    rows: list[BucketRow] = []
    for major_dir in sorted([p for p in root.iterdir() if p.is_dir()], key=lambda p: p.name):
        major_count = count_files(major_dir)
        rows.append(BucketRow("major", major_dir.name, major_count, classify_flag("major", major_count, thresholds)))
        for middle_dir in sorted([p for p in major_dir.iterdir() if p.is_dir()], key=lambda p: p.name):
            middle_path = f"{major_dir.name} > {middle_dir.name}"
            middle_count = count_files(middle_dir)
            rows.append(BucketRow("middle", middle_path, middle_count, classify_flag("middle", middle_count, thresholds)))
            for sub_dir in sorted([p for p in middle_dir.iterdir() if p.is_dir()], key=lambda p: p.name):
                sub_path = f"{major_dir.name} > {middle_dir.name} > {sub_dir.name}"
                sub_count = direct_file_count(sub_dir)
                rows.append(BucketRow("subminor", sub_path, sub_count, classify_flag("subminor", sub_count, thresholds)))

    csv_rows = [{"level": row.level, "path": row.path, "file_count": str(row.file_count), "flag": row.flag} for row in rows]
    volume_csv = reports_dir / f"{args.report_prefix}_{timestamp}.csv"
    summary_json = reports_dir / f"{args.report_prefix}_{timestamp}.json"
    run_log = logs_dir / f"step12_generic_bucket_audit_{args.report_prefix}_{timestamp}.log"
    write_csv(volume_csv, csv_rows, ["level", "path", "file_count", "flag"])

    summary = {
        "timestamp": datetime.now().isoformat(),
        "mode": "BUCKET_VOLUME_AUDIT",
        "original_mutation": "none",
        "root": str(root),
        "total_files": count_files(root),
        "major_count": sum(1 for row in rows if row.level == "major"),
        "middle_count": sum(1 for row in rows if row.level == "middle"),
        "subminor_count": sum(1 for row in rows if row.level == "subminor"),
        "flagged_count": sum(1 for row in rows if row.flag != "OK"),
        "too_large_count": sum(1 for row in rows if row.flag == "TOO_LARGE"),
        "too_small_or_small_count": sum(1 for row in rows if row.flag in {"TOO_SMALL", "SMALL"}),
        "empty_count": sum(1 for row in rows if row.flag == "EMPTY"),
    }
    summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    run_log.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Volume CSV: {volume_csv}")
    print(f"Summary JSON: {summary_json}")
    print(f"Run Log: {run_log}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

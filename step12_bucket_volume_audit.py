#!/usr/bin/env python3
"""
Audit folder volume balance for Proposal 4 merged classification.

This script is read-only for classified files. It writes reports and logs.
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


def classify_flag(level: str, count: int) -> str:
    if level == "major":
        if count >= 1500:
            return "TOO_LARGE"
        if count <= 10:
            return "TOO_SMALL"
        if count <= 30:
            return "SMALL"
        return "OK"
    if level == "middle":
        if count >= 700:
            return "TOO_LARGE"
        if count <= 5:
            return "TOO_SMALL"
        if count <= 20:
            return "SMALL"
        return "OK"
    if level == "subminor":
        if count >= 500:
            return "TOO_LARGE"
        if count == 0:
            return "EMPTY"
        if count <= 3:
            return "TOO_SMALL"
        if count <= 10:
            return "SMALL"
        return "OK"
    return "OK"


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit bucket volume balance for Proposal 4 merged folders.")
    parser.add_argument("--workspace", default=".")
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    merged_root = workspace / "Sort_Complete" / "_Working" / "제안4_통합"
    report_dir = workspace / "Sort_Complete" / "_System" / "Reports"
    log_dir = workspace / "Sort_Complete" / "_System" / "Logs"
    timestamp = now_stamp()

    rows: list[BucketRow] = []
    for major_dir in sorted([p for p in merged_root.iterdir() if p.is_dir()], key=lambda p: p.name):
        major_path = major_dir.name
        major_count = count_files(major_dir)
        rows.append(BucketRow("major", major_path, major_count, classify_flag("major", major_count)))
        for middle_dir in sorted([p for p in major_dir.iterdir() if p.is_dir()], key=lambda p: p.name):
            middle_path = f"{major_dir.name} > {middle_dir.name}"
            middle_count = count_files(middle_dir)
            rows.append(BucketRow("middle", middle_path, middle_count, classify_flag("middle", middle_count)))
            for sub_dir in sorted([p for p in middle_dir.iterdir() if p.is_dir()], key=lambda p: p.name):
                sub_path = f"{major_dir.name} > {middle_dir.name} > {sub_dir.name}"
                sub_count = direct_file_count(sub_dir)
                rows.append(BucketRow("subminor", sub_path, sub_count, classify_flag("subminor", sub_count)))

    csv_rows = [
        {"level": row.level, "path": row.path, "file_count": str(row.file_count), "flag": row.flag}
        for row in rows
    ]
    volume_csv = report_dir / f"step12_bucket_volume_audit_{timestamp}.csv"
    report_md = report_dir / f"step12_bucket_volume_audit_{timestamp}.md"
    summary_json = report_dir / f"step12_bucket_volume_audit_{timestamp}.json"
    run_log = log_dir / f"step12_bucket_volume_audit_{timestamp}.log"
    write_csv(volume_csv, csv_rows, ["level", "path", "file_count", "flag"])

    total_files = count_files(merged_root)
    majors = [row for row in rows if row.level == "major"]
    middles = [row for row in rows if row.level == "middle"]
    subs = [row for row in rows if row.level == "subminor"]
    flagged = [row for row in rows if row.flag != "OK"]
    too_large = [row for row in rows if row.flag == "TOO_LARGE"]
    too_small = [row for row in rows if row.flag in {"TOO_SMALL", "SMALL"}]
    empty = [row for row in rows if row.flag == "EMPTY"]

    summary = {
        "timestamp": datetime.now().isoformat(),
        "mode": "BUCKET_VOLUME_AUDIT",
        "original_mutation": "none",
        "merged_root": str(merged_root),
        "total_files": total_files,
        "major_count": len(majors),
        "middle_count": len(middles),
        "subminor_count": len(subs),
        "flagged_count": len(flagged),
        "too_large_count": len(too_large),
        "too_small_or_small_count": len(too_small),
        "empty_count": len(empty),
    }
    summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# STEP 12 Bucket Volume Audit",
        "",
        "## Summary",
        "",
        "| Item | Value |",
        "|---|---:|",
        f"| Total files | {total_files} |",
        f"| Major buckets | {len(majors)} |",
        f"| Middle buckets | {len(middles)} |",
        f"| Subminor buckets | {len(subs)} |",
        f"| Flagged buckets | {len(flagged)} |",
        f"| Too large buckets | {len(too_large)} |",
        f"| Too small/small buckets | {len(too_small)} |",
        f"| Empty buckets | {len(empty)} |",
        "",
        "## Too Large",
        "",
        "| Level | Path | Files |",
        "|---|---|---:|",
    ]
    for row in sorted(too_large, key=lambda item: item.file_count, reverse=True)[:40]:
        md.append(f"| {row.level} | {row.path} | {row.file_count} |")

    md.extend([
        "",
        "## Too Small Or Small",
        "",
        "| Level | Path | Files |",
        "|---|---|---:|",
    ])
    for row in sorted(too_small, key=lambda item: (item.file_count, item.path))[:80]:
        md.append(f"| {row.level} | {row.path} | {row.file_count} |")

    report_md.write_text("\n".join(md) + "\n", encoding="utf-8")

    log_lines = [
        "STEP 12 Bucket Volume Audit",
        f"Timestamp: {datetime.now().isoformat()}",
        "Mode: BUCKET_VOLUME_AUDIT",
        "OriginalMutation: none",
        f"MergedRoot: {merged_root}",
        f"ReportMd: {report_md}",
        f"VolumeCsv: {volume_csv}",
        f"SummaryJson: {summary_json}",
        f"TotalFiles: {total_files}",
        f"FlaggedCount: {len(flagged)}",
        f"TooLargeCount: {len(too_large)}",
        f"TooSmallOrSmallCount: {len(too_small)}",
        f"EmptyCount: {len(empty)}",
    ]
    run_log.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    print(f"Report MD: {report_md}")
    print(f"Volume CSV: {volume_csv}")
    print(f"Summary JSON: {summary_json}")
    print(f"Run Log: {run_log}")
    print(f"Flagged Buckets: {len(flagged)}")
    print(f"Too Large: {len(too_large)}")
    print(f"Too Small/Small: {len(too_small)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Flatten middle folders that contain exactly one remaining subminor folder.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from datetime import datetime
from pathlib import Path


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def unique_target_path(target: Path) -> tuple[Path, bool]:
    if not target.exists():
        return target, False
    parent = target.parent
    stem = target.stem
    suffix = target.suffix
    counter = 1
    while True:
        candidate = parent / f"{stem}__dup{counter}{suffix}"
        if not candidate.exists():
            return candidate, True
        counter += 1


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Flatten middle folders that have exactly one subminor.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--root", required=True)
    parser.add_argument("--report-prefix", default="flatten_single_subminor")
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    root = Path(args.root).resolve()
    output_dir = workspace / "Sort_Complete" / "08_AutoReview"
    log_dir = workspace / "Sort_Complete" / "_System" / "Logs"
    timestamp = now_stamp()

    move_rows: list[dict[str, str]] = []
    moved_count = 0
    collision_count = 0
    removed_subminor_count = 0
    affected_middle_count = 0

    for major_dir in [p for p in root.iterdir() if p.is_dir()]:
        for middle_dir in [p for p in major_dir.iterdir() if p.is_dir()]:
            subminors = [p for p in middle_dir.iterdir() if p.is_dir()]
            if len(subminors) != 1:
                continue
            subminor_dir = subminors[0]
            files = [p for p in subminor_dir.iterdir() if p.is_file()]
            if not files:
                continue
            affected_middle_count += 1
            for file_path in files:
                target = middle_dir / file_path.name
                final_target, collided = unique_target_path(target)
                if collided:
                    collision_count += 1
                shutil.move(str(file_path), str(final_target))
                moved_count += 1
                move_rows.append({
                    "status": "MOVED",
                    "major": major_dir.name,
                    "middle": middle_dir.name,
                    "removed_subminor": subminor_dir.name,
                    "source_absolute_path": str(file_path),
                    "target_absolute_path": str(final_target),
                })
            if not any(subminor_dir.iterdir()):
                subminor_dir.rmdir()
                removed_subminor_count += 1

    move_log_csv = output_dir / f"{args.report_prefix}_{timestamp}.csv"
    checkpoint_json = output_dir / f"{args.report_prefix}_{timestamp}.json"
    run_log = log_dir / f"step16_generic_flatten_single_subminor_{timestamp}.log"

    write_csv(move_log_csv, move_rows, ["status", "major", "middle", "removed_subminor", "source_absolute_path", "target_absolute_path"])
    summary = {
        "timestamp": datetime.now().isoformat(),
        "mode": "EXECUTE_FLATTEN_SINGLE_SUBMINOR",
        "original_mutation": "none",
        "root": str(root),
        "moved_count": moved_count,
        "collision_count": collision_count,
        "removed_subminor_count": removed_subminor_count,
        "affected_middle_count": affected_middle_count,
        "move_log_csv": str(move_log_csv),
    }
    checkpoint_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    run_log.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Move Log CSV: {move_log_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Moved: {moved_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

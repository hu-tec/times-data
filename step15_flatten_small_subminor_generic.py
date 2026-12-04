#!/usr/bin/env python3
"""
Flatten subminor folders whose direct file count is below a threshold.

Moves files from subminor to middle, then removes emptied subminor folders.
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
    parser = argparse.ArgumentParser(description="Flatten small subminor folders into their middle folder.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--root", required=True)
    parser.add_argument("--max-files", type=int, default=4)
    parser.add_argument("--report-prefix", default="flatten_small_subminor")
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    root = Path(args.root).resolve()
    output_dir = workspace / "Sort_Complete" / "08_AutoReview"
    log_dir = workspace / "Sort_Complete" / "_System" / "Logs"
    timestamp = now_stamp()

    action_rows: list[dict[str, str]] = []
    moved_count = 0
    collision_count = 0
    removed_subminor_count = 0

    for major_dir in [p for p in root.iterdir() if p.is_dir()]:
        for middle_dir in [p for p in major_dir.iterdir() if p.is_dir()]:
            for subminor_dir in [p for p in middle_dir.iterdir() if p.is_dir()]:
                direct_files = [p for p in subminor_dir.iterdir() if p.is_file()]
                if len(direct_files) == 0 or len(direct_files) > args.max_files:
                    continue
                for file_path in direct_files:
                    target = middle_dir / file_path.name
                    final_target, collided = unique_target_path(target)
                    if collided:
                        collision_count += 1
                    shutil.move(str(file_path), str(final_target))
                    moved_count += 1
                    action_rows.append({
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

    action_csv = output_dir / f"{args.report_prefix}_{timestamp}.csv"
    checkpoint_json = output_dir / f"{args.report_prefix}_{timestamp}.json"
    run_log = log_dir / f"step15_generic_flatten_small_subminor_{timestamp}.log"

    write_csv(action_csv, action_rows, ["status", "major", "middle", "removed_subminor", "source_absolute_path", "target_absolute_path"])
    summary = {
        "timestamp": datetime.now().isoformat(),
        "mode": "EXECUTE_FLATTEN_SMALL_SUBMINOR",
        "original_mutation": "none",
        "root": str(root),
        "max_files": args.max_files,
        "moved_count": moved_count,
        "collision_count": collision_count,
        "removed_subminor_count": removed_subminor_count,
        "action_csv": str(action_csv),
    }
    checkpoint_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    run_log.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Action CSV: {action_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Moved: {moved_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

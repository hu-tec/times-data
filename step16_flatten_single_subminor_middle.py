#!/usr/bin/env python3
"""
Flatten middle folders that contain exactly one remaining subminor folder.

Moves files from that sole subminor directly into the middle folder, then removes
the emptied subminor directory. Operates only inside Sort_Complete/_Working/제안4_통합.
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
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    merged_root = workspace / "Sort_Complete" / "_Working" / "제안4_통합"
    output_dir = workspace / "Sort_Complete" / "08_AutoReview"
    log_dir = workspace / "Sort_Complete" / "_System" / "Logs"
    timestamp = now_stamp()

    move_rows: list[dict[str, str]] = []
    moved_count = 0
    collision_count = 0
    removed_subminor_count = 0
    affected_middle_count = 0

    middle_dirs = []
    for major_dir in [p for p in merged_root.iterdir() if p.is_dir()]:
        for middle_dir in [p for p in major_dir.iterdir() if p.is_dir()]:
            middle_dirs.append((major_dir, middle_dir))

    for major_dir, middle_dir in middle_dirs:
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

    move_log_csv = output_dir / f"proposal4_flatten_single_subminor_log_{timestamp}.csv"
    checkpoint_json = output_dir / f"proposal4_flatten_single_subminor_checkpoint_{timestamp}.json"
    run_log = log_dir / f"step16_flatten_single_subminor_{timestamp}.log"

    write_csv(
        move_log_csv,
        move_rows,
        ["status", "major", "middle", "removed_subminor", "source_absolute_path", "target_absolute_path"],
    )

    checkpoint = {
        "timestamp": datetime.now().isoformat(),
        "mode": "EXECUTE_FLATTEN_SINGLE_SUBMINOR",
        "original_mutation": "none",
        "merged_root": str(merged_root),
        "move_log_csv": str(move_log_csv),
        "moved_count": moved_count,
        "collision_count": collision_count,
        "removed_subminor_count": removed_subminor_count,
        "affected_middle_count": affected_middle_count,
    }
    checkpoint_json.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")

    run_log.write_text(
        "\n".join([
            "STEP 16 Flatten Single Subminor Middle",
            f"Timestamp: {datetime.now().isoformat()}",
            "Mode: EXECUTE_FLATTEN_SINGLE_SUBMINOR",
            "OriginalMutation: none",
            f"MergedRoot: {merged_root}",
            f"MoveLogCsv: {move_log_csv}",
            f"CheckpointJson: {checkpoint_json}",
            f"MovedCount: {moved_count}",
            f"CollisionCount: {collision_count}",
            f"RemovedSubminorCount: {removed_subminor_count}",
            f"AffectedMiddleCount: {affected_middle_count}",
        ]) + "\n",
        encoding="utf-8",
    )

    print(f"Move Log CSV: {move_log_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Moved: {moved_count}")
    print(f"Removed Subminor Folders: {removed_subminor_count}")
    print(f"Affected Middle Folders: {affected_middle_count}")
    print(f"Collisions: {collision_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

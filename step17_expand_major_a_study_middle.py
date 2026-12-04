#!/usr/bin/env python3
"""
Expand A.공부연구 middle folders from one bucket into three clearer buckets.

Moves only inside Sort_Complete/_Working/제안4_통합:
- A.공부연구/01.대학원/01.논문자료 -> A.공부연구/01.대학원-논문연구/01.논문자료
- A.공부연구/01.대학원/02.수업자료 -> A.공부연구/02.대학원-수업과제/01.수업자료
- Direct files under A.공부연구/01.대학원 -> A.공부연구/03.대학원-학사행정

Then removes the old 01.대학원 folder if it becomes empty.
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


def count_files(root: Path) -> int:
    return sum(1 for path in root.rglob("*") if path.is_file())


def move_tree_contents(
    source_dir: Path,
    target_dir: Path,
    move_rows: list[dict[str, str]],
    move_type: str,
) -> tuple[int, int]:
    moved_count = 0
    collision_count = 0
    if not source_dir.exists():
        return moved_count, collision_count

    target_dir.mkdir(parents=True, exist_ok=True)
    for file_path in source_dir.rglob("*"):
        if not file_path.is_file():
            continue
        relative_tail = file_path.relative_to(source_dir)
        target = target_dir / relative_tail
        target.parent.mkdir(parents=True, exist_ok=True)
        final_target, collided = unique_target_path(target)
        if collided:
            collision_count += 1
        shutil.move(str(file_path), str(final_target))
        moved_count += 1
        move_rows.append({
            "move_type": move_type,
            "source_absolute_path": str(file_path),
            "target_absolute_path": str(final_target),
            "source_relative_path": str(file_path),
            "target_relative_path": str(final_target),
        })
    return moved_count, collision_count


def remove_empty_dirs_deepest_first(root: Path) -> int:
    removed_count = 0
    dirs = sorted([path for path in root.rglob("*") if path.is_dir()], key=lambda p: len(p.parts), reverse=True)
    for dir_path in dirs:
        try:
            next(dir_path.iterdir())
        except StopIteration:
            dir_path.rmdir()
            removed_count += 1
    return removed_count


def main() -> int:
    parser = argparse.ArgumentParser(description="Expand A.공부연구 into three middle folders.")
    parser.add_argument("--workspace", default=".")
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    merged_root = workspace / "Sort_Complete" / "_Working" / "제안4_통합"
    output_dir = workspace / "Sort_Complete" / "08_AutoReview"
    log_dir = workspace / "Sort_Complete" / "_System" / "Logs"
    timestamp = now_stamp()

    major_dir = merged_root / "A.공부연구"
    old_middle_dir = major_dir / "01.대학원"
    paper_source = old_middle_dir / "01.논문자료"
    class_source = old_middle_dir / "02.수업자료"

    paper_target = major_dir / "01.대학원-논문연구" / "01.논문자료"
    class_target = major_dir / "02.대학원-수업과제" / "01.수업자료"
    admin_target = major_dir / "03.대학원-학사행정"

    before_total = count_files(merged_root)
    move_rows: list[dict[str, str]] = []
    moved_count = 0
    collision_count = 0

    moved, collided = move_tree_contents(paper_source, paper_target, move_rows, "MOVE_PAPER_SUBMINOR")
    moved_count += moved
    collision_count += collided

    moved, collided = move_tree_contents(class_source, class_target, move_rows, "MOVE_CLASS_SUBMINOR")
    moved_count += moved
    collision_count += collided

    direct_files = [path for path in old_middle_dir.iterdir() if path.is_file()] if old_middle_dir.exists() else []
    admin_target.mkdir(parents=True, exist_ok=True)
    for file_path in direct_files:
        target = admin_target / file_path.name
        final_target, collided = unique_target_path(target)
        if collided:
            collision_count += 1
        shutil.move(str(file_path), str(final_target))
        moved_count += 1
        move_rows.append({
            "move_type": "MOVE_ADMIN_DIRECT_FILE",
            "source_absolute_path": str(file_path),
            "target_absolute_path": str(final_target),
            "source_relative_path": str(file_path),
            "target_relative_path": str(final_target),
        })

    removed_empty_dirs = 0
    if old_middle_dir.exists():
        removed_empty_dirs += remove_empty_dirs_deepest_first(old_middle_dir)
        try:
            next(old_middle_dir.iterdir())
        except StopIteration:
            old_middle_dir.rmdir()
            removed_empty_dirs += 1

    after_total = count_files(merged_root)

    move_log_csv = output_dir / f"proposal4_expand_major_a_log_{timestamp}.csv"
    checkpoint_json = output_dir / f"proposal4_expand_major_a_checkpoint_{timestamp}.json"
    run_log = log_dir / f"step17_expand_major_a_{timestamp}.log"

    write_csv(
        move_log_csv,
        move_rows,
        [
            "move_type",
            "source_absolute_path",
            "target_absolute_path",
            "source_relative_path",
            "target_relative_path",
        ],
    )

    checkpoint = {
        "timestamp": datetime.now().isoformat(),
        "mode": "EXECUTE_EXPAND_MAJOR_A",
        "original_mutation": "none",
        "merged_root": str(merged_root),
        "move_log_csv": str(move_log_csv),
        "before_total_files": before_total,
        "after_total_files": after_total,
        "moved_count": moved_count,
        "collision_count": collision_count,
        "removed_empty_dirs": removed_empty_dirs,
        "new_middle_dirs": [
            str(major_dir / "01.대학원-논문연구"),
            str(major_dir / "02.대학원-수업과제"),
            str(major_dir / "03.대학원-학사행정"),
        ],
    }
    checkpoint_json.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")

    run_log.write_text(
        "\n".join([
            "STEP 17 Expand Major A Middle Folders",
            f"Timestamp: {datetime.now().isoformat()}",
            "Mode: EXECUTE_EXPAND_MAJOR_A",
            "OriginalMutation: none",
            f"MergedRoot: {merged_root}",
            f"MoveLogCsv: {move_log_csv}",
            f"CheckpointJson: {checkpoint_json}",
            f"BeforeTotalFiles: {before_total}",
            f"AfterTotalFiles: {after_total}",
            f"MovedCount: {moved_count}",
            f"CollisionCount: {collision_count}",
            f"RemovedEmptyDirs: {removed_empty_dirs}",
        ]) + "\n",
        encoding="utf-8",
    )

    print(f"Move Log CSV: {move_log_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Moved: {moved_count}")
    print(f"Collisions: {collision_count}")
    print(f"BeforeTotalFiles: {before_total}")
    print(f"AfterTotalFiles: {after_total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Finalize Proposal 4 merged folders.

1. Reclassify the remaining 85 personal/family/travel edge cases.
2. Remove subminor folders with fewer than 5 direct files by moving those files
   up to the middle folder, leaving them there.

This script only moves files and removes emptied subminor folders inside
Sort_Complete/_Working/제안4_통합.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def safe_under(path: Path, root: Path) -> Path:
    resolved = path.resolve()
    root_resolved = root.resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise ValueError(f"Path escapes root: {resolved}")
    return resolved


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


def contains(text: str, pattern: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def choose_personal_target(relative_path: str) -> tuple[str, str, str, str]:
    path = relative_path
    if contains(path, r"보험|보험증서|보험 득실"):
        return ("B.가족", "02.가족행정", "01.보험증빙", "personal85_to_family_insurance")
    if contains(path, r"제니|jenny|학생|재학증명|성적표|school|student|학년|출생증명"):
        return ("C.자녀", "01.학교학습", "03.학교행정", "personal85_to_child_school_admin")
    if contains(path, r"비자|visa|몰타|rental|invoice|숙박|refund|여행일정|피렌체|travel|입학|registration"):
        return ("D.개인취미여행", "02.여행", "02.여행자료", "personal85_to_personal_travel")
    if contains(path, r"통장|은행|증권|카드|집계약서|계약서|지불|세금|면허증"):
        return ("B.가족", "02.가족행정", "02.계약행정", "personal85_to_family_admin")
    return ("D.개인취미여행", "02.여행", "02.여행자료", "personal85_keep_travel")


def count_files(root: Path) -> int:
    return sum(1 for _ in root.rglob("*") if _.is_file())


def main() -> int:
    parser = argparse.ArgumentParser(description="Finalize personal edge cases and flatten tiny subminor folders.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--issue-csv", required=True)
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    merged_root = workspace / "Sort_Complete" / "_Working" / "제안4_통합"
    output_dir = workspace / "Sort_Complete" / "08_AutoReview"
    log_dir = workspace / "Sort_Complete" / "_System" / "Logs"
    timestamp = now_stamp()

    issue_rows = load_rows(Path(args.issue_csv).resolve())
    before_total = count_files(merged_root)

    action_rows: list[dict[str, str]] = []
    personal_move_count = 0
    flatten_move_count = 0
    deleted_subminor_count = 0
    collision_count = 0
    missing_count = 0
    rule_counts: Counter[str] = Counter()

    for row in issue_rows:
        source = safe_under(Path(row["current_absolute_path"]), merged_root)
        if not source.exists():
            missing_count += 1
            action_rows.append({
                "action_type": "PERSONAL85_MISSING",
                "relative_path": row["relative_path"],
                "source_absolute_path": str(source),
                "from_major": row["current_major"],
                "from_middle": row["current_middle"],
                "from_subminor": row["current_subminor"],
                "to_major": "",
                "to_middle": "",
                "to_subminor": "",
                "target_absolute_path": "",
                "rule_name": "missing_source",
            })
            continue
        to_major, to_middle, to_subminor, rule_name = choose_personal_target(row["relative_path"])
        target = safe_under(merged_root / to_major / to_middle / to_subminor / source.name, merged_root)
        if source != target:
            final_target, collided = unique_target_path(target)
            if collided:
                collision_count += 1
            final_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(final_target))
            personal_move_count += 1
            rule_counts[rule_name] += 1
            action_rows.append({
                "action_type": "PERSONAL85_MOVED",
                "relative_path": row["relative_path"],
                "source_absolute_path": str(source),
                "from_major": row["current_major"],
                "from_middle": row["current_middle"],
                "from_subminor": row["current_subminor"],
                "to_major": to_major,
                "to_middle": to_middle,
                "to_subminor": to_subminor,
                "target_absolute_path": str(final_target),
                "rule_name": rule_name,
            })

    subminor_dirs = []
    for major_dir in [p for p in merged_root.iterdir() if p.is_dir()]:
        for middle_dir in [p for p in major_dir.iterdir() if p.is_dir()]:
            for subminor_dir in [p for p in middle_dir.iterdir() if p.is_dir()]:
                subminor_dirs.append(subminor_dir)

    for subminor_dir in subminor_dirs:
        direct_files = [p for p in subminor_dir.iterdir() if p.is_file()]
        if len(direct_files) == 0 or len(direct_files) >= 5:
            continue
        middle_dir = subminor_dir.parent
        major_dir = middle_dir.parent
        for file_path in direct_files:
            target = safe_under(middle_dir / file_path.name, merged_root)
            final_target, collided = unique_target_path(target)
            if collided:
                collision_count += 1
            shutil.move(str(file_path), str(final_target))
            flatten_move_count += 1
            action_rows.append({
                "action_type": "FLATTEN_SMALL_SUBMINOR",
                "relative_path": str(file_path.relative_to(merged_root)).replace("/", "\\"),
                "source_absolute_path": str(file_path),
                "from_major": major_dir.name,
                "from_middle": middle_dir.name,
                "from_subminor": subminor_dir.name,
                "to_major": major_dir.name,
                "to_middle": middle_dir.name,
                "to_subminor": "",
                "target_absolute_path": str(final_target),
                "rule_name": f"subminor_lt5_to_middle:{len(direct_files)}",
            })
        if not any(subminor_dir.iterdir()):
            subminor_dir.rmdir()
            deleted_subminor_count += 1

    after_total = count_files(merged_root)

    action_log_csv = output_dir / f"proposal4_finalize_small_subminor_log_{timestamp}.csv"
    checkpoint_json = output_dir / f"proposal4_finalize_small_subminor_checkpoint_{timestamp}.json"
    run_log = log_dir / f"step15_finalize_small_subminor_{timestamp}.log"

    write_csv(
        action_log_csv,
        action_rows,
        [
            "action_type",
            "relative_path",
            "source_absolute_path",
            "from_major",
            "from_middle",
            "from_subminor",
            "to_major",
            "to_middle",
            "to_subminor",
            "target_absolute_path",
            "rule_name",
        ],
    )

    checkpoint = {
        "timestamp": datetime.now().isoformat(),
        "mode": "EXECUTE_FINALIZE_SMALL_SUBMINOR",
        "original_mutation": "none",
        "merged_root": str(merged_root),
        "issue_csv": str(Path(args.issue_csv).resolve()),
        "action_log_csv": str(action_log_csv),
        "before_total_files": before_total,
        "after_total_files": after_total,
        "personal_move_count": personal_move_count,
        "flatten_move_count": flatten_move_count,
        "deleted_subminor_count": deleted_subminor_count,
        "collision_count": collision_count,
        "missing_count": missing_count,
        "rule_counts": dict(rule_counts),
    }
    checkpoint_json.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")

    log_lines = [
        "STEP 15 Finalize Small Subminor And Personal85",
        f"Timestamp: {datetime.now().isoformat()}",
        "Mode: EXECUTE_FINALIZE_SMALL_SUBMINOR",
        "OriginalMutation: none",
        f"MergedRoot: {merged_root}",
        f"IssueCsv: {Path(args.issue_csv).resolve()}",
        f"ActionLogCsv: {action_log_csv}",
        f"CheckpointJson: {checkpoint_json}",
        f"BeforeTotalFiles: {before_total}",
        f"AfterTotalFiles: {after_total}",
        f"PersonalMoveCount: {personal_move_count}",
        f"FlattenMoveCount: {flatten_move_count}",
        f"DeletedSubminorCount: {deleted_subminor_count}",
        f"CollisionCount: {collision_count}",
        f"MissingCount: {missing_count}",
        "RuleCounts:",
    ]
    for rule_name, count in rule_counts.most_common():
        log_lines.append(f"  {rule_name}: {count}")
    run_log.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    print(f"Action Log CSV: {action_log_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Before Total Files: {before_total}")
    print(f"After Total Files: {after_total}")
    print(f"Personal Moves: {personal_move_count}")
    print(f"Flatten Moves: {flatten_move_count}")
    print(f"Deleted Subminor Folders: {deleted_subminor_count}")
    print(f"Missing: {missing_count}")
    print(f"Collisions: {collision_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

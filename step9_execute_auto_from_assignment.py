#!/usr/bin/env python3
"""
Move selected assignments into Sort_Complete/_Working/제안4_실행.

The script only moves working-copy files inside Sort_Complete/_Working. It never
touches the original source folders outside Sort_Complete.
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


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def safe_resolve_under(path: Path, root: Path) -> Path:
    resolved = path.resolve()
    root_resolved = root.resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise ValueError(f"Path escapes working root: {resolved}")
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


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute selected moves from a Proposal 4 assignment CSV.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--assignment", required=True)
    parser.add_argument("--decision", default="AUTO", choices=["AUTO", "REVIEW"])
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    sort_root = workspace / "Sort_Complete"
    working_root = sort_root / "_Working"
    output_dir = sort_root / "08_AutoReview"
    log_dir = sort_root / "_System" / "Logs"
    timestamp = now_stamp()

    assignment_path = Path(args.assignment).resolve()
    decision_lower = args.decision.lower()
    move_log_csv = output_dir / f"proposal4_{decision_lower}_move_log_{timestamp}.csv"
    checkpoint_json = output_dir / f"proposal4_{decision_lower}_execute_checkpoint_{timestamp}.json"
    run_log = log_dir / f"step9_proposal4_{decision_lower}_execute_{timestamp}.log"

    rows = load_rows(assignment_path)
    selected_rows = [row for row in rows if row.get("decision") == args.decision]

    move_rows: list[dict[str, str]] = []
    moved_count = 0
    missing_count = 0
    skipped_existing_target = 0
    collision_count = 0
    total_bytes = 0

    working_root_resolved = working_root.resolve()

    for row in selected_rows:
        source = safe_resolve_under(working_root / row["relative_path"], working_root_resolved)
        target = safe_resolve_under(working_root / row["target_relative_path"], working_root_resolved)

        if not source.exists():
            missing_count += 1
            move_rows.append({
                "status": "MISSING",
                "source_relative_path": row["relative_path"],
                "source_absolute_path": str(source),
                "target_absolute_path": str(target),
                "final_target_absolute_path": "",
                "decision": row["decision"],
                "confidence": row["confidence"],
                "major": row["major"],
                "middle": row["middle"],
                "subminor": row["subminor"],
                "source_size_bytes": row["source_size_bytes"],
            })
            continue

        if source == target:
            skipped_existing_target += 1
            move_rows.append({
                "status": "ALREADY_IN_TARGET",
                "source_relative_path": row["relative_path"],
                "source_absolute_path": str(source),
                "target_absolute_path": str(target),
                "final_target_absolute_path": str(target),
                "decision": row["decision"],
                "confidence": row["confidence"],
                "major": row["major"],
                "middle": row["middle"],
                "subminor": row["subminor"],
                "source_size_bytes": row["source_size_bytes"],
            })
            continue

        final_target, collided = unique_target_path(target)
        if collided:
            collision_count += 1
        final_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(final_target))
        moved_count += 1
        total_bytes += int(row.get("source_size_bytes", "0") or "0")
        move_rows.append({
            "status": "MOVED",
            "source_relative_path": row["relative_path"],
            "source_absolute_path": str(source),
            "target_absolute_path": str(target),
            "final_target_absolute_path": str(final_target),
            "decision": row["decision"],
            "confidence": row["confidence"],
            "major": row["major"],
            "middle": row["middle"],
            "subminor": row["subminor"],
            "source_size_bytes": row["source_size_bytes"],
        })

    fieldnames = [
        "status",
        "source_relative_path",
        "source_absolute_path",
        "target_absolute_path",
        "final_target_absolute_path",
        "decision",
        "confidence",
        "major",
        "middle",
        "subminor",
        "source_size_bytes",
    ]
    write_csv(move_log_csv, move_rows, fieldnames)

    checkpoint = {
        "timestamp": datetime.now().isoformat(),
        "mode": f"EXECUTE_{args.decision}_ONLY",
        "original_mutation": "none",
        "workspace": str(workspace),
        "working_root": str(working_root),
        "assignment_csv": str(assignment_path),
        "move_log_csv": str(move_log_csv),
        "selected_decision": args.decision,
        "selected_rows": len(selected_rows),
        "moved_count": moved_count,
        "missing_count": missing_count,
        "already_in_target_count": skipped_existing_target,
        "collision_count": collision_count,
        "moved_bytes": total_bytes,
    }
    checkpoint_json.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        f"STEP 9 Proposal 4 {args.decision} Execute",
        f"Timestamp: {datetime.now().isoformat()}",
        f"Mode: EXECUTE_{args.decision}_ONLY",
        "OriginalMutation: none",
        f"Workspace: {workspace}",
        f"WorkingRoot: {working_root}",
        f"AssignmentCsv: {assignment_path}",
        f"MoveLogCsv: {move_log_csv}",
        f"CheckpointJson: {checkpoint_json}",
        f"SelectedDecision: {args.decision}",
        f"SelectedRows: {len(selected_rows)}",
        f"MovedCount: {moved_count}",
        f"MissingCount: {missing_count}",
        f"AlreadyInTargetCount: {skipped_existing_target}",
        f"CollisionCount: {collision_count}",
        f"MovedBytes: {total_bytes}",
    ]
    run_log.parent.mkdir(parents=True, exist_ok=True)
    run_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Move Log CSV: {move_log_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Selected Decision: {args.decision}")
    print(f"Selected Rows: {len(selected_rows)}")
    print(f"Moved: {moved_count}")
    print(f"Missing: {missing_count}")
    print(f"Collisions: {collision_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Execute selected assignment moves inside a working root.

Expected assignment CSV columns:
- relative_path
- target_relative_path
- decision
- confidence
- major
- middle
- subminor
- source_size_bytes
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


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Execute moves from a generic assignment CSV.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--working-root", required=True)
    parser.add_argument("--assignment", required=True)
    parser.add_argument("--decision", default="AUTO")
    parser.add_argument("--report-prefix", default="generic_execute")
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    sort_root = workspace / "Sort_Complete"
    output_dir = sort_root / "08_AutoReview"
    log_dir = sort_root / "_System" / "Logs"
    working_root = Path(args.working_root).resolve()
    assignment_path = Path(args.assignment).resolve()
    timestamp = now_stamp()

    rows = load_rows(assignment_path)
    selected_rows = [row for row in rows if row.get("decision") == args.decision]

    move_rows: list[dict[str, str]] = []
    moved_count = 0
    missing_count = 0
    collision_count = 0
    already_in_target_count = 0
    moved_bytes = 0

    working_root_resolved = working_root.resolve()
    for row in selected_rows:
        source = safe_resolve_under(working_root / row["relative_path"], working_root_resolved)
        target = safe_resolve_under(working_root / row["target_relative_path"], working_root_resolved)

        if not source.exists():
            missing_count += 1
            status = "MISSING"
            final_target = ""
        elif source == target:
            already_in_target_count += 1
            status = "ALREADY_IN_TARGET"
            final_target = str(target)
        else:
            resolved_target, collided = unique_target_path(target)
            if collided:
                collision_count += 1
            resolved_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(resolved_target))
            moved_count += 1
            moved_bytes += int(row.get("source_size_bytes", "0") or "0")
            status = "MOVED"
            final_target = str(resolved_target)

        move_rows.append({
            "status": status,
            "source_relative_path": row["relative_path"],
            "source_absolute_path": str(source),
            "target_absolute_path": str(target),
            "final_target_absolute_path": final_target,
            "decision": row.get("decision", ""),
            "confidence": row.get("confidence", ""),
            "major": row.get("major", ""),
            "middle": row.get("middle", ""),
            "subminor": row.get("subminor", ""),
            "source_size_bytes": row.get("source_size_bytes", ""),
        })

    move_log_csv = output_dir / f"{args.report_prefix}_{args.decision.lower()}_move_log_{timestamp}.csv"
    checkpoint_json = output_dir / f"{args.report_prefix}_{args.decision.lower()}_checkpoint_{timestamp}.json"
    run_log = log_dir / f"step9_generic_execute_{args.report_prefix}_{args.decision.lower()}_{timestamp}.log"

    write_csv(
        move_log_csv,
        move_rows,
        ["status", "source_relative_path", "source_absolute_path", "target_absolute_path", "final_target_absolute_path", "decision", "confidence", "major", "middle", "subminor", "source_size_bytes"],
    )

    checkpoint = {
        "timestamp": datetime.now().isoformat(),
        "mode": f"EXECUTE_{args.decision}",
        "original_mutation": "none",
        "working_root": str(working_root),
        "assignment_csv": str(assignment_path),
        "move_log_csv": str(move_log_csv),
        "selected_rows": len(selected_rows),
        "moved_count": moved_count,
        "missing_count": missing_count,
        "already_in_target_count": already_in_target_count,
        "collision_count": collision_count,
        "moved_bytes": moved_bytes,
    }
    checkpoint_json.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")
    run_log.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Move Log CSV: {move_log_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Moved: {moved_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

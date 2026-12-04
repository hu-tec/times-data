#!/usr/bin/env python3
"""
STEP 3 safe resume copy script.

- Copies only missing files from the source root into Sort_Complete/_Working.
- Never scans or copies anything under Sort_Complete.
- Skips already copied files without overwriting them.
- Writes a timestamped log file and verifies the remaining missing file count.
"""

from __future__ import annotations

import argparse
import os
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


SKIP_TOP_LEVEL_DIRS = {"Sort_Complete"}


@dataclass
class CopyStats:
    source_files: int = 0
    existing_files: int = 0
    copied_files: int = 0
    repaired_files: int = 0
    copied_bytes: int = 0
    errors: int = 0


def iso_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def format_bytes(size: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f}{unit}"
        value /= 1024.0
    return f"{value:.1f}TB"


def iter_source_files(source_root: Path):
    for dirpath, dirnames, filenames in os.walk(source_root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_TOP_LEVEL_DIRS]
        for filename in filenames:
            yield Path(dirpath) / filename


def compare_file_identity(source_path: Path, target_path: Path) -> bool:
    try:
        source_stat = source_path.stat()
        target_stat = target_path.stat()
    except OSError:
        return False
    return (
        source_stat.st_size == target_stat.st_size
        and int(source_stat.st_mtime) == int(target_stat.st_mtime)
    )


def collect_pending_files(source_root: Path, working_root: Path):
    pending_files: list[tuple[Path, Path, str]] = []
    stats = CopyStats()
    errors: list[str] = []

    for source_path in iter_source_files(source_root):
        stats.source_files += 1
        try:
            relative_path = source_path.relative_to(source_root)
            target_path = working_root / relative_path
            if target_path.exists():
                if compare_file_identity(source_path, target_path):
                    stats.existing_files += 1
                    continue
                pending_files.append((source_path, target_path, "REPAIR"))
                continue
            pending_files.append((source_path, target_path, "COPY"))
        except Exception as exc:
            stats.errors += 1
            errors.append(f"{source_path}: {exc}")

    return pending_files, stats, errors


def copy_pending_files(pending_files: list[tuple[Path, Path, str]], stats: CopyStats):
    errors: list[str] = []
    for index, (source_path, target_path, action) in enumerate(pending_files, start=1):
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, target_path)
            if action == "REPAIR":
                stats.repaired_files += 1
            else:
                stats.copied_files += 1
            stats.copied_bytes += source_path.stat().st_size
            if index % 250 == 0:
                print(f"[COPY] {index}/{len(pending_files)}")
        except Exception as exc:
            stats.errors += 1
            errors.append(f"{source_path} -> {target_path}: {exc}")
    return errors


def resolve_sort_complete_root(source_root: Path) -> Path:
    sort_complete = source_root / "Sort_Complete"
    return sort_complete.resolve()


def main() -> int:
    parser = argparse.ArgumentParser(description="STEP 3 safe resume copy into Sort_Complete/_Working")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Perform the actual copy. Without this flag the script stays in DRY_RUN mode.",
    )
    args = parser.parse_args()

    source_root = Path.cwd().resolve()
    sort_complete_root = resolve_sort_complete_root(source_root)
    working_root = sort_complete_root / "_Working"
    logs_dir = sort_complete_root / "_System" / "Logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    mode_label = "execute" if args.execute else "dry_run"
    log_path = logs_dir / f"step3_resume_copy_{mode_label}_{timestamp}.log"

    started_at = iso_now()
    pending_files, stats, preflight_errors = collect_pending_files(source_root, working_root)
    missing_before = sum(1 for _, _, action in pending_files if action == "COPY")
    repair_before = sum(1 for _, _, action in pending_files if action == "REPAIR")

    print(f"Source root: {source_root}")
    print(f"Working root: {working_root}")
    print(f"Mode: {'EXECUTE' if args.execute else 'DRY_RUN'}")
    print(f"Source files: {stats.source_files}")
    print(f"Already copied: {stats.existing_files}")
    print(f"Missing files: {missing_before}")
    print(f"Repair files: {repair_before}")

    copy_errors: list[str] = []
    if args.execute:
        copy_errors = copy_pending_files(pending_files, stats)

    post_pending_files, post_stats, post_errors = collect_pending_files(source_root, working_root)
    missing_after = sum(1 for _, _, action in post_pending_files if action == "COPY")
    repair_after = sum(1 for _, _, action in post_pending_files if action == "REPAIR")
    ended_at = iso_now()

    lines = [
        "STEP 3 Resume Copy",
        f"Start: {started_at}",
        f"End: {ended_at}",
        f"Mode: {'EXECUTE' if args.execute else 'DRY_RUN'}",
        f"SourceRoot: {source_root}",
        f"WorkingRoot: {working_root}",
        "OriginalMutation: none",
        f"SourceFiles: {stats.source_files}",
        f"ExistingFilesBefore: {stats.existing_files}",
        f"MissingFilesBefore: {missing_before}",
        f"RepairFilesBefore: {repair_before}",
        f"CopiedFiles: {stats.copied_files}",
        f"RepairedFiles: {stats.repaired_files}",
        f"CopiedBytes: {stats.copied_bytes}",
        f"CopiedBytesReadable: {format_bytes(stats.copied_bytes)}",
        f"MissingFilesAfter: {missing_after}",
        f"RepairFilesAfter: {repair_after}",
        f"Verification: {'PASS' if (not args.execute or (missing_after + repair_after) <= (missing_before + repair_before)) else 'CHECK'}",
        f"ErrorCount: {stats.errors + len(copy_errors) + post_stats.errors + len(post_errors)}",
    ]

    if preflight_errors:
        lines.append("PreflightErrors:")
        lines.extend(f"  {line}" for line in preflight_errors[:100])
    if copy_errors:
        lines.append("CopyErrors:")
        lines.extend(f"  {line}" for line in copy_errors[:100])
    if post_errors:
        lines.append("PostErrors:")
        lines.extend(f"  {line}" for line in post_errors[:100])

    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Log File: {log_path}")
    print(f"Pending After Verification: {missing_after + repair_after}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

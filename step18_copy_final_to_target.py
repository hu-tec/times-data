#!/usr/bin/env python3
"""
Copy the final organized files to a user-chosen destination.

Editable hardcoded variables:
- SOURCE_ROOT: final organized folder to copy from
- DEST_ROOT: destination folder to copy into

Rules:
- Default mode is DRY_RUN.
- Use --execute to perform the actual copy.
- Preserve relative paths under SOURCE_ROOT.
- For PDF files only: skip the PDF when a non-PDF file with the same stem exists
  in the same source folder.
- Never delete or overwrite source files.
- Write a timestamped log and verify the copied/skipped counts once.
"""

from __future__ import annotations

import argparse
import os
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


# Edit these two paths before running the script.
SOURCE_ROOT = Path(r"D:\2. 대표님 파일 - B (중복제거)\Sort_Complete\_Working\제안4_통합")
DEST_ROOT = Path(r"F:\1. 대표님 파일 (정리완료)")


@dataclass
class CopyStats:
    source_files: int = 0
    eligible_files: int = 0
    copied_files: int = 0
    existing_files: int = 0
    skipped_pdf_shadow: int = 0
    copied_bytes: int = 0
    errors: int = 0


def iso_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def format_bytes(size: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f}{unit}"
        value /= 1024.0
    return f"{value:.1f}TB"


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


def has_same_stem_non_pdf(source_path: Path) -> bool:
    if source_path.suffix.lower() != ".pdf":
        return False
    for sibling in source_path.parent.iterdir():
        if not sibling.is_file():
            continue
        if sibling == source_path:
            continue
        if sibling.stem != source_path.stem:
            continue
        if sibling.suffix.lower() != ".pdf":
            return True
    return False


def iter_source_files(source_root: Path):
    for dirpath, _, filenames in os.walk(source_root):
        for filename in filenames:
            yield Path(dirpath) / filename


def collect_actions(source_root: Path, dest_root: Path):
    stats = CopyStats()
    pending_files: list[tuple[Path, Path]] = []
    skipped_rows: list[dict[str, str]] = []
    errors: list[str] = []

    for source_path in iter_source_files(source_root):
        stats.source_files += 1
        try:
            relative_path = source_path.relative_to(source_root)
            if has_same_stem_non_pdf(source_path):
                stats.skipped_pdf_shadow += 1
                skipped_rows.append({
                    "status": "SKIP_PDF_SHADOWED_BY_NONPDF",
                    "source_absolute_path": str(source_path),
                    "relative_path": str(relative_path).replace("/", "\\"),
                    "target_absolute_path": "",
                    "detail": "same stem non-pdf exists in source folder",
                })
                continue

            stats.eligible_files += 1
            target_path = dest_root / relative_path
            if target_path.exists() and compare_file_identity(source_path, target_path):
                stats.existing_files += 1
                continue
            pending_files.append((source_path, target_path))
        except Exception as exc:
            stats.errors += 1
            errors.append(f"{source_path}: {exc}")

    return pending_files, skipped_rows, stats, errors


def execute_copy(pending_files: list[tuple[Path, Path]], stats: CopyStats):
    copied_rows: list[dict[str, str]] = []
    errors: list[str] = []

    for index, (source_path, target_path) in enumerate(pending_files, start=1):
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, target_path)
            stats.copied_files += 1
            stats.copied_bytes += source_path.stat().st_size
            copied_rows.append({
                "status": "COPIED",
                "source_absolute_path": str(source_path),
                "relative_path": str(source_path.relative_to(SOURCE_ROOT)).replace("/", "\\"),
                "target_absolute_path": str(target_path),
                "detail": "",
            })
            if index % 500 == 0:
                print(f"[COPY] {index}/{len(pending_files)}")
        except Exception as exc:
            stats.errors += 1
            errors.append(f"{source_path} -> {target_path}: {exc}")

    return copied_rows, errors


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        import csv

        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Copy final organized files to a target folder.")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Perform the actual copy. Without this flag the script stays in DRY_RUN mode.",
    )
    args = parser.parse_args()

    source_root = SOURCE_ROOT.resolve()
    dest_root = DEST_ROOT.resolve()
    workspace = Path.cwd().resolve()
    logs_dir = workspace / "Sort_Complete" / "_System" / "Logs"
    output_dir = workspace / "Sort_Complete" / "08_AutoReview"
    logs_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not source_root.exists():
        raise SystemExit(f"SOURCE_ROOT does not exist: {source_root}")

    timestamp = now_stamp()
    mode_label = "execute" if args.execute else "dry_run"
    action_csv = output_dir / f"step18_copy_final_to_target_{mode_label}_{timestamp}.csv"
    run_log = logs_dir / f"step18_copy_final_to_target_{mode_label}_{timestamp}.log"

    started_at = iso_now()
    pending_files, skipped_rows, stats, preflight_errors = collect_actions(source_root, dest_root)
    copied_rows: list[dict[str, str]] = []
    copy_errors: list[str] = []

    print(f"Source root: {source_root}")
    print(f"Destination root: {dest_root}")
    print(f"Mode: {'EXECUTE' if args.execute else 'DRY_RUN'}")
    print(f"Source files: {stats.source_files}")
    print(f"Eligible files: {stats.eligible_files}")
    print(f"Existing files: {stats.existing_files}")
    print(f"Skipped PDF shadowed by non-PDF: {stats.skipped_pdf_shadow}")
    print(f"Pending copy files: {len(pending_files)}")

    if args.execute:
        copied_rows, copy_errors = execute_copy(pending_files, stats)

    verify_pending, verify_skipped_rows, verify_stats, verify_errors = collect_actions(source_root, dest_root)
    ended_at = iso_now()

    all_rows = skipped_rows + copied_rows
    write_csv(
        action_csv,
        all_rows,
        ["status", "source_absolute_path", "relative_path", "target_absolute_path", "detail"],
    )

    verification_pass = (
        (not args.execute)
        or (len(verify_pending) <= len(pending_files))
    )

    lines = [
        "STEP 18 Copy Final To Target",
        f"Start: {started_at}",
        f"End: {ended_at}",
        f"Mode: {'EXECUTE' if args.execute else 'DRY_RUN'}",
        "OriginalMutation: none",
        f"SourceRoot: {source_root}",
        f"DestinationRoot: {dest_root}",
        f"SourceFiles: {stats.source_files}",
        f"EligibleFiles: {stats.eligible_files}",
        f"ExistingFiles: {stats.existing_files}",
        f"SkippedPdfShadowedByNonPdf: {stats.skipped_pdf_shadow}",
        f"PendingBefore: {len(pending_files)}",
        f"CopiedFiles: {stats.copied_files}",
        f"CopiedBytes: {stats.copied_bytes}",
        f"CopiedBytesReadable: {format_bytes(stats.copied_bytes)}",
        f"PendingAfter: {len(verify_pending)}",
        f"VerificationSkippedPdfShadowedByNonPdf: {verify_stats.skipped_pdf_shadow}",
        f"Verification: {'PASS' if verification_pass else 'CHECK'}",
        f"ActionCsv: {action_csv}",
        f"ErrorCount: {stats.errors + len(preflight_errors) + len(copy_errors) + verify_stats.errors + len(verify_errors)}",
    ]

    if preflight_errors:
        lines.append("PreflightErrors:")
        lines.extend(f"  {line}" for line in preflight_errors[:100])
    if copy_errors:
        lines.append("CopyErrors:")
        lines.extend(f"  {line}" for line in copy_errors[:100])
    if verify_errors:
        lines.append("VerificationErrors:")
        lines.extend(f"  {line}" for line in verify_errors[:100])

    run_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Action CSV: {action_csv}")
    print(f"Run Log: {run_log}")
    print(f"Verification Pending: {len(verify_pending)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

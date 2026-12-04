#!/usr/bin/env python3
"""
STEP 2 inventory builder for the current workspace.

- Reads files under the target root without modifying originals.
- Excludes Sort_Complete from scanning to avoid indexing generated outputs.
- Writes a timestamped inventory CSV with SHA-256 values.
- Writes a timestamped log file for the run.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


CHUNK_SIZE = 1024 * 1024
SKIP_DIRS = {"Sort_Complete"}
DOCUMENT_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".xlsx",
    ".hwp",
    ".pptx",
    ".doc",
    ".xls",
    ".ppt",
    ".txt",
    ".csv",
    ".hwpx",
    ".rtf",
    ".md",
}


@dataclass
class ScanStats:
    files_scanned: int = 0
    total_bytes: int = 0
    errors: int = 0


def isoformat_local(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp).astimezone().isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def iter_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for filename in filenames:
            yield Path(dirpath) / filename


def build_row(file_id: int, root: Path, path: Path, compute_hash: bool) -> dict[str, str]:
    stat = path.stat()
    rel_path = path.relative_to(root)
    suffix = path.suffix.lower()
    sha256 = sha256_file(path) if compute_hash else ""
    parent_parts = rel_path.parts[:-1]
    depth_values = list(parent_parts[:4])
    while len(depth_values) < 4:
        depth_values.append("")

    return {
        "file_id": str(file_id),
        "original_path": str(path),
        "relative_path": str(rel_path),
        "file_name": path.name,
        "extension": suffix,
        "size_bytes": str(stat.st_size),
        "created_time": isoformat_local(stat.st_ctime),
        "modified_time": isoformat_local(stat.st_mtime),
        "sha256": sha256,
        "hash_status": "READY_STEP3" if compute_hash else "PENDING_STEP3",
        "duplicate_group_id": "",
        "text_extract_status": "",
        "sample_text_path": "",
        "predicted_major": "",
        "predicted_middle": "",
        "predicted_minor": "",
        "confidence": "",
        "review_required": "",
        "notes": "",
        "inventory_status": "OK",
        "parent_folder": rel_path.parent.name if rel_path.parent != Path(".") else "",
        "depth_1": depth_values[0],
        "depth_2": depth_values[1],
        "depth_3": depth_values[2],
        "depth_4": depth_values[3],
        "is_document": "Y" if suffix in DOCUMENT_EXTENSIONS else "N",
    }


def format_bytes(size: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f}{unit}"
        value /= 1024.0
    return f"{value:.1f}TB"


def resolve_sort_complete_root(scan_root: Path) -> Path:
    """
    스캔 루트 기준으로 Sort_Complete 출력 루트를 찾는다.
    _Working 내부에서 실행해도 _Working/Sort_Complete가 다시 생기지 않게 한다.
    """
    for candidate in [scan_root, *scan_root.parents]:
        if candidate.name == "Sort_Complete":
            return candidate
    return scan_root / "Sort_Complete"


def main() -> int:
    parser = argparse.ArgumentParser(description="STEP 2 inventory generator")
    parser.add_argument(
        "--metadata-only",
        action="store_true",
        help="Skip SHA-256 calculation and leave hash_status as PENDING_STEP3.",
    )
    args = parser.parse_args()

    root = Path.cwd().resolve()
    sort_complete = resolve_sort_complete_root(root)
    inventory_dir = sort_complete / "01_Inventory"
    logs_dir = sort_complete / "00_Logs"
    inventory_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_label = "inventory_metadata" if args.metadata_only else "inventory_metadata_sha"
    csv_path = inventory_dir / f"{run_label}_{ts}.csv"
    log_path = logs_dir / f"step2_{run_label}_{ts}.log"

    fieldnames = [
        "file_id",
        "original_path",
        "relative_path",
        "file_name",
        "extension",
        "size_bytes",
        "created_time",
        "modified_time",
        "sha256",
        "hash_status",
        "duplicate_group_id",
        "text_extract_status",
        "sample_text_path",
        "predicted_major",
        "predicted_middle",
        "predicted_minor",
        "confidence",
        "review_required",
        "notes",
        "inventory_status",
        "parent_folder",
        "depth_1",
        "depth_2",
        "depth_3",
        "depth_4",
        "is_document",
    ]

    stats = ScanStats()
    rows: list[dict[str, str]] = []
    ext_counts: Counter[str] = Counter()
    started_at = datetime.now(timezone.utc).astimezone()
    errors: list[str] = []

    for file_id, path in enumerate(iter_files(root), start=1):
        try:
            row = build_row(file_id, root, path, compute_hash=not args.metadata_only)
            rows.append(row)
            stats.files_scanned += 1
            size_bytes = int(row["size_bytes"])
            stats.total_bytes += size_bytes
            ext_counts[row["extension"] or "[no_ext]"] += 1
        except Exception as exc:
            stats.errors += 1
            errors.append(f"{path}: {exc}")

    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    ended_at = datetime.now(timezone.utc).astimezone()
    duration_seconds = (ended_at - started_at).total_seconds()

    log_lines = [
        (
            "STEP 2 Inventory Metadata CSV Generation"
            if args.metadata_only
            else "STEP 2 Inventory Metadata CSV Generation With SHA-256"
        ),
        f"Start: {started_at.isoformat()}",
        f"End: {ended_at.isoformat()}",
        f"DurationSeconds: {duration_seconds:.2f}",
        f"Root: {root}",
        "Mode: EXECUTE after explicit approval",
        "OriginalMutation: none",
        f"SkippedTopLevelDirs: {', '.join(sorted(SKIP_DIRS))}",
        f"FilesScanned: {stats.files_scanned}",
        f"TotalBytes: {stats.total_bytes}",
        f"TotalBytesReadable: {format_bytes(stats.total_bytes)}",
        (
            "Sha256Status: deferred to STEP 3 by metadata-only mode"
            if args.metadata_only
            else "Sha256Status: completed in STEP 2"
        ),
        f"CsvPath: {csv_path}",
        f"ErrorCount: {stats.errors}",
        "TopExtensions:",
    ]

    for ext, count in ext_counts.most_common(20):
        log_lines.append(f"  {ext}: {count}")

    if errors:
        log_lines.append("Errors:")
        log_lines.extend(f"  {line}" for line in errors[:50])

    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    print(f"Inventory CSV: {csv_path}")
    print(f"Log File: {log_path}")
    print(f"Files Scanned: {stats.files_scanned}")
    print(f"Errors: {stats.errors}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

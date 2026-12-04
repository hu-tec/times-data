#!/usr/bin/env python3
"""
Build a metadata inventory CSV for a working-copy tree.

- Scans a target directory recursively.
- Captures file metadata without hashing file contents.
- Writes a timestamped CSV and log under Sort_Complete/_System.
"""

from __future__ import annotations

import csv
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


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


def isoformat_local(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp).astimezone().isoformat()


def format_bytes(size: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f}{unit}"
        value /= 1024.0
    return f"{value:.1f}TB"


def resolve_sort_complete_root(target: Path, cwd_root: Path) -> Path:
    """
    대상 폴더 또는 현재 작업 경로 기준으로 Sort_Complete 루트를 찾는다.
    작업본 내부에서 실행해도 _Working 아래에 Sort_Complete가 중첩 생성되지 않게 한다.
    """
    for candidate in [target, *target.parents, cwd_root, *cwd_root.parents]:
        if candidate.name == "Sort_Complete":
            return candidate
    return cwd_root / "Sort_Complete"


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python build_working_inventory.py <target_dir>")
        return 1

    target = Path(sys.argv[1]).resolve()
    if not target.exists() or not target.is_dir():
        print(f"Target directory not found: {target}")
        return 1

    root = Path.cwd().resolve()
    sort_complete = resolve_sort_complete_root(target, root)
    logs_dir = sort_complete / "_System" / "Logs"
    inventory_dir = sort_complete / "_System" / "Inventory"
    logs_dir.mkdir(parents=True, exist_ok=True)
    inventory_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = inventory_dir / f"inventory_working_metadata_{ts}.csv"
    log_path = logs_dir / f"step2_inventory_working_metadata_{ts}.log"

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

    rows = []
    errors = []
    ext_counts: Counter[str] = Counter()
    total_bytes = 0
    started_at = datetime.now(timezone.utc).astimezone()

    for file_id, path in enumerate(target.rglob("*"), start=1):
        if not path.is_file():
            continue
        try:
            stat = path.stat()
            rel_path = path.relative_to(target)
            suffix = path.suffix.lower()
            parts = list(rel_path.parts[:-1])
            while len(parts) < 4:
                parts.append("")

            row = {
                "file_id": str(len(rows) + 1),
                "original_path": str(path),
                "relative_path": str(rel_path),
                "file_name": path.name,
                "extension": suffix,
                "size_bytes": str(stat.st_size),
                "created_time": isoformat_local(stat.st_ctime),
                "modified_time": isoformat_local(stat.st_mtime),
                "sha256": "",
                "hash_status": "PENDING_STEP3",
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
                "depth_1": parts[0],
                "depth_2": parts[1],
                "depth_3": parts[2],
                "depth_4": parts[3],
                "is_document": "Y" if suffix in DOCUMENT_EXTENSIONS else "N",
            }
            rows.append(row)
            total_bytes += stat.st_size
            ext_counts[suffix or "[no_ext]"] += 1
        except Exception as exc:
            errors.append(f"{path}: {exc}")

    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    ended_at = datetime.now(timezone.utc).astimezone()
    duration_seconds = (ended_at - started_at).total_seconds()

    lines = [
        "STEP 2 Working Copy Inventory Metadata Generation",
        f"Start: {started_at.isoformat()}",
        f"End: {ended_at.isoformat()}",
        f"DurationSeconds: {duration_seconds:.2f}",
        f"SourceWorkingRoot: {target}",
        "Mode: EXECUTE after explicit approval",
        "OriginalMutation: none",
        "HashMode: deferred to STEP 3",
        f"FilesScanned: {len(rows)}",
        f"TotalBytes: {total_bytes}",
        f"TotalBytesReadable: {format_bytes(total_bytes)}",
        f"CsvPath: {csv_path}",
        f"ErrorCount: {len(errors)}",
        "TopExtensions:",
    ]

    for ext, count in ext_counts.most_common(20):
        lines.append(f"  {ext}: {count}")

    if errors:
        lines.append("Errors:")
        lines.extend(f"  {line}" for line in errors[:50])

    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Inventory CSV: {csv_path}")
    print(f"Log File: {log_path}")
    print(f"Files Scanned: {len(rows)}")
    print(f"Errors: {len(errors)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

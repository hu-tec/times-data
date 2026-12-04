#!/usr/bin/env python3
"""
Rollback moved files from a Proposal 4 move log.
"""

from __future__ import annotations

import argparse
import csv
import shutil
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Rollback Proposal 4 move log")
    parser.add_argument("--move-log", required=True)
    args = parser.parse_args()

    move_log = Path(args.move_log).resolve()
    with move_log.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    moved_rows = [row for row in rows if row.get("status") == "MOVED"]
    restored = 0
    for row in reversed(moved_rows):
        source_absolute_path = Path(row["source_absolute_path"])
        target_absolute_path = Path(row["target_absolute_path"])
        if target_absolute_path.exists():
            source_absolute_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(target_absolute_path), str(source_absolute_path))
            restored += 1

    print(f"Move Log: {move_log}")
    print(f"Restored Files: {restored}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

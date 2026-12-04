#!/usr/bin/env python3
"""
Build a generic DRY_RUN assignment CSV from a 3-level template folder.

Assumptions:
- Source tree is organized under SOURCE_ROOT.
- Template tree is organized as major/middle/subminor directories.
- The script is read-only for source files.
- The script writes inventory / assignment / checkpoint / log files only.

How classification works:
- Uses file path + file name tokens.
- Scores template labels by token overlap.
- Falls back to the first available template path when no strong match exists.
- Writes decision AUTO/REVIEW based on confidence.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


INTERNAL_ROOT_EXACT_FILES = {"AGENTS.md", "CLAUDE.md"}
INTERNAL_ROOT_PREFIXES = ("step", "inventory", "tagged_", "proposal", "build_", "extract_")
INTERNAL_ROOT_SUFFIXES = (".py", ".json", ".db", ".log", ".csv")


@dataclass
class TemplateTree:
    majors: dict[str, dict[str, list[str]]]


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def rel_text(path: Path, root: Path) -> str:
    return str(path.relative_to(root)).replace("/", "\\")


def tokenize(text: str) -> list[str]:
    parts = re.split(r"[^0-9A-Za-z가-힣]+", text.lower())
    return [part for part in parts if part]


def clean_label(label: str) -> str:
    return re.sub(r"^[A-Z]\.|^\d+\.", "", label).strip()


def read_template_tree(template_root: Path) -> TemplateTree:
    majors: dict[str, dict[str, list[str]]] = {}
    for major_dir in sorted([p for p in template_root.iterdir() if p.is_dir()], key=lambda p: p.name):
        middle_map: dict[str, list[str]] = {}
        for middle_dir in sorted([p for p in major_dir.iterdir() if p.is_dir()], key=lambda p: p.name):
            subminors = [sub.name for sub in sorted([p for p in middle_dir.iterdir() if p.is_dir()], key=lambda p: p.name)]
            if not subminors:
                subminors = [""]
            middle_map[middle_dir.name] = subminors
        majors[major_dir.name] = middle_map
    return TemplateTree(majors=majors)


def should_skip(path: Path, source_root: Path, skip_dirs: set[str]) -> bool:
    relative = rel_text(path, source_root)
    parts = relative.split("\\")
    if parts[0] in skip_dirs or parts[0] == "__pycache__":
        return True
    if len(parts) == 1:
        lowered = path.name.lower()
        if path.name in INTERNAL_ROOT_EXACT_FILES:
            return True
        if lowered.endswith(INTERNAL_ROOT_SUFFIXES):
            return True
        if any(lowered.startswith(prefix.lower()) for prefix in INTERNAL_ROOT_PREFIXES):
            return True
    return False


def inventory_rows(source_root: Path, skip_dirs: set[str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(source_root):
        dirnames[:] = sorted([d for d in dirnames if d not in {"__pycache__"}])
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            relative = rel_text(path, source_root)
            stat = path.stat()
            rows.append({
                "relative_path": relative,
                "file_name": path.name,
                "extension": path.suffix.lower(),
                "size_bytes": str(stat.st_size),
                "skip_internal": "Y" if should_skip(path, source_root, skip_dirs) else "N",
            })
    return rows


def score_label(text_tokens: set[str], label: str) -> int:
    label_tokens = set(tokenize(clean_label(label)))
    if not label_tokens:
        return 0
    overlap = text_tokens & label_tokens
    return len(overlap) * 4


def choose_first(tree: TemplateTree) -> tuple[str, str, str]:
    major = next(iter(tree.majors))
    middle = next(iter(tree.majors[major]))
    subminor = tree.majors[major][middle][0]
    return major, middle, subminor


def classify_row(tree: TemplateTree, row: dict[str, str], execution_dir_name: str) -> dict[str, str]:
    if row["skip_internal"] == "Y":
        return {}

    relative_path = row["relative_path"]
    file_name = row["file_name"]
    text_tokens = set(tokenize(relative_path + " " + file_name))
    best_score = -1
    best_path: tuple[str, str, str] | None = None

    for major, middle_map in tree.majors.items():
        major_score = score_label(text_tokens, major)
        for middle, subminors in middle_map.items():
            middle_score = major_score + score_label(text_tokens, middle)
            for subminor in subminors:
                score = middle_score + score_label(text_tokens, subminor)
                if score > best_score:
                    best_score = score
                    best_path = (major, middle, subminor)

    if best_path is None:
        major, middle, subminor = choose_first(tree)
        confidence = 20
        decision = "REVIEW"
        reason = "template_fallback"
    else:
        major, middle, subminor = best_path
        confidence = min(95, 35 + best_score * 5)
        decision = "AUTO" if confidence >= 65 else "REVIEW"
        reason = f"token_score:{best_score}"

    target_parts = [execution_dir_name, decision, major, middle]
    if subminor:
        target_parts.append(subminor)
    target_parts.append(file_name)
    target_relative_path = "\\".join(target_parts)

    return {
        "relative_path": relative_path,
        "file_name": file_name,
        "decision": decision,
        "confidence": str(confidence),
        "major": major,
        "middle": middle,
        "subminor": subminor,
        "reason": reason,
        "target_relative_path": target_relative_path,
        "source_size_bytes": row["size_bytes"],
    }


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build DRY_RUN assignments from a generic 3-level template.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--source-root", required=True)
    parser.add_argument("--template-root", required=True)
    parser.add_argument("--execution-dir-name", default="분류_실행")
    parser.add_argument("--report-prefix", default="generic_template")
    parser.add_argument("--skip-dir", action="append", default=[])
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    sort_root = workspace / "Sort_Complete"
    output_dir = sort_root / "08_AutoReview"
    inventory_dir = sort_root / "_System" / "Inventory"
    log_dir = sort_root / "_System" / "Logs"
    source_root = Path(args.source_root).resolve()
    template_root = Path(args.template_root).resolve()
    skip_dirs = set(args.skip_dir)
    timestamp = now_stamp()

    tree = read_template_tree(template_root)
    inventory = inventory_rows(source_root, skip_dirs)
    assignments = [
        classify_row(tree, row, args.execution_dir_name)
        for row in inventory
        if row["skip_internal"] == "N"
    ]
    assignments = [row for row in assignments if row]

    inventory_csv = inventory_dir / f"{args.report_prefix}_inventory_{timestamp}.csv"
    assignment_csv = output_dir / f"{args.report_prefix}_assignments_{timestamp}.csv"
    checkpoint_json = output_dir / f"{args.report_prefix}_checkpoint_{timestamp}.json"
    run_log = log_dir / f"step8_generic_dryrun_{args.report_prefix}_{timestamp}.log"

    write_csv(
        inventory_csv,
        inventory,
        ["relative_path", "file_name", "extension", "size_bytes", "skip_internal"],
    )
    write_csv(
        assignment_csv,
        assignments,
        ["relative_path", "file_name", "decision", "confidence", "major", "middle", "subminor", "reason", "target_relative_path", "source_size_bytes"],
    )

    summary = {
        "timestamp": datetime.now().isoformat(),
        "mode": "DRY_RUN_TEMPLATE_ASSIGNMENT",
        "original_mutation": "none",
        "source_root": str(source_root),
        "template_root": str(template_root),
        "execution_dir_name": args.execution_dir_name,
        "inventory_csv": str(inventory_csv),
        "assignment_csv": str(assignment_csv),
        "inventory_rows": len(inventory),
        "assignment_rows": len(assignments),
        "auto_count": sum(1 for row in assignments if row["decision"] == "AUTO"),
        "review_count": sum(1 for row in assignments if row["decision"] == "REVIEW"),
    }
    checkpoint_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    run_log.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Inventory CSV: {inventory_csv}")
    print(f"Assignment CSV: {assignment_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Assignments: {len(assignments)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

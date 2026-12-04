#!/usr/bin/env python3
"""
find_duplicates.py - 범용 SHA-256 기반 완전 중복 검출 스크립트
==============================================================
inventory.csv를 읽어 동일 크기 파일을 그룹화한 뒤,
SHA-256 해시로 완전 중복을 확인하고 결과를 CSV로 출력한다.

성능 최적화:
  1단계: 파일 크기로 후보 그룹 생성 (크기 유일 → 즉시 제외)
  2단계: 후보 그룹 내에서 앞부분 8KB만 빠른 해시 (partial hash)
  3단계: partial hash 동일 → 전체 SHA-256 (full hash)

사용법:
  python find_duplicates.py                                    # 기본
  python find_duplicates.py --inventory path/inventory.csv     # 인벤토리 지정
  python find_duplicates.py --target /other/root               # 대상 루트 변경
  python find_duplicates.py --include-excluded                 # 제외 파일도 포함
  python find_duplicates.py --min-size 1024                    # 최소 크기 필터 (bytes)
"""

import os
import sys
import csv
import json
import hashlib
import argparse
from collections import defaultdict
from datetime import datetime
from pathlib import Path


# ─────────────────────────────────────────────
# 해시 함수
# ─────────────────────────────────────────────

def hash_file_partial(filepath, chunk_size=8192):
    """파일 앞부분만 해시 (빠른 사전 필터)"""
    try:
        h = hashlib.sha256()
        with open(filepath, "rb") as f:
            data = f.read(chunk_size)
            h.update(data)
        return h.hexdigest()
    except (OSError, PermissionError):
        return None


def hash_file_full(filepath, chunk_size=65536):
    """파일 전체 SHA-256 해시"""
    try:
        h = hashlib.sha256()
        with open(filepath, "rb") as f:
            while True:
                data = f.read(chunk_size)
                if not data:
                    break
                h.update(data)
        return h.hexdigest()
    except (OSError, PermissionError):
        return None


def format_size(size_bytes):
    """바이트를 읽기 좋은 단위로 변환"""
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f}TB"


# ─────────────────────────────────────────────
# 메인 로직
# ─────────────────────────────────────────────

def load_inventory(inventory_path, target_root, include_excluded=False, min_size=1):
    """인벤토리 CSV에서 파일 목록 로드"""
    files = []
    with open(inventory_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # 제외 파일 필터
            if not include_excluded and row.get("is_excluded", "N") == "Y":
                continue
            size = int(row["size_bytes"])
            if size < min_size:
                continue

            rel_path = row["relative_path"]
            abs_path = os.path.join(target_root, rel_path)

            files.append({
                "file_id": row["file_id"],
                "file_name": row["file_name"],
                "extension": row["extension"],
                "file_type": row.get("file_type", ""),
                "size_bytes": size,
                "size_readable": row.get("size_readable", format_size(size)),
                "modified": row.get("modified", ""),
                "relative_path": rel_path,
                "absolute_path": abs_path,
                "depth_1": row.get("depth_1", ""),
                "depth_2": row.get("depth_2", ""),
                "is_document": row.get("is_document", "N")
            })
    return files


def find_duplicates(files, progress_interval=100):
    """
    3단계 중복 검출:
    1) 파일 크기로 그룹화
    2) partial hash로 필터
    3) full hash로 최종 확인
    """
    # ── 1단계: 크기 그룹화 ──
    size_groups = defaultdict(list)
    for f in files:
        size_groups[f["size_bytes"]].append(f)

    # 크기 유일 파일 제거
    candidates = {s: group for s, group in size_groups.items() if len(group) > 1}
    candidate_count = sum(len(g) for g in candidates.values())
    print(f"  1단계 (크기 그룹화): {len(candidates)}개 그룹, {candidate_count}개 파일")

    # ── 2단계: partial hash ──
    partial_groups = defaultdict(list)
    hashed = 0
    for size, group in candidates.items():
        for f in group:
            ph = hash_file_partial(f["absolute_path"])
            if ph:
                key = f"{size}_{ph}"
                f["partial_hash"] = ph
                partial_groups[key].append(f)
            hashed += 1
            if hashed % progress_interval == 0:
                print(f"    partial hash 진행: {hashed}/{candidate_count}", end="\r")

    # partial hash 유일 파일 제거
    partial_candidates = {k: g for k, g in partial_groups.items() if len(g) > 1}
    partial_count = sum(len(g) for g in partial_candidates.values())
    print(f"  2단계 (partial hash): {len(partial_candidates)}개 그룹, {partial_count}개 파일")

    # ── 3단계: full hash ──
    full_groups = defaultdict(list)
    hashed = 0
    for key, group in partial_candidates.items():
        for f in group:
            fh = hash_file_full(f["absolute_path"])
            if fh:
                f["full_hash"] = fh
                full_groups[fh].append(f)
            hashed += 1
            if hashed % progress_interval == 0:
                print(f"    full hash 진행: {hashed}/{partial_count}", end="\r")

    # full hash 유일 파일 제거
    duplicates = {h: g for h, g in full_groups.items() if len(g) > 1}
    dup_count = sum(len(g) for g in duplicates.values())
    print(f"  3단계 (full hash):    {len(duplicates)}개 그룹, {dup_count}개 파일")

    return duplicates


def pick_original(group):
    """
    중복 그룹에서 '원본'을 선정하는 휴리스틱:
    1) 경로 깊이가 가장 얕은 파일
    2) 동일 깊이면 수정일이 가장 오래된 파일
    3) 그래도 동일하면 파일명 사전순 첫 번째
    """
    def sort_key(f):
        depth = f["relative_path"].count(os.sep)
        mod = f.get("modified", "9999")
        return (depth, mod, f["file_name"])

    sorted_group = sorted(group, key=sort_key)
    return sorted_group[0], sorted_group[1:]


def write_results(duplicates, output_csv, summary_csv):
    """결과 CSV 두 개 생성: 상세 목록 + 그룹 요약"""

    # ── 상세 CSV ──
    detail_fields = [
        "dup_group_id", "sha256", "role", "file_id", "file_name",
        "extension", "file_type", "size_bytes", "size_readable",
        "modified", "relative_path", "depth_1", "depth_2", "is_document"
    ]

    detail_rows = []
    summary_rows = []
    group_id = 0

    for sha, group in sorted(duplicates.items(), key=lambda x: -x[1][0]["size_bytes"]):
        group_id += 1
        original, copies = pick_original(group)

        # 원본 행
        row = {
            "dup_group_id": group_id,
            "sha256": sha,
            "role": "ORIGINAL",
        }
        row.update({k: original[k] for k in detail_fields if k in original})
        row["dup_group_id"] = group_id
        row["sha256"] = sha
        row["role"] = "ORIGINAL"
        detail_rows.append(row)

        # 복사본 행
        for c in copies:
            row = {
                "dup_group_id": group_id,
                "sha256": sha,
                "role": "DUPLICATE",
            }
            row.update({k: c[k] for k in detail_fields if k in c})
            row["dup_group_id"] = group_id
            row["sha256"] = sha
            row["role"] = "DUPLICATE"
            detail_rows.append(row)

        # 요약 행
        all_paths = [original["relative_path"]] + [c["relative_path"] for c in copies]
        all_depth1 = list(set(
            [original.get("depth_1", "")] + [c.get("depth_1", "") for c in copies]
        ))
        summary_rows.append({
            "dup_group_id": group_id,
            "sha256": sha[:16] + "...",
            "file_name_sample": original["file_name"],
            "extension": original["extension"],
            "size_readable": original["size_readable"],
            "count": len(group),
            "wasted_size_bytes": original["size_bytes"] * (len(group) - 1),
            "wasted_readable": format_size(original["size_bytes"] * (len(group) - 1)),
            "original_path": original["relative_path"],
            "duplicate_paths": " | ".join(c["relative_path"] for c in copies),
            "spans_folders": "Y" if len(all_depth1) > 1 else "N",
            "folders_involved": " / ".join(sorted(filter(None, all_depth1)))
        })

    # 상세 CSV 저장
    with open(output_csv, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=detail_fields)
        writer.writeheader()
        writer.writerows(detail_rows)

    # 요약 CSV 저장
    summary_fields = [
        "dup_group_id", "sha256", "file_name_sample", "extension",
        "size_readable", "count", "wasted_size_bytes", "wasted_readable",
        "original_path", "duplicate_paths", "spans_folders", "folders_involved"
    ]
    with open(summary_csv, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summary_rows)

    return detail_rows, summary_rows


def print_report(duplicates, detail_rows, summary_rows):
    """콘솔에 보고서 출력"""
    total_groups = len(duplicates)
    total_files = sum(len(g) for g in duplicates.values())
    total_wasted = sum(
        g[0]["size_bytes"] * (len(g) - 1) for g in duplicates.values()
    )
    doc_groups = sum(
        1 for g in duplicates.values()
        if any(f.get("is_document") == "Y" for f in g)
    )
    cross_folder = sum(
        1 for r in summary_rows if r["spans_folders"] == "Y"
    )

    print(f"\n{'='*60}")
    print(f"  SHA-256 중복 검출 결과")
    print(f"{'='*60}")
    print(f"  중복 그룹 수:        {total_groups:>6}")
    print(f"  중복 파일 총 수:     {total_files:>6}")
    print(f"  낭비 용량 합계:      {format_size(total_wasted):>10}")
    print(f"  문서 중복 그룹:      {doc_groups:>6}")
    print(f"  폴더간 중복 그룹:    {cross_folder:>6}")
    print(f"{'='*60}")

    # 상위 10개 그룹 (낭비 용량 기준)
    print("\n  [낭비 용량 상위 10개 그룹]")
    top_summary = sorted(summary_rows, key=lambda x: -x["wasted_size_bytes"])[:10]
    for r in top_summary:
        print(f"    그룹#{r['dup_group_id']:>3} | {r['file_name_sample'][:35]:<35} | "
              f"{r['size_readable']:>8} x{r['count']} | 낭비: {r['wasted_readable']:>8} | "
              f"폴더: {r['folders_involved'][:30]}")

    print()


def main():
    parser = argparse.ArgumentParser(description="범용 SHA-256 중복 파일 검출기")
    parser.add_argument("--inventory", default="inventory.csv",
                        help="인벤토리 CSV 경로 (기본: inventory.csv)")
    parser.add_argument("--target", default=".",
                        help="파일 루트 경로 (인벤토리의 relative_path 기준)")
    parser.add_argument("--output", default="duplicates_detail.csv",
                        help="상세 결과 CSV 출력 경로")
    parser.add_argument("--summary", default="duplicates_summary.csv",
                        help="요약 결과 CSV 출력 경로")
    parser.add_argument("--include-excluded", action="store_true",
                        help="제외 태그 파일도 포함")
    parser.add_argument("--min-size", type=int, default=1,
                        help="최소 파일 크기 (bytes, 기본: 1)")
    args = parser.parse_args()

    # 경로 처리
    inventory_path = args.inventory
    target_root = os.path.abspath(args.target)

    if not os.path.isabs(args.output):
        output_csv = os.path.join(target_root, args.output)
    else:
        output_csv = args.output

    if not os.path.isabs(args.summary):
        summary_csv = os.path.join(target_root, args.summary)
    else:
        summary_csv = args.summary

    if not os.path.isabs(inventory_path):
        inventory_path = os.path.join(target_root, inventory_path)

    print(f"인벤토리: {inventory_path}")
    print(f"대상 루트: {target_root}")
    print(f"제외 파일 포함: {'예' if args.include_excluded else '아니오'}")
    print(f"최소 크기: {format_size(args.min_size)}")
    print()

    # 로드
    files = load_inventory(
        inventory_path, target_root,
        include_excluded=args.include_excluded,
        min_size=args.min_size
    )
    print(f"로드된 파일: {len(files):,}개")

    # 중복 검출
    duplicates = find_duplicates(files)

    if not duplicates:
        print("\n중복 파일이 없습니다.")
        return

    # 결과 저장
    detail_rows, summary_rows = write_results(duplicates, output_csv, summary_csv)
    print_report(duplicates, detail_rows, summary_rows)

    print(f"상세 CSV: {output_csv}")
    print(f"요약 CSV: {summary_csv}")


if __name__ == "__main__":
    main()

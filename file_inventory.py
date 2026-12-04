#!/usr/bin/env python3
"""
file_inventory.py - 범용 파일 인벤토리 생성 스크립트
=====================================================
지정 폴더를 재귀 스캔하여 모든 파일의 메타데이터를 CSV로 출력한다.
비업무 파일은 제외하지 않고, exclude_tag 컬럼으로 태그만 달아 놓는다.
다른 폴더에서도 config만 수정하면 재사용 가능.

사용법:
  python file_inventory.py                    # 기본 설정으로 실행
  python file_inventory.py --target /path     # 대상 폴더 지정
  python file_inventory.py --config my.json   # 커스텀 설정 파일 사용
"""

import os
import sys
import csv
import json
import hashlib
import argparse
import re
from datetime import datetime
from pathlib import Path

# ─────────────────────────────────────────────
# 기본 설정 (DEFAULT_CONFIG)
# 다른 폴더 작업 시 이 부분만 수정하거나 --config 로 JSON 전달
# ─────────────────────────────────────────────
DEFAULT_CONFIG = {
    # 스캔 대상 루트 (실행 시 --target 으로 오버라이드 가능)
    "target_root": ".",

    # 출력 CSV 경로 (target_root 기준 상대 경로 또는 절대 경로)
    "output_csv": "inventory.csv",

    # ── 제외 태그 규칙 ──
    # 아래 규칙에 걸리는 파일은 삭제하지 않고 exclude_tag 컬럼에 사유를 기록한다.
    # 여러 규칙에 걸리면 | 로 연결.

    # 1) 폴더명 완전 일치 (대소문자 무시)
    "exclude_folder_names": [
        "드라마",
        "SW_DVD5_Office_Professional_Plus_2016_64Bit_Korean_MLF_X20-42445",
        "Biobrain_Translate"
    ],

    # 2) 폴더명 패턴 (정규식) - 웹 저장 캐시 폴더 등
    "exclude_folder_patterns": [
        r"_files$"          # 웹페이지 저장 시 생성되는 리소스 폴더
    ],

    # 3) 확장자 제외 (소문자, 점 제외)
    "exclude_extensions": [
        "exe", "dll", "opal", "msi", "cab", "sys", "ocx",
        "다운로드",
        "tmp", "bak"
    ],

    # 4) 파일명 패턴 제외 (정규식)
    "exclude_file_patterns": [
        r"^thumbs\.db$",
        r"^desktop\.ini$",
        r"^\.ds_store$"
    ],

    # 5) 특수 태그 (제외는 아니지만 별도 표시)
    #    폴더명 → 태그명
    "special_tags": {
        "Screenshots": "screenshot",
        "screenshots": "screenshot"
    },

    # ── 분류 보조 정보 ──
    # 문서 확장자 목록 (텍스트 추출 대상)
    "document_extensions": [
        "pdf", "docx", "xlsx", "hwp", "pptx",
        "doc", "xls", "ppt", "txt", "csv",
        "hwpx", "rtf", "md"
    ],

    # 이미지 확장자
    "image_extensions": [
        "png", "jpg", "jpeg", "gif", "bmp", "tif", "tiff", "svg", "webp"
    ],

    # 미디어 확장자
    "media_extensions": [
        "mp4", "avi", "mkv", "mov", "wmv", "flv",
        "mp3", "wav", "flac", "aac", "ogg", "wma"
    ]
}


def load_config(config_path=None):
    """설정 로드: JSON 파일이 있으면 병합, 없으면 기본값 사용"""
    config = dict(DEFAULT_CONFIG)
    if config_path and os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            user_config = json.load(f)
        config.update(user_config)
    return config


def classify_extension(ext, config):
    """확장자로 파일 유형 분류"""
    ext_lower = ext.lower()
    if ext_lower in config["document_extensions"]:
        return "document"
    elif ext_lower in config["image_extensions"]:
        return "image"
    elif ext_lower in config["media_extensions"]:
        return "media"
    elif ext_lower in config["exclude_extensions"]:
        return "system/program"
    elif ext_lower in ("html", "css", "js", "json", "xml"):
        return "web"
    elif ext_lower in ("zip", "rar", "7z", "tar", "gz"):
        return "archive"
    elif ext_lower in ("ai", "psd", "indd", "eps"):
        return "design"
    elif ext_lower in ("twdx", "twbx", "twb"):
        return "tableau"
    else:
        return "other"


def get_exclude_tags(file_path, file_name, ext, dir_parts, config):
    """파일에 해당하는 제외/특수 태그 목록 반환"""
    tags = []

    # 1) 폴더명 완전 일치
    exclude_folders_lower = [f.lower() for f in config["exclude_folder_names"]]
    for part in dir_parts:
        if part.lower() in exclude_folders_lower:
            tags.append(f"excluded_folder:{part}")
            break

    # 2) 폴더명 패턴
    for part in dir_parts:
        for pattern in config["exclude_folder_patterns"]:
            if re.search(pattern, part, re.IGNORECASE):
                tags.append(f"web_cache:{part}")
                break

    # 3) 확장자 제외
    if ext.lower() in config["exclude_extensions"]:
        tags.append(f"excluded_ext:{ext}")

    # 4) 파일명 패턴
    for pattern in config["exclude_file_patterns"]:
        if re.search(pattern, file_name, re.IGNORECASE):
            tags.append("system_file")
            break

    # 5) 특수 태그
    for part in dir_parts:
        if part in config["special_tags"]:
            tags.append(config["special_tags"][part])

    return tags


def extract_folder_hierarchy(rel_path, max_depth=4):
    """상대 경로에서 depth별 폴더명 추출 (대분류~소분류 힌트용)"""
    parts = Path(rel_path).parent.parts
    result = {}
    for i in range(min(len(parts), max_depth)):
        result[f"depth_{i+1}"] = parts[i]
    return result


def scan_files(target_root, config):
    """대상 폴더 전체 스캔, 파일 메타데이터 리스트 반환"""
    results = []
    target = Path(target_root).resolve()
    total_scanned = 0
    errors = []

    for dirpath, dirnames, filenames in os.walk(target):
        for fname in filenames:
            total_scanned += 1
            full_path = os.path.join(dirpath, fname)
            try:
                rel_path = os.path.relpath(full_path, target)
                stat = os.stat(full_path)
                ext = fname.rsplit(".", 1)[-1] if "." in fname else ""
                dir_parts = Path(rel_path).parent.parts

                # 폴더 계층
                hierarchy = extract_folder_hierarchy(rel_path)

                # 제외/특수 태그
                tags = get_exclude_tags(full_path, fname, ext, dir_parts, config)

                row = {
                    "file_id": total_scanned,
                    "file_name": fname,
                    "extension": ext.lower(),
                    "file_type": classify_extension(ext, config),
                    "size_bytes": stat.st_size,
                    "size_readable": format_size(stat.st_size),
                    "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                    "relative_path": rel_path,
                    "parent_folder": os.path.basename(dirpath),
                    "depth_1": hierarchy.get("depth_1", ""),
                    "depth_2": hierarchy.get("depth_2", ""),
                    "depth_3": hierarchy.get("depth_3", ""),
                    "depth_4": hierarchy.get("depth_4", ""),
                    "exclude_tag": "|".join(tags) if tags else "",
                    "is_excluded": "Y" if any(t.startswith("excluded_") for t in tags) else "N",
                    "is_document": "Y" if ext.lower() in config["document_extensions"] else "N"
                }
                results.append(row)

            except Exception as e:
                errors.append({"path": full_path, "error": str(e)})

    return results, errors, total_scanned


def format_size(size_bytes):
    """바이트를 읽기 좋은 단위로 변환"""
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f}{unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f}TB"


def write_csv(results, output_path):
    """결과를 CSV로 저장"""
    if not results:
        print("결과가 비어 있습니다.")
        return

    fieldnames = [
        "file_id", "file_name", "extension", "file_type",
        "size_bytes", "size_readable", "modified",
        "relative_path", "parent_folder",
        "depth_1", "depth_2", "depth_3", "depth_4",
        "exclude_tag", "is_excluded", "is_document"
    ]

    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)


def print_summary(results, errors, total_scanned):
    """콘솔에 요약 출력"""
    included = [r for r in results if r["is_excluded"] == "N"]
    excluded = [r for r in results if r["is_excluded"] == "Y"]
    documents = [r for r in results if r["is_document"] == "Y"]

    print(f"\n{'='*60}")
    print(f"  파일 인벤토리 스캔 완료")
    print(f"{'='*60}")
    print(f"  총 스캔 파일:     {total_scanned:>8,}")
    print(f"  인벤토리 등록:    {len(results):>8,}")
    print(f"  ├─ 포함(분류대상): {len(included):>7,}")
    print(f"  ├─ 제외(태그):     {len(excluded):>7,}")
    print(f"  └─ 문서 파일:      {len(documents):>7,}")
    print(f"  오류:             {len(errors):>8,}")
    print(f"{'='*60}")

    # 파일유형별 통계
    type_counts = {}
    for r in results:
        ft = r["file_type"]
        type_counts[ft] = type_counts.get(ft, 0) + 1
    print("\n  [파일 유형별 분포]")
    for ft, cnt in sorted(type_counts.items(), key=lambda x: -x[1]):
        bar = "#" * min(cnt // 100, 40)
        print(f"    {ft:<16} {cnt:>6,}  {bar}")

    # 제외 사유별 통계
    tag_counts = {}
    for r in excluded:
        for t in r["exclude_tag"].split("|"):
            tag_counts[t] = tag_counts.get(t, 0) + 1
    if tag_counts:
        print("\n  [제외 태그별 분포]")
        for t, cnt in sorted(tag_counts.items(), key=lambda x: -x[1]):
            print(f"    {t:<40} {cnt:>6,}")

    print()


def main():
    parser = argparse.ArgumentParser(description="범용 파일 인벤토리 생성기")
    parser.add_argument("--target", help="스캔 대상 루트 폴더")
    parser.add_argument("--output", help="출력 CSV 경로")
    parser.add_argument("--config", help="설정 JSON 파일 경로")
    args = parser.parse_args()

    config = load_config(args.config)

    if args.target:
        config["target_root"] = args.target
    if args.output:
        config["output_csv"] = args.output

    target_root = config["target_root"]
    output_csv = config["output_csv"]

    # 상대 경로이면 target_root 기준으로 해석
    if not os.path.isabs(output_csv):
        output_csv = os.path.join(target_root, output_csv)

    print(f"스캔 시작: {os.path.abspath(target_root)}")
    print(f"출력 경로: {os.path.abspath(output_csv)}")

    results, errors, total_scanned = scan_files(target_root, config)
    write_csv(results, output_csv)
    print_summary(results, errors, total_scanned)

    if errors:
        print(f"  [오류 목록 (상위 10건)]")
        for e in errors[:10]:
            print(f"    {e['path']}: {e['error']}")

    print(f"CSV 저장 완료: {os.path.abspath(output_csv)}")


if __name__ == "__main__":
    main()

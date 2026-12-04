#!/usr/bin/env python3
"""
Split oversized Proposal 4 buckets within the existing 3-level structure.

This script only moves files inside Sort_Complete/_Working/제안4_통합 and keeps
the major/middle/subminor depth unchanged.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def safe_under(path: Path, root: Path) -> Path:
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


def contains(text: str, pattern: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def choose_target(row: dict[str, str]) -> tuple[str, str, str, str] | None:
    rel = row["relative_path"]
    ext = Path(rel).suffix.lower()
    major = row["new_major"]
    middle = row["new_middle"]
    subminor = row["new_subminor"]
    current = f"{major}|{middle}|{subminor}"

    if current == "I.웹디자인운영|03.퍼블리싱운영|02.캡처검수":
        if contains(rel, r"작업물-퍼블|\\html_|\\html\\|\.html$|\.css$|\.js$|퍼블파일|퍼블\\"):
            return ("I.웹디자인운영", "03.퍼블리싱운영", "01.퍼블파일", "web_capture_to_publish_files")
        if contains(rel, r"화면설계|시나리오"):
            return ("I.웹디자인운영", "01.홈페이지기획", "02.화면설계", "web_capture_to_screen_design")
        if contains(rel, r"요구사항|설문지"):
            return ("I.웹디자인운영", "01.홈페이지기획", "03.요구사항", "web_capture_to_requirements")
        if contains(rel, r"디자인 파일 1개씩|메인|서브|배너|포스터|상세|시안"):
            if contains(rel, r"메인"):
                return ("I.웹디자인운영", "02.디자인시안", "01.메인시안", "web_capture_to_main_design")
            if contains(rel, r"서브|상세|페이지"):
                return ("I.웹디자인운영", "02.디자인시안", "02.상세페이지", "web_capture_to_detail_design")
            return ("I.웹디자인운영", "02.디자인시안", "03.참고디자인", "web_capture_to_reference_design")
        if contains(rel, r"수정|에러|검수|보고|피드백"):
            return ("I.웹디자인운영", "03.퍼블리싱운영", "03.수정이력", "web_capture_to_revision_history")

    if current == "Q.직원확인-강사직원자료|01.직원자료|02.업무자료":
        if contains(rel, r"마케팅|블로그포스팅|SNS|카카오|포스팅"):
            if contains(rel, r"카카오"):
                return ("H.마케팅홍보", "02.SNS블로그", "03.카카오톡홍보", "staff_material_to_kakao_marketing")
            if contains(rel, r"블로그|포스팅"):
                return ("H.마케팅홍보", "02.SNS블로그", "01.블로그", "staff_material_to_blog_marketing")
            return ("H.마케팅홍보", "02.SNS블로그", "02.SNS콘텐츠", "staff_material_to_sns_marketing")
        if contains(rel, r"브로셔|리플렛|포스터|배너|홍보"):
            if contains(rel, r"배너|포스터"):
                return ("H.마케팅홍보", "01.브로셔홍보물", "02.배너이미지", "staff_material_to_banner_marketing")
            return ("H.마케팅홍보", "01.브로셔홍보물", "01.브로셔", "staff_material_to_brochure_marketing")

    if current == "P.직원확인-회계세무|02.급여보험|01.급여자료":
        if contains(rel, r"성적표|재학증명|student|school|학년"):
            return ("C.자녀", "01.학교학습", "03.학교행정", "payroll_to_child_school_admin")
        if contains(rel, r"몰타|비자|visa|refund|여행"):
            return ("D.개인취미여행", "02.여행", "02.여행자료", "payroll_to_personal_travel")
        if contains(rel, r"보험") and rel.startswith("개인\\"):
            return ("B.가족", "02.가족행정", "01.보험증빙", "payroll_to_family_insurance")
        if contains(rel, r"통장|은행|증권|주주명부|잔액|지불|계약서"):
            return ("P.직원확인-회계세무", "03.결산증빙", "02.증빙서류", "payroll_to_accounting_evidence")
        if contains(rel, r"세금|국세청|원천"):
            return ("P.직원확인-회계세무", "01.회계세무", "01.세무신고", "payroll_to_tax_filing")

    if current == "D.개인취미여행|01.취미|01.독서학습":
        if ext in {".wav", ".mp3", ".opal", ".opax"}:
            return ("D.개인취미여행", "01.취미", "02.문화콘텐츠", "hobby_study_to_culture_audio")
        if ext in {".dll", ".cab", ".msi", ".exe", ".qm", ".xml", ".inf", ".cat", ".egg", ".chm"}:
            return ("D.개인취미여행", "01.취미", "02.문화콘텐츠", "hobby_study_to_culture_program")
        if contains(rel, r"개인-|자서전|년간계획|인생|할일|습관|대화"):
            return ("D.개인취미여행", "01.취미", "03.취미기록", "hobby_study_to_hobby_record")
        if contains(rel, r"AI 윤리|AI윤리|인공지능윤리"):
            return ("L.AI윤리", "02.기획자료", "01.사업기획", "hobby_study_to_ai_ethics")
        if contains(rel, r"마케팅"):
            return ("H.마케팅홍보", "01.브로셔홍보물", "03.소개문안", "hobby_study_to_marketing")
        if contains(rel, r"사업|서비스|기획|컨설팅"):
            return ("E.기획전략", "01.사업기획", "03.신규사업", "hobby_study_to_new_business")

    if current == "A.공부연구|01.대학원|01.논문자료":
        if contains(rel, r"수업|강의|과제|교안"):
            return ("A.공부연구", "01.대학원", "02.수업자료", "graduate_paper_to_course_material")
        if contains(rel, r"일정|등록|재학|행정|성적|원서|지원"):
            return ("A.공부연구", "01.대학원", "03.행정일정", "graduate_paper_to_admin")

    return None


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Split oversized Proposal 4 buckets within the 3-level structure.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--merge-log", required=True)
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    working_root = workspace / "Sort_Complete" / "_Working"
    merged_root = working_root / "제안4_통합"
    output_dir = workspace / "Sort_Complete" / "08_AutoReview"
    log_dir = workspace / "Sort_Complete" / "_System" / "Logs"
    timestamp = now_stamp()

    merge_rows = load_rows(Path(args.merge_log).resolve())
    move_log_csv = output_dir / f"proposal4_split_large_buckets_log_{timestamp}.csv"
    checkpoint_json = output_dir / f"proposal4_split_large_buckets_checkpoint_{timestamp}.json"
    run_log = log_dir / f"step13_split_large_buckets_{timestamp}.log"

    moved_count = 0
    collision_count = 0
    skipped_count = 0
    missing_count = 0
    rule_counts: Counter[str] = Counter()
    log_rows: list[dict[str, str]] = []

    for row in merge_rows:
        choice = choose_target(row)
        if not choice:
            skipped_count += 1
            continue
        new_major, new_middle, new_subminor, rule_name = choice
        source = safe_under(Path(row["final_target_absolute_path"]), working_root)
        if not source.exists():
            missing_count += 1
            log_rows.append({
                "status": "MISSING",
                "relative_path": row["relative_path"],
                "source_absolute_path": str(source),
                "old_major": row["new_major"],
                "old_middle": row["new_middle"],
                "old_subminor": row["new_subminor"],
                "new_major": new_major,
                "new_middle": new_middle,
                "new_subminor": new_subminor,
                "rule_name": rule_name,
                "final_target_absolute_path": "",
            })
            continue
        target = safe_under(merged_root / new_major / new_middle / new_subminor / source.name, working_root)
        if source == target:
            skipped_count += 1
            continue
        final_target, collided = unique_target_path(target)
        if collided:
            collision_count += 1
        final_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(final_target))
        moved_count += 1
        rule_counts[rule_name] += 1
        log_rows.append({
            "status": "MOVED",
            "relative_path": row["relative_path"],
            "source_absolute_path": str(source),
            "old_major": row["new_major"],
            "old_middle": row["new_middle"],
            "old_subminor": row["new_subminor"],
            "new_major": new_major,
            "new_middle": new_middle,
            "new_subminor": new_subminor,
            "rule_name": rule_name,
            "final_target_absolute_path": str(final_target),
        })

    write_csv(
        move_log_csv,
        log_rows,
        [
            "status",
            "relative_path",
            "source_absolute_path",
            "old_major",
            "old_middle",
            "old_subminor",
            "new_major",
            "new_middle",
            "new_subminor",
            "rule_name",
            "final_target_absolute_path",
        ],
    )

    checkpoint = {
        "timestamp": datetime.now().isoformat(),
        "mode": "EXECUTE_SPLIT_LARGE_BUCKETS",
        "original_mutation": "none",
        "merged_root": str(merged_root),
        "merge_log_csv": str(Path(args.merge_log).resolve()),
        "move_log_csv": str(move_log_csv),
        "moved_count": moved_count,
        "collision_count": collision_count,
        "skipped_count": skipped_count,
        "missing_count": missing_count,
        "rule_counts": dict(rule_counts),
    }
    checkpoint_json.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "STEP 13 Split Large Buckets",
        f"Timestamp: {datetime.now().isoformat()}",
        "Mode: EXECUTE_SPLIT_LARGE_BUCKETS",
        "OriginalMutation: none",
        f"MergedRoot: {merged_root}",
        f"MergeLogCsv: {Path(args.merge_log).resolve()}",
        f"MoveLogCsv: {move_log_csv}",
        f"CheckpointJson: {checkpoint_json}",
        f"MovedCount: {moved_count}",
        f"CollisionCount: {collision_count}",
        f"SkippedCount: {skipped_count}",
        f"MissingCount: {missing_count}",
        "RuleCounts:",
    ]
    for rule_name, count in rule_counts.most_common():
        lines.append(f"  {rule_name}: {count}")
    run_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Move Log CSV: {move_log_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Moved: {moved_count}")
    print(f"Skipped: {skipped_count}")
    print(f"Missing: {missing_count}")
    print(f"Collisions: {collision_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

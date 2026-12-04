#!/usr/bin/env python3
"""
Build a current-path DRY_RUN classification from an existing Proposal 4 folder.

This script only reads files and writes reports under Sort_Complete. It does not
move, copy, delete, or rename source files.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


INTERNAL_ROOT_EXACT_FILES = {
    "AGENTS.md",
    "CLAUDE.md",
}
INTERNAL_ROOT_PREFIXES = (
    "build_working_inventory",
    "extract_and_tag",
    "extract_fast",
    "file_inventory",
    "find_duplicates",
    "run_batch",
    "sha_copy_search",
    "step2_",
    "step3_",
    "step6_",
    "step8_",
    "step9_",
    "tagged_batch_",
    "proposal4_",
    "mvp_",
)
INTERNAL_ROOT_SUFFIXES = (
    ".py",
    ".json",
    ".db",
    ".log",
)


MAJOR_HINTS = {
    "A.공부연구": ["공부", "연구", "대학원", "논문", "수업", "학습", "자격학습", "시험공부", "과제"],
    "B.가족": ["가족", "엄마", "아빠", "부모", "보험", "민원", "상담", "생활문서"],
    "C.자녀": ["자녀", "아이", "학교", "숙제", "성장", "돌봄", "유학", "report-도장"],
    "D.개인취미여행": ["개인", "취미", "여행", "사진", "영상", "캐나다", "유럽", "문화", "드라마", "음악", "바탕화면"],
    "E.기획전략": ["기획", "전략", "시장조사", "사업계획", "초안", "메모", "검토", "내부검토", "인수인계"],
    "F.영업제안": ["영업", "제안", "제안서", "proposal", "견적", "가격표", "단가", "회사소개"],
    "G.거래처관리": ["거래처", "고객", "업체", "클라이언트", "미팅", "문의", "요청"],
    "H.마케팅홍보": ["마케팅", "홍보", "블로그", "sns", "인스타", "카카오", "배너", "행사", "박람회"],
    "I.웹디자인운영": ["웹", "홈페이지", "디자인", "랜딩", "화면", "ui", "ux", "와이어", "퍼블리싱", "캡처"],
    "J.교육사업": ["교육", "강의", "강사", "커리큘럼", "교안", "수업", "테솔", "tesol", "출석"],
    "K.번역통번역": ["번역", "통역", "mtpe", "trados", "고전번역", "번역견적"],
    "L.AI윤리": ["ai윤리", "ai 윤리", "인공지능윤리", "ethics", "윤리"],
    "M.자격시험": ["자격", "시험", "cbt", "문항", "문제", "채점", "접수", "자격증"],
    "N.IT개발시스템": ["개발", "시스템", "db", "database", "api", "스크립트", "자동화", "배치", "코딩", "프로그램"],
    "O.직원확인-인사": ["인사", "채용", "면접", "이력서", "근로계약", "입사", "퇴사", "직원확인"],
    "P.직원확인-회계세무": ["회계", "세무", "급여", "보험", "원천징수", "부가세", "계산", "정산"],
    "Q.직원확인-강사직원자료": ["직원", "강사", "인턴", "아르바이트", "업무일지", "업무확인"],
    "R.법무소송보관": ["법무", "소송", "고소", "고소장", "변호사", "법률", "내용증명", "분쟁"],
    "S.계약협약보관": ["계약", "협약", "mou", "거래문서", "발주", "납품", "계약서"],
    "T.정부지원인증보관": ["정부지원", "지원금", "nia", "인증", "특허", "벤처", "공문제출", "등록"],
    "U.종결증빙보관": ["종결", "증빙", "공문", "마감", "완료", "백업", "참고", "archive"],
}


SUB_HINTS = {
    "01.스크립트": [".py", ".ps1", ".bat", ".cmd", ".js", ".ts"],
    "01.인벤토리": ["inventory", "인벤토리"],
    "02.로그리포트": ["log", "로그", "report", "리포트"],
    "01.사진영상": [".jpg", ".jpeg", ".png", ".gif", ".mp4", ".avi", ".mkv", ".mov"],
    "01.개인사진": [".jpg", ".jpeg", ".png", "사진"],
    "02.가족사진": ["가족사진", "엄마", "아빠", "자녀"],
    "03.영상보관": [".mp4", ".avi", ".mkv", ".mov", "영상"],
    "01.시장리서치": ["시장조사", "리서치"],
    "01.기획초안": ["초안", "기획"],
    "02.회의검토": ["회의", "검토"],
    "01.교육사업": ["교육", "강의", "테솔", "tesol"],
    "02.번역사업": ["번역", "통역", "mtpe"],
    "03.AI시장": ["ai", "인공지능"],
    "01.견적안": ["견적", "가격", "단가"],
    "01.제안서": ["제안서", "proposal"],
    "01.이력서": ["이력서"],
    "02.면접자료": ["면접"],
    "01.고소장초안": ["고소장", "고소"],
    "01.계약서": ["계약서"],
    "01.공문": ["공문"],
    "02.증빙서류": ["증빙"],
    "03.기타참고": ["참고", "기타"],
}


@dataclass
class ProposalTree:
    majors: dict[str, dict[str, list[str]]]
    relative_dirs: list[str]


@dataclass
class Assignment:
    relative_path: str
    decision: str
    confidence: int
    major: str
    middle: str
    subminor: str
    reason: str
    target_relative_path: str
    source_size_bytes: int


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def clean_label(label: str) -> str:
    return re.sub(r"^[A-Z]\.|^\d+\.", "", label).strip().lower()


def rel_text(path: Path, root: Path) -> str:
    return str(path.relative_to(root)).replace("/", "\\")


def read_proposal_tree(proposal_root: Path) -> ProposalTree:
    majors: dict[str, dict[str, list[str]]] = {}
    relative_dirs: list[str] = []
    for major_dir in sorted([p for p in proposal_root.iterdir() if p.is_dir()], key=lambda p: p.name):
        major_map: dict[str, list[str]] = {}
        relative_dirs.append(rel_text(major_dir, proposal_root))
        for middle_dir in sorted([p for p in major_dir.iterdir() if p.is_dir()], key=lambda p: p.name):
            relative_dirs.append(rel_text(middle_dir, proposal_root))
            subminors = []
            for sub_dir in sorted([p for p in middle_dir.iterdir() if p.is_dir()], key=lambda p: p.name):
                relative_dirs.append(rel_text(sub_dir, proposal_root))
                subminors.append(sub_dir.name)
            major_map[middle_dir.name] = subminors
        majors[major_dir.name] = major_map
    return ProposalTree(majors=majors, relative_dirs=relative_dirs)


def should_skip(path: Path, working_root: Path) -> bool:
    relative = rel_text(path, working_root)
    parts = relative.split("\\")
    if parts[0] in {"__pycache__", "제안4_실행"}:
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


def file_inventory(working_root: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    paths: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(working_root):
        dirnames.sort()
        filenames.sort()
        base = Path(dirpath)
        for filename in filenames:
            paths.append(base / filename)
    for path in paths:
        relative = rel_text(path, working_root)
        parts = relative.split("\\")
        stat = path.stat()
        rows.append({
            "relative_path": relative,
            "file_name": path.name,
            "extension": path.suffix.lower(),
            "size_bytes": str(stat.st_size),
            "modified_time": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "depth_1": parts[0] if len(parts) > 1 else "",
            "depth_2": parts[1] if len(parts) > 2 else "",
            "depth_3": parts[2] if len(parts) > 3 else "",
            "depth_4": parts[3] if len(parts) > 4 else "",
            "skip_internal": "Y" if should_skip(path, working_root) else "N",
        })
    return rows


def score_keywords(text: str, keywords: list[str]) -> int:
    score = 0
    for keyword in keywords:
        key = keyword.lower()
        if key and key in text:
            score += 3 if len(key) >= 3 else 1
    return score


def choose_first(tree: ProposalTree, major_hint: str, middle_hint: str | None = None, sub_hint: str | None = None) -> tuple[str, str, str]:
    major = major_hint if major_hint in tree.majors else next(iter(tree.majors))
    middle_map = tree.majors[major]
    middle = middle_hint if middle_hint in middle_map else next(iter(middle_map))
    subminors = middle_map[middle]
    subminor = sub_hint if sub_hint in subminors else subminors[0]
    return major, middle, subminor


def classify_row(tree: ProposalTree, row: dict[str, str]) -> Assignment:
    text = " ".join([
        row["relative_path"],
        row["file_name"],
        row["extension"],
        row["depth_1"],
        row["depth_2"],
        row["depth_3"],
        row["depth_4"],
    ]).lower()

    ext = row["extension"]
    if ext in {".py", ".ps1", ".bat", ".cmd", ".js", ".ts"}:
        major, middle, subminor = choose_first(tree, "N.IT개발시스템", "01.개발", "01.스크립트")
        return make_assignment(row, "AUTO", 92, major, middle, subminor, f"extension:{ext}")

    if row["file_name"].lower().startswith(("inventory", "tagged_")):
        major, middle, subminor = choose_first(tree, "N.IT개발시스템", "03.운영개선", "01.인벤토리")
        return make_assignment(row, "AUTO", 88, major, middle, subminor, "generated_inventory")

    media_exts = {".jpg", ".jpeg", ".png", ".gif", ".mp4", ".avi", ".mkv", ".mov"}
    if ext in media_exts:
        if any(word in text for word in ["캡처", "capture", "스크린샷", "화면", "디자인"]):
            major, middle, subminor = choose_first(tree, "I.웹디자인운영", "03.퍼블리싱운영", "02.캡처검수")
            return make_assignment(row, "AUTO", 82, major, middle, subminor, f"media_work:{ext}")
        major, middle, subminor = choose_first(tree, "D.개인취미여행", "03.사진영상", "01.개인사진")
        return make_assignment(row, "REVIEW", 55, major, middle, subminor, f"media_default:{ext}")

    major_scores: dict[str, int] = defaultdict(int)
    middle_scores: dict[tuple[str, str], int] = defaultdict(int)
    sub_scores: dict[tuple[str, str, str], int] = defaultdict(int)

    for major, middle_map in tree.majors.items():
        major_scores[major] += score_keywords(text, [clean_label(major)])
        major_scores[major] += score_keywords(text, MAJOR_HINTS.get(major, []))
        for middle, subminors in middle_map.items():
            middle_scores[(major, middle)] += score_keywords(text, [clean_label(middle)])
            middle_scores[(major, middle)] += score_keywords(text, SUB_HINTS.get(middle, []))
            for subminor in subminors:
                sub_scores[(major, middle, subminor)] += score_keywords(text, [clean_label(subminor)])
                sub_scores[(major, middle, subminor)] += score_keywords(text, SUB_HINTS.get(subminor, []))

    for (major, middle), score in middle_scores.items():
        if score:
            major_scores[major] += score
    for (major, middle, subminor), score in sub_scores.items():
        if score:
            major_scores[major] += score
            middle_scores[(major, middle)] += score

    ranked_majors = sorted(major_scores.items(), key=lambda item: item[1], reverse=True)
    top_major, top_major_score = ranked_majors[0] if ranked_majors else ("U.종결증빙보관", 0)
    second_major_score = ranked_majors[1][1] if len(ranked_majors) > 1 else 0

    if top_major_score <= 0:
        major, middle, subminor = choose_first(tree, "U.종결증빙보관", "03.참고보관", "03.기타참고")
        return make_assignment(row, "REVIEW", 10, major, middle, subminor, "fallback:no_keyword")

    candidate_middles = tree.majors[top_major]
    ranked_middles = sorted(
        [(middle, middle_scores[(top_major, middle)]) for middle in candidate_middles],
        key=lambda item: item[1],
        reverse=True,
    )
    middle = ranked_middles[0][0] if ranked_middles and ranked_middles[0][1] > 0 else next(iter(candidate_middles))
    candidate_subs = candidate_middles[middle]
    ranked_subs = sorted(
        [(sub, sub_scores[(top_major, middle, sub)]) for sub in candidate_subs],
        key=lambda item: item[1],
        reverse=True,
    )
    subminor = ranked_subs[0][0] if ranked_subs and ranked_subs[0][1] > 0 else candidate_subs[0]

    margin = top_major_score - second_major_score
    confidence = min(99, 35 + top_major_score * 4 + margin * 3)
    decision = "AUTO" if top_major_score >= 9 and margin >= 3 else "REVIEW"
    reason = f"major_score:{top_major_score};margin:{margin}"
    return make_assignment(row, decision, confidence, top_major, middle, subminor, reason)


def make_assignment(
    row: dict[str, str],
    decision: str,
    confidence: int,
    major: str,
    middle: str,
    subminor: str,
    reason: str,
) -> Assignment:
    target = f"제안4_실행\\{decision}\\{major}\\{middle}\\{subminor}\\{row['file_name']}"
    return Assignment(
        relative_path=row["relative_path"],
        decision=decision,
        confidence=confidence,
        major=major,
        middle=middle,
        subminor=subminor,
        reason=reason,
        target_relative_path=target,
        source_size_bytes=int(row["size_bytes"]),
    )


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create current-path Proposal 4 DRY_RUN assignments.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--proposal-root", required=True)
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    sort_root = workspace / "Sort_Complete"
    working_root = sort_root / "_Working"
    proposal_root = Path(args.proposal_root).resolve()
    inventory_dir = sort_root / "_System" / "Inventory"
    log_dir = sort_root / "_System" / "Logs"
    output_dir = sort_root / "08_AutoReview"

    timestamp = now_stamp()
    inventory_csv = inventory_dir / f"inventory_current_proposal4_{timestamp}.csv"
    assignment_csv = output_dir / f"proposal4_current_assignments_{timestamp}.csv"
    checkpoint_json = output_dir / f"proposal4_current_checkpoint_{timestamp}.json"
    run_log = log_dir / f"step8_current_proposal4_dryrun_{timestamp}.log"

    tree = read_proposal_tree(proposal_root)
    inventory_rows = file_inventory(working_root)
    write_csv(
        inventory_csv,
        inventory_rows,
        ["relative_path", "file_name", "extension", "size_bytes", "modified_time", "depth_1", "depth_2", "depth_3", "depth_4", "skip_internal"],
    )

    eligible_rows = [
        row for row in inventory_rows
        if row["skip_internal"] != "Y" and int(row["size_bytes"] or "0") > 0
    ]
    skipped_internal = sum(1 for row in inventory_rows if row["skip_internal"] == "Y")
    skipped_zero = sum(1 for row in inventory_rows if row["skip_internal"] != "Y" and int(row["size_bytes"] or "0") == 0)
    assignments = [classify_row(tree, row) for row in eligible_rows]

    assignment_dicts = [assignment.__dict__ for assignment in assignments]
    write_csv(
        assignment_csv,
        assignment_dicts,
        ["relative_path", "decision", "confidence", "major", "middle", "subminor", "reason", "target_relative_path", "source_size_bytes"],
    )

    decision_counts = Counter(assignment.decision for assignment in assignments)
    major_counts = Counter(assignment.major for assignment in assignments)
    total_bytes = sum(assignment.source_size_bytes for assignment in assignments)
    checkpoint = {
        "timestamp": datetime.now().isoformat(),
        "mode": "DRY_RUN",
        "original_mutation": "none",
        "workspace": str(workspace),
        "working_root": str(working_root),
        "proposal_root": str(proposal_root),
        "proposal_major_count": len(tree.majors),
        "proposal_directory_count": len(tree.relative_dirs),
        "inventory_csv": str(inventory_csv),
        "assignment_csv": str(assignment_csv),
        "eligible_files": len(assignments),
        "eligible_bytes": total_bytes,
        "skipped_internal": skipped_internal,
        "skipped_zero_byte": skipped_zero,
        "auto_count": decision_counts.get("AUTO", 0),
        "review_count": decision_counts.get("REVIEW", 0),
    }
    checkpoint_json.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "STEP 8 Current Proposal 4 DRY_RUN Classification",
        f"Timestamp: {datetime.now().isoformat()}",
        f"Mode: DRY_RUN",
        f"OriginalMutation: none",
        f"Workspace: {workspace}",
        f"WorkingRoot: {working_root}",
        f"ProposalRoot: {proposal_root}",
        f"ProposalMajorCount: {len(tree.majors)}",
        f"ProposalDirectoryCount: {len(tree.relative_dirs)}",
        f"InventoryCsv: {inventory_csv}",
        f"AssignmentCsv: {assignment_csv}",
        f"CheckpointJson: {checkpoint_json}",
        f"TotalWorkingFiles: {len(inventory_rows)}",
        f"EligibleFiles: {len(assignments)}",
        f"EligibleBytes: {total_bytes}",
        f"SkippedInternal: {skipped_internal}",
        f"SkippedZeroByte: {skipped_zero}",
        f"AutoCount: {decision_counts.get('AUTO', 0)}",
        f"ReviewCount: {decision_counts.get('REVIEW', 0)}",
        "MajorCounts:",
    ]
    for major, count in major_counts.most_common():
        lines.append(f"  {major}: {count}")
    run_log.parent.mkdir(parents=True, exist_ok=True)
    run_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Inventory CSV: {inventory_csv}")
    print(f"Assignment CSV: {assignment_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Eligible Files: {len(assignments)}")
    print(f"AUTO: {decision_counts.get('AUTO', 0)}")
    print(f"REVIEW: {decision_counts.get('REVIEW', 0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

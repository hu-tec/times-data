#!/usr/bin/env python3
"""
Apply quality-review corrections and merge AUTO/REVIEW into one Proposal 4 tree.

This script only moves files inside Sort_Complete/_Working.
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


def already_merged(target: Path) -> bool:
    if target.exists():
        return True
    parent = target.parent
    if not parent.exists():
        return False
    stem = target.stem
    suffix = target.suffix
    return any(parent.glob(f"{stem}__dup*{suffix}"))


def norm(text: str) -> str:
    return text.lower()


def contains(text: str, pattern: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def target_row(major: str, middle: str, subminor: str, reason: str) -> dict[str, str]:
    return {
        "major": major,
        "middle": middle,
        "subminor": subminor,
        "correction_reason": reason,
    }


def classify_business_media(path: str) -> dict[str, str] | None:
    if contains(path, r"개인사진 자료"):
        return None
    if contains(path, r"가족|딸|아들|엄마|아빠"):
        return target_row("B.가족", "01.가족기록", "01.사진영상", "family_media_keyword")
    if contains(path, r"거래처사람별|교수님|거래처|고객|업체|클라이언트"):
        sub = "01.교육거래처" if contains(path, r"교수|강사|교육") else "03.기타거래처"
        return target_row("G.거래처관리", "01.거래처별", sub, "client_path_keyword")
    if contains(path, r"변호사|경찰서|소송|고소|노동청|과징금|독촉장|증거|법률"):
        if contains(path, r"변호사|법률|금감원|EasyLaw|과태료"):
            return target_row("R.법무소송보관", "03.법률검토", "03.참고법률", "legal_reference_keyword")
        return target_row("R.법무소송보관", "01.소송", "03.증빙자료", "litigation_keyword")
    if contains(path, r"회계|세금|급여|통장|은행|주주명부|증권|결산|국세청|원천징수|보험"):
        if contains(path, r"급여|보험|4대보험|연말정산"):
            return target_row("P.직원확인-회계세무", "02.급여보험", "01.급여자료", "payroll_keyword")
        if contains(path, r"세금|국세청|원천"):
            return target_row("P.직원확인-회계세무", "01.회계세무", "01.세무신고", "tax_keyword")
        return target_row("P.직원확인-회계세무", "03.결산증빙", "02.증빙서류", "accounting_evidence_keyword")
    if contains(path, r"채용|면접|이력서"):
        return target_row("O.직원확인-인사", "01.채용면접", "02.면접자료", "hr_keyword")
    if contains(path, r"직원|조교|알바|강사"):
        return target_row("Q.직원확인-강사직원자료", "01.직원자료", "02.업무자료", "staff_keyword")
    if contains(path, r"홈페이지|홈피|퍼블|화면|디자인|html|css|웹사이트|인트라|ui|ux"):
        if contains(path, r"\.html$|\.css$|\.js$|작업물-퍼블|퍼블"):
            return target_row("I.웹디자인운영", "03.퍼블리싱운영", "01.퍼블파일", "publishing_keyword")
        if contains(path, r"캡처|capture|png$|jpg$|jpeg$"):
            return target_row("I.웹디자인운영", "03.퍼블리싱운영", "02.캡처검수", "web_image_keyword")
        if contains(path, r"화면|설계|시나리오"):
            return target_row("I.웹디자인운영", "01.홈페이지기획", "02.화면설계", "web_planning_keyword")
        return target_row("I.웹디자인운영", "01.홈페이지기획", "01.사이트구성", "website_keyword")
    if contains(path, r"브로셔|리플렛|광고|포스터|배너"):
        sub = "02.배너이미지" if contains(path, r"배너|포스터|광고") else "01.브로셔"
        return target_row("H.마케팅홍보", "01.브로셔홍보물", sub, "marketing_material_keyword")
    if contains(path, r"카드뉴스|블로그|sns|카카오"):
        sub = "03.카카오톡홍보" if contains(path, r"카카오") else "02.SNS콘텐츠"
        return target_row("H.마케팅홍보", "02.SNS블로그", sub, "sns_keyword")
    if contains(path, r"박람회|설명회|행사|활동사진"):
        return target_row("H.마케팅홍보", "03.행사박람회", "02.운영자료", "event_keyword")
    if contains(path, r"제안서|제안|견적|단가|회사소개|포트폴리오"):
        if contains(path, r"견적|단가|가격"):
            return target_row("F.영업제안", "02.견적단가", "02.견적서", "quotation_keyword")
        if contains(path, r"회사소개|포트폴리오"):
            return target_row("F.영업제안", "03.영업자료", "01.회사소개", "sales_material_keyword")
        return target_row("F.영업제안", "01.제안서", "03.정부제안", "proposal_keyword")
    if contains(path, r"시장조사|인수인계|참조|양식|메뉴얼|매뉴얼|로드맵|기획|자료"):
        return target_row("E.기획전략", "03.내부검토", "03.참고메모", "planning_reference_keyword")
    return target_row("E.기획전략", "03.내부검토", "03.참고메모", "business_media_default")


def classify_gov_media(path: str) -> dict[str, str]:
    if contains(path, r"정부지원금 신청|정부지원|지원금|NIA|니아|중소기업확인서|인증|특허"):
        if contains(path, r"결과|통보"):
            return target_row("T.정부지원인증보관", "01.정부지원금", "03.결과통보", "gov_result_keyword")
        return target_row("T.정부지원인증보관", "01.정부지원금", "02.제출자료", "gov_support_keyword")
    if contains(path, r"공문|평가|보완|제출"):
        return target_row("T.정부지원인증보관", "03.대외제출", "02.평가대응", "external_submission_keyword")
    if contains(path, r"카드뉴스|블로그|sns|카카오"):
        return target_row("H.마케팅홍보", "02.SNS블로그", "02.SNS콘텐츠", "gov_marketing_keyword")
    if contains(path, r"포스터|광고|리플렛|배너|신문광고"):
        return target_row("H.마케팅홍보", "01.브로셔홍보물", "02.배너이미지", "gov_promo_design_keyword")
    if contains(path, r"박람회|설명회|행사|활동사진|초청장"):
        return target_row("H.마케팅홍보", "03.행사박람회", "02.운영자료", "gov_event_keyword")
    return target_row("T.정부지원인증보관", "01.정부지원금", "02.제출자료", "gov_media_default")


def classify_study_business(path: str) -> dict[str, str]:
    if contains(path, r"EasyLaw|금감원|법률|과태료|변호사|소송"):
        return target_row("R.법무소송보관", "03.법률검토", "03.참고법률", "legal_reference_reclass")
    if contains(path, r"홈페이지|홈피|웹|시나리오|퍼블|화면|브로셔"):
        if contains(path, r"시나리오|화면|설계"):
            return target_row("I.웹디자인운영", "01.홈페이지기획", "02.화면설계", "website_scenario_reclass")
        return target_row("I.웹디자인운영", "01.홈페이지기획", "01.사이트구성", "website_reference_reclass")
    return target_row("E.기획전략", "03.내부검토", "03.참고메모", "study_to_planning_reclass")


def classify_fallback(path: str) -> dict[str, str]:
    if contains(path, r"긍정심리|심리학|대학원|스터디|논문"):
        return target_row("A.공부연구", "01.대학원", "01.논문자료", "study_fallback_reclass")
    if contains(path, r"딸|자녀|아이"):
        return target_row("C.자녀", "03.상담돌봄", "01.상담기록", "child_fallback_reclass")
    if contains(path, r"가족"):
        return target_row("B.가족", "01.가족기록", "02.생활문서", "family_fallback_reclass")
    if contains(path, r"각서|지불각서"):
        return target_row("S.계약협약보관", "02.협약서", "03.확인각서", "agreement_fallback_reclass")
    if contains(path, r"국세청|세무|제출|구룡건설"):
        return target_row("P.직원확인-회계세무", "03.결산증빙", "02.증빙서류", "tax_submission_reclass")
    if contains(path, r"인테리어|가구|투시도|아파트|솜다리|스튜디오"):
        return target_row("E.기획전략", "01.사업기획", "03.신규사업", "interior_project_reclass")
    if contains(path, r"프로젝트|설립|컨설팅"):
        return target_row("E.기획전략", "01.사업기획", "03.신규사업", "project_fallback_reclass")
    if contains(path, r"수정안|연습용|진행|요점 정리|문서"):
        return target_row("E.기획전략", "03.내부검토", "01.기획초안", "draft_fallback_reclass")
    return target_row("E.기획전략", "03.내부검토", "03.참고메모", "generic_fallback_reclass")


def classify_web_domain(path: str) -> dict[str, str]:
    if contains(path, r"번역"):
        return target_row("K.번역통번역", "01.번역자료", "02.번역기획", "translation_domain_reclass")
    if contains(path, r"윤리|ai 윤리|ai윤리|인공지능윤리"):
        return target_row("L.AI윤리", "02.기획자료", "02.홈페이지기획", "ai_ethics_domain_reclass")
    return target_row("I.웹디자인운영", "01.홈페이지기획", "01.사이트구성", "web_domain_keep")


ISSUE_PRIORITY = {
    "PERSONAL_MEDIA_BUT_GOV_PROJECT_PATH": 1,
    "STUDY_BUT_STAFF_BUSINESS_REFERENCE": 2,
    "WEB_FOLDER_BUT_BUSINESS_DOMAIN_CONTENT": 3,
    "PERSONAL_MEDIA_BUT_BUSINESS_PATH": 4,
    "FALLBACK_ARCHIVE_ASSIGNMENT": 5,
}


def choose_correction(path: str, issue_rows: list[dict[str, str]]) -> dict[str, str] | None:
    actionable = [row for row in issue_rows if row["severity"] in {"HIGH", "MEDIUM"}]
    if not actionable:
        return None
    actionable.sort(key=lambda row: ISSUE_PRIORITY.get(row["issue_type"], 99))
    issue_type = actionable[0]["issue_type"]
    if issue_type == "PERSONAL_MEDIA_BUT_GOV_PROJECT_PATH":
        return classify_gov_media(path)
    if issue_type == "STUDY_BUT_STAFF_BUSINESS_REFERENCE":
        return classify_study_business(path)
    if issue_type == "WEB_FOLDER_BUT_BUSINESS_DOMAIN_CONTENT":
        return classify_web_domain(path)
    if issue_type == "PERSONAL_MEDIA_BUT_BUSINESS_PATH":
        return classify_business_media(path)
    if issue_type == "FALLBACK_ARCHIVE_ASSIGNMENT":
        return classify_fallback(path)
    return None


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Reclassify flagged Proposal 4 files and merge AUTO/REVIEW.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--assignment", required=True)
    parser.add_argument("--auto-log", required=True)
    parser.add_argument("--review-log", required=True)
    parser.add_argument("--issue-csv", required=True)
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    sort_root = workspace / "Sort_Complete"
    working_root = sort_root / "_Working"
    execution_root = working_root / "제안4_실행"
    merged_root = working_root / "제안4_통합"
    output_dir = sort_root / "08_AutoReview"
    log_dir = sort_root / "_System" / "Logs"
    timestamp = now_stamp()

    assignment_rows = load_rows(Path(args.assignment).resolve())
    auto_logs = load_rows(Path(args.auto_log).resolve())
    review_logs = load_rows(Path(args.review_log).resolve())
    issue_rows = load_rows(Path(args.issue_csv).resolve())

    current_path_map: dict[str, str] = {}
    for row in auto_logs + review_logs:
        if row.get("status") == "MOVED":
            current_path_map[row["source_relative_path"]] = row["final_target_absolute_path"]

    issue_map: dict[str, list[dict[str, str]]] = {}
    for row in issue_rows:
        issue_map.setdefault(row["relative_path"], []).append(row)

    merge_log_csv = output_dir / f"proposal4_reclassify_merge_log_{timestamp}.csv"
    checkpoint_json = output_dir / f"proposal4_reclassify_merge_checkpoint_{timestamp}.json"
    run_log = log_dir / f"step11_proposal4_reclassify_merge_{timestamp}.log"

    move_rows: list[dict[str, str]] = []
    moved_count = 0
    missing_count = 0
    collision_count = 0
    corrected_count = 0
    merged_only_count = 0
    already_merged_count = 0
    correction_reason_counts: Counter[str] = Counter()

    working_root_resolved = working_root.resolve()
    merged_root_resolved = merged_root.resolve()

    for row in assignment_rows:
        relative_path = row["relative_path"]
        source_hint = current_path_map.get(relative_path)
        if not source_hint:
            missing_count += 1
            move_rows.append({
                "status": "MISSING_MAP",
                "relative_path": relative_path,
                "source_absolute_path": "",
                "from_decision": row["decision"],
                "old_major": row["major"],
                "old_middle": row["middle"],
                "old_subminor": row["subminor"],
                "new_major": "",
                "new_middle": "",
                "new_subminor": "",
                "correction_reason": "missing_move_log_mapping",
                "final_target_absolute_path": "",
                "source_size_bytes": row["source_size_bytes"],
            })
            continue

        source = safe_under(Path(source_hint), working_root_resolved)

        correction = choose_correction(relative_path, issue_map.get(relative_path, []))
        if correction:
            new_major = correction["major"]
            new_middle = correction["middle"]
            new_subminor = correction["subminor"]
            correction_reason = correction["correction_reason"]
            corrected_count += 1
            correction_reason_counts[correction_reason] += 1
        else:
            new_major = row["major"]
            new_middle = row["middle"]
            new_subminor = row["subminor"]
            correction_reason = "merge_without_reclassify"
            merged_only_count += 1

        target = safe_under(
            merged_root_resolved / new_major / new_middle / new_subminor / Path(source).name,
            working_root_resolved,
        )
        if not source.exists():
            if already_merged(target):
                already_merged_count += 1
                move_rows.append({
                    "status": "ALREADY_MERGED",
                    "relative_path": relative_path,
                    "source_absolute_path": str(source),
                    "from_decision": row["decision"],
                    "old_major": row["major"],
                    "old_middle": row["middle"],
                    "old_subminor": row["subminor"],
                    "new_major": new_major,
                    "new_middle": new_middle,
                    "new_subminor": new_subminor,
                    "correction_reason": correction_reason,
                    "final_target_absolute_path": str(target),
                    "source_size_bytes": row["source_size_bytes"],
                })
                continue
            missing_count += 1
            move_rows.append({
                "status": "MISSING_FILE",
                "relative_path": relative_path,
                "source_absolute_path": str(source),
                "from_decision": row["decision"],
                "old_major": row["major"],
                "old_middle": row["middle"],
                "old_subminor": row["subminor"],
                "new_major": new_major,
                "new_middle": new_middle,
                "new_subminor": new_subminor,
                "correction_reason": correction_reason,
                "final_target_absolute_path": str(target),
                "source_size_bytes": row["source_size_bytes"],
            })
            continue
        final_target, collided = unique_target_path(target)
        if collided:
            collision_count += 1
        final_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(final_target))
        moved_count += 1

        move_rows.append({
            "status": "MOVED",
            "relative_path": relative_path,
            "source_absolute_path": str(source),
            "from_decision": row["decision"],
            "old_major": row["major"],
            "old_middle": row["middle"],
            "old_subminor": row["subminor"],
            "new_major": new_major,
            "new_middle": new_middle,
            "new_subminor": new_subminor,
            "correction_reason": correction_reason,
            "final_target_absolute_path": str(final_target),
            "source_size_bytes": row["source_size_bytes"],
        })

    fieldnames = [
        "status",
        "relative_path",
        "source_absolute_path",
        "from_decision",
        "old_major",
        "old_middle",
        "old_subminor",
        "new_major",
        "new_middle",
        "new_subminor",
        "correction_reason",
        "final_target_absolute_path",
        "source_size_bytes",
    ]
    write_csv(merge_log_csv, move_rows, fieldnames)

    checkpoint = {
        "timestamp": datetime.now().isoformat(),
        "mode": "EXECUTE_RECLASSIFY_AND_MERGE",
        "original_mutation": "none",
        "workspace": str(workspace),
        "working_root": str(working_root),
        "execution_root": str(execution_root),
        "merged_root": str(merged_root),
        "assignment_csv": str(Path(args.assignment).resolve()),
        "issue_csv": str(Path(args.issue_csv).resolve()),
        "merge_log_csv": str(merge_log_csv),
        "assigned_rows": len(assignment_rows),
        "moved_count": moved_count,
        "already_merged_count": already_merged_count,
        "missing_count": missing_count,
        "collision_count": collision_count,
        "corrected_count": corrected_count,
        "merged_only_count": merged_only_count,
        "correction_reason_counts": dict(correction_reason_counts),
    }
    checkpoint_json.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "STEP 11 Proposal 4 Reclassify And Merge",
        f"Timestamp: {datetime.now().isoformat()}",
        "Mode: EXECUTE_RECLASSIFY_AND_MERGE",
        "OriginalMutation: none",
        f"ExecutionRoot: {execution_root}",
        f"MergedRoot: {merged_root}",
        f"AssignmentCsv: {Path(args.assignment).resolve()}",
        f"IssueCsv: {Path(args.issue_csv).resolve()}",
        f"MergeLogCsv: {merge_log_csv}",
        f"CheckpointJson: {checkpoint_json}",
        f"AssignedRows: {len(assignment_rows)}",
        f"MovedCount: {moved_count}",
        f"AlreadyMergedCount: {already_merged_count}",
        f"MissingCount: {missing_count}",
        f"CollisionCount: {collision_count}",
        f"CorrectedCount: {corrected_count}",
        f"MergedOnlyCount: {merged_only_count}",
        "CorrectionReasonCounts:",
    ]
    for reason, count in correction_reason_counts.most_common():
        lines.append(f"  {reason}: {count}")
    run_log.parent.mkdir(parents=True, exist_ok=True)
    run_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Merge Log CSV: {merge_log_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Assigned Rows: {len(assignment_rows)}")
    print(f"Moved: {moved_count}")
    print(f"Already Merged: {already_merged_count}")
    print(f"Corrected: {corrected_count}")
    print(f"Missing: {missing_count}")
    print(f"Collisions: {collision_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Audit current merged Proposal 4 classification after large-bucket splitting.

This script is read-only for classified files. It reconstructs the current
location of each file from the merge/split logs and flags likely odd placements.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path


def now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def load_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def contains(text: str, pattern: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def add_issue(issues: list[dict[str, str]], row: dict[str, str], issue_type: str, severity: str, why: str, suggestion: str) -> None:
    issues.append({
        "severity": severity,
        "issue_type": issue_type,
        "relative_path": row["relative_path"],
        "current_major": row["current_major"],
        "current_middle": row["current_middle"],
        "current_subminor": row["current_subminor"],
        "current_absolute_path": row["current_absolute_path"],
        "suggestion": suggestion,
        "why": why,
    })


def review_row(row: dict[str, str], issues: list[dict[str, str]]) -> None:
    path = row["relative_path"]
    major = row["current_major"]
    middle = row["current_middle"]
    subminor = row["current_subminor"]

    if major == "D.개인취미여행" and contains(path, r"정부지원|NIA|니아|프로젝트-정부제안서|관공서|산업부"):
        add_issue(
            issues, row, "PERSONAL_BUT_GOV_PATH", "HIGH",
            "개인취미여행으로 분류됐지만 정부지원/NIA/관공서/정부제안서 경로",
            "T.정부지원인증보관 또는 H.마케팅홍보/E.기획전략 검토",
        )
    elif major == "D.개인취미여행" and contains(path, r"거래처|교수님|고객|업체|클라이언트|회사|업무|기획|시장조사|마케팅|법률|세금|채용|직원"):
        add_issue(
            issues, row, "PERSONAL_BUT_WORK_PATH", "MEDIUM",
            "개인취미여행으로 분류됐지만 업무성 경로 키워드 다수",
            "G/H/E/P/Q/R/O 중 목적 기준 재검토",
        )

    if major == "P.직원확인-회계세무" and contains(path, r"몰타|비자|student|재학증명|성적표|학교|딸|가족|여행"):
        add_issue(
            issues, row, "ACCOUNTING_BUT_FAMILY_TRAVEL_PATH", "HIGH",
            "회계세무로 분류됐지만 가족/자녀/여행 문맥이 강함",
            "C.자녀, B.가족, D.개인취미여행 쪽 재검토",
        )

    if major == "Q.직원확인-강사직원자료" and contains(path, r"블로그포스팅|SNS|카카오|브로셔|리플렛|포스터|배너|홍보"):
        add_issue(
            issues, row, "STAFF_BUT_MARKETING_PATH", "HIGH",
            "직원자료로 분류됐지만 홍보/콘텐츠 제작 문맥이 강함",
            "H.마케팅홍보로 재검토",
        )

    if major == "I.웹디자인운영" and middle == "03.퍼블리싱운영" and subminor == "02.캡처검수" and contains(path, r"문서 다보임|회사 모바일|KakaoTalk|스크린샷|capture|캡쳐"):
        return
    if major == "I.웹디자인운영" and contains(path, r"번역 홈페이지|윤리 홈페이지|고전 번역 홈페이지|윤리 홈페이지 목차"):
        add_issue(
            issues, row, "WEB_BUT_DOMAIN_CONTENT", "MEDIUM",
            "웹디자인으로 분류됐지만 번역/AI윤리 콘텐츠 성격이 강함",
            "K.번역통번역 또는 L.AI윤리와 비교 검토",
        )

    if major == "A.공부연구" and contains(path, r"EasyLaw|금감원|법률|홈페이지 시나리오|브로셔|직원-현재,예전|기획안 모음"):
        add_issue(
            issues, row, "STUDY_BUT_REFERENCE_WORK_PATH", "HIGH",
            "공부연구로 분류됐지만 업무 참고자료/법률/홈페이지 문맥",
            "E.기획전략, I.웹디자인운영, R.법무소송보관 중 재검토",
        )

    if major == "U.종결증빙보관":
        add_issue(
            issues, row, "ARCHIVE_SINGLETON_RECHECK", "MEDIUM",
            "종결증빙보관에 남은 파일은 최종 정리 전 재확인 필요",
            "최종 정리 기준에서 유지 여부 재판단",
        )


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Post-split quality audit for Proposal 4 classification.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--merge-log", required=True)
    parser.add_argument("--split-log", required=True)
    parser.add_argument("--finalize-log")
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    report_dir = workspace / "Sort_Complete" / "_System" / "Reports"
    log_dir = workspace / "Sort_Complete" / "_System" / "Logs"
    merge_rows = load_rows(Path(args.merge_log).resolve())
    split_rows = load_rows(Path(args.split_log).resolve())
    finalize_rows = load_rows(Path(args.finalize_log).resolve()) if args.finalize_log else []

    current_map: dict[str, dict[str, str]] = {}
    for row in merge_rows:
        if row.get("status") != "MOVED":
            continue
        current_map[row["relative_path"]] = {
            "relative_path": row["relative_path"],
            "current_major": row["new_major"],
            "current_middle": row["new_middle"],
            "current_subminor": row["new_subminor"],
            "current_absolute_path": row["final_target_absolute_path"],
        }

    for row in split_rows:
        if row.get("status") != "MOVED":
            continue
        current_map[row["relative_path"]] = {
            "relative_path": row["relative_path"],
            "current_major": row["new_major"],
            "current_middle": row["new_middle"],
            "current_subminor": row["new_subminor"],
            "current_absolute_path": row["final_target_absolute_path"],
        }

    for row in finalize_rows:
        if row.get("action_type") != "PERSONAL85_MOVED":
            continue
        current_map[row["relative_path"]] = {
            "relative_path": row["relative_path"],
            "current_major": row["to_major"],
            "current_middle": row["to_middle"],
            "current_subminor": row["to_subminor"],
            "current_absolute_path": row["target_absolute_path"],
        }

    issues: list[dict[str, str]] = []
    for row in current_map.values():
        review_row(row, issues)

    timestamp = now_stamp()
    issue_csv = report_dir / f"step14_post_split_quality_issues_{timestamp}.csv"
    report_md = report_dir / f"step14_post_split_quality_{timestamp}.md"
    summary_json = report_dir / f"step14_post_split_quality_{timestamp}.json"
    run_log = log_dir / f"step14_post_split_quality_{timestamp}.log"

    fieldnames = [
        "severity",
        "issue_type",
        "relative_path",
        "current_major",
        "current_middle",
        "current_subminor",
        "current_absolute_path",
        "suggestion",
        "why",
    ]
    write_csv(issue_csv, issues, fieldnames)

    severity_counts = Counter(item["severity"] for item in issues)
    type_counts = Counter(item["issue_type"] for item in issues)
    unique_files = {item["relative_path"] for item in issues}
    high_medium = {item["relative_path"] for item in issues if item["severity"] in {"HIGH", "MEDIUM"}}

    summary = {
        "timestamp": datetime.now().isoformat(),
        "mode": "POST_SPLIT_QUALITY_AUDIT",
        "original_mutation": "none",
        "current_files": len(current_map),
        "issue_rows": len(issues),
        "unique_flagged_files": len(unique_files),
        "high_count": severity_counts.get("HIGH", 0),
        "medium_count": severity_counts.get("MEDIUM", 0),
        "high_medium_unique_files": len(high_medium),
    }
    summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# STEP 14 Post Split Quality Audit",
        "",
        "## Summary",
        "",
        "| Item | Value |",
        "|---|---:|",
        f"| Current files checked | {len(current_map)} |",
        f"| Issue rows | {len(issues)} |",
        f"| Unique flagged files | {len(unique_files)} |",
        f"| HIGH issues | {severity_counts.get('HIGH', 0)} |",
        f"| MEDIUM issues | {severity_counts.get('MEDIUM', 0)} |",
        f"| HIGH/MEDIUM unique files | {len(high_medium)} |",
        "",
        "## Issue Types",
        "",
        "| Issue Type | Count |",
        "|---|---:|",
    ]
    for issue_type, count in type_counts.most_common():
        md.append(f"| {issue_type} | {count} |")
    md.extend([
        "",
        "## Sample Issues",
        "",
        "| Severity | Issue | Current | Suggestion | Sample |",
        "|---|---|---|---|---|",
    ])
    for item in [x for x in issues if x["severity"] in {"HIGH", "MEDIUM"}][:50]:
        current = f"{item['current_major']} > {item['current_middle']} > {item['current_subminor']}"
        sample = item["relative_path"].replace("|", "/")
        md.append(f"| {item['severity']} | {item['issue_type']} | {current} | {item['suggestion']} | {sample} |")
    report_md.write_text("\n".join(md) + "\n", encoding="utf-8")

    run_log.write_text(
        "\n".join([
            "STEP 14 Post Split Quality Audit",
            f"Timestamp: {datetime.now().isoformat()}",
            "Mode: POST_SPLIT_QUALITY_AUDIT",
            "OriginalMutation: none",
            f"MergeLog: {Path(args.merge_log).resolve()}",
            f"SplitLog: {Path(args.split_log).resolve()}",
            f"FinalizeLog: {Path(args.finalize_log).resolve() if args.finalize_log else ''}",
            f"IssueCsv: {issue_csv}",
            f"ReportMd: {report_md}",
            f"IssueRows: {len(issues)}",
            f"UniqueFlaggedFiles: {len(unique_files)}",
            f"HighMediumUniqueFiles: {len(high_medium)}",
        ]) + "\n",
        encoding="utf-8",
    )

    print(f"Report MD: {report_md}")
    print(f"Issue CSV: {issue_csv}")
    print(f"Summary JSON: {summary_json}")
    print(f"Run Log: {run_log}")
    print(f"Issues: {len(issues)}")
    print(f"High/Medium Unique Files: {len(high_medium)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Create a qualitative review report for Proposal 4 classification.

This script is read-only for classified files. It flags likely wrong-folder
assignments from the assignment CSV using conservative path/name heuristics.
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


def match(text: str, pattern: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def add_issue(issues: list[dict[str, str]], row: dict[str, str], issue_type: str, severity: str, why: str, suggestion: str) -> None:
    issues.append({
        "severity": severity,
        "issue_type": issue_type,
        "relative_path": row["relative_path"],
        "decision": row["decision"],
        "confidence": row["confidence"],
        "current_major": row["major"],
        "current_middle": row["middle"],
        "current_subminor": row["subminor"],
        "suggestion": suggestion,
        "why": why,
    })


def review_row(row: dict[str, str], issues: list[dict[str, str]]) -> None:
    path = row["relative_path"]
    major = row["major"]
    confidence = int(row.get("confidence", "0") or "0")

    if major == "D.개인취미여행" and match(path, r"정부지원|NIA|니아|프로젝트-정부제안서|관공서|산업부"):
        add_issue(
            issues,
            row,
            "PERSONAL_MEDIA_BUT_GOV_PROJECT_PATH",
            "HIGH",
            "개인 사진/영상으로 들어갔지만 정부지원, NIA, 관공서, 프로젝트 경로에 있음",
            "T.정부지원인증보관 또는 E.기획전략/H.마케팅홍보로 재검토",
        )
    elif major == "D.개인취미여행" and match(path, r"기획|업무|시장조사|영업|거래처|회사|자료|제안"):
        add_issue(
            issues,
            row,
            "PERSONAL_MEDIA_BUT_BUSINESS_PATH",
            "MEDIUM",
            "개인 취미/사진으로 들어갔지만 업무성 경로 키워드가 있음",
            "E.기획전략, F.영업제안, H.마케팅홍보, I.웹디자인운영 중 재검토",
        )

    if major == "A.공부연구" and match(path, r"직원|업무|기획|홈페이지|회사|정부|법률|금감원|EasyLaw"):
        add_issue(
            issues,
            row,
            "STUDY_BUT_STAFF_BUSINESS_REFERENCE",
            "HIGH",
            "공부연구로 들어갔지만 직원/업무/기획/법률 참고자료 경로에 있음",
            "E.기획전략, I.웹디자인운영, R.법무소송보관, U.종결증빙보관 중 재검토",
        )

    if major == "I.웹디자인운영" and match(path, r"^고전 번역 홈페이지|^윤리 홈페이지|번역 홈페이지|윤리 홈페이지"):
        add_issue(
            issues,
            row,
            "WEB_FOLDER_BUT_BUSINESS_DOMAIN_CONTENT",
            "MEDIUM",
            "홈페이지 문서지만 업무 목적이 번역 또는 AI윤리 콘텐츠일 수 있음",
            "K.번역통번역 또는 L.AI윤리 우선 검토, 필요 시 I.웹디자인운영 유지",
        )

    if major == "I.웹디자인운영" and match(path, r"수험생|채점|시험|자격증") and not match(path, r"홈페이지|홈피|화면|퍼블|디자인|html|css"):
        add_issue(
            issues,
            row,
            "WEB_BUT_EXAM_OPERATION_CONTENT",
            "MEDIUM",
            "웹디자인으로 들어갔지만 시험/채점 운영 자료일 가능성이 있음",
            "M.자격시험 또는 I.웹디자인운영 중 재검토",
        )

    if major == "U.종결증빙보관" and "fallback" in row.get("reason", ""):
        add_issue(
            issues,
            row,
            "FALLBACK_ARCHIVE_ASSIGNMENT",
            "MEDIUM",
            "명확한 규칙 매칭 없이 기타 참고 보관으로 들어감",
            "파일명/상위 폴더 기준으로 업무 목적 재검토",
        )

    if confidence <= 45:
        add_issue(
            issues,
            row,
            "LOW_CONFIDENCE_ASSIGNMENT",
            "LOW",
            "분류 신뢰도가 낮음",
            "최종 정리 기준 적용 시 재검토",
        )


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create qualitative classification review reports.")
    parser.add_argument("--workspace", default=".")
    parser.add_argument("--assignment", required=True)
    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    sort_root = workspace / "Sort_Complete"
    report_dir = sort_root / "_System" / "Reports"
    log_dir = sort_root / "_System" / "Logs"
    assignment_path = Path(args.assignment).resolve()
    timestamp = now_stamp()

    rows = load_rows(assignment_path)
    issues: list[dict[str, str]] = []
    for row in rows:
        review_row(row, issues)

    fieldnames = [
        "severity",
        "issue_type",
        "relative_path",
        "decision",
        "confidence",
        "current_major",
        "current_middle",
        "current_subminor",
        "suggestion",
        "why",
    ]
    issue_csv = report_dir / f"step10_quality_review_issues_{timestamp}.csv"
    report_md = report_dir / f"step10_quality_review_{timestamp}.md"
    summary_json = report_dir / f"step10_quality_review_{timestamp}.json"
    run_log = log_dir / f"step10_quality_review_{timestamp}.log"

    write_csv(issue_csv, issues, fieldnames)

    severity_counts = Counter(issue["severity"] for issue in issues)
    type_counts = Counter(issue["issue_type"] for issue in issues)
    high_medium_unique = {
        issue["relative_path"]
        for issue in issues
        if issue["severity"] in {"HIGH", "MEDIUM"}
    }
    all_unique = {issue["relative_path"] for issue in issues}

    summary = {
        "timestamp": datetime.now().isoformat(),
        "mode": "QUALITY_REVIEW_READ_ONLY",
        "original_mutation": "none",
        "assignment_csv": str(assignment_path),
        "assignment_rows": len(rows),
        "issue_rows": len(issues),
        "unique_flagged_files": len(all_unique),
        "high_count": severity_counts.get("HIGH", 0),
        "medium_count": severity_counts.get("MEDIUM", 0),
        "low_count": severity_counts.get("LOW", 0),
        "high_medium_unique_files": len(high_medium_unique),
    }
    summary_json.parent.mkdir(parents=True, exist_ok=True)
    summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [
        "# STEP 10 Quality Review",
        "",
        "## Summary",
        "",
        "| Item | Value |",
        "|---|---:|",
        f"| Assignment rows | {len(rows)} |",
        f"| Issue rows | {len(issues)} |",
        f"| Unique flagged files | {len(all_unique)} |",
        f"| HIGH issues | {severity_counts.get('HIGH', 0)} |",
        f"| MEDIUM issues | {severity_counts.get('MEDIUM', 0)} |",
        f"| LOW issues | {severity_counts.get('LOW', 0)} |",
        f"| HIGH/MEDIUM unique files | {len(high_medium_unique)} |",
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
        "## HIGH/MEDIUM Samples",
        "",
        "| Severity | Issue | Current | Suggestion | Sample |",
        "|---|---|---|---|---|",
    ])
    for issue in [item for item in issues if item["severity"] in {"HIGH", "MEDIUM"}][:40]:
        current = f"{issue['current_major']} > {issue['current_middle']} > {issue['current_subminor']}"
        sample = issue["relative_path"].replace("|", "/")
        md.append(f"| {issue['severity']} | {issue['issue_type']} | {current} | {issue['suggestion']} | {sample} |")

    md.extend([
        "",
        "## Files",
        "",
        f"- Issue CSV: `{issue_csv}`",
        f"- Summary JSON: `{summary_json}`",
        f"- Run Log: `{run_log}`",
    ])
    report_md.write_text("\n".join(md) + "\n", encoding="utf-8")

    run_log.parent.mkdir(parents=True, exist_ok=True)
    run_log.write_text(
        "\n".join([
            "STEP 10 Quality Review",
            f"Timestamp: {datetime.now().isoformat()}",
            "Mode: QUALITY_REVIEW_READ_ONLY",
            "OriginalMutation: none",
            f"AssignmentCsv: {assignment_path}",
            f"ReportMd: {report_md}",
            f"IssueCsv: {issue_csv}",
            f"IssueRows: {len(issues)}",
            f"UniqueFlaggedFiles: {len(all_unique)}",
            f"HighMediumUniqueFiles: {len(high_medium_unique)}",
        ]) + "\n",
        encoding="utf-8",
    )

    print(f"Report MD: {report_md}")
    print(f"Issue CSV: {issue_csv}")
    print(f"Summary JSON: {summary_json}")
    print(f"Run Log: {run_log}")
    print(f"Issues: {len(issues)}")
    print(f"High/Medium Unique Files: {len(high_medium_unique)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

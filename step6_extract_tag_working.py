#!/usr/bin/env python3
"""
STEP 6 text sample extraction and tag generation for Sort_Complete/_Working.

- Reads the STEP 2 working-copy inventory CSV.
- Extracts text samples for document-like files, skipping zero-byte files.
- Generates broad tags from path, file name, and extracted text.
- Writes a timestamped tagged CSV and log under Sort_Complete.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import zipfile
import zlib
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_RULES = {
    "top_categories": [
        {
            "name": "A_개인",
            "keywords": [
                "개인", "가족", "아이들", "여행", "보험", "대학원", "사주", "심리학", "자서전",
                "취미", "사진", "캐나다", "유럽", "몰타", "개인방", "개인자료", "개인공부",
                "핸드폰", "셀까", "친구", "엄마", "제니", "민지", "승재", "연담", "가연",
                "영규", "드라마", "카톡",
            ],
            "folder_keywords": ["개인", "2. 개인자료", "개인공부업무", "10.아이들-수정", "7.몰타", "가연 영규"],
        },
        {
            "name": "B_고유업무",
            "keywords": [
                "기획", "영업", "거래처", "마케팅", "단가", "견적", "제안서", "프로젝트", "프로그",
                "홈피", "홈페이지", "디자인", "퍼블", "UI", "UX", "화면설계", "와이어프레임",
                "업무일지", "보고서", "회의", "일정", "계획", "시장조사", "박람회", "컨퍼런스",
            ],
            "folder_keywords": ["1. 기획,디자인", "프롬-기획", "5.홈피GPT", "바이브 홈피", "테솔 제안서", "프롬프트 제안서", "마캐팅쓸것", "회사소개"],
        },
        {
            "name": "C_사내고유기획",
            "keywords": [
                "개발", "프로그래밍", "코딩", "API", "서버", "DB", "데이터베이스", "시스템", "아키텍처",
                "배포", "AI", "인공지능", "윤리", "번역", "통역", "MTPE", "고전번역", "메타트랜스",
                "시험", "자격", "교육", "커리큘럼", "강의", "원데이",
            ],
            "folder_keywords": ["3. 참조", "PPt참조", "4.인공지능일자리", "5.그리너스", "Biobrain"],
        },
        {
            "name": "D_직원확인업무",
            "keywords": [
                "인사", "회계", "급여", "4대보험", "연말정산", "퇴직", "근로계약", "재직증명", "원천징수",
                "세금", "부가세", "법인세", "결산", "세무", "노무", "고용", "채용", "면접", "이력서",
                "직원", "인턴", "알바",
            ],
            "folder_keywords": ["2. 인사,회계", "4. 직원-현재,예전", "12.결산", "26. 강사 관리"],
        },
        {
            "name": "E_보관용",
            "keywords": ["계약서", "소송", "고소장", "변호사", "법률", "정부지원금", "벤처기업", "인증", "특허", "등록", "증명서", "공문", "관공서"],
            "folder_keywords": ["고소장", "5. 계약서", "13. 정부지원금", "25년 마무리"],
        },
    ],
    "business_areas": [
        {"name": "교육", "keywords": ["교육", "강의", "강사", "커리큘럼", "원데이", "수업", "학습", "테솔", "TESOL"]},
        {"name": "번역", "keywords": ["번역", "통역", "MTPE", "고전번역", "메타트랜스", "Biobrain", "번역대결", "통번역"]},
        {"name": "AI_윤리", "keywords": ["AI윤리", "인공지능윤리", "ai 윤리", "윤리", "AI Ethics"]},
        {"name": "자격시험", "keywords": ["시험", "자격증", "자격", "CBT", "문제은행"]},
        {"name": "마케팅", "keywords": ["마케팅", "홍보", "SNS", "인스타", "블로그", "광고", "브로셔"]},
        {"name": "회계_세무", "keywords": ["회계", "세무", "결산", "부가세", "법인세", "원천징수", "4대보험"]},
        {"name": "법률", "keywords": ["고소", "소송", "변호사", "노무사", "법률", "계약서"]},
        {"name": "IT_개발", "keywords": ["개발", "프로그래밍", "홈페이지", "웹", "앱", "서버", "DB", "API", "퍼블리싱"]},
        {"name": "정부사업", "keywords": ["정부지원", "정부제안", "니아", "NIA", "벤처기업", "이의신청"]},
        {"name": "기획_전략", "keywords": ["기획", "전략", "사업계획", "시장조사", "컨설팅"]},
    ],
    "user_subjects": [
        {"name": "대표", "keywords": ["박이사", "PMJ", "박미진", "대표"]},
        {"name": "직원", "keywords": ["직원", "인턴", "알바"]},
        {"name": "강사", "keywords": ["강사", "선생님", "교수"]},
        {"name": "외부기관", "keywords": ["정부", "관공서", "니아", "NIA", "중기부"]},
        {"name": "거래처", "keywords": ["거래처", "클라이언트", "고객", "업체"]},
    ],
    "max_text_chars": 500,
}


def iso_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def format_bytes(size: int) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f}{unit}"
        value /= 1024.0
    return f"{value:.1f}TB"


def extract_pdf(filepath: str, max_chars: int) -> str:
    try:
        result = subprocess.run(
            ["pdftotext", "-l", "2", "-enc", "UTF-8", filepath, "-"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        if result.stdout.strip():
            return result.stdout[:max_chars].strip()
    except Exception:
        pass
    return ""


def extract_docx(filepath: str, max_chars: int) -> str:
    try:
        with zipfile.ZipFile(filepath) as archive:
            xml_data = archive.read("word/document.xml")
        root = ET.fromstring(xml_data)
        texts = [t.text for t in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t") if t.text]
        return " ".join(texts)[:max_chars].strip()
    except Exception:
        return ""


def extract_xlsx(filepath: str, max_chars: int) -> str:
    try:
        import openpyxl

        wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
        parts = ["시트: " + ", ".join(wb.sheetnames[:5])]
        ws = wb.worksheets[0]
        for index, row in enumerate(ws.iter_rows(max_row=15, values_only=True), start=1):
            cells = [str(cell) for cell in row if cell is not None]
            if cells:
                parts.append(" | ".join(cells))
            if index >= 12 and len("\n".join(parts)) >= max_chars:
                break
        wb.close()
        return "\n".join(parts)[:max_chars].strip()
    except Exception:
        return ""


def extract_pptx(filepath: str, max_chars: int) -> str:
    try:
        with zipfile.ZipFile(filepath) as archive:
            texts: list[str] = []
            slide_files = sorted(
                name for name in archive.namelist()
                if name.startswith("ppt/slides/slide") and name.endswith(".xml")
            )
            for slide_name in slide_files[:4]:
                root = ET.fromstring(archive.read(slide_name))
                for elem in root.iter():
                    if elem.tag.endswith("}t") and elem.text:
                        texts.append(elem.text)
                if len(" ".join(texts)) >= max_chars:
                    break
        return " ".join(texts)[:max_chars].strip()
    except Exception:
        return ""


def extract_txt(filepath: str, max_chars: int) -> str:
    for encoding in ["utf-8", "cp949", "euc-kr", "utf-16"]:
        try:
            with open(filepath, "r", encoding=encoding) as handle:
                return handle.read(max_chars).strip()
        except Exception:
            continue
    return ""


def extract_hwp(filepath: str, max_chars: int) -> str:
    try:
        import olefile

        ole = olefile.OleFileIO(filepath)
        parts: list[str] = []
        for section in range(5):
            stream_name = f"BodyText/Section{section}"
            if not ole.exists(stream_name):
                break
            data = ole.openstream(stream_name).read()
            try:
                data = zlib.decompress(data, -15)
            except Exception:
                pass
            raw = data.decode("utf-16-le", errors="ignore")
            cleaned = re.findall(r"[가-힣a-zA-Z0-9\s.,;:!?%()\-/]+", raw)
            parts.extend(cleaned)
            if len(" ".join(parts)) >= max_chars:
                break
        ole.close()
        return re.sub(r"\s+", " ", " ".join(parts))[:max_chars].strip()
    except Exception:
        return ""


def extract_old_office(filepath: str, max_chars: int) -> str:
    try:
        with open(filepath, "rb") as handle:
            raw = handle.read(30000)
        text = raw.decode("utf-16-le", errors="ignore")
        cleaned = re.findall(r"[가-힣a-zA-Z0-9\s.,;:!?%()\-/]+", text)
        result = re.sub(r"\s+", " ", " ".join(cleaned)).strip()
        return result[:max_chars] if len(result) > 20 else ""
    except Exception:
        return ""


EXTRACTORS = {
    ".pdf": extract_pdf,
    ".docx": extract_docx,
    ".xlsx": extract_xlsx,
    ".pptx": extract_pptx,
    ".txt": extract_txt,
    ".md": extract_txt,
    ".rtf": extract_txt,
    ".csv": extract_txt,
    ".hwp": extract_hwp,
    ".hwpx": extract_txt,
    ".doc": extract_old_office,
    ".xls": extract_old_office,
    ".ppt": extract_old_office,
}


def match_keywords(text: str, keywords: list[str]) -> tuple[int, list[str]]:
    lowered = text.lower()
    matched = [keyword for keyword in keywords if keyword.lower() in lowered]
    return len(matched), matched


def generate_tags(row: dict[str, str], text_sample: str, rules: dict) -> dict[str, str | int]:
    combined = " ".join([row.get("relative_path", ""), row.get("file_name", ""), text_sample])
    folder_path = row.get("relative_path", "")

    best_category = ""
    best_category_score = 0
    best_category_keywords: list[str] = []
    for category in rules["top_categories"]:
        score, matched = match_keywords(combined, category["keywords"])
        for folder_keyword in category.get("folder_keywords", []):
            if folder_keyword.lower() in folder_path.lower():
                score += 2
                matched.append(f"[폴더]{folder_keyword}")
        if score > best_category_score:
            best_category = category["name"]
            best_category_score = score
            best_category_keywords = matched[:5]

    best_business = ""
    best_business_score = 0
    for area in rules["business_areas"]:
        score, _ = match_keywords(combined, area["keywords"])
        if score > best_business_score:
            best_business = area["name"]
            best_business_score = score

    best_subject = ""
    best_subject_score = 0
    for subject in rules["user_subjects"]:
        score, _ = match_keywords(combined, subject["keywords"])
        if score > best_subject_score:
            best_subject = subject["name"]
            best_subject_score = score

    person_name = ""
    for depth_key in ["depth_2", "depth_3", "depth_4"]:
        folder_name = row.get(depth_key, "")
        match = re.match(r"^([가-힣]{2,4})[\s_\-,]", folder_name)
        if match:
            person_name = match.group(1)
            break

    return {
        "top_category": best_category,
        "top_score": best_category_score,
        "top_matched_keywords": "|".join(best_category_keywords),
        "business_area": best_business,
        "biz_score": best_business_score,
        "user_subject": best_subject,
        "sub_score": best_subject_score,
        "person_name": person_name,
        "company_name": "",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="STEP 6 extract text samples and generate tags")
    parser.add_argument("--inventory", required=True, help="Working inventory CSV path")
    parser.add_argument("--target", required=True, help="Working root path")
    parser.add_argument("--output-dir", required=True, help="Directory for tagged CSV outputs")
    parser.add_argument("--log-dir", required=True, help="Directory for log files")
    parser.add_argument("--limit", type=int, default=0, help="Optional max files to process")
    args = parser.parse_args()

    inventory_path = Path(args.inventory).resolve()
    target_root = Path(args.target).resolve()
    output_dir = Path(args.output_dir).resolve()
    log_dir = Path(args.log_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = output_dir / f"tagged_inventory_working_{timestamp}.csv"
    log_path = log_dir / f"step6_extract_tag_{timestamp}.log"

    started_at = iso_now()
    with inventory_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        input_fields = reader.fieldnames or []
        rows = list(reader)

    document_rows = [
        row for row in rows
        if row.get("is_document") == "Y" and int(row.get("size_bytes", "0") or "0") > 0
    ]
    if args.limit > 0:
        document_rows = document_rows[:args.limit]

    stats = Counter()
    ext_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "extracted": 0})
    category_counts = Counter()
    business_counts = Counter()
    subject_counts = Counter()
    errors: list[str] = []
    results: list[dict[str, str]] = []
    max_chars = int(DEFAULT_RULES["max_text_chars"])

    for index, row in enumerate(document_rows, start=1):
        relative_path = row["relative_path"]
        extension = row["extension"].lower()
        absolute_path = target_root / relative_path

        text_sample = ""
        extract_status = "SKIPPED_UNSUPPORTED"
        extractor = EXTRACTORS.get(extension)
        if extractor and absolute_path.exists():
            try:
                text_sample = extractor(str(absolute_path), max_chars)
                extract_status = "OK" if text_sample else "EMPTY"
            except Exception as exc:
                extract_status = "ERROR"
                errors.append(f"{relative_path}: {exc}")
        elif not absolute_path.exists():
            extract_status = "MISSING_FILE"
            errors.append(f"{relative_path}: missing working file")

        ext_stats[extension]["total"] += 1
        if text_sample:
            stats["extracted"] += 1
            ext_stats[extension]["extracted"] += 1
        elif extract_status == "ERROR":
            stats["error"] += 1
        else:
            stats["empty"] += 1

        tags = generate_tags(row, text_sample, DEFAULT_RULES)
        category_counts[tags["top_category"] or "(미분류)"] += 1
        business_counts[tags["business_area"] or "(미분류)"] += 1
        subject_counts[tags["user_subject"] or "(미분류)"] += 1

        result_row = dict(row)
        result_row["text_sample"] = text_sample[:300]
        result_row["text_length"] = str(len(text_sample))
        result_row["text_extract_status"] = extract_status
        result_row["sample_text_path"] = ""
        for key, value in tags.items():
            result_row[key] = str(value)
        results.append(result_row)

        if index % 200 == 0 or index == len(document_rows):
            print(f"[STEP6] {index}/{len(document_rows)}")

    output_fields = list(input_fields) + [
        "text_sample",
        "text_length",
        "top_category",
        "top_score",
        "top_matched_keywords",
        "business_area",
        "biz_score",
        "user_subject",
        "sub_score",
        "person_name",
        "company_name",
    ]

    with output_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=output_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(results)

    ended_at = iso_now()
    lines = [
        "STEP 6 Text Sample Extraction And Tag Generation",
        f"Start: {started_at}",
        f"End: {ended_at}",
        f"InventoryPath: {inventory_path}",
        f"WorkingRoot: {target_root}",
        "OriginalMutation: none",
        f"RowsLoaded: {len(rows)}",
        f"DocumentRowsProcessed: {len(document_rows)}",
        f"OutputCsv: {output_path}",
        f"ExtractedTextRows: {stats['extracted']}",
        f"EmptyTextRows: {stats['empty']}",
        f"ErrorRows: {stats['error']}",
        f"OutputCsvSizeBytes: {output_path.stat().st_size}",
        f"OutputCsvSizeReadable: {format_bytes(output_path.stat().st_size)}",
        "TopCategories:",
    ]
    for name, count in category_counts.most_common():
        lines.append(f"  {name}: {count}")
    lines.append("BusinessAreas:")
    for name, count in business_counts.most_common():
        lines.append(f"  {name}: {count}")
    lines.append("UserSubjects:")
    for name, count in subject_counts.most_common():
        lines.append(f"  {name}: {count}")
    lines.append("ExtensionExtractionRates:")
    for extension, data in sorted(ext_stats.items(), key=lambda item: item[1]["total"], reverse=True):
        rate = int((data["extracted"] / data["total"]) * 100) if data["total"] else 0
        lines.append(f"  {extension}: {data['extracted']}/{data['total']} ({rate}%)")
    lines.append(f"ErrorCount: {len(errors)}")
    if errors:
        lines.append("Errors:")
        lines.extend(f"  {line}" for line in errors[:100])

    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Tagged CSV: {output_path}")
    print(f"Log File: {log_path}")
    print(f"Processed Documents: {len(document_rows)}")
    print(f"Extracted Text Rows: {stats['extracted']}")
    print(f"Empty Text Rows: {stats['empty']}")
    print(f"Error Rows: {stats['error']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

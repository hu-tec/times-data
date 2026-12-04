#!/usr/bin/env python3
"""
extract_and_tag.py - 범용 텍스트 샘플 추출 및 자동 태그 생성
=============================================================
inventory.csv의 문서 파일에서 텍스트 샘플을 추출하고,
경로+파일명+내용 기반으로 업무목적/사용주체/사업영역 태그를 자동 부여.

사용법:
  python extract_and_tag.py --target /path --inventory inventory.csv
  python extract_and_tag.py --config tagging_rules.json   # 커스텀 규칙
"""

import os
import sys
import csv
import json
import re
import argparse
import subprocess
from pathlib import Path

# ─────────────────────────────────────────────
# 태그 규칙 (DEFAULT_RULES)
# 다른 폴더 작업 시 --config JSON으로 오버라이드 가능
# ─────────────────────────────────────────────

DEFAULT_RULES = {
    # ── 대분류 (top_category) ──
    # 폴더경로/파일명/내용에서 키워드 매칭 → 대분류 결정
    # 우선순위: 먼저 매칭되는 것이 적용
    "top_categories": [
        {
            "name": "A_개인",
            "keywords": ["개인", "가족", "아이들", "여행", "보험", "대학원", "사주",
                         "심리학", "자서전", "취미", "사진", "캐나다", "유럽",
                         "몰타", "개인방", "개인자료", "개인공부", "핸드폰",
                         "셀까", "친구", "엄마", "제니", "민지", "승재", "연담",
                         "가연", "영규", "드라마", "카톡"],
            "folder_keywords": ["개인", "2. 개인자료", "개인공부업무",
                                "10.아이들-수정", "7.몰타", "가연 영규"]
        },
        {
            "name": "B_고유업무",
            "keywords": ["기획", "영업", "거래처", "마케팅", "단가", "견적",
                         "제안서", "프로젝트", "프로그", "홈피", "홈페이지",
                         "디자인", "퍼블", "UI", "UX", "화면설계", "와이어프레임",
                         "업무일지", "보고서", "회의", "일정", "계획",
                         "시장조사", "박람회", "컨퍼런스"],
            "folder_keywords": ["1. 기획,디자인", "프롬-기획", "5.홈피GPT",
                                "바이브 홈피", "테솔 제안서", "프롬프트 제안서",
                                "마캐팅쓸것", "회사소개"]
        },
        {
            "name": "C_사내고유기획",
            "keywords": ["개발", "프로그래밍", "코딩", "API", "서버", "DB",
                         "데이터베이스", "시스템", "아키텍처", "배포",
                         "AI", "인공지능", "윤리", "번역", "통역", "MTPE",
                         "고전번역", "메타트랜스", "시험", "자격",
                         "교육", "커리큘럼", "강의", "원데이"],
            "folder_keywords": ["3. 참조", "PPt참조", "4.인공지능일자리",
                                "5.그리너스", "Biobrain"]
        },
        {
            "name": "D_직원확인업무",
            "keywords": ["인사", "회계", "급여", "4대보험", "연말정산",
                         "퇴직", "근로계약", "재직증명", "원천징수",
                         "세금", "부가세", "법인세", "결산", "세무",
                         "노무", "고용", "채용", "면접", "이력서",
                         "직원", "인턴", "알바"],
            "folder_keywords": ["2. 인사,회계", "4. 직원-현재,예전",
                                "12.결산", "26. 강사 관리"]
        },
        {
            "name": "E_보관용",
            "keywords": ["계약서", "소송", "고소장", "변호사", "법률",
                         "정부지원금", "벤처기업", "인증", "특허",
                         "등록", "증명서", "공문", "관공서"],
            "folder_keywords": ["고소장", "5. 계약서", "13. 정부지원금",
                                "25년 마무리"]
        }
    ],

    # ── 사업영역 (business_area) ──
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
        {"name": "기획_전략", "keywords": ["기획", "전략", "사업계획", "시장조사", "컨설팅"]}
    ],

    # ── 사용주체 (user_subject) ──
    "user_subjects": [
        {"name": "대표", "keywords": ["박이사", "PMJ", "박미진", "대표"]},
        {"name": "직원", "keywords": ["직원", "인턴", "알바"]},
        {"name": "강사", "keywords": ["강사", "선생님", "교수"]},
        {"name": "외부기관", "keywords": ["정부", "관공서", "니아", "NIA", "중기부"]},
        {"name": "거래처", "keywords": ["거래처", "클라이언트", "고객", "업체"]}
    ],

    # ── 인명 키워드 (폴더명에서 추출) ──
    # 20개 이상이면 개별 폴더 생성
    "person_folder_patterns": [
        r"직원[/-]",
        r"[가-힣]{2,4}\s*[-_]",  # 한글 이름 패턴
    ],

    # 텍스트 추출 최대 글자수
    "max_text_chars": 500
}


# ─────────────────────────────────────────────
# 텍스트 추출 함수들
# ─────────────────────────────────────────────

def extract_pdf(filepath, max_chars=500):
    """PDF에서 텍스트 추출 (pdfplumber 우선, fallback으로 pdftotext CLI)"""
    try:
        import pdfplumber
        text = ""
        with pdfplumber.open(filepath) as pdf:
            for i, page in enumerate(pdf.pages[:3]):  # 최대 3페이지
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
                if len(text) >= max_chars:
                    break
        if text.strip():
            return text[:max_chars].strip()
    except Exception:
        pass

    # fallback: pdftotext CLI
    try:
        result = subprocess.run(
            ["pdftotext", "-l", "3", "-enc", "UTF-8", filepath, "-"],
            capture_output=True, text=True, timeout=10
        )
        if result.stdout.strip():
            return result.stdout[:max_chars].strip()
    except Exception:
        pass
    return ""


def extract_docx(filepath, max_chars=500):
    """DOCX에서 텍스트 추출"""
    try:
        import docx
        doc = docx.Document(filepath)
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        return text[:max_chars].strip()
    except Exception:
        return ""


def extract_xlsx(filepath, max_chars=500):
    """XLSX에서 텍스트 추출 (시트명 + 첫 번째 시트 상위 행)"""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
        text_parts = []
        # 시트명도 정보
        text_parts.append("시트: " + ", ".join(wb.sheetnames[:5]))
        # 첫 시트 상위 20행
        ws = wb.worksheets[0]
        row_count = 0
        for row in ws.iter_rows(max_row=20, values_only=True):
            cells = [str(c) for c in row if c is not None]
            if cells:
                text_parts.append(" | ".join(cells))
                row_count += 1
        wb.close()
        text = "\n".join(text_parts)
        return text[:max_chars].strip()
    except Exception:
        return ""


def extract_pptx(filepath, max_chars=500):
    """PPTX에서 텍스트 추출 (zipfile + XML 파싱, python-pptx 호환성 문제 회피)"""
    try:
        import zipfile
        import xml.etree.ElementTree as ET
        with zipfile.ZipFile(filepath, "r") as z:
            texts = []
            slide_files = sorted([
                n for n in z.namelist()
                if n.startswith("ppt/slides/slide") and n.endswith(".xml")
            ])
            for sf in slide_files[:5]:
                data = z.read(sf)
                root = ET.fromstring(data)
                for elem in root.iter():
                    if elem.tag.endswith("}t") and elem.text:
                        texts.append(elem.text)
                if len(" ".join(texts)) >= max_chars:
                    break
            return " ".join(texts)[:max_chars].strip()
    except Exception:
        return ""


def extract_txt(filepath, max_chars=500):
    """TXT/MD/RTF에서 텍스트 추출"""
    encodings = ["utf-8", "cp949", "euc-kr", "utf-16"]
    for enc in encodings:
        try:
            with open(filepath, "r", encoding=enc) as f:
                text = f.read(max_chars)
            return text.strip()
        except (UnicodeDecodeError, UnicodeError):
            continue
    return ""


def extract_hwp(filepath, max_chars=500):
    """HWP에서 텍스트 추출 (olefile 기반, 제한적)"""
    try:
        import olefile
        import zlib
        f = olefile.OleFileIO(filepath)
        text_parts = []
        for section in range(10):
            stream_name = f"BodyText/Section{section}"
            if not f.exists(stream_name):
                break
            data = f.openstream(stream_name).read()
            try:
                data = zlib.decompress(data, -15)
            except Exception:
                pass
            raw = data.decode("utf-16-le", errors="ignore")
            # 한글/영문/숫자/기본문장부호만 추출
            cleaned = re.findall(r'[가-힣a-zA-Z0-9\s.,;:!?%()\-/]+', raw)
            text_parts.extend(cleaned)
            if len(" ".join(text_parts)) >= max_chars:
                break
        f.close()
        text = " ".join(text_parts)
        # 연속 공백 정리
        text = re.sub(r'\s+', ' ', text).strip()
        return text[:max_chars]
    except Exception:
        return ""


def extract_old_office(filepath, max_chars=500):
    """DOC/XLS/PPT (구 Office) - 바이너리에서 텍스트 추출 시도"""
    try:
        with open(filepath, "rb") as f:
            raw = f.read(50000)
        # UTF-16 LE로 디코딩 시도
        text = raw.decode("utf-16-le", errors="ignore")
        cleaned = re.findall(r'[가-힣a-zA-Z0-9\s.,;:!?%()\-/]+', text)
        result = " ".join(cleaned)
        result = re.sub(r'\s+', ' ', result).strip()
        if len(result) > 30:
            return result[:max_chars]
    except Exception:
        pass
    return ""


EXTRACTORS = {
    "pdf": extract_pdf,
    "docx": extract_docx,
    "xlsx": extract_xlsx,
    "pptx": extract_pptx,
    "txt": extract_txt,
    "md": extract_txt,
    "rtf": extract_txt,
    "hwp": extract_hwp,
    "hwpx": extract_txt,  # hwpx는 XML 기반
    "doc": extract_old_office,
    "xls": extract_old_office,
    "ppt": extract_old_office,
    "csv": extract_txt,
}


# ─────────────────────────────────────────────
# 태그 생성
# ─────────────────────────────────────────────

def match_keywords(text, keywords):
    """텍스트에서 키워드 매칭 수 반환"""
    text_lower = text.lower()
    count = 0
    matched = []
    for kw in keywords:
        if kw.lower() in text_lower:
            count += 1
            matched.append(kw)
    return count, matched


def generate_tags(file_info, text_sample, rules):
    """경로+파일명+텍스트에서 태그 생성"""
    # 통합 텍스트: 경로 + 파일명 + 추출 텍스트
    combined = " ".join([
        file_info.get("relative_path", ""),
        file_info.get("file_name", ""),
        text_sample
    ])

    # 폴더 경로만 따로
    folder_path = file_info.get("relative_path", "")

    tags = {
        "top_category": "",
        "top_score": 0,
        "top_matched_keywords": "",
        "business_area": "",
        "biz_score": 0,
        "user_subject": "",
        "sub_score": 0,
        "person_name": "",
        "company_name": ""
    }

    # ── 대분류 ──
    best_cat = ""
    best_score = 0
    best_matched = []

    for cat in rules["top_categories"]:
        score, matched = match_keywords(combined, cat["keywords"])
        # 폴더 키워드는 가중치 2배
        for fk in cat.get("folder_keywords", []):
            if fk.lower() in folder_path.lower():
                score += 2
                matched.append(f"[폴더]{fk}")
        if score > best_score:
            best_score = score
            best_cat = cat["name"]
            best_matched = matched

    tags["top_category"] = best_cat
    tags["top_score"] = best_score
    tags["top_matched_keywords"] = "|".join(best_matched[:5])

    # ── 사업영역 ──
    best_biz = ""
    best_biz_score = 0
    for area in rules["business_areas"]:
        score, _ = match_keywords(combined, area["keywords"])
        if score > best_biz_score:
            best_biz_score = score
            best_biz = area["name"]

    tags["business_area"] = best_biz
    tags["biz_score"] = best_biz_score

    # ── 사용주체 ──
    best_sub = ""
    best_sub_score = 0
    for sub in rules["user_subjects"]:
        score, _ = match_keywords(combined, sub["keywords"])
        if score > best_sub_score:
            best_sub_score = score
            best_sub = sub["name"]

    tags["user_subject"] = best_sub
    tags["sub_score"] = best_sub_score

    # ── 인명 추출 (depth_2~3 폴더명에서) ──
    for depth_key in ["depth_2", "depth_3", "depth_4"]:
        folder_name = file_info.get(depth_key, "")
        if folder_name:
            # 한글 이름 패턴: 2~4글자 한글 (폴더명 시작 또는 구분자 뒤)
            name_match = re.match(r'^([가-힣]{2,4})[\s_\-,]', folder_name)
            if name_match:
                tags["person_name"] = name_match.group(1)
                break
            # "이름_" 패턴
            name_match = re.search(r'[,\s]([가-힣]{2,4})[\s_\-]', folder_name)
            if name_match:
                tags["person_name"] = name_match.group(1)

    return tags


# ─────────────────────────────────────────────
# 메인
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="범용 텍스트 샘플 추출 및 태그 생성")
    parser.add_argument("--target", default=".", help="파일 루트 경로")
    parser.add_argument("--inventory", default="inventory.csv", help="인벤토리 CSV")
    parser.add_argument("--output", default="tagged_inventory.csv", help="출력 CSV")
    parser.add_argument("--config", help="커스텀 태그 규칙 JSON")
    parser.add_argument("--limit", type=int, default=0, help="처리 제한 (0=전체)")
    parser.add_argument("--doc-only", action="store_true", help="문서 파일만 처리")
    args = parser.parse_args()

    target_root = os.path.abspath(args.target)

    # 경로 처리
    inventory_path = args.inventory
    if not os.path.isabs(inventory_path):
        inventory_path = os.path.join(target_root, inventory_path)
    output_path = args.output
    if not os.path.isabs(output_path):
        output_path = os.path.join(target_root, output_path)

    # 규칙 로드
    rules = dict(DEFAULT_RULES)
    if args.config and os.path.exists(args.config):
        with open(args.config, "r", encoding="utf-8") as f:
            rules.update(json.load(f))

    max_chars = rules.get("max_text_chars", 500)

    # 인벤토리 로드
    rows = []
    with open(inventory_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        inv_fields = reader.fieldnames
        for row in reader:
            rows.append(row)

    print(f"인벤토리 로드: {len(rows)}행")

    # 처리 대상 필터
    if args.doc_only:
        targets = [r for r in rows if r.get("is_document") == "Y" and r.get("is_excluded") == "N"]
    else:
        targets = [r for r in rows if r.get("is_excluded") == "N"]

    if args.limit > 0:
        targets = targets[:args.limit]

    print(f"처리 대상: {len(targets)}개")

    # 추출 및 태그 생성
    results = []
    stats = {"extracted": 0, "empty": 0, "error": 0}
    ext_stats = {}

    for i, row in enumerate(targets):
        ext = row["extension"].lower()
        rel_path = row["relative_path"]
        abs_path = os.path.join(target_root, rel_path)

        # 텍스트 추출
        text_sample = ""
        if ext in EXTRACTORS:
            try:
                text_sample = EXTRACTORS[ext](abs_path, max_chars)
            except Exception as e:
                stats["error"] += 1

        if text_sample:
            stats["extracted"] += 1
        else:
            stats["empty"] += 1

        # 태그 생성 (텍스트 없어도 경로+파일명으로 태그 가능)
        tags = generate_tags(row, text_sample, rules)

        # 결과 행 구성
        result_row = dict(row)
        result_row["text_sample"] = text_sample[:300]  # CSV에는 300자까지
        result_row["text_length"] = len(text_sample)
        result_row.update(tags)
        results.append(result_row)

        # 확장자별 통계
        ext_stats.setdefault(ext, {"total": 0, "extracted": 0})
        ext_stats[ext]["total"] += 1
        if text_sample:
            ext_stats[ext]["extracted"] += 1

        # 진행률
        if (i + 1) % 200 == 0 or i + 1 == len(targets):
            print(f"  진행: {i+1}/{len(targets)} ({(i+1)*100//len(targets)}%)", end="\r")

    print()

    # CSV 저장
    out_fields = list(inv_fields) + [
        "text_sample", "text_length",
        "top_category", "top_score", "top_matched_keywords",
        "business_area", "biz_score",
        "user_subject", "sub_score",
        "person_name", "company_name"
    ]

    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=out_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(results)

    # 보고
    print(f"\n{'='*60}")
    print(f"  텍스트 추출 및 태그 생성 완료")
    print(f"{'='*60}")
    print(f"  처리 파일:    {len(results):>8,}")
    print(f"  텍스트 추출:  {stats['extracted']:>8,}")
    print(f"  텍스트 없음:  {stats['empty']:>8,}")
    print(f"  오류:         {stats['error']:>8,}")
    print(f"{'='*60}")

    # 확장자별 추출률
    print("\n  [확장자별 추출률]")
    for ext in sorted(ext_stats, key=lambda x: -ext_stats[x]["total"]):
        s = ext_stats[ext]
        rate = s["extracted"] * 100 // s["total"] if s["total"] > 0 else 0
        print(f"    {ext:<8} {s['extracted']:>5}/{s['total']:<5} ({rate}%)")

    # 대분류별 분포
    from collections import Counter
    cat_counts = Counter(r.get("top_category", "") for r in results)
    print("\n  [대분류 분포]")
    for cat, cnt in cat_counts.most_common():
        label = cat if cat else "(미분류)"
        print(f"    {label:<20} {cnt:>6,}")

    # 사업영역별 분포
    biz_counts = Counter(r.get("business_area", "") for r in results)
    print("\n  [사업영역 분포]")
    for biz, cnt in biz_counts.most_common():
        label = biz if biz else "(미분류)"
        print(f"    {label:<20} {cnt:>6,}")

    print(f"\n출력 CSV: {output_path}")


if __name__ == "__main__":
    main()
t_common():
        label = biz if biz else "(미분류)"
        print(f"    {label:<20} {cnt:>6,}")

    print(f"\n출력 CSV: {output_path}")


if __name__ == "__main__":
    main()

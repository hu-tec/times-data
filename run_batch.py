#!/usr/bin/env python3
"""배치 실행 래퍼: extract_fast.py의 출력을 배치별 CSV로 저장"""
import os, sys, csv, re, subprocess, zlib, zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

TARGET = "/sessions/clever-tender-clarke/mnt/박미진 바탕"
INV = os.path.join(TARGET, "inventory.csv")
BATCH_SIZE = 250
MAX_CHARS = 400

# 배치 번호 (커맨드라인)
batch_num = int(sys.argv[1]) if len(sys.argv) > 1 else 0
offset = batch_num * BATCH_SIZE
OUT = os.path.join(TARGET, f"tagged_batch_{batch_num}.csv")

# ── 추출 함수들 ──
def ex_pdf(fp):
    try:
        r = subprocess.run(["pdftotext","-l","1","-enc","UTF-8",fp,"-"],
                          capture_output=True, text=True, timeout=3)
        return r.stdout[:MAX_CHARS].strip()
    except: return ""

def ex_docx(fp):
    try:
        with zipfile.ZipFile(fp) as z:
            xml_data = z.read("word/document.xml")
        root = ET.fromstring(xml_data)
        texts = [t.text for t in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t") if t.text]
        return " ".join(texts)[:MAX_CHARS].strip()
    except: return ""

def ex_xlsx(fp):
    try:
        import openpyxl
        wb = openpyxl.load_workbook(fp, read_only=True, data_only=True)
        parts = ["시트:" + ",".join(wb.sheetnames[:5])]
        ws = wb.worksheets[0]
        for i, row in enumerate(ws.iter_rows(max_row=10, values_only=True)):
            cells = [str(c) for c in row if c is not None]
            if cells: parts.append("|".join(cells))
        wb.close()
        return "\n".join(parts)[:MAX_CHARS].strip()
    except: return ""

def ex_pptx(fp):
    try:
        with zipfile.ZipFile(fp) as z:
            texts = []
            slides = sorted([n for n in z.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")])
            for sf in slides[:3]:
                root = ET.fromstring(z.read(sf))
                for e in root.iter():
                    if e.tag.endswith("}t") and e.text: texts.append(e.text)
            return " ".join(texts)[:MAX_CHARS].strip()
    except: return ""

def ex_txt(fp):
    for enc in ["utf-8","cp949","euc-kr"]:
        try:
            with open(fp,"r",encoding=enc) as f: return f.read(MAX_CHARS).strip()
        except: continue
    return ""

def ex_hwp(fp):
    try:
        import olefile
        f = olefile.OleFileIO(fp)
        parts = []
        for s in range(3):
            sn = f"BodyText/Section{s}"
            if not f.exists(sn): break
            data = f.openstream(sn).read()
            try: data = zlib.decompress(data, -15)
            except: pass
            raw = data.decode("utf-16-le", errors="ignore")
            cleaned = re.findall(r'[가-힣a-zA-Z0-9\s.,;:!?%()\-/]+', raw)
            parts.extend(cleaned)
        f.close()
        return re.sub(r'\s+',' '," ".join(parts))[:MAX_CHARS].strip()
    except: return ""

def ex_old(fp):
    try:
        with open(fp,"rb") as f: raw = f.read(20000)
        text = raw.decode("utf-16-le", errors="ignore")
        cleaned = re.findall(r'[가-힣a-zA-Z0-9\s.,;:!?%()\-/]+', text)
        r = re.sub(r'\s+',' '," ".join(cleaned)).strip()
        return r[:MAX_CHARS] if len(r) > 20 else ""
    except: return ""

EX = {"pdf":ex_pdf,"docx":ex_docx,"xlsx":ex_xlsx,"pptx":ex_pptx,
      "txt":ex_txt,"md":ex_txt,"rtf":ex_txt,"csv":ex_txt,
      "hwp":ex_hwp,"hwpx":ex_txt,"doc":ex_old,"xls":ex_old,"ppt":ex_old}

# ── 태그 ──
TOP_CATS = [
  ("A_개인",["개인","가족","아이들","여행","보험","대학원","사주","심리학","자서전","취미","사진","몰타","개인방","개인자료","개인공부","핸드폰","카톡","드라마","캐나다"],["개인","2. 개인자료","개인공부업무","10.아이들","7.몰타","가연 영규"]),
  ("B_고유업무",["기획","영업","거래처","마케팅","단가","견적","제안서","프로젝트","홈피","홈페이지","디자인","퍼블","화면설계","업무일지","보고서","회의","시장조사","박람회"],["1. 기획,디자인","프롬-기획","5.홈피GPT","바이브 홈피","테솔 제안서","마캐팅쓸것","회사소개"]),
  ("C_사내고유기획",["개발","프로그래밍","API","서버","DB","데이터베이스","AI","인공지능","윤리","번역","통역","MTPE","고전번역","시험","자격","교육","커리큘럼","강의"],["3. 참조","PPt참조","4.인공지능일자리","5.그리너스"]),
  ("D_직원확인업무",["인사","회계","급여","4대보험","연말정산","퇴직","근로계약","세금","부가세","법인세","결산","세무","노무","채용","면접","이력서","직원","인턴"],["2. 인사,회계","4. 직원-현재,예전","12.결산","26. 강사 관리"]),
  ("E_보관용",["계약서","소송","고소장","변호사","법률","정부지원금","벤처기업","인증","특허","증명서","공문"],["고소장","5. 계약서","13. 정부지원금","25년 마무리"]),
]
BIZ = [("교육",["교육","강의","강사","커리큘럼","원데이","수업","테솔"]),("번역",["번역","통역","MTPE","고전번역","메타트랜스","통번역"]),("AI_윤리",["AI윤리","ai 윤리","인공지능윤리","윤리"]),("자격시험",["시험","자격증","자격","CBT","문제은행"]),("마케팅",["마케팅","홍보","SNS","인스타","블로그","광고","브로셔"]),("회계_세무",["회계","세무","결산","부가세","법인세","원천징수","4대보험"]),("법률",["고소","소송","변호사","노무사","법률","계약서"]),("IT_개발",["개발","프로그래밍","홈페이지","웹","서버","DB","API","퍼블리싱"]),("정부사업",["정부지원","정부제안","니아","NIA","벤처기업","이의신청"]),("기획_전략",["기획","전략","사업계획","시장조사","컨설팅"])]
SUB = [("대표",["박이사","PMJ","박미진","대표"]),("직원",["직원","인턴","알바"]),("강사",["강사","선생님","교수"]),("외부기관",["정부","관공서","니아","NIA","중기부"]),("거래처",["거래처","클라이언트","고객","업체"])]

def kw_sc(t, kws):
    tl = t.lower()
    return sum(1 for k in kws if k.lower() in tl)

def tag(row, text):
    c = f"{row.get('relative_path','')} {row.get('file_name','')} {text}"
    fl = row.get('relative_path','').lower()
    bc, bs2 = "", 0
    for n, kws, fkws in TOP_CATS:
        s = kw_sc(c, kws)
        for fk in fkws:
            if fk.lower() in fl: s += 2
        if s > bs2: bs2, bc = s, n
    bb, bbs = "", 0
    for n, kws in BIZ:
        s = kw_sc(c, kws)
        if s > bbs: bbs, bb = s, n
    su, sus = "", 0
    for n, kws in SUB:
        s = kw_sc(c, kws)
        if s > sus: sus, su = s, n
    pn = ""
    for dk in ["depth_2","depth_3","depth_4"]:
        fn = row.get(dk,"")
        m = re.match(r'^([가-힣]{2,4})[\s_\-,]', fn)
        if m: pn = m.group(1); break
    return bc, bs2, bb, bbs, su, sus, pn

# ── 실행 ──
rows = []
with open(INV,"r",encoding="utf-8-sig") as f:
    rdr = csv.DictReader(f); fields = rdr.fieldnames
    for r in rdr:
        if r.get("is_document")=="Y" and r.get("is_excluded")=="N":
            rows.append(r)

total = len(rows)
batch_rows = rows[offset:offset+BATCH_SIZE]
print(f"Batch {batch_num}: {len(batch_rows)} rows (offset={offset}, total={total})")

of = fields + ["text_sample","text_length","top_category","top_score",
    "business_area","biz_score","user_subject","sub_score","person_name"]

results = []; ok = 0; fail = 0
for i, row in enumerate(batch_rows):
    ext = row["extension"].lower()
    fp = os.path.join(TARGET, row["relative_path"])
    text = EX.get(ext, lambda x: "")(fp) if ext in EX else ""
    if text: ok += 1
    else: fail += 1
    ct, cs, bz, bsc, sb, ssc, pn = tag(row, text)
    out = dict(row)
    out.update({"text_sample":text[:300],"text_length":len(text),
                "top_category":ct,"top_score":cs,"business_area":bz,
                "biz_score":bsc,"user_subject":sb,"sub_score":ssc,"person_name":pn})
    results.append(out)
    if (i+1) % 100 == 0: print(f"  {i+1}/{len(batch_rows)}", flush=True)

with open(OUT,"w",newline="",encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=of, extrasaction="ignore")
    w.writeheader(); w.writerows(results)

print(f"Saved {len(results)} rows -> {OUT}")
print(f"  ok={ok} fail={fail}")

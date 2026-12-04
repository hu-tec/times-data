#!/usr/bin/env python3
"""
Apply Proposal 4 classification rules to Sort_Complete/_Working.

- Creates an assignment CSV with AUTO / REVIEW decisions.
- On execute, moves files into 제안4_실행/AUTO or 제안4_실행/REVIEW.
- Writes checkpoint and move log files so the run can be rolled back later.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


EXECUTION_DIR_NAME = "제안4_실행"
SKIP_PREFIXES = (f"{EXECUTION_DIR_NAME}\\", "__pycache__\\")
STRUCTURE_JSON = "proposal4_3level_structure.json"
INTERNAL_ROOT_EXACT_FILES = {
    "AGENTS.md",
    "CLAUDE.md",
    "proposal4_3level_structure.json",
    "inventory.csv",
    "tagged_inventory.csv",
    "tagged_test.csv",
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
    "mvp_",
    "proposal4_",
)
INTERNAL_ROOT_SUFFIXES = (
    ".py",
    ".json",
    ".db",
    ".log",
)


RULES = {
    "A.공부연구": {
        "01.대학원": ["대학원", "논문", "석사", "박사", "학위"],
        "02.업무학습": ["공부", "학습", "스터디", "강의노트", "수업내용", "연구"],
        "03.자격학습": ["자격", "시험공부", "문제집", "기출"],
    },
    "B.가족": {
        "01.가족기록": ["가족", "엄마", "아빠", "부모", "친구", "가연", "영규"],
        "02.가족행정": ["보험", "행정", "증명", "등본", "가족관계"],
        "03.가족상담": ["상담", "심리", "상담일지"],
    },
    "C.자녀": {
        "01.학교학습": ["자녀", "아이들", "학교", "학원", "숙제", "수업", "학생"],
        "02.성장기록": ["성장", "사진", "영상", "생일", "기록"],
        "03.상담돌봄": ["상담", "돌봄", "양육", "보육", "딸", "아들", "대화"],
    },
    "D.개인취미여행": {
        "01.개인사진기록": ["셀카", "인물", "개인", "프로필", "봄사진"],
        "02.가족자녀사진": ["가족", "아이들", "자녀", "엄마", "아빠", "제니", "민지"],
        "03.여행취미자료": ["여행", "몰타", "캐나다", "유럽", "드라마", "테니스", "음악", "심리학"],
        "04.업무캡처이미지": ["스크린샷", "캡처", "capture", "화면", "디자인", "박람회", "회사"],
    },
    "E.기획전략": {
        "01.사업기획": ["기획", "사업계획", "전략", "컨설팅"],
        "02.시장조사": ["시장조사", "리서치", "조사"],
        "03.운영정책관리": ["운영", "관리", "정책", "아이디비번", "등록", "신청", "관리자", "체크리스트", "협의"],
        "04.참고초안메모": ["검토", "정리", "메모", "초안", "회의", "수정안", "진행", "분류체계", "상황", "명칭변경", "업무들", "연습용"],
    },
    "F.영업제안": {
        "01.제안서": ["제안서", "proposal", "제안"],
        "02.견적단가": ["견적", "단가", "가격", "quotation"],
        "03.영업자료": ["영업", "소개서", "소개자료"],
    },
    "G.거래처관리": {
        "01.거래처별": ["거래처", "고객", "업체", "클라이언트"],
        "02.협업이력": ["협업", "미팅", "커뮤니케이션", "이력", "박이사", "협회"],
        "03.고객대응": ["응대", "문의", "상담", "고객대응"],
    },
    "H.마케팅홍보": {
        "01.브로셔홍보물": ["브로셔", "홍보물", "리플렛", "카드뉴스"],
        "02.SNS블로그": ["sns", "인스타", "블로그", "포스팅", "카카오톡"],
        "03.행사박람회": ["박람회", "행사", "전시", "컨퍼런스"],
    },
    "I.웹디자인운영": {
        "01.홈페이지기획": ["홈페이지", "홈피", "화면설계", "와이어", "웹사이트", "인테리어", "스타일링", "투시도"],
        "02.디자인시안": ["디자인", "시안", "브랜드", "ui", "ux", "요구사항", "설문지", "확인할것들", "제작가구", "루버셔터"],
        "03.퍼블리싱운영": ["퍼블", "퍼블리싱", "운영", "캡쳐", "capture"],
    },
    "J.교육사업": {
        "01.강의과정": ["강의", "과정", "교육", "커리큘럼", "테솔"],
        "02.수업자료": ["수업", "교안", "워크북", "교재"],
        "03.운영자료": ["운영", "안내", "등록", "출석"],
    },
    "K.번역통번역": {
        "01.번역자료": ["번역", "번역문", "고전번역"],
        "02.통역자료": ["통역", "통번역"],
        "03.MTPE": ["mtpe", "메타트랜스", "trados", "mte"],
    },
    "L.AI윤리": {
        "01.시장조사": ["ai 윤리", "ai윤리", "인공지능윤리", "ethics"],
        "02.기획자료": ["윤리 기획", "윤리 시장조사", "윤리 홈페이지"],
        "03.교육콘텐츠": ["윤리 교육", "윤리 강의", "윤리 콘텐츠"],
    },
    "M.자격시험": {
        "01.시험기획": ["시험", "자격시험", "cbt", "시험기획"],
        "02.문항운영": ["문항", "문제", "문제은행", "채점"],
        "03.자격관리": ["자격증", "자격관리", "접수"],
    },
    "N.IT개발시스템": {
        "01.코드스크립트": [".py", "코딩", "스크립트", "api", "source code"],
        "02.시스템설계DB": ["db", "데이터베이스", "시스템", "서버", "구조", "architecture"],
        "03.자동화운영": ["운영개선", "자동화", "인벤토리", "배치", "프로그램", "log"],
        "04.AI플랫폼기획": ["ai비즈니스플랫폼", "플랫폼", "기능정의", "서비스구상", "개발기획"],
    },
    "O.직원확인-인사": {
        "01.채용면접": ["채용", "면접", "이력서"],
        "02.근로계약": ["근로계약", "퇴사", "입사", "재직"],
        "03.재직인사": ["인사", "직원확인", "인사자료"],
    },
    "P.직원확인-회계세무": {
        "01.회계세무": ["회계", "세무", "부가세", "법인세", "원천징수"],
        "02.급여보험": ["급여", "4대보험", "연말정산", "보험"],
        "03.결산증빙": ["결산", "증빙", "전표", "정산"],
    },
    "Q.직원확인-강사직원자료": {
        "01.직원자료": ["직원", "인턴", "알바"],
        "02.강사관리": ["강사", "선생님", "교수"],
        "03.업무확인": ["업무일지", "업무확인", "확인서"],
    },
    "R.법무소송보관": {
        "01.소송진행": ["소송", "손해배상", "준비서면", "기일", "소송진행"],
        "02.고소장서면": ["고소장", "소장", "서면"],
        "03.계약분쟁": ["계약", "내용증명", "답변서", "분쟁", "전화통화"],
        "04.법률참고": ["법률", "변호사", "노무사", "판결", "검토", "질의응답"],
    },
    "S.계약협약보관": {
        "01.계약서": ["계약서", "계약"],
        "02.협약서": ["협약서", "mou"],
        "03.거래문서": ["거래문서", "발주", "납품", "지불각서"],
    },
    "T.정부지원인증보관": {
        "01.정부지원금": ["정부지원", "지원금", "nia", "정부제안"],
        "02.인증특허": ["인증", "특허", "벤처기업"],
        "03.대외제출": ["제출", "등록", "신청", "접수"],
    },
    "U.종결증빙보관": {
        "01.공문증빙": ["공문", "증빙", "확인서"],
        "02.종결보관": ["종결", "마무리", "보관"],
        "03.참고보관": ["참고자료", "참고", "archive", "inventory", "tagged"],
    },
}


SUBMINOR_RULES = {
    "A.공부연구|01.대학원": {
        "01.논문자료": ["논문", "학위", "연구", "저널"],
        "02.수업자료": ["수업", "교안", "과제", "강의"],
        "03.행정일정": ["일정", "등록", "성적", "행정"],
    },
    "A.공부연구|02.업무학습": {
        "01.업무교육": ["교육", "강의", "학습", "수업"],
        "02.참고자료": ["참고", "자료", "리서치", "시장조사"],
        "03.정리노트": ["정리", "메모", "노트", "요약"],
    },
    "A.공부연구|03.자격학습": {
        "01.시험준비": ["시험", "기출", "준비", "공부"],
        "02.교재문항": ["교재", "문항", "문제", "문제은행"],
        "03.접수운영": ["접수", "결과", "일정", "운영"],
    },
    "B.가족|01.가족기록": {
        "01.사진영상": [".jpg", ".jpeg", ".png", ".gif", ".mp4", ".avi", ".mkv"],
        "02.생활문서": ["문서", "가족", "생활", "기록"],
        "03.추억기록": ["추억", "기념", "여행", "행사"],
    },
    "B.가족|02.가족행정": {
        "01.보험증빙": ["보험", "증빙"],
        "02.계약행정": ["계약", "행정", "서류"],
        "03.민원서류": ["민원", "증명", "등본", "확인서"],
    },
    "B.가족|03.가족상담": {
        "01.상담기록": ["상담", "일지", "상담기록"],
        "02.심리자료": ["심리", "정서", "검사"],
        "03.참고자료": ["참고", "자료", "안내"],
    },
    "C.자녀|01.학교학습": {
        "01.수업자료": ["수업", "교안", "학습", "공부"],
        "02.숙제평가": ["숙제", "평가", "시험", "채점"],
        "03.학교행정": ["학교", "행정", "안내", "가정통신문"],
    },
    "C.자녀|02.성장기록": {
        "01.사진영상": [".jpg", ".jpeg", ".png", ".gif", ".mp4"],
        "02.발달기록": ["발달", "성장", "기록"],
        "03.행사기록": ["행사", "생일", "공연", "졸업"],
    },
    "C.자녀|03.상담돌봄": {
        "01.상담기록": ["상담", "상담기록", "대화"],
        "02.돌봄자료": ["돌봄", "양육", "보육"],
        "03.참고자료": ["참고", "자료", "안내"],
    },
    "D.개인취미여행|01.개인사진기록": {
        "01.셀카인물": ["셀카", "인물", "프로필"],
        "02.일상기록": ["일상", "개인", "기록"],
        "03.개인행사": ["행사", "생일", "모임"],
    },
    "D.개인취미여행|02.가족자녀사진": {
        "01.가족사진": ["가족", "엄마", "아빠"],
        "02.자녀사진": ["자녀", "아이들", "제니", "민지"],
        "03.가족행사": ["가족행사", "여행", "기념"],
    },
    "D.개인취미여행|03.여행취미자료": {
        "01.여행자료": ["여행", "몰타", "캐나다", "유럽", "항공", "숙박"],
        "02.취미자료": ["테니스", "취미", "심리학"],
        "03.문화콘텐츠": ["드라마", "영화", "음악", "문화"],
    },
    "D.개인취미여행|04.업무캡처이미지": {
        "01.업무스크린샷": ["스크린샷", "캡처", "capture", "화면"],
        "02.홍보디자인이미지": ["배너", "디자인", "홍보", "박람회", "회사"],
        "03.증빙캡처": ["증빙", "영수증", "확인", "계약"],
    },
    "E.기획전략|01.사업기획": {
        "01.교육사업": ["교육", "강의", "테솔"],
        "02.번역사업": ["번역", "통역", "mtpe"],
        "03.신규사업": ["신규", "신사업", "정부사업", "ai"],
    },
    "E.기획전략|02.시장조사": {
        "01.교육시장": ["교육", "강의", "학습"],
        "02.번역시장": ["번역", "통역", "고전번역"],
        "03.AI시장": ["ai", "인공지능", "윤리", "ethics"],
    },
    "E.기획전략|03.운영정책관리": {
        "01.운영정책": ["운영", "정책", "규정"],
        "02.관리자료": ["관리", "관리자", "아이디비번", "권한", "체크리스트"],
        "03.접수등록흐름": ["접수", "등록", "신청", "문의에서 신청까지", "협의"],
    },
    "E.기획전략|04.참고초안메모": {
        "01.기획초안": ["초안", "기획", "draft", "수정안"],
        "02.회의검토": ["회의", "검토", "협의", "진행", "상황"],
        "03.참고메모": ["메모", "정리", "참고", "분류체계", "명칭변경", "연습용", "업무들"],
    },
    "F.영업제안|01.제안서": {
        "01.교육제안": ["교육", "강의", "테솔"],
        "02.번역제안": ["번역", "통역", "mtpe"],
        "03.정부제안": ["정부", "nia", "지원", "공공"],
    },
    "F.영업제안|02.견적단가": {
        "01.가격표": ["가격표", "단가"],
        "02.견적서": ["견적서", "견적"],
        "03.비용산출": ["비용", "산출", "예산"],
    },
    "F.영업제안|03.영업자료": {
        "01.회사소개": ["회사소개", "소개서"],
        "02.포트폴리오": ["포트폴리오", "사례"],
        "03.발표자료": ["발표", "ppt", "브로셔"],
    },
    "G.거래처관리|01.거래처별": {
        "01.교육거래처": ["교육", "학교", "테솔"],
        "02.번역거래처": ["번역", "통역", "메타트랜스"],
        "03.기타거래처": ["거래처", "고객", "업체"],
    },
    "G.거래처관리|02.협업이력": {
        "01.미팅자료": ["미팅", "회의"],
        "02.진행이력": ["진행", "이력", "경과"],
        "03.전달자료": ["전달", "공유", "이메일"],
    },
    "G.거래처관리|03.고객대응": {
        "01.문의응대": ["문의", "응대"],
        "02.요청사항": ["요청", "요구사항"],
        "03.후속조치": ["후속", "조치", "대응"],
    },
    "H.마케팅홍보|01.브로셔홍보물": {
        "01.브로셔": ["브로셔", "리플렛"],
        "02.배너이미지": ["배너", "이미지", ".png", ".jpg"],
        "03.소개문안": ["문안", "소개", "카드뉴스"],
    },
    "H.마케팅홍보|02.SNS블로그": {
        "01.블로그": ["블로그", "포스팅"],
        "02.SNS콘텐츠": ["sns", "인스타", "facebook"],
        "03.카카오톡홍보": ["카카오톡", "kakao", "카톡"],
    },
    "H.마케팅홍보|03.행사박람회": {
        "01.행사기획": ["행사", "기획"],
        "02.운영자료": ["운영", "안내", "부스"],
        "03.결과정리": ["결과", "후기", "정리"],
    },
    "I.웹디자인운영|01.홈페이지기획": {
        "01.사이트구성": ["구성", "메뉴", "사이트", "인테리어", "스타일링"],
        "02.화면설계": ["화면설계", "와이어", "기획", "투시도"],
        "03.요구사항": ["요구사항", "요청", "수정사항"],
    },
    "I.웹디자인운영|02.디자인시안": {
        "01.메인시안": ["메인", "첫화면", "시안"],
        "02.상세페이지": ["상세", "서브", "페이지", "제작가구", "루버셔터"],
        "03.참고디자인": ["참고", "레퍼런스", "디자인", "설문지", "확인할것들"],
    },
    "I.웹디자인운영|03.퍼블리싱운영": {
        "01.퍼블파일": ["퍼블", "html", "css", "js"],
        "02.캡처검수": ["캡처", "screenshot", "검수"],
        "03.수정이력": ["수정", "이력", "버전"],
    },
    "J.교육사업|01.강의과정": {
        "01.과정기획": ["과정", "기획"],
        "02.강의안": ["강의안", "강의", "교안"],
        "03.커리큘럼": ["커리큘럼", "차시", "구성"],
    },
    "J.교육사업|02.수업자료": {
        "01.교안": ["교안", "수업안"],
        "02.학습자료": ["학습", "워크북", "교재"],
        "03.평가자료": ["평가", "시험", "과제"],
    },
    "J.교육사업|03.운영자료": {
        "01.등록안내": ["등록", "신청", "안내"],
        "02.출결운영": ["출결", "운영", "일정"],
        "03.안내문서": ["안내", "공지", "문서"],
    },
    "K.번역통번역|01.번역자료": {
        "01.번역문서": ["번역", "원문", "번역문"],
        "02.번역기획": ["기획", "번역사업"],
        "03.참고자료": ["참고", "용어", "리서치"],
    },
    "K.번역통번역|02.통역자료": {
        "01.통역안내": ["통역안내", "안내"],
        "02.통역운영": ["통역", "운영", "배정"],
        "03.고객자료": ["고객", "클라이언트", "업체"],
    },
    "K.번역통번역|03.MTPE": {
        "01.메타트랜스": ["메타트랜스", "metatrans"],
        "02.트라도스": ["trados", "트라도스"],
        "03.후편집자료": ["mtpe", "후편집", "mte"],
    },
    "L.AI윤리|01.시장조사": {
        "01.시장리서치": ["시장", "리서치", "조사"],
        "02.정책동향": ["정책", "동향", "법제"],
        "03.참고논문": ["논문", "연구", "저널"],
    },
    "L.AI윤리|02.기획자료": {
        "01.사업기획": ["사업", "기획"],
        "02.홈페이지기획": ["홈페이지", "웹", "사이트"],
        "03.제안자료": ["제안", "발표", "보고"],
    },
    "L.AI윤리|03.교육콘텐츠": {
        "01.강의자료": ["강의", "교육"],
        "02.교안콘텐츠": ["교안", "콘텐츠"],
        "03.홍보자료": ["홍보", "브로셔", "안내"],
    },
    "M.자격시험|01.시험기획": {
        "01.시험설계": ["설계", "시험기획"],
        "02.운영기획": ["운영", "일정", "관리"],
        "03.제안자료": ["제안", "보고", "발표"],
    },
    "M.자격시험|02.문항운영": {
        "01.문항개발": ["문항", "문제개발"],
        "02.채점관리": ["채점", "평가"],
        "03.문제은행": ["문제은행", "cbt", "문제"],
    },
    "M.자격시험|03.자격관리": {
        "01.접수관리": ["접수", "신청"],
        "02.자격규정": ["규정", "자격관리"],
        "03.결과관리": ["결과", "합격", "발표"],
    },
    "N.IT개발시스템|01.코드스크립트": {
        "01.스크립트": [".py", ".ps1", ".bat", "script"],
        "02.자동화": ["자동화", "batch", "workflow"],
        "03.배치도구": ["배치", "도구", "tool"],
    },
    "N.IT개발시스템|02.시스템설계DB": {
        "01.DB구조": ["db", "데이터베이스", "schema", "구조"],
        "02.시스템설계": ["시스템", "설계", "architecture"],
        "03.운영환경": ["서버", "환경", "배포"],
    },
    "N.IT개발시스템|03.자동화운영": {
        "01.인벤토리": ["inventory", "인벤토리"],
        "02.로그리포트": ["log", "로그", "report", "보고"],
        "03.개선안": ["개선", "정리", "plan"],
    },
    "N.IT개발시스템|04.AI플랫폼기획": {
        "01.AI플랫폼기획": ["ai비즈니스플랫폼", "플랫폼", "플랫폼 기획"],
        "02.기능정의": ["기능정의", "요구사항", "기능"],
        "03.서비스구상": ["서비스", "구상", "비즈니스모델"],
    },
    "O.직원확인-인사|01.채용면접": {
        "01.이력서": ["이력서", "cv", "resume"],
        "02.면접자료": ["면접", "interview"],
        "03.채용결과": ["채용", "합격", "불합격"],
    },
    "O.직원확인-인사|02.근로계약": {
        "01.계약서": ["계약서", "근로계약"],
        "02.퇴사휴직": ["퇴사", "휴직", "복직"],
        "03.증명서": ["증명", "재직", "확인서"],
    },
    "O.직원확인-인사|03.재직인사": {
        "01.인사자료": ["인사", "평가"],
        "02.직원현황": ["현황", "명단", "직원"],
        "03.확인문서": ["확인", "보고", "제출"],
    },
    "P.직원확인-회계세무|01.회계세무": {
        "01.세무신고": ["세무", "신고", "부가세", "법인세"],
        "02.회계자료": ["회계", "전표", "장부"],
        "03.원천징수": ["원천징수", "소득", "지급명세"],
    },
    "P.직원확인-회계세무|02.급여보험": {
        "01.급여자료": ["급여", "월급", "임금"],
        "02.4대보험": ["4대보험", "보험"],
        "03.연말정산": ["연말정산", "소득공제"],
    },
    "P.직원확인-회계세무|03.결산증빙": {
        "01.결산자료": ["결산", "마감"],
        "02.증빙서류": ["증빙", "영수증", "확인서"],
        "03.정산문서": ["정산", "settlement"],
    },
    "Q.직원확인-강사직원자료|01.직원자료": {
        "01.직원기본": ["직원", "인턴", "알바"],
        "02.업무자료": ["업무", "직무", "일지"],
        "03.제출서류": ["제출", "서류", "확인"],
    },
    "Q.직원확인-강사직원자료|02.강사관리": {
        "01.강사기본": ["강사", "선생님", "교수"],
        "02.강의배정": ["배정", "스케줄", "시간표"],
        "03.강사정산": ["정산", "수당", "료"],
    },
    "Q.직원확인-강사직원자료|03.업무확인": {
        "01.업무일지": ["업무일지", "일지"],
        "02.확인서": ["확인서", "확인"],
        "03.전달사항": ["전달", "공지", "안내"],
    },
    "R.법무소송보관|01.소송진행": {
        "01.소장서면": ["소장", "서면", "준비서면"],
        "02.진행기록": ["진행", "기일", "상황"],
        "03.증빙자료": ["증빙", "자료", "첨부"],
    },
    "R.법무소송보관|02.고소장서면": {
        "01.고소장초안": ["초안", "draft"],
        "02.제출본": ["제출", "접수", "완성"],
        "03.서면수정본": ["수정", "정리", "clean"],
    },
    "R.법무소송보관|03.계약분쟁": {
        "01.계약문서": ["계약", "계약서", "지불각서"],
        "02.내용증명답변서": ["내용증명", "답변서"],
        "03.통화메모정리": ["전화통화", "통화", "메모", "질문용"],
    },
    "R.법무소송보관|04.법률참고": {
        "01.변호사의견": ["변호사", "의견"],
        "02.질의응답": ["질의", "응답", "qa"],
        "03.참고법률": ["법률", "판례", "참고"],
    },
    "S.계약협약보관|01.계약서": {
        "01.거래계약": ["거래", "매매", "용역"],
        "02.용역계약": ["용역", "컨설팅", "서비스"],
        "03.지불문서": ["지불", "각서", "대금"],
    },
    "S.계약협약보관|02.협약서": {
        "01.MOU협약": ["mou", "m.o.u"],
        "02.제휴협약": ["제휴", "협력"],
        "03.확인각서": ["각서", "확인"],
    },
    "S.계약협약보관|03.거래문서": {
        "01.발주납품": ["발주", "납품"],
        "02.견적합의": ["견적", "합의"],
        "03.거래증빙": ["거래", "증빙", "인수"],
    },
    "T.정부지원인증보관|01.정부지원금": {
        "01.신청서": ["신청", "지원금"],
        "02.제출자료": ["제출", "첨부", "자료"],
        "03.결과통보": ["결과", "통보", "선정"],
    },
    "T.정부지원인증보관|02.인증특허": {
        "01.인증자료": ["인증"],
        "02.특허자료": ["특허"],
        "03.등록증": ["등록증", "증서"],
    },
    "T.정부지원인증보관|03.대외제출": {
        "01.공문제출": ["공문", "제출"],
        "02.평가대응": ["평가", "심사", "대응"],
        "03.보완자료": ["보완", "수정", "추가"],
    },
    "U.종결증빙보관|01.공문증빙": {
        "01.공문": ["공문", "official"],
        "02.증빙서류": ["증빙", "영수증", "증명"],
        "03.확인서": ["확인서", "cert"],
    },
    "U.종결증빙보관|02.종결보관": {
        "01.완료자료": ["완료", "완결"],
        "02.마감자료": ["마감", "종료"],
        "03.종료보고": ["보고", "결과", "종결"],
    },
    "U.종결증빙보관|03.참고보관": {
        "01.생성산출물": ["inventory", "tagged", "duplicate", "assignment"],
        "02.백업자료": ["backup", "백업", "copy"],
        "03.기타참고": ["참고", "archive", "log"],
    },
}


TAG_HINTS = {
    "A_개인": ["A.공부연구", "B.가족", "C.자녀", "D.개인취미여행"],
    "B_고유업무": ["E.기획전략", "F.영업제안", "G.거래처관리", "H.마케팅홍보", "I.웹디자인운영"],
    "C_사내고유기획": ["J.교육사업", "K.번역통번역", "L.AI윤리", "M.자격시험", "N.IT개발시스템"],
    "D_직원확인업무": ["O.직원확인-인사", "P.직원확인-회계세무", "Q.직원확인-강사직원자료"],
    "E_보관용": ["R.법무소송보관", "S.계약협약보관", "T.정부지원인증보관", "U.종결증빙보관"],
}


BUSINESS_HINTS = {
    "교육": "J.교육사업",
    "번역": "K.번역통번역",
    "AI_윤리": "L.AI윤리",
    "자격시험": "M.자격시험",
    "마케팅": "H.마케팅홍보",
    "회계_세무": "P.직원확인-회계세무",
    "법률": "R.법무소송보관",
    "IT_개발": "N.IT개발시스템",
    "정부사업": "T.정부지원인증보관",
    "기획_전략": "E.기획전략",
}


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


def iso_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def normalize_text(*values: str) -> str:
    return " ".join(value for value in values if value).lower()


def should_skip(relative_path: str) -> bool:
    normalized = relative_path.replace("/", "\\")
    if normalized.startswith(SKIP_PREFIXES):
        return True

    if "\\" not in normalized:
        file_name = Path(normalized).name
        lowered = file_name.lower()
        if file_name in INTERNAL_ROOT_EXACT_FILES:
            return True
        if lowered.endswith(INTERNAL_ROOT_SUFFIXES):
            return True
        if any(lowered.startswith(prefix.lower()) for prefix in INTERNAL_ROOT_PREFIXES):
            return True

    return False


def load_structure_json(path: Path) -> dict[str, dict[str, list[str]]]:
    return json.loads(path.read_text(encoding="utf-8"))


def score_candidates(
    structure: dict[str, dict[str, list[str]]],
    row: dict[str, str],
    tagged: dict[str, str] | None,
) -> tuple[dict[str, int], dict[str, list[str]]]:
    combined = normalize_text(
        row.get("relative_path", ""),
        row.get("file_name", ""),
        tagged.get("top_category", "") if tagged else "",
        tagged.get("business_area", "") if tagged else "",
        tagged.get("user_subject", "") if tagged else "",
        tagged.get("top_matched_keywords", "") if tagged else "",
        tagged.get("text_sample", "") if tagged else "",
    )
    scores: dict[str, int] = defaultdict(int)
    reasons: dict[str, list[str]] = defaultdict(list)

    for major, minors in RULES.items():
        for minor, keywords in minors.items():
            hit_count = 0
            for keyword in keywords:
                if keyword.lower() in combined:
                    hit_count += 1
            if hit_count:
                scores[f"{major}|{minor}"] += hit_count * 3
                reasons[f"{major}|{minor}"].append(f"kw:{hit_count}")

    tag_category = tagged.get("top_category", "") if tagged else ""
    if tag_category in TAG_HINTS:
        for major in TAG_HINTS[tag_category]:
            first_middle = next(iter(structure[major].keys()))
            scores[f"{major}|{first_middle}"] += 2
            reasons[f"{major}|{first_middle}"].append(f"tag:{tag_category}")

    business_area = tagged.get("business_area", "") if tagged else ""
    if business_area in BUSINESS_HINTS:
        major = BUSINESS_HINTS[business_area]
        first_middle = next(iter(structure[major].keys()))
        scores[f"{major}|{first_middle}"] += 3
        reasons[f"{major}|{first_middle}"].append(f"biz:{business_area}")

    extension = row.get("extension", "").lower()
    file_name = row.get("file_name", "").lower()
    if extension in {".py", ".ps1", ".bat"}:
        scores["N.IT개발시스템|01.코드스크립트"] += 8
        reasons["N.IT개발시스템|01.코드스크립트"].append(f"ext:{extension}")
    elif file_name.startswith("inventory") or file_name.startswith("tagged_"):
        scores["U.종결증빙보관|03.참고보관"] += 7
        reasons["U.종결증빙보관|03.참고보관"].append("generated_inventory")
    elif extension in {".jpg", ".jpeg", ".png", ".gif", ".mp4", ".avi", ".mkv"}:
        if any(word in combined for word in ["스크린샷", "캡처", "capture", "화면", "박람회", "회사", "디자인"]):
            scores["D.개인취미여행|04.업무캡처이미지"] += 7
            reasons["D.개인취미여행|04.업무캡처이미지"].append(f"media_work:{extension}")
        elif any(word in combined for word in ["가족", "아이들", "자녀", "엄마", "아빠", "제니", "민지"]):
            scores["D.개인취미여행|02.가족자녀사진"] += 6
            reasons["D.개인취미여행|02.가족자녀사진"].append(f"media_family:{extension}")
        elif any(word in combined for word in ["여행", "몰타", "캐나다", "유럽", "드라마", "테니스", "음악"]):
            scores["D.개인취미여행|03.여행취미자료"] += 6
            reasons["D.개인취미여행|03.여행취미자료"].append(f"media_hobby:{extension}")
        else:
            scores["D.개인취미여행|01.개인사진기록"] += 5
            reasons["D.개인취미여행|01.개인사진기록"].append(f"media_personal:{extension}")

    if row.get("depth_1", "") == "고소장":
        scores["R.법무소송보관|02.고소장서면"] += 10
        reasons["R.법무소송보관|02.고소장서면"].append("depth1:고소장")
    if row.get("depth_1", "") == "개인":
        scores["A.공부연구|02.업무학습"] += 2
        reasons["A.공부연구|02.업무학습"].append("depth1:개인")
    if row.get("depth_1", "") == "개인공부업무":
        scores["A.공부연구|02.업무학습"] += 5
        reasons["A.공부연구|02.업무학습"].append("depth1:개인공부업무")
    return scores, reasons


def pick_subminor(
    structure: dict[str, dict[str, list[str]]],
    major: str,
    middle: str,
    row: dict[str, str],
    tagged: dict[str, str] | None,
) -> tuple[str, str]:
    combined = normalize_text(
        row.get("relative_path", ""),
        row.get("file_name", ""),
        tagged.get("business_area", "") if tagged else "",
        tagged.get("text_sample", "") if tagged else "",
    )
    options = structure[major][middle]
    key = f"{major}|{middle}"
    if key in SUBMINOR_RULES:
        best_option = options[0]
        best_score = -1
        best_reason = "sub:fallback"
        for option in options:
            keywords = SUBMINOR_RULES[key].get(option, [])
            score = sum(1 for keyword in keywords if keyword.lower() in combined)
            if score > best_score:
                best_score = score
                best_option = option
                best_reason = f"subkw:{score}" if score > 0 else "sub:fallback"
        return best_option, best_reason
    return options[0], "sub:default_first"


def pick_assignment(
    structure: dict[str, dict[str, list[str]]],
    row: dict[str, str],
    tagged: dict[str, str] | None,
) -> Assignment:
    scores, reasons = score_candidates(structure, row, tagged)
    if not scores:
        major = "U.종결증빙보관"
        middle = "03.참고보관"
        subminor = structure[major][middle][0]
        decision = "REVIEW"
        confidence = 10
        reason = "fallback:no_rule_match;sub:fallback"
    else:
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        top_key, top_score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0
        major, middle = top_key.split("|", 1)
        margin = top_score - second_score
        confidence = min(99, top_score * 6 + margin * 4)
        direct_reasons = ";".join(reasons[top_key][:4])
        subminor, sub_reason = pick_subminor(structure, major, middle, row, tagged)
        reason = (direct_reasons or f"score:{top_score}") + ";" + sub_reason
        if top_score >= 9 and margin >= 3:
            decision = "AUTO"
        elif top_score >= 7 and margin >= 2 and tagged and tagged.get("top_category"):
            decision = "AUTO"
        else:
            decision = "REVIEW"

    if not scores:
        subminor, _ = pick_subminor(structure, major, middle, row, tagged)
    target_relative = f"{EXECUTION_DIR_NAME}\\{decision}\\{major}\\{middle}\\{subminor}\\{row['file_name']}"
    return Assignment(
        relative_path=row["relative_path"],
        decision=decision,
        confidence=confidence,
        major=major,
        middle=middle,
        subminor=subminor,
        reason=reason,
        target_relative_path=target_relative,
        source_size_bytes=int(row.get("size_bytes", "0") or "0"),
    )


def unique_target_path(target_path: Path) -> Path:
    if not target_path.exists():
        return target_path
    stem = target_path.stem
    suffix = target_path.suffix
    parent = target_path.parent
    counter = 1
    while True:
        candidate = parent / f"{stem}__dup{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def ensure_structure(root: Path, structure: dict[str, dict[str, list[str]]]) -> None:
    for decision in ["AUTO", "REVIEW"]:
        for major, middles in structure.items():
            for middle, subminors in middles.items():
                for subminor in subminors:
                    (root / EXECUTION_DIR_NAME / decision / major / middle / subminor).mkdir(parents=True, exist_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply Proposal 4 classification")
    parser.add_argument("--inventory", required=True)
    parser.add_argument("--tagged", required=True)
    parser.add_argument("--working-root", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--log-dir", required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()

    inventory_path = Path(args.inventory).resolve()
    tagged_path = Path(args.tagged).resolve()
    working_root = Path(args.working_root).resolve()
    output_dir = Path(args.output_dir).resolve()
    log_dir = Path(args.log_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    structure = load_structure_json(Path(__file__).resolve().with_name(STRUCTURE_JSON))

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    assignment_csv = output_dir / f"proposal4_assignments_{timestamp}.csv"
    checkpoint_json = output_dir / f"proposal4_checkpoint_{timestamp}.json"
    move_log_csv = output_dir / f"proposal4_move_log_{timestamp}.csv"
    run_log = log_dir / f"step8_9_proposal4_{timestamp}.log"

    inventory_rows = load_csv_rows(inventory_path)
    tagged_rows = load_csv_rows(tagged_path)
    tagged_map = {row["relative_path"]: row for row in tagged_rows}

    assignments: list[Assignment] = []
    skipped_zero_byte = 0
    skipped_internal = 0
    total_bytes = 0

    for row in inventory_rows:
        relative_path = row["relative_path"]
        if should_skip(relative_path):
            skipped_internal += 1
            continue
        size_bytes = int(row.get("size_bytes", "0") or "0")
        if size_bytes == 0:
            skipped_zero_byte += 1
            continue
        total_bytes += size_bytes
        assignments.append(pick_assignment(structure, row, tagged_map.get(relative_path)))

    with assignment_csv.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "relative_path",
                "decision",
                "confidence",
                "major",
                "middle",
                "subminor",
                "reason",
                "target_relative_path",
                "source_size_bytes",
            ],
        )
        writer.writeheader()
        for assignment in assignments:
            writer.writerow(assignment.__dict__)

    auto_count = sum(1 for assignment in assignments if assignment.decision == "AUTO")
    review_count = sum(1 for assignment in assignments if assignment.decision == "REVIEW")
    major_counts = Counter(assignment.major for assignment in assignments)

    checkpoint = {
        "timestamp": iso_now(),
        "working_root": str(working_root),
        "eligible_file_count": len(assignments),
        "eligible_total_bytes": total_bytes,
        "skipped_zero_byte": skipped_zero_byte,
        "skipped_internal": skipped_internal,
        "assignment_csv": str(assignment_csv),
    }
    checkpoint_json.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")

    moved_count = 0
    missing_count = 0
    collision_count = 0
    move_rows: list[dict[str, str]] = []

    if args.execute:
        ensure_structure(working_root, structure)
        for assignment in assignments:
            source_path = working_root / assignment.relative_path
            if not source_path.exists():
                missing_count += 1
                move_rows.append({
                    "status": "MISSING",
                    "source_relative_path": assignment.relative_path,
                    "source_absolute_path": str(source_path),
                    "target_absolute_path": "",
                    "decision": assignment.decision,
                    "major": assignment.major,
                    "middle": assignment.middle,
                    "subminor": assignment.subminor,
                })
                continue
            target_path = unique_target_path(working_root / assignment.target_relative_path)
            if target_path.name != source_path.name:
                collision_count += 1
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source_path), str(target_path))
            moved_count += 1
            move_rows.append({
                "status": "MOVED",
                "source_relative_path": assignment.relative_path,
                "source_absolute_path": str(source_path),
                "target_absolute_path": str(target_path),
                "decision": assignment.decision,
                "major": assignment.major,
                "middle": assignment.middle,
                "subminor": assignment.subminor,
            })

        with move_log_csv.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=[
                    "status",
                    "source_relative_path",
                    "source_absolute_path",
                    "target_absolute_path",
                    "decision",
                    "major",
                    "middle",
                    "subminor",
                ],
            )
            writer.writeheader()
            writer.writerows(move_rows)

    lines = [
        "STEP 8/9 Proposal 4 Auto/Review Classification",
        f"Start: {iso_now()}",
        f"InventoryPath: {inventory_path}",
        f"TaggedPath: {tagged_path}",
        f"WorkingRoot: {working_root}",
        f"Mode: {'EXECUTE' if args.execute else 'DRY_RUN'}",
        "OriginalMutation: none",
        f"EligibleFiles: {len(assignments)}",
        f"EligibleBytes: {total_bytes}",
        f"SkippedZeroByte: {skipped_zero_byte}",
        f"SkippedInternal: {skipped_internal}",
        f"AutoCount: {auto_count}",
        f"ReviewCount: {review_count}",
        f"AssignmentCsv: {assignment_csv}",
        f"CheckpointJson: {checkpoint_json}",
        f"MoveLogCsv: {move_log_csv if args.execute else ''}",
        f"MovedCount: {moved_count}",
        f"MissingCountDuringMove: {missing_count}",
        f"CollisionCount: {collision_count}",
        "MajorCounts:",
    ]
    for major, count in major_counts.most_common():
        lines.append(f"  {major}: {count}")
    run_log.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Assignment CSV: {assignment_csv}")
    print(f"Checkpoint JSON: {checkpoint_json}")
    print(f"Run Log: {run_log}")
    print(f"Eligible Files: {len(assignments)}")
    print(f"AUTO: {auto_count}")
    print(f"REVIEW: {review_count}")
    if args.execute:
        print(f"Moved Files: {moved_count}")
        print(f"Move Log CSV: {move_log_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

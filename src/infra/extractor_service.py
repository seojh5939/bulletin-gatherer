import os
import re
from datetime import datetime
from typing import List, Tuple, Optional
from src.core.interfaces import IEventExtractor, IOcrService
from src.core.models import BulletinSource, ChurchEvent


class LocalRuleEventExtractor(IEventExtractor):
    def __init__(self):
        # ── 카테고리별 키워드 사전 (한국 교회 용어 대폭 확장) ──
        self.category_keywords = {
            "절기": [
                "부활절", "성탄절", "추수감사", "맥추감사", "사순절", "고난주간",
                "신년", "송구영신", "성탄예배", "부활예배", "대림절",
                "맥추절", "추수절", "종려주일", "성령강림절", "오순절",
                "성금요일", "부활주일", "성탄", "크리스마스",
            ],
            "여름사역": [
                "성경학교", "여름캠프", "단기선교", "여름사역",
                "VBS", "아동부 수련회", "학생부 수련회", "청년부 수련회",
                "여름성경학교", "어린이 성경학교",
            ],
            "수련회": [
                "전교인 수련회", "제직 수련회", "가족 수련회",
                "수련회", "세미나", "수양회", "캠프", "부흥회",
                "사경회", "성회", "집회", "특별집회", "전도집회",
                "특별새벽기도", "특별기도회",
            ],
            "담임목사일정": [
                "담임목사", "목사님 휴가", "목사님 출타", "목사님 세미나",
                "목사님 노회", "목사님 동정", "외부설교", "강사 목사",
                "목사 일정", "담임 일정", "담임목사님",
            ],
            "임직식": [
                "임직식", "장로장립", "권사임직", "집사안수",
                "임직예배", "장립식", "안수식", "임직",
            ],
            "은퇴식": [
                "은퇴식", "은퇴예배", "원로추대", "은퇴찬하",
                "은퇴", "원로목사",
            ],
            "총회_노회": [
                "총회", "노회", "지방회", "교단총회",
                "연회", "협의회",
            ],
            "건축_헌당": [
                "헌당식", "헌당", "건축", "입당", "예배당",
                "성전", "기공식",
            ],
        }

        # ── 날짜 추출 정규식 패턴 ──
        # 1. 7월 25일 ~ 7월 28일
        self.pat_kor_range = re.compile(r"(\d{1,2})월\s*(\d{1,2})일\s*(?:~|-)\s*(\d{1,2})월\s*(\d{1,2})일")
        # 2. 7월 25일 ~ 28일
        self.pat_kor_short = re.compile(r"(\d{1,2})월\s*(\d{1,2})일\s*(?:~|-)\s*(\d{1,2})일")
        # 3. 7/25 ~ 7/28
        self.pat_slash_range = re.compile(r"(\d{1,2})/(\d{1,2})\s*(?:~|-)\s*(\d{1,2})/(\d{1,2})")
        # 4. 7/25 ~ 28
        self.pat_slash_short = re.compile(r"(\d{1,2})/(\d{1,2})\s*(?:~|-)\s*(\d{1,2})")
        # 5. 단일 날짜 (한국어)
        self.pat_kor_single = re.compile(r"(\d{1,2})월\s*(\d{1,2})일")
        # 6. 단일 날짜 (슬래시)
        self.pat_slash_single = re.compile(r"(\d{1,2})/(\d{1,2})")
        # 7. YYYY-MM-DD 완전 형식
        self.pat_full_date = re.compile(r"(20\d{2})[.\-/](\d{1,2})[.\-/](\d{1,2})")

    def extract_events(self, bulletin: BulletinSource, ocr_service: IOcrService) -> List[ChurchEvent]:
        # ── 1. 텍스트 통합 (본문 + OCR 결과) ──
        combined_text = bulletin.content_text or ""

        for file_path in bulletin.attachment_paths:
            fname = os.path.basename(file_path)
            print(f"[{bulletin.church_name}] 첨부파일 파싱 중: {fname}")
            ocr_text = ocr_service.extract_text_from_file(file_path)
            if ocr_text and len(ocr_text) > 10:
                combined_text += "\n" + ocr_text
                print(f"[{bulletin.church_name}]   → OCR 결과 {len(ocr_text)}자 추출")
            else:
                print(f"[{bulletin.church_name}]   → OCR 결과 없음 또는 짧음 (건너뜀)")

        if not combined_text.strip():
            print(f"[{bulletin.church_name}] 주보 '{bulletin.title}': 추출 가능한 텍스트가 없습니다.")
            return []

        events: List[ChurchEvent] = []
        lines = [line.strip() for line in combined_text.splitlines() if len(line.strip()) > 3]

        # ── 2. 문맥 윈도우 방식 — 현재 줄 + 앞뒤 줄 합쳐서 날짜 탐색 ──
        for i, line in enumerate(lines):
            matched_category, matched_keyword = self._detect_category(line)
            if not matched_category:
                continue

            # 앞뒤 1~2줄과 합친 문맥으로 날짜 탐색
            context_start = max(0, i - 2)
            context_end = min(len(lines), i + 3)
            context = " ".join(lines[context_start:context_end])

            date_info = self._parse_date_range(context, bulletin.publish_date.year)
            if not date_info:
                # 날짜 정보 없어도 키워드가 명확한 경우는 주보 발행 날짜로 기록
                if len(line) < 80:
                    events.append(ChurchEvent(
                        church_name=bulletin.church_name,
                        event_name=self._clean_event_name(line, matched_keyword),
                        start_date=bulletin.publish_date,
                        end_date=bulletin.publish_date,
                        category=matched_category,
                        description=line,
                        source_url=bulletin.url
                    ))
                continue

            start_dt, end_dt = date_info
            events.append(ChurchEvent(
                church_name=bulletin.church_name,
                event_name=self._clean_event_name(line, matched_keyword),
                start_date=start_dt,
                end_date=end_dt,
                category=matched_category,
                description=line,
                source_url=bulletin.url
            ))

        return self._remove_duplicate_events(events)

    def _detect_category(self, text: str) -> Tuple[Optional[str], Optional[str]]:
        """텍스트에서 매칭되는 카테고리와 키워드를 찾아 반환합니다."""
        for category, keywords in self.category_keywords.items():
            for kw in keywords:
                if kw in text:
                    return category, kw
        return None, None

    def _parse_date_range(self, text: str, year: int) -> Optional[Tuple[datetime, Optional[datetime]]]:
        """텍스트에서 다양한 형태의 날짜/기간을 파싱합니다."""
        try:
            # 0. YYYY-MM-DD 완전 형식 (연도 포함)
            m = self.pat_full_date.search(text)
            if m:
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                return datetime(y, mo, d), datetime(y, mo, d)

            # 1. 7월 25일 ~ 7월 28일
            m = self.pat_kor_range.search(text)
            if m:
                s = datetime(year, int(m.group(1)), int(m.group(2)))
                e = datetime(year, int(m.group(3)), int(m.group(4)))
                return s, e

            # 2. 7월 25일 ~ 28일
            m = self.pat_kor_short.search(text)
            if m:
                s = datetime(year, int(m.group(1)), int(m.group(2)))
                e = datetime(year, int(m.group(1)), int(m.group(3)))
                return s, e

            # 3. 7/25 ~ 7/28
            m = self.pat_slash_range.search(text)
            if m:
                s = datetime(year, int(m.group(1)), int(m.group(2)))
                e = datetime(year, int(m.group(3)), int(m.group(4)))
                return s, e

            # 4. 7/25 ~ 28
            m = self.pat_slash_short.search(text)
            if m:
                s = datetime(year, int(m.group(1)), int(m.group(2)))
                e = datetime(year, int(m.group(1)), int(m.group(3)))
                return s, e

            # 5. 7월 25일 (단일)
            m = self.pat_kor_single.search(text)
            if m:
                dt = datetime(year, int(m.group(1)), int(m.group(2)))
                return dt, dt

            # 6. 7/25 (단일)
            m = self.pat_slash_single.search(text)
            if m:
                mo, d = int(m.group(1)), int(m.group(2))
                # 월/일 범위 검증 (잘못된 비율 등 필터)
                if 1 <= mo <= 12 and 1 <= d <= 31:
                    dt = datetime(year, mo, d)
                    return dt, dt

        except ValueError:
            pass

        return None

    def _clean_event_name(self, line: str, keyword: str) -> str:
        """한 줄의 텍스트에서 불필요한 날짜/특수문자를 제거하고 깔끔한 행사명을 반환합니다."""
        cleaned = re.sub(r"\d{1,2}월\s*\d{1,2}일|\d{1,2}/\d{1,2}", "", line)
        cleaned = re.sub(r"~\s*\d{1,2}월?\s*\d{1,2}일?|~", "", cleaned)
        cleaned = re.sub(r"[\[\]()\:\-★■▶※•·→\d]", "", cleaned)
        cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()

        if len(cleaned) > 25:
            idx = cleaned.find(keyword)
            if idx != -1:
                start = max(0, idx - 5)
                end = min(len(cleaned), idx + len(keyword) + 12)
                cleaned = cleaned[start:end].strip()
                if start > 0:
                    cleaned = "..." + cleaned

        return cleaned if cleaned else keyword

    def _remove_duplicate_events(self, events: List[ChurchEvent]) -> List[ChurchEvent]:
        """날짜 3일 오차 범위 내 동일 카테고리 이벤트를 중복 제거합니다."""
        if not events:
            return []

        unique: List[ChurchEvent] = []
        for e in events:
            is_dup = False
            for u in unique:
                if (u.church_name == e.church_name
                        and u.category == e.category
                        and abs((u.start_date - e.start_date).days) <= 3):
                    # 더 긴 이름을 대표로 유지
                    if len(e.event_name) > len(u.event_name):
                        u.event_name = e.event_name
                    is_dup = True
                    break
            if not is_dup:
                unique.append(e)
        return unique

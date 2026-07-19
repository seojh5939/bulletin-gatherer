import os
from datetime import datetime, timedelta
from typing import List, Dict, Tuple
from src.core.interfaces import IPredictorService
from src.core.models import ChurchEvent, PredictedEvent

class LocalCalendarPredictor(IPredictorService):
    def __init__(self):
        # 2026년~2028년 주요 변동 절기 매핑 테이블 (공식 교회력 기준)
        # 절기가 과거 행사 목록에 있을 경우 정확하게 매핑하기 위함
        self.liturgical_calendar = {
            2026: {
                "부활": datetime(2026, 4, 5),
                "맥추": datetime(2026, 7, 5),
                "추수": datetime(2026, 11, 15),
                "고난주간": datetime(2026, 3, 29),
                "사순절": datetime(2026, 2, 18),
                "성탄": datetime(2026, 12, 25),
                "송구영신": datetime(2026, 12, 31),
                "신년": datetime(2026, 1, 1)
            },
            2027: {
                "부활": datetime(2027, 3, 28),
                "맥추": datetime(2027, 7, 4),
                "추수": datetime(2027, 11, 21),
                "고난주간": datetime(2027, 3, 21),
                "사순절": datetime(2027, 2, 10),
                "성탄": datetime(2027, 12, 25),
                "송구영신": datetime(2027, 12, 31),
                "신년": datetime(2027, 1, 1)
            }
        }

    def predict_events(self, past_events: List[ChurchEvent], target_year: int) -> List[PredictedEvent]:
        if not past_events:
            return []

        predicted_list = []
        
        # 1. 교회별로 데이터 그룹화
        church_groups: Dict[str, List[ChurchEvent]] = {}
        for event in past_events:
            if event.church_name not in church_groups:
                church_groups[event.church_name] = []
            church_groups[event.church_name].append(event)
            
        # 2. 각 교회별 패턴 분석
        for church_name, events in church_groups.items():
            # 카테고리별/유사 행사별 2차 그룹화
            event_clusters = self._cluster_similar_events(events)
            
            for base_name, cluster in event_clusters.items():
                if not cluster:
                    continue
                
                # 예측 모델 실행
                pred_event = self._predict_single_cluster(church_name, base_name, cluster, target_year)
                if pred_event:
                    predicted_list.append(pred_event)
                    
        return predicted_list

    def _cluster_similar_events(self, events: List[ChurchEvent]) -> Dict[str, List[ChurchEvent]]:
        """
        행사명 문자열 유사도 및 카테고리를 활용해 매칭 클러스터링을 수행합니다.
        예: "2024 여름수련회", "2025 여름수련회" -> "여름수련회" 클러스터로 매핑
        """
        clusters: Dict[str, List[ChurchEvent]] = {}
        
        for event in events:
            # 1. 행사명에서 연도 정보(숫자 4자리) 제거하여 공통 키 생성
            clean_name = event.event_name
            clean_name = "".join([c for c in clean_name if not c.isdigit()]).strip()
            clean_name = clean_name.replace("년", "").replace("월", "").replace("일", "").strip()
            
            # 너무 짧아진 경우 카테고리로 보완
            if len(clean_name) < 2:
                clean_key = f"{event.category} 행사"
            else:
                clean_key = clean_name
                
            # 기존 클러스터 중 글자 공통 매치율 70% 이상 탐색
            matched_key = None
            for key in clusters.keys():
                if self._get_similarity(key, clean_key) >= 0.6:
                    matched_key = key
                    break
                    
            if matched_key:
                clusters[matched_key].append(event)
            else:
                clusters[clean_key] = [event]
                
        return clusters

    def _get_similarity(self, s1: str, s2: str) -> float:
        """단순 자카드 유사도를 활용한 텍스트 유사도 계산"""
        set1 = set(s1)
        set2 = set(s2)
        if not set1 or not set2:
            return 0.0
        return len(set1.intersection(set2)) / len(set1.union(set2))

    def _predict_single_cluster(self, church_name: str, base_name: str, cluster: List[ChurchEvent], target_year: int) -> PredictedEvent:
        category = cluster[0].category
        
        # 1. 2026년~2028년 주요 변동 절기인지 사전 검사
        if category == "절기":
            for liturgical_key, target_date in self.liturgical_calendar.get(target_year, {}).items():
                if any(liturgical_key in e.event_name for e in cluster):
                    reason = f"공식 교회력 기준 {target_year}년도 '{liturgical_key}' 절기 일정 적용. (100% 매칭)"
                    return PredictedEvent(
                        church_name=church_name,
                        event_name=f"{target_year} {base_name}",
                        predicted_date=target_date,
                        confidence=0.99,
                        reason=reason,
                        category=category
                    )

        # 2. 날짜 고정형 분석 (예: 성탄절 12/25 등 매년 동일 날짜)
        # 모든 데이터가 월/일이 정확히 같다면 고정일로 판단
        is_date_fixed = True
        first_md = (cluster[0].start_date.month, cluster[0].start_date.day)
        for e in cluster[1:]:
            if (e.start_date.month, e.start_date.day) != first_md:
                is_date_fixed = False
                break
                
        if is_date_fixed:
            pred_date = datetime(target_year, first_md[0], first_md[1])
            reason = f"매년 {first_md[0]}월 {first_md[1]}일 고정 개최되는 정기 행사 패턴 감지."
            return PredictedEvent(
                church_name=church_name,
                event_name=f"{target_year} {base_name}",
                predicted_date=pred_date,
                confidence=0.95,
                reason=reason,
                category=category
            )

        # 3. 요일/주차 고정형 분석 (예: 7월 마지막 주 금요일 시작 수련회)
        # 과거 개최일들의 주차와 요일이 동일한지 체크
        weekday_pattern = True
        first_weekday = cluster[0].start_date.weekday() # 월:0, 일:6
        first_week_idx = self._get_week_of_month(cluster[0].start_date)
        
        for e in cluster[1:]:
            if e.start_date.weekday() != first_weekday or self._get_week_of_month(e.start_date) != first_week_idx:
                weekday_pattern = False
                break
                
        if weekday_pattern and len(cluster) >= 2:
            # target_year의 해당 월, N번째 주, 해당 요일 날짜를 계산
            target_month = cluster[0].start_date.month
            pred_date = self._get_date_by_weekday_pattern(target_year, target_month, first_week_idx, first_weekday)
            if pred_date:
                week_desc = "마지막" if first_week_idx == -1 else f"{first_week_idx}번째"
                weekday_desc = ["월", "화", "수", "목", "금", "토", "일"][first_weekday]
                reason = f"과거 패턴 분석 결과 매년 {target_month}월 {week_desc} 주 {weekday_desc}요일에 시작하는 일정 감지."
                return PredictedEvent(
                    church_name=church_name,
                    event_name=f"{target_year} {base_name}",
                    predicted_date=pred_date,
                    confidence=0.90,
                    reason=reason + " 3개월 전 사전 기획 및 예산 편성 필요.",
                    category=category
                )

        # 4. 단순 평균 통계 예측 (위 패턴에 해당이 안 되거나 1회성 데이터인 경우)
        avg_month = int(sum(e.start_date.month for e in cluster) / len(cluster))
        avg_day = int(sum(e.start_date.day for e in cluster) / len(cluster))
        
        try:
            pred_date = datetime(target_year, avg_month, avg_day)
        except ValueError:
            pred_date = datetime(target_year, avg_month, 28)
            
        confidence = 0.8 if len(cluster) >= 2 else 0.5
        reason = f"과거 {len(cluster)}개의 유사한 행사 일정을 종합하여 도출한 평균 일자({avg_month}월 {avg_day}일 부근) 기반 예측."
        if confidence < 0.6:
            reason += " (과거 누적 횟수가 적어 신뢰도 낮음)"
            
        return PredictedEvent(
            church_name=church_name,
            event_name=f"{target_year} {base_name}",
            predicted_date=pred_date,
            confidence=confidence,
            reason=reason,
            category=category
        )

    def _get_week_of_month(self, dt: datetime) -> int:
        """해당 날짜가 속한 달의 몇 번째 주차(1~5)인지, 또는 마지막 주인지(-1) 리턴"""
        first_day = datetime(dt.year, dt.month, 1)
        # 첫째 주 차이 보정
        dom = dt.day
        adjusted_dom = dom + first_day.weekday()
        week_idx = int(adjusted_dom / 7) + 1
        
        # 마지막 주 여부 체크
        next_month = dt.month + 1 if dt.month < 12 else 1
        next_year = dt.year if dt.month < 12 else dt.year + 1
        last_day = datetime(next_year, next_month, 1) - timedelta(days=1)
        if last_day.day - dt.day < 7:
            return -1 # 마지막 주 마킹
        return week_idx

    def _get_date_by_weekday_pattern(self, year: int, month: int, week_idx: int, weekday: int) -> datetime:
        """특정 년/월의 N번째 주(또는 마지막 주) 특정 요일의 datetime 리턴"""
        if week_idx == -1:
            # 마지막 주부터 거꾸로 탐색
            next_month = month + 1 if month < 12 else 1
            next_year = year if month < 12 else year + 1
            last_day = datetime(next_year, next_month, 1) - timedelta(days=1)
            while last_day.weekday() != weekday:
                last_day -= timedelta(days=1)
            return last_day
        else:
            # 1일터 순방향 탐색
            day = datetime(year, month, 1)
            # 첫 번째 해당 요일 찾기
            while day.weekday() != weekday:
                day += timedelta(days=1)
            # N번째 주차만큼 가산
            target_day = day + timedelta(weeks=week_idx - 1)
            if target_day.month == month:
                return target_day
            return day

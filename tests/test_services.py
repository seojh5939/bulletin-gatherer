import os
import pytest
from datetime import datetime
from src.core.models import ChurchInfo, ChurchEvent, PredictedEvent, BulletinSource
from src.infra.excel_service import ExcelService
from src.infra.predictor_service import LocalCalendarPredictor

def test_excel_service_import_export(tmp_path):
    excel_service = ExcelService()
    test_file = tmp_path / "test_churches.xlsx"
    
    # 1. 테스트용 엑셀 데이터 파일 쓰기
    import pandas as pd
    df = pd.DataFrame({
        "교회명": ["가나다교회", "라마바교회"],
        "홈페이지 주소": ["http://ganada.org", "http://ramaba.org"],
        "주보링크": ["http://ganada.org/bulletin", ""]
    })
    df.to_excel(test_file, index=False)
    
    # 2. 임포트 테스트
    churches = excel_service.import_churches(str(test_file))
    assert len(churches) == 2
    assert churches[0].name == "가나다교회"
    assert churches[0].homepage_url == "http://ganada.org"
    assert churches[0].bulletin_url == "http://ganada.org/bulletin"
    assert churches[1].bulletin_url is None

    # 3. 익스포트 테스트
    report_file = tmp_path / "report.xlsx"
    past_events = [
        ChurchEvent(
            church_name="가나다교회",
            event_name="여름수련회",
            start_date=datetime(2025, 7, 25),
            category="수련회",
            description="전교인 수련회",
            source_url="http://ganada.org/1"
        )
    ]
    predicted_events = [
        PredictedEvent(
            church_name="가나다교회",
            event_name="2026 여름수련회",
            predicted_date=datetime(2026, 7, 24),
            confidence=0.9,
            reason="과거 패턴 분석",
            category="수련회"
        )
    ]
    
    success = excel_service.export_report(past_events, predicted_events, str(report_file))
    assert success is True
    assert os.path.exists(report_file)

def test_predictor_service_fallback():
    # 로컬 캘린더 매칭 엔진 동작 테스트
    predictor = LocalCalendarPredictor()
    
    past_events = [
        ChurchEvent(
            church_name="가나다교회",
            event_name="2024 여름수련회",
            start_date=datetime(2024, 7, 20),
            category="수련회",
            description="",
            source_url=""
        ),
        ChurchEvent(
            church_name="가나다교회",
            event_name="2025 여름수련회",
            start_date=datetime(2025, 7, 22),
            category="수련회",
            description="",
            source_url=""
        )
    ]
    
    predicted = predictor.predict_events(past_events, target_year=2026)
    assert len(predicted) == 1
    assert predicted[0].church_name == "가나다교회"
    assert predicted[0].category == "수련회"
    # 7월 20일과 7월 22일의 평균은 7월 21일 부근이어야 함
    assert predicted[0].predicted_date.month == 7
    assert predicted[0].predicted_date.day in [20, 21, 22]

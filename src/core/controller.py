import os
from datetime import datetime
from typing import List, Callable, Optional
from src.core.interfaces import (
    IExcelService, ICrawlerService, IOcrService,
    IEventExtractor, IPredictorService, INotificationService
)
from src.core.models import ChurchInfo, BulletinSource, ChurchEvent, PredictedEvent

class ChurchWorkflowController:
    def __init__(
        self,
        excel_service: IExcelService,
        crawler_service: ICrawlerService,
        ocr_service: IOcrService,
        extractor_service: IEventExtractor,
        predictor_service: IPredictorService,
        notification_service: INotificationService
    ):
        self.excel_service = excel_service
        self.crawler_service = crawler_service
        self.ocr_service = ocr_service
        self.extractor_service = extractor_service
        self.predictor_service = predictor_service
        self.notification_service = notification_service

    def run_pipeline(
        self,
        input_excel_path: str,
        output_excel_path: str,
        progress_callback: Optional[Callable[[str, int, int], None]] = None
    ) -> bool:
        """
        교회 주보 분석 및 예측 전체 워크플로우를 처리합니다.
        
        :param input_excel_path: 입력 엑셀 경로
        :param output_excel_path: 출력 결과 저장 엑셀 경로
        :param progress_callback: 진행 상태 콜백 (메시지, 현재인덱스, 전체개수)
        """
        # 1. 엑셀 파일에서 교회 목록 임포트
        if progress_callback:
            progress_callback("엑셀 파일에서 교회 목록을 불러오는 중...", 0, 100)
            
        churches = self.excel_service.import_churches(input_excel_path)
        if not churches:
            if progress_callback:
                progress_callback("엑셀 파일에서 교회 목록을 찾을 수 없거나 임포트하지 못했습니다. (0개 로드)", 0, 100)
            self.notification_service.send_notification("분석 실패", "입력 엑셀 파일이 비어있거나 읽을 수 없습니다.")
            return False
            
        total_churches = len(churches)
        if progress_callback:
            progress_callback(f"성공적으로 {total_churches}개의 교회를 로드했습니다. 분석을 수행합니다.", 0, 100)
            
        all_past_events: List[ChurchEvent] = []
        current_year = datetime.now().year
        since_year = current_year - 2  # 과거 2개년 데이터 크롤링 대상
        
        # 2. 각 교회별 크롤링 및 정보 추출 수행
        for idx, church in enumerate(churches):
            if progress_callback:
                progress_callback(f"[{church.name}] 주보 크롤링 및 정보 추출 시작...", idx, total_churches)
            
            # 주보 목록 크롤링
            bulletins: List[BulletinSource] = self.crawler_service.crawl_bulletins(church, since_year)
            if progress_callback:
                progress_callback(f"  └ [{church.name}] 주보 {len(bulletins)}개 수집 완료.", idx, total_churches)
            
            # 주보 데이터로부터 행사(Event) 추출
            church_events: List[ChurchEvent] = []
            for b in bulletins:
                events = self.extractor_service.extract_events(b, self.ocr_service)
                church_events.extend(events)
                
            if progress_callback:
                progress_callback(f"  └ [{church.name}] 텍스트 파싱 완료 (행사 {len(church_events)}개 추출 성공).", idx, total_churches)
                
            all_past_events.extend(church_events)
            
        # 3. 과거 행사 패턴 분석 및 예측
        if progress_callback:
            progress_callback("행사 패턴 분석 및 미래(올해) 행사 일정 예측 중...", total_churches, total_churches + 1)
            
        predicted_events: List[PredictedEvent] = self.predictor_service.predict_events(
            all_past_events, target_year=current_year
        )
        
        # 4. 분석 리포트 엑셀 출력
        if progress_callback:
            progress_callback("결과 보고서 엑셀 파일을 작성하는 중...", total_churches, total_churches + 2)
            
        success = self.excel_service.export_report(all_past_events, predicted_events, output_excel_path)
        
        # 5. 완료 알림 전송
        if success:
            self.notification_service.send_notification(
                "분석 완료", 
                f"총 {total_churches}개 교회의 주보 분석이 완료되었습니다. 결과가 저장되었습니다."
            )
            if progress_callback:
                progress_callback("모든 작업이 성공적으로 완료되었습니다.", total_churches, total_churches)
        else:
            self.notification_service.send_notification(
                "분석 완료 (오류 발생)", 
                "분석은 끝났으나 결과 파일 저장에 실패했습니다."
            )
            
        return success

    def create_sample_excel(self, file_path: str) -> bool:
        """기본 입력을 위한 샘플 엑셀 양식 생성을 대리 호출합니다."""
        return self.excel_service.create_sample_excel(file_path)

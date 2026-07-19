from abc import ABC, abstractmethod
from typing import List
from src.core.models import ChurchInfo, BulletinSource, ChurchEvent, PredictedEvent

class IExcelService(ABC):
    @abstractmethod
    def import_churches(self, file_path: str) -> List[ChurchInfo]:
        """엑셀 파일에서 교회 목록을 파싱하여 반환합니다."""
        pass

    @abstractmethod
    def export_report(self, past_events: List[ChurchEvent], predicted_events: List[PredictedEvent], file_path: str) -> bool:
        """분석 결과(과거 행사 및 예측 행사)를 엑셀 파일로 내보냅니다."""
        pass

    @abstractmethod
    def create_sample_excel(self, file_path: str) -> bool:
        """기본 입력을 위한 교회 목록 엑셀 양식 샘플 파일을 생성합니다."""
        pass


class ICrawlerService(ABC):
    @abstractmethod
    def crawl_bulletins(self, church: ChurchInfo, since_year: int) -> List[BulletinSource]:
        """지정된 교회에 대해 특정 연도 이후의 모든 주보 데이터를 크롤링하여 다운로드하고 텍스트 정보를 수집합니다."""
        pass


class IOcrService(ABC):
    @abstractmethod
    def extract_text_from_file(self, file_path: str) -> str:
        """이미지(PNG, JPG) 또는 PDF 파일 경로를 받아 텍스트를 추출하여 반환합니다."""
        pass


class IEventExtractor(ABC):
    @abstractmethod
    def extract_events(self, bulletin: BulletinSource, ocr_service: IOcrService) -> List[ChurchEvent]:
        """주보 소스(본문 텍스트 및 첨부파일)로부터 주요 교회 행사 목록을 추출합니다."""
        pass


class IPredictorService(ABC):
    @abstractmethod
    def predict_events(self, past_events: List[ChurchEvent], target_year: int) -> List[PredictedEvent]:
        """과거 행사 이력을 분석하여 목표 연도(target_year)에 개최될 행사를 예측합니다."""
        pass


class INotificationService(ABC):
    @abstractmethod
    def send_notification(self, title: str, message: str) -> bool:
        """사용자에게 시스템 알림(Toast 알림 등)을 발송합니다."""
        pass

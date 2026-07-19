import os
import sys

# 프로젝트 루트 디렉토리를 sys.path에 추가하여 모듈 참조 오류 해결
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from PyQt6.QtWidgets import QApplication
from src.infra.excel_service import ExcelService
from src.infra.crawler_service import CrawlerService
from src.infra.ocr_service import TesseractOcrService
from src.infra.extractor_service import LocalRuleEventExtractor
from src.infra.predictor_service import LocalCalendarPredictor
from src.infra.notification_service import WindowsNotificationService
from src.core.controller import ChurchWorkflowController
from src.gui.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    
    # 1. 로컬 무비용 인프라 서비스 컴포넌트 생성
    excel_service = ExcelService()
    crawler_service = CrawlerService()
    ocr_service = TesseractOcrService()
    extractor_service = LocalRuleEventExtractor()
    predictor_service = LocalCalendarPredictor()
    notification_service = WindowsNotificationService()

    # 2. 비즈니스 컨트롤러에 의존성 주입 (DIP 준수)
    controller = ChurchWorkflowController(
        excel_service=excel_service,
        crawler_service=crawler_service,
        ocr_service=ocr_service,
        extractor_service=extractor_service,
        predictor_service=predictor_service,
        notification_service=notification_service
    )

    # 3. 메인 GUI 생성 및 컨트롤러 주입
    window = MainWindow(controller)
    window.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()

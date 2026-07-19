from PyQt6.QtCore import QThread, pyqtSignal
from src.core.controller import ChurchWorkflowController

class AnalysisWorker(QThread):
    # (진행상황 메시지, 진행률 퍼센트, 완료 여부)를 전달하는 시그널 정의
    progress_updated = pyqtSignal(str, int)
    finished = pyqtSignal(bool)

    def __init__(
        self,
        controller: ChurchWorkflowController,
        input_excel: str,
        output_excel: str
    ):
        super().__init__()
        self.controller = controller
        self.input_excel = input_excel
        self.output_excel = output_excel

    def run(self):
        def progress_adapter(message: str, current: int, total: int):
            # 퍼센트 계산
            if total > 0:
                percent = int((current / total) * 100)
            else:
                percent = 0
            # UI 스레드로 시그널 방출
            self.progress_updated.emit(message, percent)

        try:
            success = self.controller.run_pipeline(
                input_excel_path=self.input_excel,
                output_excel_path=self.output_excel,
                progress_callback=progress_adapter
            )
            self.finished.emit(success)
        except Exception as e:
            self.progress_updated.emit(f"백그라운드 스레드 작업 중 오류 발생: {e}", 100)
            self.finished.emit(False)
        finally:
            # 임시 다운로드 파일 자동 청소 로직을 넣을 수도 있습니다.
            pass

import os
import sys
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QLineEdit, QPushButton, QFileDialog, QProgressBar, QTextEdit, 
    QSystemTrayIcon, QMenu, QMessageBox
)
from PyQt6.QtCore import Qt, QObject, pyqtSignal
from PyQt6.QtGui import QIcon, QAction
from src.core.controller import ChurchWorkflowController
from src.gui.worker import AnalysisWorker

class WriteStream(QObject):
    message_written = pyqtSignal(str)

    def write(self, text):
        # 개행 문자를 포함해 공백 문자 제거 후 비어있지 않으면 방출
        val = text.strip()
        if val:
            self.message_written.emit(val)

    def flush(self):
        pass

class MainWindow(QMainWindow):
    def __init__(self, controller: ChurchWorkflowController):
        super().__init__()
        self.controller = controller
        self.worker = None
        self.init_ui()
        self.init_tray()
        
        # 표준 출력 및 표준 에러를 GUI 텍스트 모니터로 리다이렉션하여 에러 역추적 가용성 확보
        self.stdout_stream = WriteStream()
        self.stdout_stream.message_written.connect(self.append_log)
        sys.stdout = self.stdout_stream
        sys.stderr = self.stdout_stream

    def init_ui(self):
        self.setWindowTitle("교회 주보 분석 및 행사 예측 시스템 (Offline Pro)")
        self.resize(700, 550)
        
        # 메인 스타일시트 (프리미엄 다크 테마 적용)
        self.setStyleSheet("""
            QMainWindow {
                background-color: #1e1e24;
            }
            QWidget {
                color: #e0e0e6;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 13px;
            }
            QLabel {
                font-weight: bold;
                color: #a0a0ab;
            }
            QLineEdit {
                background-color: #2b2b36;
                border: 1px solid #444454;
                border-radius: 4px;
                padding: 6px;
                color: #ffffff;
            }
            QLineEdit:focus {
                border: 1px solid #6c5ce7;
            }
            QPushButton {
                background-color: #6c5ce7;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #5b4cc4;
            }
            QPushButton:pressed {
                background-color: #4a3db0;
            }
            QPushButton:disabled {
                background-color: #444454;
                color: #888894;
            }
            QProgressBar {
                border: 1px solid #444454;
                border-radius: 4px;
                text-align: center;
                background-color: #2b2b36;
                color: #ffffff;
            }
            QProgressBar::chunk {
                background-color: #6c5ce7;
                width: 10px;
            }
            QTextEdit {
                background-color: #15151a;
                border: 1px solid #2b2b36;
                border-radius: 4px;
                padding: 8px;
                color: #00ff66;
                font-family: 'Consolas', monospace;
            }
        """)

        # 센트럴 위젯 및 레이아웃
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)

        # 1. 헤더 타이틀
        title_label = QLabel("교회 주보 크롤러 & 로컬 행사 예측기")
        title_label.setStyleSheet("font-size: 20px; color: #ffffff; font-weight: bold; padding-bottom: 10px;")
        main_layout.addWidget(title_label)

        # 2. 파일 선택 영역 (입력 엑셀)
        input_layout = QHBoxLayout()
        input_label = QLabel("입력 엑셀 (교회 목록):")
        input_label.setFixedWidth(140)
        self.input_path_edit = QLineEdit()
        self.input_path_edit.setPlaceholderText("분석할 교회 목록 엑셀 파일 (.xlsx) 선택")
        btn_browse_input = QPushButton("찾아보기")
        btn_browse_input.clicked.connect(self.browse_input_file)
        
        btn_sample_download = QPushButton("양식 샘플 다운로드")
        btn_sample_download.setStyleSheet("""
            QPushButton {
                background-color: #10ac84;
            }
            QPushButton:hover {
                background-color: #0b9472;
            }
        """)
        btn_sample_download.clicked.connect(self.download_sample_excel)
        
        input_layout.addWidget(input_label)
        input_layout.addWidget(self.input_path_edit)
        input_layout.addWidget(btn_browse_input)
        input_layout.addWidget(btn_sample_download)
        main_layout.addLayout(input_layout)

        # 3. 파일 저장 영역 (결과 리포트)
        output_layout = QHBoxLayout()
        output_label = QLabel("저장할 파일 경로:")
        output_label.setFixedWidth(140)
        self.output_path_edit = QLineEdit()
        self.output_path_edit.setPlaceholderText("분석 결과 리포트 저장 파일명 지정")
        btn_browse_output = QPushButton("찾아보기")
        btn_browse_output.clicked.connect(self.browse_output_file)
        
        output_layout.addWidget(output_label)
        output_layout.addWidget(self.output_path_edit)
        output_layout.addWidget(btn_browse_output)
        main_layout.addLayout(output_layout)

        # 4. Tesseract OCR 경로 설정 영역
        tess_layout = QHBoxLayout()
        tess_label = QLabel("Tesseract OCR 경로:")
        tess_label.setFixedWidth(140)
        self.tess_path_edit = QLineEdit()
        
        # 기본 감지 경로 불러오기
        detected_path = self.controller.ocr_service.tesseract_path or ""
        self.tess_path_edit.setText(detected_path)
        self.tess_path_edit.setPlaceholderText("예: C:\\Program Files\\Tesseract-OCR\\tesseract.exe")
        
        btn_browse_tess = QPushButton("찾아보기")
        btn_browse_tess.clicked.connect(self.browse_tess_path)
        
        tess_layout.addWidget(tess_label)
        tess_layout.addWidget(self.tess_path_edit)
        tess_layout.addWidget(btn_browse_tess)
        main_layout.addLayout(tess_layout)

        # 5. 실행 및 상태 제어 영역
        self.btn_start = QPushButton("분석 및 예측 시작")
        self.btn_start.setStyleSheet("font-size: 15px; padding: 12px;")
        self.btn_start.clicked.connect(self.start_analysis)
        main_layout.addWidget(self.btn_start)

        # 6. 프로그레스바
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        main_layout.addWidget(self.progress_bar)

        # 7. 실시간 로그 창
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        main_layout.addWidget(self.log_text)
        
        # 안내 메시지 초기화
        self.append_log("프로그램 준비 완료. 100% 로컬 무료 구동 모드로 실행됩니다.")
        self._check_tesseract_warning()

    def _check_tesseract_warning(self):
        # Tesseract를 아직 못 찾았을 경우 안내 로그
        if not self.controller.ocr_service.engine_available:
            self.append_log(
                "※ [경고] 컴퓨터에서 Tesseract OCR 엔진을 자동으로 감지하지 못했습니다.\n"
                "  이미지 형식의 주보를 정확히 파싱하려면 위 'Tesseract OCR 경로'를 직접 설정해 주시기 바랍니다.\n"
                "  (게시글 본문 텍스트나 PDF 첨부파일 주보 분석은 OCR 없이 정상 동작합니다.)"
            )
        else:
            self.append_log(f"Tesseract OCR 엔진 감지 및 초기화 성공: {self.controller.ocr_service.tesseract_path}")

    def init_tray(self):
        """시스템 트레이 아이콘 초기화"""
        self.tray_icon = QSystemTrayIcon(self)
        default_icon = self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon)
        self.tray_icon.setIcon(default_icon)
        
        tray_menu = QMenu()
        show_action = QAction("열기", self)
        show_action.triggered.connect(self.showNormal)
        quit_action = QAction("종료", self)
        quit_action.triggered.connect(self.quit_app)
        
        tray_menu.addAction(show_action)
        tray_menu.addSeparator()
        tray_menu.addAction(quit_action)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.tray_icon_activated)
        self.tray_icon.show()

    def tray_icon_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.showNormal()

    def closeEvent(self, event):
        """X 버튼 클릭 시 시스템 트레이로 최소화"""
        if self.tray_icon.isVisible():
            self.hide()
            self.tray_icon.showMessage(
                "교회 주보 분석기",
                "프로그램이 백그라운드에서 계속 실행 중입니다.",
                QSystemTrayIcon.MessageIcon.Information,
                2000
            )
            event.ignore()
        else:
            event.accept()

    def download_sample_excel(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self, "교회 목록 양식 샘플 저장", "교회목록_샘플양식.xlsx", "Excel Files (*.xlsx)"
        )
        if file_path:
            success = self.controller.create_sample_excel(file_path)
            if success:
                self.append_log(f"교회 목록 샘플 엑셀 양식이 생성되었습니다: {file_path}")
                # 폴더 자동 열기
                os.startfile(os.path.dirname(file_path))
            else:
                QMessageBox.critical(self, "오류", "샘플 엑셀 파일 생성에 실패했습니다.")

    def browse_input_file(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "입력 엑셀 선택", "", "Excel Files (*.xlsx *.xls)")
        if file_path:
            self.input_path_edit.setText(file_path)
            dir_name = os.path.dirname(file_path)
            base_name = os.path.basename(file_path)
            name, ext = os.path.splitext(base_name)
            self.output_path_edit.setText(os.path.join(dir_name, f"{name}_분석결과리포트{ext}"))

    def browse_output_file(self):
        file_path, _ = QFileDialog.getSaveFileName(self, "결과 엑셀 저장 경로 지정", "", "Excel Files (*.xlsx)")
        if file_path:
            self.output_path_edit.setText(file_path)

    def browse_tess_path(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "tesseract.exe 파일 선택", "C:\\Program Files", "Executables (tesseract.exe)")
        if file_path:
            self.tess_path_edit.setText(file_path)
            # 설정 값 즉각 반영
            self.controller.ocr_service.tesseract_path = file_path
            self.controller.ocr_service._initialize_tesseract()
            self._check_tesseract_warning()

    def start_analysis(self):
        input_excel = self.input_path_edit.text().strip()
        output_excel = self.output_path_edit.text().strip()
        tess_path = self.tess_path_edit.text().strip()

        if not input_excel or not os.path.exists(input_excel):
            QMessageBox.warning(self, "오류", "유효한 입력 엑셀 파일을 선택해 주세요.")
            return
        if not output_excel:
            QMessageBox.warning(self, "오류", "분석 결과가 저장될 경로를 입력해 주세요.")
            return

        # GUI에서 설정한 Tesseract 경로 재검증 적용
        if tess_path:
            self.controller.ocr_service.tesseract_path = tess_path
            self.controller.ocr_service._initialize_tesseract()

        # 작업 중 UI 비활성화
        self.btn_start.setEnabled(False)
        self.progress_bar.setValue(0)
        self.log_text.clear()
        
        # 백그라운드 워커 스레드 기동
        self.worker = AnalysisWorker(self.controller, input_excel, output_excel)
        self.worker.progress_updated.connect(self.handle_progress)
        self.worker.finished.connect(self.handle_finish)
        self.worker.start()

        self.append_log("백그라운드 스레드에서 100% 로컬 분석 엔진(하이브리드 모드) 동작 시작...")

    def handle_progress(self, msg: str, percent: int):
        self.append_log(msg)
        self.progress_bar.setValue(percent)
        self.tray_icon.setToolTip(f"교회 주보 분석기 - 진행률: {percent}%")

    def handle_finish(self, success: bool):
        self.btn_start.setEnabled(True)
        if success:
            self.append_log("★ 모든 분석 및 예측이 완료되었습니다! 저장된 엑셀 리포트를 확인해 보세요.")
            self.progress_bar.setValue(100)
            
            # 저장 폴더 자동 열기
            output_excel = self.output_path_edit.text().strip()
            folder = os.path.dirname(output_excel)
            if os.path.exists(folder):
                os.startfile(folder)
        else:
            self.append_log("⚠ 파이프라인 수행 실패. 로그를 확인해 주시기 바랍니다.")

    def append_log(self, text: str):
        self.log_text.append(text)
        self.log_text.ensureCursorVisible()

    def quit_app(self):
        self.tray_icon.hide()
        sys.exit(0)

import os
import shutil
import pytesseract
from PIL import Image
from src.core.interfaces import IOcrService

class TesseractOcrService(IOcrService):
    def __init__(self, tesseract_cmd_path: str = None):
        """
        :param tesseract_cmd_path: tesseract.exe 파일의 절대 경로.
                                   지정되지 않을 경우 시스템 환경 변수 및 표준 설치 경로 탐색.
        """
        self.tesseract_path = tesseract_cmd_path
        self.engine_available = False
        self._initialize_tesseract()

    def _initialize_tesseract(self):
        # 1. 사용자가 경로를 수동 지정한 경우
        if self.tesseract_path and os.path.exists(self.tesseract_path):
            pytesseract.pytesseract.tesseract_cmd = self.tesseract_path
            self.engine_available = True
            return

        # 2. 윈도우 기본 표준 경로 탐색
        standard_paths = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")
        ]
        
        for path in standard_paths:
            if os.path.exists(path):
                self.tesseract_path = path
                pytesseract.pytesseract.tesseract_cmd = path
                self.engine_available = True
                print(f"[OCR] Tesseract 엔진 감지됨: {path}")
                return

        # 3. 환경 변수 PATH에 등록되어 실행 가능한지 확인
        which_tesseract = shutil.which("tesseract")
        if which_tesseract:
            self.tesseract_path = which_tesseract
            pytesseract.pytesseract.tesseract_cmd = which_tesseract
            self.engine_available = True
            print(f"[OCR] 시스템 PATH에서 Tesseract 엔진 감지됨: {which_tesseract}")
            return

        print("[OCR Warning] 시스템에서 Tesseract OCR 엔진을 찾을 수 없습니다.")
        print("[OCR Warning] 이미지 주보 분석을 하려면 Tesseract-OCR(한글 팩 포함)을 PC에 설치해 주시기 바랍니다.")

    def extract_text_from_file(self, file_path: str) -> str:
        if not os.path.exists(file_path):
            return ""

        file_lower = file_path.lower()
        
        # 1. PDF 파일의 경우 -> pypdf를 이용해 로컬에서 즉시 디지털 텍스트 추출 (OCR 불필요)
        if file_lower.endswith(".pdf"):
            return self._extract_text_from_pdf(file_path)
            
        # 2. 이미지 파일 (PNG, JPG 등) 처리 -> Tesseract 로컬 OCR 실행
        if file_lower.endswith((".png", ".jpg", ".jpeg", ".bmp")):
            return self._extract_text_from_image(file_path)
            
        return ""

    def _extract_text_from_pdf(self, pdf_path: str) -> str:
        try:
            import pypdf
            reader = pypdf.PdfReader(pdf_path)
            text = ""
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
            
            extracted = text.strip()
            if extracted:
                print(f"[OCR] PDF 파일 '{os.path.basename(pdf_path)}'에서 디지털 텍스트 {len(extracted)}자 추출 성공.")
                return extracted
            else:
                print(f"[OCR] PDF 파일 '{os.path.basename(pdf_path)}'이 비어있거나 스캔 이미지 형태입니다. 이미지 OCR 처리가 권장됩니다.")
                return ""
        except Exception as e:
            print(f"[OCR] PDF 파싱 중 오류 발생: {e}")
            return ""

    def _extract_text_from_image(self, image_path: str) -> str:
        if not self.engine_available:
            self._initialize_tesseract() # 재검사 시도
            if not self.engine_available:
                return (
                    f"[OCR 실행 실패] 이미지 주보: {os.path.basename(image_path)}\n"
                    "사유: Tesseract-OCR 프로그램이 로컬 컴퓨터에 설치되어 있지 않거나 경로가 잘못되었습니다.\n"
                    "해결방법: https://github.com/UB-Mannheim/tesseract/wiki 에서 윈도우용 버전을 다운로드하고 설치한 뒤, "
                    "한글 데이터 팩(kor)을 다운로드하여 tessdata 폴더에 복사하거나 설정에서 tesseract.exe 경로를 지정해 주세요."
                )

        try:
            image = Image.open(image_path)
            # Tesseract 실행 (한글 + 영어 데이터 적용)
            text = pytesseract.image_to_string(image, lang="kor+eng")
            return text.strip()
        except Exception as e:
            print(f"[OCR] 이미지 OCR 처리 실패 ({image_path}): {e}")
            return f"[OCR 처리 오류] {os.path.basename(image_path)}: {str(e)}"

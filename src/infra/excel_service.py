import pandas as pd
from typing import List
from src.core.interfaces import IExcelService
from src.core.models import ChurchInfo, ChurchEvent, PredictedEvent

class ExcelService(IExcelService):
    def import_churches(self, file_path: str) -> List[ChurchInfo]:
        try:
            # 엑셀 파일 로드 (첫 번째 시트)
            df = pd.read_excel(file_path)
            
            # 컬럼 매핑 표준화 (공백 제거 및 대소문자 변환)
            df.columns = [str(col).strip() for col in df.columns]
            
            churches = []
            for _, row in df.iterrows():
                # 필수 컬럼 검사 (교회명, 홈페이지 주소)
                name = row.get("교회명") or row.get("church_name")
                url = row.get("홈페이지") or row.get("homepage_url") or row.get("홈페이지 주소")
                bulletin_url = row.get("주보링크") or row.get("bulletin_url") or row.get("주보게시판")
                
                if pd.isna(name) or pd.isna(url):
                    continue
                
                churches.append(ChurchInfo(
                    name=str(name).strip(),
                    homepage_url=str(url).strip(),
                    bulletin_url=str(bulletin_url).strip() if not pd.isna(bulletin_url) else None
                ))
            return churches
        except Exception as e:
            print(f"엑셀 임포트 중 오류 발생: {e}")
            return []

    def export_report(self, past_events: List[ChurchEvent], predicted_events: List[PredictedEvent], file_path: str) -> bool:
        try:
            # 1. 과거 행사 DataFrame 생성
            past_data = []
            for event in past_events:
                past_data.append({
                    "교회명": event.church_name,
                    "행사명": event.event_name,
                    "시작일": event.start_date.strftime("%Y-%m-%d") if event.start_date else "",
                    "종료일": event.end_date.strftime("%Y-%m-%d") if event.end_date else "",
                    "카테고리": event.category,
                    "상세내용": event.description,
                    "출처 URL": event.source_url
                })
            df_past = pd.DataFrame(past_data)

            # 2. 예측 행사 DataFrame 생성
            pred_data = []
            for event in predicted_events:
                pred_data.append({
                    "교회명": event.church_name,
                    "예측 행사명": event.event_name,
                    "예측 일자": event.predicted_date.strftime("%Y-%m-%d") if event.predicted_date else "",
                    "카테고리": event.category,
                    "예측 신뢰도": f"{event.confidence * 100:.1f}%",
                    "예측 근거 및 제안": event.reason
                })
            df_pred = pd.DataFrame(pred_data)

            # ExcelWriter를 사용하여 복수 시트로 저장
            with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
                df_past.to_excel(writer, sheet_name="과거행사_정리", index=False)
                df_pred.to_excel(writer, sheet_name="올해행사_예측및제안", index=False)
                
                # 시트 셀 폭 자동 조정 및 포맷팅 (선택사항, 가독성 향상)
                for sheet_name in writer.sheets:
                    worksheet = writer.sheets[sheet_name]
                    for col in worksheet.columns:
                        max_len = max(len(str(cell.value or '')) for cell in col)
                        col_letter = col[0].column_letter
                        worksheet.column_dimensions[col_letter].width = max(max_len + 3, 12)
            
            return True
        except Exception as e:
            print(f"엑셀 내보내기 중 오류 발생: {e}")
            return False

    def create_sample_excel(self, file_path: str) -> bool:
        try:
            df = pd.DataFrame({
                "교회명": ["가나다교회 (샘플)", "라마바교회 (샘플)"],
                "홈페이지": ["http://ganada.org", "http://ramaba.org"],
                "주보링크": ["http://ganada.org/board/weekly", ""]
            })
            with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False)
                worksheet = writer.sheets["Sheet1"]
                for col in worksheet.columns:
                    col_letter = col[0].column_letter
                    worksheet.column_dimensions[col_letter].width = 30
            return True
        except Exception as e:
            print(f"샘플 엑셀 파일 생성 중 오류 발생: {e}")
            return False

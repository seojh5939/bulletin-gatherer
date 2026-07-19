from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List

@dataclass
class ChurchInfo:
    name: str
    homepage_url: str
    bulletin_url: Optional[str] = None

@dataclass
class BulletinSource:
    church_name: str
    publish_date: datetime
    title: str
    url: str
    content_text: str
    attachment_paths: List[str]  # 이미지나 PDF 등 로컬 다운로드 파일 경로 목록

@dataclass
class ChurchEvent:
    church_name: str
    event_name: str
    start_date: datetime
    category: str  # 절기, 여름사역, 수련회, 담임목사일정, 임직식, 은퇴식, 기타
    description: str
    source_url: str  # 정보의 출처가 되는 게시물 URL
    end_date: Optional[datetime] = None

@dataclass
class PredictedEvent:
    church_name: str
    event_name: str
    predicted_date: datetime
    confidence: float  # 예측 신뢰도 (0.0 ~ 1.0)
    reason: str        # 예측 근거 설명
    category: str

import sys
from src.core.interfaces import INotificationService

class WindowsNotificationService(INotificationService):
    def __init__(self, app_id: str = "ChurchBulletinCrawler"):
        self.app_id = app_id
        self.winotify_available = False
        
        # 윈도우 환경에서만 winotify 시도
        if sys.platform == "win32":
            try:
                from winotify import Notification, Registry
                self.NotificationClass = Notification
                self.winotify_available = True
            except ImportError:
                print("[Notification] 'winotify' 라이브러리가 설치되지 않았습니다. 기본 콘솔/알림으로 대체합니다.")

    def send_notification(self, title: str, message: str) -> bool:
        print(f"[알림 발송] {title} - {message}")
        
        if self.winotify_available:
            try:
                # 윈도우 OS의 Toast Notification 생성 및 전송
                toast = self.NotificationClass(
                    app_id=self.app_id,
                    title=title,
                    msg=message,
                    duration="short"
                )
                toast.show()
                return True
            except Exception as e:
                print(f"[Notification] 윈도우 토스트 알림 전송 오류: {e}")
                
        # winotify가 사용 불가능하거나 전송 실패한 경우 가벼운 fallback (Tkinter, CLI 출력 등)
        return False

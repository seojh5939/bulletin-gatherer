import os
import subprocess
import sys

def build():
    print("[Build] PyInstaller를 사용한 윈도우 실행 파일(.exe) 빌드를 시작합니다.")
    
    # 1. PyInstaller 패키지 설치 확인
    try:
        import PyInstaller
    except ImportError:
        print("[Build] PyInstaller가 설치되어 있지 않습니다. 설치를 시도합니다.")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])

    # 2. 빌드 커맨드 설정
    # --noconsole: GUI 전용 (콘솔 창 숨김)
    # --onefile: 단일 exe 파일로 배포
    # --clean: 빌드 전 캐시 정리
    # --name: 실행 파일명 지정
    cmd = [
        "pyinstaller",
        "--noconsole",
        "--onefile",
        "--clean",
        "--name=ChurchBulletinPredictor",
        "src/main.py"
    ]
    
    print(f"[Build] 실행 명령: {' '.join(cmd)}")
    
    try:
        subprocess.run(cmd, check=True)
        print("\n" + "="*50)
        print("[Build] 빌드가 성공적으로 완료되었습니다!")
        print("생성된 실행 파일 경로: dist/ChurchBulletinPredictor.exe")
        print("="*50)
    except subprocess.CalledProcessError as e:
        print(f"[Build] 빌드 중 오류 발생: {e}")
        sys.exit(1)

if __name__ == "__main__":
    build()

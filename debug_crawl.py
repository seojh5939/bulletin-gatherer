"""
크롤러 디버그 스크립트
사용: python debug_crawl.py <주보게시판URL> <교회이름>
예:   python debug_crawl.py https://www.wangsung.or.kr/bbs/board.php?bo_table=bulletin 왕성교회
"""
import sys
import os
# Windows 콘솔 UTF-8 출력 강제
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# 프로젝트 루트를 sys.path에 추가
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from datetime import datetime
from src.infra.crawler_service import CrawlerService
from src.infra.extractor_service import LocalRuleEventExtractor
from src.infra.ocr_service import TesseractOcrService
from src.core.models import ChurchInfo


def main():
    if len(sys.argv) < 3:
        print("사용법: python debug_crawl.py <주보게시판URL> <교회이름>")
        print("예시:   python debug_crawl.py https://egwangju.org/bbs/board.php?bo_table=jw 광주성결교회")
        sys.exit(1)

    bulletin_url = sys.argv[1]
    church_name  = sys.argv[2]

    print("=" * 60)
    print("[DEBUG] 크롤러 디버그 테스트")
    print(f"교회명: {church_name}")
    print(f"URL:    {bulletin_url}")
    print("=" * 60)

    church = ChurchInfo(
        name=church_name,
        homepage_url=bulletin_url,
        bulletin_url=bulletin_url,
    )

    since_year = datetime.now().year - 2
    crawler    = CrawlerService(download_dir="temp_debug_downloads")
    extractor  = LocalRuleEventExtractor()
    ocr        = TesseractOcrService()

    print(f"\n[1단계] 주보 크롤링 (since_year={since_year})...")
    bulletins = crawler.crawl_bulletins(church, since_year)
    print(f"\n→ 수집된 주보 수: {len(bulletins)}")

    if not bulletins:
        print("[경고] 주보가 한 건도 수집되지 않았습니다.")
        print("  - URL이 게시판 목록 페이지인지 확인해주세요.")
        print("  - 사이트가 로그인 없이 접근 가능한지 확인해주세요.")
        return

    print(f"\n[2단계] 행사 추출...")
    all_events = []
    for b in bulletins:
        print(f"\n  주보: [{b.publish_date.strftime('%Y-%m-%d')}] {b.title}")
        print(f"  본문 텍스트 길이: {len(b.content_text)}자")
        print(f"  첨부파일: {len(b.attachment_paths)}개")
        if b.content_text:
            # 본문 앞 200자만 미리보기
            preview = b.content_text[:200].replace('\n', ' ')
            print(f"  본문 미리보기: {preview}...")

        events = extractor.extract_events(b, ocr)
        all_events.extend(events)
        print(f"  → 추출된 행사: {len(events)}개")
        for ev in events:
            print(f"     [{ev.category}] {ev.event_name} ({ev.start_date.strftime('%Y-%m-%d')})")

    print("\n" + "=" * 60)
    print(f"[완료] 최종 결과: 주보 {len(bulletins)}건, 행사 {len(all_events)}개 추출 완료")
    print("=" * 60)


if __name__ == "__main__":
    main()

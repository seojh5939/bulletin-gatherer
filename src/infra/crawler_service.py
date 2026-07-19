import os
import re
import ssl
import hashlib
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup
from typing import List, Optional
from src.core.interfaces import ICrawlerService
from src.core.models import ChurchInfo, BulletinSource


class CrawlerService(ICrawlerService):
    def __init__(self, download_dir: str = "temp_downloads"):
        self.download_dir = download_dir
        if not os.path.exists(self.download_dir):
            os.makedirs(self.download_dir)

        # 일반적인 주보/소식 게시판 탐색 키워드
        self.target_keywords = ["주보", "교회소식", "알림", "주간소식", "bulletin", "news"]
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1"
        }

    # ───────────────────────────────────────────────────
    # 공개 메서드
    # ───────────────────────────────────────────────────
    def crawl_bulletins(self, church: ChurchInfo, since_year: int) -> List[BulletinSource]:
        print(f"[{church.name}] 크롤링 시작...")

        # 오프라인 Mock 테스트 지원
        if not church.homepage_url or any(k in church.homepage_url.lower()
                                           for k in ["mock", "sample", "ganada.org", "ramaba.org"]):
            return self._generate_mock_bulletins(church.name, since_year)

        bulletin_sources: List[BulletinSource] = []
        target_url = church.bulletin_url if church.bulletin_url else church.homepage_url
        if not target_url:
            return []

        try:
            # 주보 게시판 URL 자동 탐색 (bulletin_url 미입력 시)
            if not church.bulletin_url:
                found_url = self._discover_bulletin_board(church.homepage_url)
                if found_url:
                    target_url = found_url
                    print(f"[{church.name}] 주보 게시판 탐색 성공: {target_url}")
                else:
                    print(f"[{church.name}] 주보 게시판 탐색 실패. 메인 페이지 크롤링을 시도합니다.")

            limit_date = datetime(since_year, 1, 1)

            # ── 페이징 루프 ─────────────────────────────
            page = 1
            max_pages = 20  # 2년치 안전 상한
            reached_end = False

            while page <= max_pages and not reached_end:
                current_url = self._add_page_param(target_url, page)
                print(f"[{church.name}] 게시판 {page}페이지 분석 중: {current_url}")

                html = self._fetch_page(current_url)
                if html is None:
                    print(f"[{church.name}] 페이지 {page} 응답 없음 — 크롤링 중단")
                    break

                soup = BeautifulSoup(html, "html.parser")
                post_links = self._extract_post_links(current_url, soup)
                print(f"[{church.name}]   → 게시글 후보 링크 {len(post_links)}개 발견")

                if not post_links:
                    print(f"[{church.name}] 더 이상 게시글 링크를 찾을 수 없어 중단합니다.")
                    break

                valid_in_page = 0
                old_in_page = 0
                for link in post_links:
                    try:
                        post_source = self._crawl_post_detail(church.name, link, limit_date)
                        if post_source == "TOO_OLD":
                            old_in_page += 1
                        elif post_source:
                            bulletin_sources.append(post_source)
                            valid_in_page += 1
                    except Exception as e:
                        print(f"[{church.name}] 개별 게시글 파싱 오류 ({link}): {e}")

                print(f"[{church.name}]   → 수집 {valid_in_page}건, 범위초과(오래된글) {old_in_page}건")

                # 한 페이지의 글이 모두 범위 밖이면 종료
                if old_in_page > 0 and valid_in_page == 0 and page > 1:
                    reached_end = True
                    print(f"[{church.name}] 과거 2년({since_year}년 이후) 수집 완료로 페이징 종료.")

                page += 1

        except Exception as e:
            print(f"[{church.name}] 크롤링 실패: {e}")

        print(f"[{church.name}] 총 {len(bulletin_sources)}개의 주보 수집 완료.")
        return bulletin_sources

    # ───────────────────────────────────────────────────
    # 내부 헬퍼 – HTTP 요청 (폴백 내장)
    # ───────────────────────────────────────────────────
    def _fetch_page(self, url: str) -> Optional[str]:
        """
        URL에서 HTML을 가져옵니다.
        1차: requests (빠름, 대부분의 사이트에서 동작)
        2차: urllib (일부 TLS 호환성 문제 대응)
        3차: Playwright 헤드리스 Chrome (봇 감지/방화벽 우회)
        """
        # 1차: requests
        try:
            r = requests.get(url, headers=self.headers, timeout=15)
            if r.status_code == 200:
                return r.text
            else:
                print(f"  [HTTP] requests {r.status_code} 응답: {url}")
        except Exception as e:
            print(f"  [HTTP] requests 실패 ({url}): {type(e).__name__} — urllib로 폴백...")

        # 2차: urllib (TLS 미호환 사이트 대응)
        try:
            req = urllib.request.Request(url, headers=self.headers)
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
                if resp.status == 200:
                    raw = resp.read()
                    charset = resp.headers.get_content_charset() or "utf-8"
                    try:
                        return raw.decode(charset)
                    except (UnicodeDecodeError, LookupError):
                        return raw.decode("utf-8", errors="replace")
        except Exception as e:
            print(f"  [HTTP] urllib 폴백 실패 ({url}): {type(e).__name__} — Playwright로 폴백...")

        # 3차: Playwright 헤드리스 Chrome (봇 차단/Cloudflare 대응)
        return self._fetch_page_with_playwright(url)

    def _fetch_page_with_playwright(self, url: str) -> Optional[str]:
        """Playwright 헤드리스 Chrome으로 페이지 HTML을 가져옵니다."""
        try:
            from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
            print(f"  [Playwright] 브라우저로 접근 시도 중: {url}")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage",
                          "--disable-blink-features=AutomationControlled"]
                )
                context = browser.new_context(
                    user_agent=self.headers["User-Agent"],
                    locale="ko-KR",
                    viewport={"width": 1280, "height": 800},
                    extra_http_headers={
                        "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8"
                    }
                )
                page = context.new_page()
                # 자동화 감지 스크립트 우회
                page.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                    Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3]});
                """)
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=25000)
                    # JS 렌더링 완료 대기
                    page.wait_for_timeout(1500)
                    html = page.content()
                    print(f"  [Playwright] 성공! HTML {len(html)}자 수신")
                    return html
                except PlaywrightTimeout:
                    print(f"  [Playwright] 타임아웃: {url}")
                    return None
                finally:
                    browser.close()
        except ImportError:
            print("  [Playwright] 미설치. 'python -m playwright install chromium' 실행 필요.")
        except Exception as e:
            print(f"  [Playwright] 실패 ({url}): {type(e).__name__}: {e}")

        return None

    def _add_page_param(self, url: str, page: int) -> str:
        """URL에 page=N 파라미터를 안전하게 추가/교체합니다."""
        parsed = urllib.parse.urlparse(url)
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        # 다양한 페이지 파라미터명 지원
        page_key = "page"
        for existing_key in list(query.keys()):
            if existing_key.lower() in ("page", "p", "pg", "pageno", "page_num", "pno"):
                page_key = existing_key
                break
        query[page_key] = [str(page)]
        new_query = urllib.parse.urlencode(query, doseq=True)
        return urllib.parse.urlunparse((
            parsed.scheme, parsed.netloc, parsed.path,
            parsed.params, new_query, parsed.fragment
        ))

    # ───────────────────────────────────────────────────
    # 내부 헬퍼 – 게시판 탐색
    # ───────────────────────────────────────────────────
    def _discover_bulletin_board(self, homepage_url: str) -> str:
        """홈페이지 메인에서 주보/교회소식 게시판 경로 탐색"""
        try:
            html = self._fetch_page(homepage_url)
            if not html:
                return ""
            soup = BeautifulSoup(html, "html.parser")

            for a_tag in soup.find_all("a", href=True):
                href = a_tag["href"]
                text = a_tag.get_text().strip()
                if any(kw in text or kw in href.lower() for kw in self.target_keywords):
                    return urllib.parse.urljoin(homepage_url, href)
        except Exception as e:
            print(f"게시판 검색 실패 ({homepage_url}): {e}")
        return ""

    # ───────────────────────────────────────────────────
    # 내부 헬퍼 – 게시글 링크 추출 (핵심 개선)
    # ───────────────────────────────────────────────────
    def _extract_post_links(self, base_url: str, soup: BeautifulSoup) -> List[str]:
        """
        목록 페이지에서 게시글 링크만 정확하게 추출합니다.

        전략:
        1. <table> 또는 게시판 목록 클래스를 먼저 탐색 (신뢰도 높음)
        2. 게시글 번호 파라미터 패턴 매칭 (wr_id, no, seq, idx 등)
        3. 링크 텍스트에 날짜/주보 키워드 포함 여부 확인
        4. 네비게이션/페이지 링크 필터링 (login, join, search, page 파라미터만 있는 경우 제외)
        """
        parsed_base = urllib.parse.urlparse(base_url)
        base_domain = f"{parsed_base.scheme}://{parsed_base.netloc}"

        # ── 네비게이션 제외 키워드 ──
        nav_exclude = [
            "javascript:", "#", "login", "logout", "join", "signup", "register",
            "search", "sitemap", "rss", "feed", "print", "mailto:", "tel:",
            "facebook.com", "youtube.com", "instagram.com", "twitter.com",
            "kakao", ".css", ".js"
        ]

        # ── 게시글 URL 패턴 (파라미터 포함 형식) ──
        post_param_patterns = [
            r"wr_id=\d+",        # XpressEngine, Gnuboard
            r"document_srl=\d+", # Rhymix/XE
            r"\bno=\d+",         # 일반 PHP 게시판
            r"\bseq=\d+",        # 커스텀 게시판
            r"\bidx=\d+",        # 커스텀 게시판
            r"\buid=\d+",
            r"\bnum=\d+",
            r"\bpost[_-]?id=\d+",
            r"\barticle[_-]?no=\d+",
            r"\bdb=\d+",
        ]

        # ── 게시글 경로 패턴 (path 기반) ──
        post_path_patterns = [
            r"/board/\w+/\d+",
            r"/bbs/[^/]+/\d+",
            r"/article/\d+",
            r"/post/\d+",
            r"/bulletin/\d+",
            r"/view/\d+",
            r"/read/\d+",
            r"/\d{4,}$",         # 경로 끝이 숫자 4자리 이상
        ]

        links = []
        seen = set()

        # ── 1단계: 게시판 목록 컨테이너 우선 탐색 ──
        # 흔히 사용되는 게시판 목록 클래스/id 패턴
        list_container = (
            soup.find(class_=re.compile(r"board.?list|bbs.?list|post.?list|article.?list|"
                                        r"bbsList|boardList|list_board|wr-list|tbl_list", re.I))
            or soup.find(id=re.compile(r"board.?list|bbs.?list|post.?list|article.?list", re.I))
            or soup.find("table", class_=re.compile(r"board|bbs|post|bulletin|list", re.I))
            or soup.find("ul", class_=re.compile(r"board|bbs|post|bulletin|list|article", re.I))
        )

        search_scope = list_container if list_container else soup

        for a_tag in search_scope.find_all("a", href=True):
            href = a_tag["href"].strip()
            text = a_tag.get_text().strip()

            if not href or len(href) < 2:
                continue

            # 네비게이션 링크 필터
            if any(ex in href.lower() for ex in nav_exclude):
                continue
            if any(ex in text.lower() for ex in ["로그인", "회원가입", "검색", "더보기", "처음", "이전", "다음", "마지막"]):
                continue

            full_url = urllib.parse.urljoin(base_url, href)

            # 같은 도메인 내 링크만 허용
            if not full_url.startswith(base_domain):
                continue

            if full_url in seen:
                continue

            # ── 점수 계산 방식으로 게시글 여부 판단 ──
            score = 0

            # 파라미터 패턴 매칭
            for pat in post_param_patterns:
                if re.search(pat, href, re.I):
                    score += 3
                    break

            # 경로 패턴 매칭
            for pat in post_path_patterns:
                if re.search(pat, urllib.parse.urlparse(href).path, re.I):
                    score += 2
                    break

            # 링크 텍스트에 주보/행사 관련 키워드
            if any(kw in text for kw in ["주보", "소식", "예배", "알림", "행사", "공지"]):
                score += 2

            # 텍스트에 날짜 패턴 (YYYY년, N월, N일)
            if re.search(r"\d{4}년|\d{1,2}월|\d{1,2}일", text):
                score += 1

            # 텍스트 길이가 적당한 게시글 제목 길이 (5~80자)
            if 5 <= len(text) <= 80:
                score += 1

            if score >= 2:  # 임계값 이상만 수집
                links.append(full_url)
                seen.add(full_url)

        # ── 2단계: 1단계에서 링크를 못 찾은 경우 — 전체 페이지에서 재시도 ──
        if not links and list_container is None:
            print(f"  ※ 게시판 컨테이너를 특정하지 못해 전체 페이지에서 링크를 탐색합니다.")
            for a_tag in soup.find_all("a", href=True):
                href = a_tag["href"].strip()
                text = a_tag.get_text().strip()

                if not href or any(ex in href.lower() for ex in nav_exclude):
                    continue

                full_url = urllib.parse.urljoin(base_url, href)
                if not full_url.startswith(base_domain) or full_url in seen:
                    continue

                for pat in post_param_patterns:
                    if re.search(pat, href, re.I):
                        links.append(full_url)
                        seen.add(full_url)
                        break

        return links[:25]  # 페이지당 최대 25개 게시글 처리

    # ───────────────────────────────────────────────────
    # 내부 헬퍼 – 개별 게시글 파싱
    # ───────────────────────────────────────────────────
    def _crawl_post_detail(self, church_name: str, post_url: str,
                           limit_date: datetime) -> Optional[BulletinSource]:
        """
        게시글 세부 정보를 파싱.
        반환값: BulletinSource (성공) / "TOO_OLD" (범위 초과) / None (실패)
        """
        html = self._fetch_page(post_url)
        if not html:
            print(f"[{church_name}] 상세글 접근 실패: {post_url}")
            return None

        soup = BeautifulSoup(html, "html.parser")

        # ── 날짜 추출 ──
        publish_date = self._parse_date_from_soup(soup)
        if publish_date and publish_date < limit_date:
            return "TOO_OLD"  # type: ignore[return-value]
        if not publish_date:
            url_dates = re.findall(r"20[2-9]\d[0-1]\d[0-3]\d", post_url)
            if url_dates:
                try:
                    publish_date = datetime.strptime(url_dates[0], "%Y%m%d")
                except ValueError:
                    pass
            if not publish_date:
                publish_date = datetime.now()

        # ── 제목 추출 ──
        title_tag = (
            soup.find(class_=re.compile(r"title|subject|head|view.?tit|post.?tit", re.I))
            or soup.find(["h1", "h2", "h3"])
            or soup.find("title")
        )
        title = title_tag.get_text().strip() if title_tag else "제목 없음"

        # ── 본문 텍스트 추출 ──
        for garbage in soup(["script", "style", "header", "footer", "nav", "aside",
                              "noscript", "iframe", "form"]):
            garbage.decompose()

        content_div = (
            soup.find(id=re.compile(r"content|post|view|article|body|detail", re.I))
            or soup.find(class_=re.compile(r"view.?content|post.?content|wr.?content|"
                                           r"content.?view|board.?view|bbs.?view|"
                                           r"article.?body|entry.?content", re.I))
            or soup.find(class_=re.compile(r"content|post|view|body|article", re.I))
        )
        if content_div:
            content_text = content_div.get_text("\n").strip()
        else:
            content_text = soup.get_text("\n").strip()

        # 연속 빈 줄 정리
        content_text = "\n".join(
            line.strip() for line in content_text.splitlines() if len(line.strip()) > 1
        )

        # ── 첨부 이미지 다운로드 (주보 이미지) ──
        attachment_paths = []
        img_tags = content_div.find_all("img") if content_div else soup.find_all("img")
        img_count = 0
        for img in img_tags:
            src = img.get("src") or img.get("data-src") or img.get("data-original")
            if not src:
                continue
            src_lower = src.lower()
            if any(ext in src_lower for ext in [".jpg", ".png", ".jpeg", ".bmp", ".gif"]):
                # 아이콘/버튼 크기 이미지 제외 (width/height 속성 확인)
                width = img.get("width", "")
                height = img.get("height", "")
                try:
                    if width and int(str(width).replace("px", "")) < 100:
                        continue
                    if height and int(str(height).replace("px", "")) < 100:
                        continue
                except (ValueError, TypeError):
                    pass

                img_url = urllib.parse.urljoin(post_url, src)
                local_path = self._download_file(
                    img_url, church_name, f"img_{publish_date.strftime('%Y%m%d')}_{img_count}"
                )
                if local_path:
                    attachment_paths.append(local_path)
                    img_count += 1
                if img_count >= 5:
                    break

        # ── 첨부 PDF 다운로드 ──
        anchor_scope = content_div if content_div else soup
        file_count = 0
        for a_tag in anchor_scope.find_all("a", href=True):
            href = a_tag["href"]
            href_lower = href.lower()
            if any(href_lower.endswith(ext) for ext in [".pdf", ".hwp"]) or \
               ("download" in href_lower and any(ext in href_lower for ext in [".pdf", ".hwp"])):
                file_url = urllib.parse.urljoin(post_url, href)
                local_path = self._download_file(
                    file_url, church_name, f"attach_{publish_date.strftime('%Y%m%d')}_{file_count}"
                )
                if local_path:
                    attachment_paths.append(local_path)
                    file_count += 1
                if file_count >= 3:
                    break

        return BulletinSource(
            church_name=church_name,
            publish_date=publish_date,
            title=title,
            url=post_url,
            content_text=content_text,
            attachment_paths=attachment_paths
        )

    # ───────────────────────────────────────────────────
    # 내부 헬퍼 – 날짜 파싱
    # ───────────────────────────────────────────────────
    def _parse_date_from_soup(self, soup: BeautifulSoup) -> Optional[datetime]:
        """HTML 문서 내에서 등록일/날짜 패턴을 찾아 datetime으로 변환"""
        # 게시판 메타 정보 영역 우선 탐색 (더 정확한 날짜 소스)
        meta_selectors = [
            {"class": re.compile(r"date|time|regdate|created|written|wdate", re.I)},
            {"itemprop": "datePublished"},
            {"property": "article:published_time"},
        ]
        for sel in meta_selectors:
            tag = soup.find(attrs=sel)
            if tag:
                text = tag.get("content") or tag.get_text()
                dt = self._try_parse_date_str(text)
                if dt:
                    return dt

        # 전체 텍스트에서 날짜 패턴 탐색
        text = soup.get_text()
        date_patterns = [
            r"20[2-9]\d[-./][0-1]?\d[-./][0-3]?\d",
            r"20[2-9]\d년\s*[0-1]?\d월\s*[0-3]?\d일"
        ]
        for pattern in date_patterns:
            matches = re.findall(pattern, text)
            if matches:
                dt = self._try_parse_date_str(matches[0])
                if dt:
                    return dt
        return None

    def _try_parse_date_str(self, raw: str) -> Optional[datetime]:
        """다양한 날짜 포맷 문자열을 datetime으로 변환 시도"""
        if not raw:
            return None
        raw = raw.strip()
        # ISO 형식 (datetime-local 등)
        for fmt in ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
                    "%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d"]:
            try:
                return datetime.strptime(raw[:len(fmt)], fmt)
            except (ValueError, TypeError):
                pass
        # 한국어 형식 숫자만 추출
        numbers = re.findall(r"\d+", raw)
        if len(numbers) >= 3:
            try:
                return datetime(int(numbers[0]), int(numbers[1]), int(numbers[2]))
            except (ValueError, IndexError):
                pass
        return None

    # ───────────────────────────────────────────────────
    # 내부 헬퍼 – 파일 다운로드
    # ───────────────────────────────────────────────────
    def _download_file(self, url: str, church_name: str, filename_hint: str) -> str:
        """파일 다운로드 후 로컬 경로 반환 (Windows 안전 파일명 생성)"""
        try:
            # Windows 경로 금지 문자 + 한글 등 비ASCII 문자 제거 (ASCII만 허용)
            def safe(s: str) -> str:
                # 한글 포함 비ASCII 제거 후, 나머지 특수문자도 제거
                ascii_only = s.encode("ascii", errors="ignore").decode("ascii")
                return re.sub(r'[\\/*?:"<>|\s]', "_", ascii_only)[:30]

            safe_church = safe(church_name) or hashlib.md5(church_name.encode()).hexdigest()[:8]
            safe_hint = safe(filename_hint) or "file"

            # 확장자 결정
            url_path = urllib.parse.urlparse(url).path.lower()
            if ".pdf" in url_path:
                ext = ".pdf"
            elif ".png" in url_path:
                ext = ".png"
            elif ".jpeg" in url_path or ".jpg" in url_path:
                ext = ".jpg"
            elif ".gif" in url_path:
                ext = ".gif"
            elif ".hwp" in url_path:
                ext = ".hwp"
            else:
                ext = ".jpg"

            local_path = os.path.join(
                self.download_dir,
                f"{safe_church}_{safe_hint}{ext}"
            )

            # 이미 다운로드된 파일이면 재사용
            if os.path.exists(local_path) and os.path.getsize(local_path) > 0:
                return local_path

            response = requests.get(url, headers=self.headers, stream=True, timeout=15)
            if response.status_code == 200:
                with open(local_path, "wb") as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)
                return local_path

        except Exception as e:
            print(f"다운로드 실패 ({url}): {e}")
        return ""

    # ───────────────────────────────────────────────────
    # Mock 데이터 (오프라인 테스트용)
    # ───────────────────────────────────────────────────
    def _generate_mock_bulletins(self, church_name: str, since_year: int) -> List[BulletinSource]:
        """오프라인 환경에서 파이프라인 전체 동작 테스트용 가상 주보 반환"""
        mock_data = [
            BulletinSource(
                church_name=church_name,
                publish_date=datetime(2024, 7, 14),
                title="2024년 7월 둘째주 주보 소식",
                url="http://mock-church.org/bulletin/1",
                content_text=(
                    "[교회 소식]\n"
                    "1. 2024년 전교인 여름수련회 안내\n"
                    "- 일시: 7월 26일(금) ~ 7월 28일(일)\n"
                    "- 장소: 대부도 수양관\n"
                    "2. 담임목사님 동정: 8월 12일 ~ 16일 여름 휴가차 출타하십니다."
                ),
                attachment_paths=[]
            ),
            BulletinSource(
                church_name=church_name,
                publish_date=datetime(2024, 12, 22),
                title="2024년 성탄 주보 소식",
                url="http://mock-church.org/bulletin/2",
                content_text=(
                    "[알림]\n"
                    "- 12월 25일은 성탄절 연합예배로 드립니다.\n"
                    "- 제직 은퇴 찬하식: 12월 29일 오후 예배 시에 장로 및 권사 은퇴식이 있습니다."
                ),
                attachment_paths=[]
            ),
            BulletinSource(
                church_name=church_name,
                publish_date=datetime(2025, 7, 13),
                title="2025년 7월 둘째주 주보 소식",
                url="http://mock-church.org/bulletin/3",
                content_text=(
                    "[교회 행사]\n"
                    "1. 2025 전교인 여름수련회\n"
                    "- 날짜: 7월 25일(금) ~ 27일(일)\n"
                    "- 강사: 김선교 목사\n"
                    "2. 담임목사 일정: 다음주 8월 11일 ~ 15일 목사님 휴가 기간입니다."
                ),
                attachment_paths=[]
            ),
            BulletinSource(
                church_name=church_name,
                publish_date=datetime(2025, 12, 21),
                title="2025년 12월 셋째주 소식",
                url="http://mock-church.org/bulletin/4",
                content_text=(
                    "[알림]\n"
                    "- 성탄절 축하 예배: 12월 25일 오전 11시\n"
                    "- 새해 송구영신예배는 12월 31일 밤 11시 30분에 본당에서 드립니다."
                ),
                attachment_paths=[]
            ),
        ]
        return [b for b in mock_data if b.publish_date.year >= since_year]

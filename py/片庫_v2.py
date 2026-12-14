# coding=utf-8
import base64
import copy
import json
import re
from urllib.parse import quote, unquote, urljoin
from bs4 import BeautifulSoup
import requests


def _decode_stream_url(raw_url: str, encrypt: int = 0) -> str:
    if not raw_url:
        return ""
    url_str = unquote(raw_url.strip())
    if encrypt == 2 or (
        not url_str.startswith("http") and re.fullmatch(r"[A-Za-z0-9+/=]+", url_str)
    ):
        try:
            padded = url_str + "=" * (-len(url_str) % 4)
            decoded = base64.b64decode(padded).decode("utf-8", errors="ignore")
            url_str = unquote(decoded).strip()
        except Exception:
            pass
    return url_str


class Spider:
    def __init__(self):
        self.host = "https://4k01.pianku.online"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            "Referer": self.host + "/",
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)

    def init(self, extend=""):
        if extend:
            self.host = extend.strip().rstrip("/")
            self.headers["Referer"] = self.host + "/"
            self.session.headers.update(self.headers)

    def _get_soup(self, url: str) -> BeautifulSoup:
        resp = self.session.get(url, timeout=15)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        return BeautifulSoup(resp.text, "html.parser")

    def _is_in_related(self, el) -> bool:
        return bool(el and el.find_parent(class_="related-section"))

    def _parse_vod_card(self, card) -> dict | None:
        a = (
            card
            if getattr(card, "name", None) == "a"
            else card.select_one("a[href*='/voddetail/']") or card.select_one("a")
        )
        if not a:
            return None

        href = (a.get("href") or "").strip()
        if not href:
            return None

        title_el = card.select_one(".vod-info .title, h4.title, .title")
        img = card.select_one(".vod-pic img, img")
        vod_name = (
            (title_el.get_text(strip=True) if title_el else "")
            or (a.get("title") or "").strip()
            or ((img.get("alt") or "").strip() if img else "")
        )

        raw_pic = ""
        if img:
            for attr in ("data-original", "data-src", "src"):
                val = (img.get(attr) or "").strip()
                if val and "/load.gif" not in val:
                    raw_pic = val
                    break

        remarks_el = card.select_one(".vod-pic .remarks, .remarks")
        subtitle_el = card.select_one(".vod-info .subtitle, .subtitle")
        remarks = remarks_el.get_text(strip=True) if remarks_el else ""
        subtitle = subtitle_el.get_text(strip=True) if subtitle_el else ""

        vod_remarks = f"{remarks} | {subtitle}".strip(" |") if subtitle else remarks

        return {
            "vod_id": urljoin(self.host, href),
            "vod_name": vod_name,
            "vod_pic": urljoin(self.host, raw_pic) if raw_pic else "",
            "vod_remarks": vod_remarks,
        }

    def _extract_videos(self, soup: BeautifulSoup, selector: str | None = None) -> list:
        videos = []
        seen_ids = set()
        target_selector = selector or ".vod-grid .vod-item, .vod-item, a[href*='/voddetail/']"
        for item in soup.select(target_selector):
            parsed = self._parse_vod_card(item)
            if not parsed or parsed["vod_id"] in seen_ids:
                continue
            seen_ids.add(parsed["vod_id"])
            videos.append(parsed)
        return videos

    def _parse_pagecount(self, soup: BeautifulSoup, current_pg: int) -> int:
        pagecount = current_pg
        for link in soup.select(".mac_pages a[href]"):
            href = link.get("href", "")
            m = re.search(r"/vodtype/\d+-(\d+)\.html", href)
            if m:
                pagecount = max(pagecount, int(m.group(1)))
        return pagecount

    def homeContent(self, filter):
        classes = [
            {"type_id": "20", "type_name": "电影"},
            {"type_id": "37", "type_name": "剧集"},
            {"type_id": "43", "type_name": "动漫"},
            {"type_id": "45", "type_name": "综艺"},
        ]
        movie_sub_types = [
            {"n": "全部", "v": "20"},
            {"n": "动作片", "v": "21"},
            {"n": "喜剧片", "v": "22"},
            {"n": "爱情片", "v": "23"},
            {"n": "科幻片", "v": "24"},
            {"n": "恐怖片", "v": "25"},
            {"n": "剧情片", "v": "26"},
            {"n": "战争片", "v": "27"},
            {"n": "惊悚片", "v": "28"},
            {"n": "犯罪片", "v": "29"},
            {"n": "冒险篇", "v": "30"},
            {"n": "动画片", "v": "31"},
            {"n": "悬疑片", "v": "32"},
            {"n": "武侠片", "v": "33"},
            {"n": "奇幻片", "v": "34"},
            {"n": "纪录片", "v": "35"},
            {"n": "其他片", "v": "36"},
        ]
        filters = {
            "20": [
                {
                    "key": "tid",
                    "name": "子分类",
                    "value": movie_sub_types,
                }
            ],
            "37": [
                {
                    "key": "tid",
                    "name": "子分类",
                    "value": [{"n": "全部", "v": "37"}],
                }
            ],
        }
        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        soup = self._get_soup(self.host)
        return {"list": self._extract_videos(soup)}

    def categoryContent(self, tid, pg, filter, extend):
        target_tid = tid
        if isinstance(extend, dict) and extend.get("tid"):
            target_tid = str(extend["tid"])

        page_num = int(pg)
        url = (
            f"{self.host}/vodtype/{target_tid}.html"
            if page_num == 1
            else f"{self.host}/vodtype/{target_tid}-{page_num}.html"
        )
        soup = self._get_soup(url)
        videos = self._extract_videos(soup)
        pagecount = self._parse_pagecount(soup, page_num)
        return {
            "page": page_num,
            "pagecount": pagecount,
            "limit": len(videos),
            "total": pagecount * max(len(videos), 1),
            "list": videos,
        }

    def detailContent(self, ids):
        detail_url = ids[0]
        if not detail_url.startswith("http"):
            detail_url = urljoin(self.host, detail_url)
        soup = self._get_soup(detail_url)

        info = soup.select_one(".detail-info") or soup

        # 1. 備註與片名（複製標題節點後移除 .detail-remarks，避免污染片名）
        remarks_el = info.select_one(".detail-remarks")
        vod_remarks = remarks_el.get_text(strip=True) if remarks_el else ""

        title_el = info.select_one("h1.detail-title, h1")
        vod_name = ""
        if title_el:
            title_copy = copy.copy(title_el)
            rem_in_title = title_copy.select_one(".detail-remarks")
            if rem_in_title:
                rem_in_title.decompose()
            vod_name = title_copy.get_text(" ", strip=True)

        # 2. .detail-meta 中繼資料
        vod_type_name = ""
        vod_area = ""
        vod_year = ""
        vod_lang = ""
        vod_director = ""
        for span in info.select(".detail-meta span"):
            txt = span.get_text(" ", strip=True)
            if txt.startswith("分类："):
                vod_type_name = txt.replace("分类：", "", 1).strip()
            elif txt.startswith("地区："):
                vod_area = txt.replace("地区：", "", 1).strip()
            elif txt.startswith("年份："):
                vod_year = txt.replace("年份：", "", 1).strip()
            elif txt.startswith("语言："):
                vod_lang = txt.replace("语言：", "", 1).strip()
            elif txt.startswith("导演："):
                vod_director = txt.replace("导演：", "", 1).strip()

        # 3. .detail-desc 劇情簡介
        desc_el = info.select_one(".detail-desc p, .detail-desc")
        vod_content = desc_el.get_text(" ", strip=True) if desc_el else ""

        # 4. 主海報（避開 /load.gif 與 .related-section）
        vod_pic = ""
        for img in soup.select(".detail-pic img, .vod-pic img, img"):
            if self._is_in_related(img):
                continue
            for attr in ("data-original", "data-src", "src"):
                raw = (img.get(attr) or "").strip()
                if raw and "/load.gif" not in raw:
                    vod_pic = urljoin(self.host, raw)
                    break
            if vod_pic:
                break

        # 5. 播放連結（明確排除 .related-section）
        episodes = []
        seen = set()
        candidate_links = info.select("a[href*='/vodplay/']") + soup.select(
            "a[href*='/vodplay/']"
        )
        for idx, link in enumerate(candidate_links, start=1):
            if self._is_in_related(link):
                continue
            href = urljoin(self.host, (link.get("href") or "").strip())
            if not href or href in seen:
                continue
            seen.add(href)
            ep_name = link.get_text(strip=True) or f"第{idx}集"
            episodes.append(f"{ep_name}${href}")

        vod = {
            "vod_id": detail_url,
            "vod_name": vod_name,
            "vod_pic": vod_pic,
            "type_name": vod_type_name,
            "vod_year": vod_year,
            "vod_area": vod_area,
            "vod_lang": vod_lang,
            "vod_director": vod_director,
            "vod_remarks": vod_remarks,
            "vod_content": vod_content,
            "vod_play_from": "預設線路" if episodes else "",
            "vod_play_url": "#".join(episodes) if episodes else "",
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        page_num = int(pg)
        if page_num > 1:
            url = f"{self.host}/vodsearch/-------------.html?wd={quote(key)}&page={page_num}"
        else:
            url = f"{self.host}/vodsearch/-------------.html?wd={quote(key)}"
        soup = self._get_soup(url)
        return {"list": self._extract_videos(soup), "page": page_num}

    def playerContent(self, flag, id, vipFlags):
        play_url = id if id.startswith("http") else urljoin(self.host, id)
        headers = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": play_url,
            "Origin": self.host,
        }
        resp = self.session.get(play_url, headers=headers, timeout=15)
        resp.raise_for_status()
        html = resp.text

        m = re.search(r"var\s+player_\w+\s*=\s*(\{.*?\})\s*</script>", html, re.S)
        if m:
            try:
                cfg = json.loads(m.group(1))
                encrypt = int(cfg.get("encrypt", 0) or 0)
                raw_url = _decode_stream_url(cfg.get("url", ""), encrypt)

                # 明確的 m3u8 / mp4 直連走 parse=0
                if re.search(r"\.(?:m3u8|mp4)(?:$|\?)", raw_url, re.I):
                    return {
                        "parse": 0,
                        "playUrl": "",
                        "url": raw_url,
                        "header": {
                            "User-Agent": self.headers["User-Agent"],
                            "Referer": self.host + "/",
                        },
                    }

                # 非直連網頁交由 TVBox 嗅探/解析（parse=1）
                if raw_url.startswith("http"):
                    return {
                        "parse": 1,
                        "playUrl": "",
                        "url": raw_url,
                        "header": headers,
                    }
            except Exception:
                pass

        direct = re.search(r"https?://[^\s\"'<>\\]+\.(?:m3u8|mp4)[^\s\"'<>\\]*", html)
        if direct:
            return {
                "parse": 0,
                "playUrl": "",
                "url": unquote(direct.group(0)),
                "header": {
                    "User-Agent": self.headers["User-Agent"],
                    "Referer": self.host + "/",
                },
            }

        iframe = re.search(r'<iframe[^>]+src=["\']([^"\']+)["\']', html, re.I)
        if iframe:
            return {
                "parse": 1,
                "playUrl": "",
                "url": urljoin(play_url, iframe.group(1)),
                "header": {
                    "User-Agent": self.headers["User-Agent"],
                    "Referer": play_url,
                },
            }

        return {
            "parse": 1,
            "playUrl": "",
            "url": play_url,
            "header": headers,
        }

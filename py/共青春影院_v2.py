# coding=utf-8
import re
import sys
import json
from urllib.parse import quote, urljoin
import requests
from bs4 import BeautifulSoup

sys.path.append("..")
from base.spider import Spider


class Spider(Spider):
    def __init__(self):
        super().__init__()
        self.site_url = "https://gqc.ink"
        self.session = requests.Session()
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": self.site_url + "/",
        }
        self.session.headers.update(self.headers)

    def getName(self):
        return "共青春影院"

    def init(self, extend=""):
        pass

    def homeContent(self, filter):
        classes = [
            {"type_id": "duanju", "type_name": "短剧"},
            {"type_id": "dianying", "type_name": "电影"},
            {"type_id": "lianxuju", "type_name": "连续剧"},
            {"type_id": "zongyi", "type_name": "综艺"},
            {"type_id": "dongman", "type_name": "动漫"},
        ]

        years = [{"n": "全部", "v": ""}] + [
            {"n": str(y), "v": str(y)} for y in range(2026, 2010, -1)
        ]
        areas = [
            {"n": "全部", "v": ""},
            {"n": "内地", "v": "内地"},
            {"n": "中国香港", "v": "中国香港"},
            {"n": "中国台湾", "v": "中国台湾"},
            {"n": "美国", "v": "美国"},
            {"n": "韩国", "v": "韩国"},
            {"n": "日本", "v": "日本"},
            {"n": "俄罗斯", "v": "俄罗斯"},
            {"n": "泰国", "v": "泰国"},
            {"n": "印度", "v": "印度"},
            {"n": "英国", "v": "英国"},
            {"n": "法国", "v": "法国"},
            {"n": "加拿大", "v": "加拿大"},
            {"n": "西班牙", "v": "西班牙"},
            {"n": "德国", "v": "德国"},
            {"n": "越南", "v": "越南"},
            {"n": "瑞典", "v": "瑞典"},
            {"n": "新加坡", "v": "新加坡"},
            {"n": "马来西亚", "v": "马来西亚"},
            {"n": "其它", "v": "其它"},
        ]
        duanju_classes = [
            {"n": "全部", "v": ""},
            {"n": "古装", "v": "古装"},
            {"n": "战争", "v": "战争"},
            {"n": "青春偶像", "v": "青春偶像"},
            {"n": "喜剧", "v": "喜剧"},
            {"n": "家庭", "v": "家庭"},
            {"n": "犯罪", "v": "犯罪"},
            {"n": "动作", "v": "动作"},
            {"n": "奇幻", "v": "奇幻"},
            {"n": "剧情", "v": "剧情"},
            {"n": "历史", "v": "历史"},
            {"n": "经典", "v": "经典"},
            {"n": "乡村", "v": "乡村"},
            {"n": "情景", "v": "情景"},
            {"n": "商战", "v": "商战"},
            {"n": "网剧", "v": "网剧"},
            {"n": "其他", "v": "其他"},
        ]

        common_filter = [
            {"key": "area", "name": "地区", "value": areas},
            {"key": "year", "name": "年代", "value": years},
        ]

        filters = {
            "duanju": [
                {"key": "class", "name": "类型", "value": duanju_classes},
                *common_filter,
            ],
            "dianying": common_filter,
            "lianxuju": common_filter,
            "zongyi": common_filter,
            "dongman": common_filter,
        }

        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        videos = self._fetch_category_videos("duanju", "1", {})
        return {"list": videos}

    def categoryContent(self, tid, pg, filter, extend):
        videos = self._fetch_category_videos(tid, str(pg), extend or {})
        return {
            "list": videos,
            "page": int(pg),
            "pagecount": 999,
            "limit": 36,
            "total": 9999,
        }

    def detailContent(self, ids):
        detail_path = ids[0]
        detail_url = urljoin(self.site_url, detail_path)
        soup = self._get_soup(detail_url)
        if not soup:
            return {"list": []}

        title_el = soup.select_one("h1.fed-part-eone, .fed-deta-content h1, .fed-list-title")
        vod_name = title_el.get_text(strip=True) if title_el else ""

        pic_el = soup.select_one(".fed-deta-images .fed-list-pics, a.fed-list-pics")
        vod_pic = ""
        if pic_el:
            vod_pic = (
                pic_el.get("data-original")
                or self._extract_bg_url(pic_el.get("style", ""))
                or ""
            )
            vod_pic = urljoin(self.site_url, vod_pic)

        remarks_el = soup.select_one(".fed-list-remarks")
        vod_remarks = remarks_el.get_text(strip=True) if remarks_el else ""

        desc_el = soup.select_one(".fed-deta-content .fed-part-esan, .fed-tabs-info .fed-part-esan")
        vod_content = desc_el.get_text(strip=True) if desc_el else ""

        play_from_list = []
        play_url_list = []

        tabs = soup.select(".fed-tabs-info .fed-tabs-head li a, .fed-play-head li a, .fed-drop-head li a")
        ep_lists = soup.select(".fed-tabs-info .fed-tabs-item ul, .fed-play-item ul, .fed-drop-item ul")

        for idx, ul in enumerate(ep_lists):
            links = ul.select("li a[href]")
            if not links:
                continue
            tab_name = tabs[idx].get_text(strip=True) if idx < len(tabs) else f"线路{idx + 1}"
            episodes = []
            for a in links:
                ep_name = a.get_text(strip=True)
                ep_href = a.get("href", "").strip()
                if ep_href and not ep_href.startswith("javascript"):
                    episodes.append(f"{ep_name}${ep_href}")
            if episodes:
                play_from_list.append(tab_name)
                play_url_list.append("#".join(episodes))

        if not play_url_list:
            fallback_links = soup.select('a[href*="/bofang/"], a[href*="/vodplay/"], a[href*="/play/"]')
            episodes = []
            seen = set()
            for a in fallback_links:
                href = a.get("href", "").strip()
                name = a.get_text(strip=True)
                if href and href not in seen and name:
                    seen.add(href)
                    episodes.append(f"{name}${href}")
            if episodes:
                play_from_list.append("默认线路")
                play_url_list.append("#".join(episodes))

        vod = {
            "vod_id": detail_path,
            "vod_name": vod_name,
            "vod_pic": vod_pic,
            "vod_remarks": vod_remarks,
            "vod_content": vod_content,
            "vod_play_from": "$$$".join(play_from_list) if play_from_list else "默认线路",
            "vod_play_url": "$$$".join(play_url_list),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        search_url = f"{self.site_url}/vodsearch/{quote(key)}----------{pg}---.html"
        videos = self._parse_cards(search_url)
        return {"list": videos, "page": int(pg)}

    def playerContent(self, flag, id, vipFlags):
        play_page_url = urljoin(self.site_url, id)
        soup = self._get_soup(play_page_url)

        real_url = ""
        if soup:
            iframe = soup.select_one("iframe#fed-play-iframe, iframe.fed-play-iframe")
            if iframe:
                real_url = (iframe.get("data-play") or "").strip()
                if not real_url:
                    src = iframe.get("src", "")
                    m = re.search(r"[?&]url=([^&]+)", src)
                    if m:
                        real_url = m.group(1)

            if not real_url:
                html = str(soup)
                m = re.search(r'"url"\s*:\s*"([^"]+\.(?:m3u8|mp4)[^"]*)"', html)
                if m:
                    real_url = m.group(1).replace("\\/", "/")

        if real_url:
            return {
                "parse": 0,
                "playUrl": "",
                "url": real_url,
                "header": json.dumps(self.headers),
            }

        return {
            "parse": 1,
            "playUrl": "",
            "url": play_page_url,
            "header": json.dumps(self.headers),
        }

    # ----------------- 內部輔助方法 -----------------

    def _fetch_category_videos(self, tid, pg, extend):
        area = quote(extend.get("area", ""))
        v_class = quote(extend.get("class", ""))
        year = quote(extend.get("year", ""))
        page_str = "" if str(pg) == "1" else str(pg)

        candidate_urls = [
            f"{self.site_url}/vodshow/{tid}-{area}--{v_class}-----{page_str}---{year}.html",
        ]
        # 若無篩選條件，多帶一組 /fenlei/ 候選路徑
        if not area and not v_class and not year:
            if str(pg) == "1":
                candidate_urls.append(f"{self.site_url}/fenlei/{tid}.html")
            else:
                candidate_urls.append(f"{self.site_url}/fenlei/{tid}-{pg}.html")

        for url in candidate_urls:
            videos = self._parse_cards(url)
            if videos:
                return videos
        return []

    def _get_soup(self, url):
        try:
            resp = self.session.get(url, timeout=12)
            if resp.status_code != 200:
                return None
            resp.encoding = resp.apparent_encoding or "utf-8"
            return BeautifulSoup(resp.text, "html.parser")
        except Exception:
            return None

    def _parse_cards(self, url):
        soup = self._get_soup(url)
        if not soup:
            return []

        videos = []
        items = soup.select("li.fed-list-item")
        for item in items:
            pic_a = item.select_one("a.fed-list-pics")
            title_a = item.select_one("a.fed-list-title") or pic_a
            if not title_a:
                continue

            vod_id = (title_a.get("href") or "").strip()
            vod_name = (title_a.get("title") or title_a.get_text(strip=True) or "").strip()
            if not vod_id or not vod_name:
                continue

            vod_pic = ""
            if pic_a:
                vod_pic = (
                    pic_a.get("data-original")
                    or self._extract_bg_url(pic_a.get("style", ""))
                    or ""
                )
                vod_pic = urljoin(self.site_url, vod_pic)

            remarks_el = item.select_one("span.fed-list-remarks")
            score_el = item.select_one("span.fed-list-score")
            desc_el = item.select_one("span.fed-list-desc")

            remarks = remarks_el.get_text(strip=True) if remarks_el else ""
            score = score_el.get_text(strip=True) if score_el else ""
            desc = desc_el.get_text(strip=True) if desc_el else ""

            parts = [p for p in [remarks, score] if p]
            vod_remarks = " / ".join(parts) if parts else desc

            videos.append(
                {
                    "vod_id": vod_id,
                    "vod_name": vod_name,
                    "vod_pic": vod_pic,
                    "vod_remarks": vod_remarks,
                }
            )
        return videos

    @staticmethod
    def _extract_bg_url(style_str):
        m = re.search(r'url\(["\']?(.*?)["\']?\)', style_str or "")
        return m.group(1) if m else ""

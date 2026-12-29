# -*- coding: utf-8 -*-
import json
import re
import time
from urllib.parse import urljoin
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup


MOVIE_FILTERS = [
    {
        "key": "tid",
        "name": "分类",
        "value": [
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
        ],
    }
]

SERIES_FILTERS = [
    {
        "key": "tid",
        "name": "分类",
        "value": [
            {"n": "全部", "v": "37"},
            {"n": "国产剧", "v": "38"},
            {"n": "港台剧", "v": "39"},
            {"n": "欧美剧", "v": "40"},
            {"n": "日韩剧", "v": "41"},
            {"n": "其他剧", "v": "42"},
        ],
    }
]


class Spider:
    def __init__(self):
        self.site_url = "https://4k01.pianku.online"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            "Referer": self.site_url + "/",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        self.session = self._build_session()

    def _build_session(self):
        session = requests.Session()
        retry = Retry(
            total=2,
            backoff_factor=0.4,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",),
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        session.headers.update(self.headers)
        return session

    def _fetch_html(self, url, params=None):
        try:
            resp = self.session.get(url, params=params, timeout=12)
            resp.encoding = resp.apparent_encoding or "utf-8"
            if resp.status_code != 200:
                return ""
            return resp.text
        except requests.RequestException:
            return ""

    def _get_soup(self, url, params=None):
        html = self._fetch_html(url, params=params)
        return BeautifulSoup(html or "", "html.parser")

    def _extract_pic(self, container, anchor):
        img = (anchor.find("img") if anchor else None) or (
            container.find("img") if container else None
        )
        if not img:
            return ""
        for attr in ("data-original", "data-src", "data-echo", "data-layzr", "src"):
            val = (img.get(attr) or "").strip()
            if val and not val.startswith("data:image"):
                return urljoin(self.site_url, val)
        return ""

    def _extract_remarks(self, container, anchor):
        for scope in (anchor, container):
            if not scope:
                continue
            for sel in (".pic-text", ".module-item-note", ".remarks", ".vod-remarks", ".label"):
                el = scope.select_one(sel)
                if el:
                    txt = el.get_text(" ", strip=True)
                    if txt:
                        return txt
        return ""

    def _parse_vod_cards(self, soup):
        vod_list = []
        seen = set()

        anchors = soup.select('a[href*="/voddetail/"]')
        for a in anchors:
            href = (a.get("href") or "").strip()
            if not href:
                continue
            full_url = urljoin(self.site_url, href)
            if full_url in seen:
                continue

            card = a.find_parent(["li", "div", "article"])
            img = a.find("img") or (card.find("img") if card else None)

            title = (a.get("title") or "").strip()
            if not title and img:
                title = (img.get("alt") or img.get("title") or "").strip()
            if not title:
                title = a.get_text(" ", strip=True)
            if not title and card:
                title_el = card.select_one(
                    ".title, .name, .vod-title, .module-poster-item-title, h3, h4"
                )
                if title_el:
                    title = title_el.get_text(" ", strip=True)

            # 跳過純文字導覽或沒有圖片也沒有有效標題的雜項連結
            if not title and not img:
                continue
            if not title:
                title = "未命名影片"

            seen.add(full_url)
            vod_list.append({
                "vod_id": full_url,
                "vod_name": title,
                "vod_pic": self._extract_pic(card, a),
                "vod_remarks": self._extract_remarks(card, a),
            })

        return vod_list

    # 1. 首頁分類、子分類篩選與推薦影片
    def homeContent(self, filter_flag):
        classes = [
            {"type_id": "20", "type_name": "电影"},
            {"type_id": "37", "type_name": "剧集"},
            {"type_id": "43", "type_name": "动漫"},
            {"type_id": "45", "type_name": "综艺"},
        ]
        filters = {
            "20": MOVIE_FILTERS,
            "37": SERIES_FILTERS,
        }
        soup = self._get_soup(self.site_url)
        return {
            "class": classes,
            "filters": filters,
            "list": self._parse_vod_cards(soup)[:30],
        }

    # 2. 分類列表
    def categoryContent(self, tid, pg, filter_flag, extend):
        target_tid = str((extend or {}).get("tid") or tid)
        page = str(pg or "1")

        candidates = (
            [
                f"{self.site_url}/vodtype/{target_tid}.html",
                f"{self.site_url}/vodshow/{target_tid}-----------.html",
            ]
            if page == "1"
            else [
                f"{self.site_url}/vodtype/{target_tid}-{page}.html",
                f"{self.site_url}/vodshow/{target_tid}---{page}--------.html",
            ]
        )

        vod_list = []
        for url in candidates:
            soup = self._get_soup(url)
            vod_list = self._parse_vod_cards(soup)
            if vod_list:
                break

        return {
            "list": vod_list,
            "page": int(page),
            "pagecount": 999 if vod_list else int(page),
            "limit": len(vod_list),
            "total": 9999 if vod_list else 0,
        }

    # 3. 詳情頁、元数据與多條播放線路
    def detailContent(self, ids):
        detail_url = ids[0]
        if not detail_url.startswith("http"):
            detail_url = urljoin(self.site_url, detail_url)

        soup = self._get_soup(detail_url)

        title_el = soup.select_one(".detail-info .detail-title") or soup.find("h1")
        remarks_el = title_el.select_one(".detail-remarks") if title_el else None
        vod_remarks = remarks_el.get_text(strip=True) if remarks_el else ""
        if remarks_el:
            remarks_el.extract()
        vod_name = title_el.get_text(strip=True) if title_el else "未知影片"

        meta_map = {}
        for span in soup.select(".detail-info .detail-meta span"):
            text = span.get_text(" ", strip=True)
            if "：" in text:
                k, v = text.split("：", 1)
                meta_map[k.strip()] = v.strip()

        desc_el = soup.select_one(".detail-info .detail-desc p:not(:empty)")
        vod_content = desc_el.get_text(" ", strip=True) if desc_el else ""

        play_from_list = []
        play_url_list = []

        tabs = soup.select(".play-source-section .source-tabs .source-tab-item")
        if tabs:
            for tab in tabs:
                source_name = tab.get_text(strip=True) or "默认线路"
                target_id = (tab.get("data-target") or "").strip()
                pane = soup.find(id=target_id) if target_id else None
                ep_items = []
                if pane:
                    for a in pane.select('a[href*="/vodplay/"]'):
                        ep_name = (a.get("title") or a.get_text(strip=True) or "正片").strip()
                        ep_url = urljoin(self.site_url, (a.get("href") or "").strip())
                        ep_items.append(f"{ep_name}${ep_url}")
                if ep_items:
                    play_from_list.append(source_name)
                    play_url_list.append("#".join(ep_items))
        else:
            ep_items = []
            for a in soup.select('a[href*="/vodplay/"]'):
                ep_name = (a.get("title") or a.get_text(strip=True) or "正片").strip()
                ep_url = urljoin(self.site_url, (a.get("href") or "").strip())
                ep_items.append(f"{ep_name}${ep_url}")
            if ep_items:
                play_from_list.append("默认线路")
                play_url_list.append("#".join(ep_items))

        return {
            "list": [{
                "vod_id": detail_url,
                "vod_name": vod_name,
                "vod_remarks": vod_remarks,
                "vod_area": meta_map.get("地区", ""),
                "vod_year": meta_map.get("年份", ""),
                "vod_director": meta_map.get("导演", ""),
                "vod_actor": meta_map.get("主演", ""),
                "vod_content": vod_content,
                "vod_play_from": "$$$".join(play_from_list),
                "vod_play_url": "$$$".join(play_url_list),
            }]
        }

    # 4. 搜尋
    def searchContent(self, key, quick, pg="1"):
        soup = self._get_soup(
            f"{self.site_url}/vodsearch/-------------.html",
            params={"wd": key, "page": pg},
        )
        return {"list": self._parse_vod_cards(soup)}

    # 5. 播放解析
    def playerContent(self, flag, id, vipFlags):
        target_url = id if id.startswith("http") else urljoin(self.site_url, id)

        if re.search(r"\.(?:m3u8|mp4)(?:\?|$)", target_url, re.I):
            return {
                "parse": 0,
                "playUrl": "",
                "url": target_url,
                "header": self.headers,
            }

        html = self._fetch_html(target_url)
        if not html:
            return {
                "parse": 1,
                "playUrl": "",
                "url": target_url,
                "header": self.headers,
            }

        # 嘗試解析 MacCMS 常見的 player_aaaa 物件
        m_player = re.search(r"var\s+player_aaaa\s*=\s*(\{.*?\})\s*</script>", html, re.S)
        if m_player:
            try:
                data = json.loads(m_player.group(1))
                play_url = (data.get("url") or "").replace("\\/", "/")
                if play_url.startswith("http") and re.search(r"\.(?:m3u8|mp4)", play_url, re.I):
                    return {
                        "parse": 0,
                        "playUrl": "",
                        "url": play_url,
                        "header": self.headers,
                    }
            except Exception:
                pass

        # 嘗試從播放頁腳本或原始碼中直接抓出 m3u8 / mp4
        m = re.search(r'(https?://[^\s\'"<>\\]+\.(?:m3u8|mp4)[^\s\'"<>\\]*)', html, re.I)
        if m:
            return {
                "parse": 0,
                "playUrl": "",
                "url": m.group(1).replace("\\/", "/"),
                "header": self.headers,
            }

        # 未直接找到直連時，交由播放器內建嗅探解析
        return {
            "parse": 1,
            "playUrl": "",
            "url": target_url,
            "header": self.headers,
        }

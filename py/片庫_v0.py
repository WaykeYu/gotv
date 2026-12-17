# -*- coding: utf-8 -*-
import re
from urllib.parse import urljoin
import requests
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
        }

    def _get_soup(self, url, params=None):
        resp = requests.get(url, headers=self.headers, params=params, timeout=10)
        resp.encoding = resp.apparent_encoding or "utf-8"
        return BeautifulSoup(resp.text, "html.parser")

    def _parse_vod_cards(self, soup):
        vod_list = []
        seen = set()
        for a in soup.select('a[href*="/voddetail/"]'):
            href = a.get("href", "").strip()
            if not href or href in seen:
                continue
            seen.add(href)

            title = (a.get("title") or a.get_text(" ", strip=True)).strip()
            if not title:
                continue

            img = a.find("img")
            pic = ""
            if img:
                pic = img.get("data-original") or img.get("data-src") or img.get("src") or ""

            vod_list.append({
                "vod_id": urljoin(self.site_url, href),
                "vod_name": title,
                "vod_pic": urljoin(self.site_url, pic) if pic else "",
                "vod_remarks": "",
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
        url = (
            f"{self.site_url}/vodtype/{target_tid}.html"
            if page == "1"
            else f"{self.site_url}/vodtype/{target_tid}-{page}.html"
        )
        soup = self._get_soup(url)
        vod_list = self._parse_vod_cards(soup)
        return {
            "list": vod_list,
            "page": int(page),
            "pagecount": 999,
            "limit": len(vod_list),
            "total": 9999,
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
                target_id = tab.get("data-target", "").strip()
                pane = soup.find(id=target_id) if target_id else None
                ep_items = []
                if pane:
                    for a in pane.select('a[href*="/vodplay/"]'):
                        ep_name = (a.get("title") or a.get_text(strip=True) or "正片").strip()
                        ep_url = urljoin(self.site_url, a.get("href", "").strip())
                        ep_items.append(f"{ep_name}${ep_url}")
                if ep_items:
                    play_from_list.append(source_name)
                    play_url_list.append("#".join(ep_items))
        else:
            ep_items = []
            for a in soup.select('a[href*="/vodplay/"]'):
                ep_name = (a.get("title") or a.get_text(strip=True) or "正片").strip()
                ep_url = urljoin(self.site_url, a.get("href", "").strip())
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

        # 若傳入的已是 m3u8 / mp4 直連
        if re.search(r"\.(?:m3u8|mp4)(?:\?|$)", target_url, re.I):
            return {
                "parse": 0,
                "playUrl": "",
                "url": target_url,
                "header": self.headers,
            }

        resp = requests.get(target_url, headers=self.headers, timeout=10)
        resp.encoding = resp.apparent_encoding or "utf-8"
        html = resp.text

        # 嘗試從播放頁腳本或原始碼中直接抓出 m3u8 / mp4
        m = re.search(r'(https?://[^\s\'"<>\\]+\.(?:m3u8|mp4)[^\s\'"<>\\]*)', html, re.I)
        if m:
            return {
                "parse": 0,
                "playUrl": "",
                "url": m.group(1).replace("\\/", "/"),
                "header": self.headers,
            }

        # 未直接找到直連時，交由 TVBox 內建嗅探解析
        return {
            "parse": 1,
            "playUrl": "",
            "url": target_url,
            "header": self.headers,
        }

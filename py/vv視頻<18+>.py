# -*- coding: utf-8 -*-
import re
import base64
import json
from urllib.parse import urljoin, quote
import requests
from bs4 import BeautifulSoup
from base.spider import Spider


class Spider(Spider):
    def __init__(self):
        super().__init__()
        self.base_url = "https://it3.it36zx.com:25118/video"
        self.api_base = "https://apissss.xn--d9u11dw2l41at78afwi.xn--fiqs8s"
        self.channel = "vvsp"
        self.api_urls = []
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/159.0.0.0 Safari/537.36"
            ),
            "Referer": self.base_url + "/",
            "Origin": "https://it3.it36zx.com:25118",
        }
        self.tab_map = [
            ("0", "首页"),
            ("1", "最新视频"),
            ("2", "热门"),
            ("3", "黑料"),
            ("4", "传媒"),
            ("5", "国产"),
            ("6", "日本AV"),
            ("7", "AV无码"),
            ("8", "欧美"),
            ("9", "动漫"),
            ("10", "三级"),
            ("11", "ai短剧"),
            ("12", "麻豆"),
            ("13", "AI换脸"),
            ("14", "探花"),
            ("15", "乱伦"),
            ("16", "自拍"),
            ("17", "强奸"),
            ("18", "中文字幕"),
        ]

    def getName(self):
        return "VV視頻<18+>"

    def init(self, extend=""):
        self.extend = extend
        self._extract_api_urls()

    def _decode_api_urls_from_html(self, html):
        m = re.search(
            r'atob\("([^"]+)"\)[\s\S]{0,200}?encode\("([^"]+)"\)',
            html,
        )
        if not m:
            return []
        b64_str, key_str = m.group(1), m.group(2)
        try:
            raw = base64.b64decode(b64_str)
            key = key_str.encode("utf-8")
            dec = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))
            urls = json.loads(dec.decode("utf-8"))
            return urls if isinstance(urls, list) else []
        except Exception as e:
            print(f"_decode_api_urls_from_html error: {e}")
            return []

    def _extract_api_urls(self):
        try:
            html = self._fetch_html(self.base_url)
            urls = self._decode_api_urls_from_html(html)
            if urls:
                self.api_urls = urls
        except Exception as e:
            print(f"_extract_api_urls error: {e}")

    def _fetch_html(self, url, params=None):
        resp = requests.get(url, headers=self.headers, params=params, timeout=15, verify=False)
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text

    def _fetch_json(self, url, params=None, method="GET", data=None):
        if method.upper() == "POST":
            resp = requests.post(url, headers=self.headers, params=params, json=data, timeout=15, verify=False)
        else:
            resp = requests.get(url, headers=self.headers, params=params, timeout=15, verify=False)
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.json()

    def _ts_to_m3u8_guess(self, ts_url):
        # 若抓到單一 .ts 片段，嘗試推導同目錄下的 .m3u8 播放清單位址
        m = re.match(r"^(https?://[^/]+/\d+/[^/]+/.+?/)([^/]+?)_\d+\.ts(?:\?.*)?$", ts_url)
        if m:
            prefix_dir, base_name = m.group(1), m.group(2)
            return f"{prefix_dir}{base_name}_720p.m3u8"
        return ts_url

    def homeContent(self, filter):
        if not self.api_urls:
            self._extract_api_urls()
        classes = [
            {"type_name": name, "type_id": tid}
            for tid, name in self.tab_map
        ]
        # TODO: 填入列表/推薦 API 路徑後即可抓出首頁影片
        return {"class": classes, "list": []}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() else 1
        videos = []
        # TODO: 依實際列表 API 網址、參數與回傳欄位修改
        return {
            "page": page,
            "pagecount": page + 1 if videos else page,
            "limit": 24,
            "total": 9999 if videos else 0,
            "list": videos,
        }

    def detailContent(self, array):
        vod_id = array[0]
        vod = {
            "vod_id": vod_id,
            "vod_name": str(vod_id),
            "vod_pic": "",
            "vod_remarks": "",
            "vod_content": "",
            "vod_play_from": "VV播放",
            "vod_play_url": "",
        }
        # TODO: 若 API 回傳 m3u8 或影片 ID，請在此組合真實播放網址
        play_url = self._ts_to_m3u8_guess(str(vod_id)) if str(vod_id).endswith(".ts") else str(vod_id)
        vod["vod_play_url"] = f"正片${play_url}"
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if str(pg).isdigit() else 1
        videos = []
        # TODO: 依實際搜尋 API 網址與參數修改
        return {"list": videos}

    def playerContent(self, flag, id, vipFlags):
        is_direct = bool(re.search(r"\.(m3u8|mp4|ts)(\?|$)", id, re.IGNORECASE))
        play_headers = dict(self.headers)
        play_headers["Referer"] = "https://ath.ath1yl8.com:51222/"
        play_headers["Origin"] = "https://ath.ath1yl8.com:51222"
        return {
            "parse": 0 if is_direct else 1,
            "playUrl": "",
            "url": id,
            "header": json.dumps(play_headers, ensure_ascii=False),
        }

    def localProxy(self, param):
        return None

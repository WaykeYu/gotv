# -*- coding: utf-8 -*-
import sys
import requests

sys.path.append("..")
from base.spider import Spider


class Spider(Spider):
    API_URL = "https://api.apibdzy.com/api.php/provide/vod"
    JX_PREFIX = "https://jx.jxbdzyw.com/m3u8/?url="
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    def getName(self):
        return "百度云资源"

    def init(self, extend=""):
        pass

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def _attach_jx_prefix(self, vod_play_url: str) -> str:
        """將 vod_play_url 中的每個播放網址自動加上解析前綴"""
        if not vod_play_url:
            return vod_play_url

        # 多組播放線路以 $$$ 分隔
        groups = vod_play_url.split("$$$")
        new_groups = []

        for group in groups:
            # 單組線路內多集以 # 分隔
            episodes = group.split("#")
            new_episodes = []
            for ep in episodes:
                if "$" in ep:
                    name, url = ep.split("$", 1)
                    url = url.strip()
                    if url.startswith("http") and not url.startswith(self.JX_PREFIX):
                        url = f"{self.JX_PREFIX}{url}"
                    new_episodes.append(f"{name}${url}")
                else:
                    new_episodes.append(ep)
            new_groups.append("#".join(new_episodes))

        return "$$$".join(new_groups)

    def _fetch_json(self, params: dict) -> dict:
        try:
            resp = requests.get(
                self.API_URL, params=params, headers=self.HEADERS, timeout=10
            )
            resp.raise_for_status()
            return resp.json()
        except Exception:
            return {}

    def homeContent(self, filter):
        data = self._fetch_json({"ac": "list"})
        classes = []
        for item in data.get("class", []):
            classes.append({
                "type_id": str(item.get("type_id", "")),
                "type_name": item.get("type_name", ""),
            })
        return {"class": classes}

    def homeVideoContent(self):
        data = self._fetch_json({"ac": "detail", "pg": 1})
        return {"list": data.get("list", [])}

    def categoryContent(self, tid, pg, filter, extend):
        data = self._fetch_json({"ac": "detail", "t": tid, "pg": pg})
        return {
            "list": data.get("list", []),
            "page": int(data.get("page", pg)),
            "pagecount": int(data.get("pagecount", 1)),
            "limit": int(data.get("limit", 20)),
            "total": int(data.get("total", 0)),
        }

    def detailContent(self, ids):
        ids_str = ",".join(str(i) for i in ids)
        data = self._fetch_json({"ac": "detail", "ids": ids_str})
        vod_list = data.get("list", [])

        for vod in vod_list:
            if "vod_play_url" in vod:
                vod["vod_play_url"] = self._attach_jx_prefix(vod["vod_play_url"])

        return {"list": vod_list}

    def searchContent(self, key, quick, pg="1"):
        data = self._fetch_json({"ac": "detail", "wd": key, "pg": pg})
        return {
            "list": data.get("list", []),
            "page": int(data.get("page", pg)),
            "pagecount": int(data.get("pagecount", 1)),
            "limit": int(data.get("limit", 20)),
            "total": int(data.get("total", 0)),
        }

    def playerContent(self, flag, id, vipFlags):
        # id 已在 detailContent 階段拼接好前綴，直接交給播放器
        return {
            "parse": 0,
            "playUrl": "",
            "url": id,
            "header": self.HEADERS,
        }

    def localProxy(self, param):
        return None

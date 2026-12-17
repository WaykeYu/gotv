# -*- coding: utf-8 -*-
import re
import base64
import json
from urllib.parse import urljoin, quote
import requests
from base.spider import Spider


class Spider(Spider):
    def __init__(self):
        super().__init__()
        self.base_url = "https://it3.it36zx.com:25118"
        self.api_base = "https://apissss.xn--d9u11dw2l41at78afwi.xn--fiqs8s"
        self.channel = "vvqddh"
        # 從 DevTools 取得的 Authorization Token（注意有過期時間 exp）
        self.token = (
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
            "eyJ1c2VySWQiOjU1NzUwMzE5LCJzaXRlSWQiOjgsInVzZXJuYW1lIjoiYzhjY2YzNWMzNzliNDE0OTg4YWZjYjE1ZTEzN2NhZTAiLCJuaWNrbmFtZSI6Iua4uOWuojczMzkxMzcwIiwidG9rZW5UeXBlIjoiYWNjZXNzIiwiZXhwIjoxNzk3NDY5NjU3fQ."
            "PUfd6sARpOnQrNAVID9ZAhf0vlaRwM9-ZdFlEtAVNek"
        )
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/159.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Origin": self.base_url,
            "Referer": self.base_url + "/",
            "Authorization": f"Bearer {self.token}",
        }
        # 分類對應：目前已確認 347 為你剛抓到的分類，其餘可依切換時的 typeId 補齊
        self.classes = [
            {"type_name": "已確認分類(347)", "type_id": "347"},
        ]

    def getName(self):
        return "VV視頻<18+>"

    def init(self, extend=""):
        self.extend = extend
        if extend and isinstance(extend, str) and extend.startswith("eyJ"):
            self.token = extend.strip()
            self.headers["Authorization"] = f"Bearer {self.token}"

    def _decrypt_data(self, b64_data, key_str):
        """解開 API 回傳的 URL-safe Base64 + XOR 加密 data"""
        if not b64_data or not key_str:
            return None
        try:
            # 補齊 Base64 padding 並處理 URL-safe 字元 (- / _)
            padded = b64_data + "=" * ((4 - len(b64_data) % 4) % 4)
            raw = base64.urlsafe_b64decode(padded)
            key = key_str.encode("utf-8")
            dec = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))
            text = dec.decode("utf-8", errors="ignore")
            return json.loads(text)
        except Exception as e:
            print(f"_decrypt_data error: {e}")
            return None

    def _api_get(self, path, params=None):
        url = urljoin(self.api_base + "/", path.lstrip("/"))
        resp = requests.get(url, headers=self.headers, params=params, timeout=15, verify=False)
        resp.encoding = "utf-8"
        j = resp.json()
        if isinstance(j, dict) and isinstance(j.get("data"), str) and j.get("key"):
            dec = self._decrypt_data(j["data"], j["key"])
            if dec is not None:
                return dec
        return j

    def _extract_video_list(self, payload):
        """從解密後的 JSON 物件中自動尋找影片陣列"""
        if isinstance(payload, list):
            return payload
        if not isinstance(payload, dict):
            return []
        for k in ["list", "records", "rows", "items", "videos", "data"]:
            val = payload.get(k)
            if isinstance(val, list):
                return val
            if isinstance(val, dict):
                nested = self._extract_video_list(val)
                if nested:
                    return nested
        return []

    def _to_vod(self, item):
        if not isinstance(item, dict):
            return None
        vod_id = str(
            item.get("id")
            or item.get("videoId")
            or item.get("vod_id")
            or ""
        )
        title = str(
            item.get("title")
            or item.get("name")
            or item.get("vod_name")
            or ""
        ).strip()
        if not vod_id or not title:
            return None

        pic = str(
            item.get("cover")
            or item.get("coverUrl")
            or item.get("pic")
            or item.get("vod_pic")
            or ""
        ).strip()
        remarks = str(
            item.get("duration")
            or item.get("durationText")
            or item.get("remarks")
            or item.get("categoryName")
            or ""
        ).strip()

        return {
            "vod_id": vod_id,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": remarks,
        }

    def homeContent(self, filter):
        videos = []
        try:
            res = self.categoryContent("347", "1", filter, {})
            videos = res.get("list", [])
        except Exception as e:
            print(f"homeContent error: {e}")
        return {"class": self.classes, "list": videos}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() else 1
        videos = []
        try:
            params = {
                "page": page,
                "limit": 20,
                "type": "cate",
                "typeId": str(tid),
                "channel": self.channel,
            }
            payload = self._api_get("/api/v2/home/public/video/list", params=params)
            items = self._extract_video_list(payload)
            for item in items:
                vod = self._to_vod(item)
                if vod:
                    videos.append(vod)
        except Exception as e:
            print(f"categoryContent error: {e}")

        return {
            "page": page,
            "pagecount": page + 1 if len(videos) >= 20 else page,
            "limit": 20,
            "total": 9999 if videos else 0,
            "list": videos,
        }

    def detailContent(self, array):
        vod_id = str(array[0])
        vod = {
            "vod_id": vod_id,
            "vod_name": vod_id,
            "vod_pic": "",
            "vod_remarks": "",
            "vod_content": "",
            "vod_play_from": "VV播放",
            "vod_play_url": "",
        }
        try:
            # TODO: 依實際詳情/播放 API 路徑調整，以下為常見猜測路徑
            payload = self._api_get(
                "/api/v2/home/public/video/detail",
                params={"id": vod_id, "channel": self.channel},
            )
            if isinstance(payload, dict):
                vod["vod_name"] = str(payload.get("title") or payload.get("name") or vod_id)
                vod["vod_pic"] = str(payload.get("cover") or payload.get("coverUrl") or "")
                vod["vod_content"] = str(payload.get("description") or payload.get("content") or "")
                play_url = (
                    payload.get("playUrl")
                    or payload.get("videoUrl")
                    or payload.get("m3u8")
                    or payload.get("url")
                    or vod_id
                )
                vod["vod_play_url"] = f"正片${play_url}"
            else:
                vod["vod_play_url"] = f"正片${vod_id}"
        except Exception as e:
            print(f"detailContent error: {e}")
            vod["vod_play_url"] = f"正片${vod_id}"

        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if str(pg).isdigit() else 1
        videos = []
        try:
            params = {
                "page": page,
                "limit": 20,
                "keyword": key,
                "channel": self.channel,
            }
            payload = self._api_get("/api/v2/home/public/video/list", params=params)
            for item in self._extract_video_list(payload):
                vod = self._to_vod(item)
                if vod:
                    videos.append(vod)
        except Exception as e:
            print(f"searchContent error: {e}")

        return {"list": videos}

    def playerContent(self, flag, id, vipFlags):
        is_direct = bool(re.search(r"\.(m3u8|mp4|ts)(\?|$)", id, re.IGNORECASE))
        play_headers = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": "https://ath.ath1yl8.com:51222/",
            "Origin": "https://ath.ath1yl8.com:51222",
        }
        return {
            "parse": 0 if is_direct else 1,
            "playUrl": "",
            "url": id,
            "header": json.dumps(play_headers, ensure_ascii=False),
        }

    def localProxy(self, param):
        return None

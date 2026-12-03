# -*- coding: utf-8 -*-
import json
import sys
from urllib.parse import urlencode
import requests

sys.path.append("..")
try:
    from base.spider import Spider
except ImportError:
    class Spider:
        def init(self, extend=""):
            pass
        def homeContent(self, filter):
            return {}
        def homeVideoContent(self):
            return {}
        def categoryContent(self, tid, pg, filter, extend):
            return {}
        def detailContent(self, ids):
            return {}
        def searchContent(self, key, quick, pg="1"):
            return {}
        def playerContent(self, flag, id, vipFlags):
            return {}


class Spider(Spider):
    DEFAULT_API = "https://api.apibdzy.com/api.php/provide/vod"
    DEFAULT_PLAY_PREFIX = "https://jx.jxbdzyw.com/m3u8/?url="

    def init(self, extend=""):
        self.api_url = self.DEFAULT_API
        self.play_prefix = self.DEFAULT_PLAY_PREFIX

        if extend:
            try:
                ext_data = json.loads(extend) if isinstance(extend, str) else extend
                if isinstance(ext_data, dict):
                    self.api_url = (ext_data.get("url") or ext_data.get("api") or self.DEFAULT_API).strip()
                    if "playUrl" in ext_data and ext_data["playUrl"] is not None:
                        self.play_prefix = str(ext_data["playUrl"]).strip()
                elif isinstance(ext_data, str) and ext_data.startswith("http"):
                    self.api_url = ext_data.strip()
            except Exception:
                if isinstance(extend, str) and extend.strip().startswith("http"):
                    self.api_url = extend.strip()

        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
        }

    def _fetch_json(self, params: dict) -> dict:
        try:
            resp = requests.get(self.api_url, params=params, headers=self.headers, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _prepend_url(self, raw_url: str) -> str:
        u = (raw_url or "").strip()
        if not u:
            return u
        if self.play_prefix and not u.startswith(self.play_prefix):
            return f"{self.play_prefix}{u}"
        return u

    def _wrap_play_urls(self, vod_play_from: str, vod_play_url: str):
        """
        CMS 常見格式：
        vod_play_from: "dbm3u8$$$dbyun"
        vod_play_url:  "第1集$https://...m3u8#第2集$https://...m3u8$$$第1集$https://..."
        """
        flags_raw = (vod_play_from or "").split("$$$")
        groups_raw = (vod_play_url or "").split("$$$")

        out_flags = []
        out_groups = []

        for idx, group in enumerate(groups_raw):
            flag = flags_raw[idx].strip() if idx < len(flags_raw) and flags_raw[idx].strip() else f"线路{idx + 1}"
            episodes = []
            for ep in group.split("#"):
                ep = ep.strip()
                if not ep:
                    continue
                if "$" in ep:
                    ep_name, ep_url = ep.split("$", 1)
                    ep_name = ep_name.strip() or "播放"
                    ep_url = self._prepend_url(ep_url)
                    episodes.append(f"{ep_name}${ep_url}")
                else:
                    episodes.append(self._prepend_url(ep))

            if episodes:
                out_flags.append(flag)
                out_groups.append("#".join(episodes))

        return "$$$".join(out_flags), "$$$".join(out_groups)

    def homeContent(self, filter):
        data = self._fetch_json({"ac": "list"})
        classes = []
        for item in data.get("class", []) or []:
            type_id = item.get("type_id")
            type_name = item.get("type_name")
            if type_id is not None and type_name:
                classes.append({
                    "type_id": str(type_id),
                    "type_name": str(type_name),
                })

        videos = []
        for item in (data.get("list", []) or [])[:20]:
            videos.append({
                "vod_id": str(item.get("vod_id", "")),
                "vod_name": str(item.get("vod_name", "")),
                "vod_pic": str(item.get("vod_pic", "")),
                "vod_remarks": str(item.get("vod_remarks") or item.get("vod_year") or ""),
            })

        return {
            "class": classes,
            "list": videos,
        }

    def homeVideoContent(self):
        data = self._fetch_json({"ac": "videolist", "pg": 1})
        videos = []
        for item in (data.get("list", []) or [])[:20]:
            videos.append({
                "vod_id": str(item.get("vod_id", "")),
                "vod_name": str(item.get("vod_name", "")),
                "vod_pic": str(item.get("vod_pic", "")),
                "vod_remarks": str(item.get("vod_remarks") or item.get("vod_year") or ""),
            })
        return {"list": videos}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() else 1
        params = {
            "ac": "videolist",
            "t": tid,
            "pg": page,
        }
        data = self._fetch_json(params)
        videos = []
        for item in data.get("list", []) or []:
            videos.append({
                "vod_id": str(item.get("vod_id", "")),
                "vod_name": str(item.get("vod_name", "")),
                "vod_pic": str(item.get("vod_pic", "")),
                "vod_remarks": str(item.get("vod_remarks") or item.get("vod_year") or ""),
            })

        total_pages = data.get("pagecount")
        try:
            pagecount = int(total_pages) if total_pages is not None else page
        except Exception:
            pagecount = page

        return {
            "page": page,
            "pagecount": pagecount,
            "limit": int(data.get("limit") or 20),
            "total": int(data.get("total") or len(videos)),
            "list": videos,
        }

    def detailContent(self, ids):
        vod_id = ids[0] if isinstance(ids, list) and ids else str(ids)
        data = self._fetch_json({"ac": "detail", "ids": vod_id})
        items = data.get("list", []) or []
        if not items:
            return {"list": []}

        info = items[0]
        play_from, play_url = self._wrap_play_urls(
            info.get("vod_play_from", ""),
            info.get("vod_play_url", ""),
        )

        vod = {
            "vod_id": str(info.get("vod_id", vod_id)),
            "vod_name": str(info.get("vod_name", "")),
            "vod_pic": str(info.get("vod_pic", "")),
            "type_name": str(info.get("type_name", "")),
            "vod_year": str(info.get("vod_year", "")),
            "vod_area": str(info.get("vod_area", "")),
            "vod_remarks": str(info.get("vod_remarks", "")),
            "vod_actor": str(info.get("vod_actor", "")),
            "vod_director": str(info.get("vod_director", "")),
            "vod_content": str(info.get("vod_content", "")),
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if str(pg).isdigit() else 1
        data = self._fetch_json({"ac": "videolist", "wd": key, "pg": page})
        videos = []
        for item in data.get("list", []) or []:
            videos.append({
                "vod_id": str(item.get("vod_id", "")),
                "vod_name": str(item.get("vod_name", "")),
                "vod_pic": str(item.get("vod_pic", "")),
                "vod_remarks": str(item.get("vod_remarks") or item.get("vod_year") or ""),
            })
        return {
            "page": page,
            "list": videos,
        }

    def playerContent(self, flag, id, vipFlags):
        final_url = self._prepend_url(id)
        return {
            "parse": 0,
            "playUrl": "",
            "url": final_url,
            "header": self.headers,
        }

# -*- coding: utf-8 -*-
import re
import base64
import json
from urllib.parse import urljoin, quote, unquote
import requests
import urllib3
from base.spider import Spider

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class Spider(Spider):
    def __init__(self):
        super().__init__()
        self.base_url = "https://it3.it36zx.com:25118"
        self.api_base = "https://apissss.xn--d9u11dw2l41at78afwi.xn--fiqs8s"
        self.m338_base = "https://m338.xn--d9u11dw2l41at78afwi.xn--fiqs8s"
        self.channel = "vvqddh"
        self.cdn_id = "22"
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
            "sec-ch-ua": '"Google Chrome";v="159", "Not/A)Brand";v="8", "Chromium";v="159"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": self.base_url,
            "Referer": self.base_url + "/",
            "Authorization": f"Bearer {self.token}",
        }
        self.classes = [
            {"type_name": "首页", "type_id": "cate:347"},
            {"type_name": "最新视频", "type_id": "cate:358"},
            {"type_name": "热门", "type_id": "cate:341"},
            {"type_name": "黑料", "type_id": "cate:267"},
            {"type_name": "传媒", "type_id": "cate:264"},
            {"type_name": "国产", "type_id": "cate:343"},
            {"type_name": "日本AV", "type_id": "cate:263"},
            {"type_name": "AV无码", "type_id": "label:146"},
            {"type_name": "欧美", "type_id": "label:121"},
            {"type_name": "动漫", "type_id": "label:133"},
            {"type_name": "三级", "type_id": "label:144"},
            {"type_name": "ai短剧", "type_id": "label:143"},
            {"type_name": "麻豆", "type_id": "cate:347"},
            {"type_name": "AI换脸", "type_id": "cate:342"},
            {"type_name": "探花", "type_id": "cate:358"},
            {"type_name": "乱伦", "type_id": "cate:341"},
            {"type_name": "自拍", "type_id": "cate:267"},
            {"type_name": "强奸", "type_id": "cate:264"},
            {"type_name": "中文字幕", "type_id": "cate:343"},
        ]

    def getName(self):
        return "VV視頻<18+>"

    def init(self, extend=""):
        self.extend = extend
        if extend and isinstance(extend, str) and extend.startswith("eyJ"):
            self.token = extend.strip()
            self.headers["Authorization"] = f"Bearer {self.token}"

    def _decrypt_data(self, b64_data, key_str):
        if not b64_data or not key_str:
            return None
        try:
            padded = b64_data + "=" * ((4 - len(b64_data) % 4) % 4)
            raw = base64.urlsafe_b64decode(padded)
            key = key_str.encode("utf-8")
            dec = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw))
            text = dec.decode("utf-8", errors="ignore")
            try:
                return json.loads(text)
            except Exception:
                return text
        except Exception as e:
            print(f"_decrypt_data error: {e}")
            return None

    def _request_parse(self, base_host, path, params=None):
        url = urljoin(base_host.rstrip("/") + "/", path.lstrip("/"))
        resp = requests.get(
            url, headers=self.headers, params=params, timeout=15, verify=False
        )
        resp.encoding = "utf-8"
        raw_text = resp.text.strip()
        if raw_text.startswith("#EXTM3U"):
            return {"m3u8_content": raw_text, "m3u8_url": url}
        try:
            j = resp.json()
        except Exception:
            return {"raw": raw_text, "url": url}

        if isinstance(j, dict) and isinstance(j.get("data"), str) and j.get("key"):
            dec = self._decrypt_data(j["data"], j["key"])
            if dec is not None:
                return dec
        return j

    def _api_get(self, path, params=None):
        return self._request_parse(self.api_base, path, params=params)

    def _extract_video_list(self, payload):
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
        play_key = (
            item.get("playKey")
            or item.get("m3u8Key")
            or item.get("hlsKey")
            or item.get("playToken")
            or item.get("playUrl")
            or item.get("videoUrl")
            or item.get("m3u8")
            or ""
        )
        base_id = str(
            item.get("id")
            or item.get("videoId")
            or item.get("vod_id")
            or ""
        ).strip()
        title = str(
            item.get("title")
            or item.get("name")
            or item.get("vod_name")
            or ""
        ).strip()
        if not (base_id or play_key) or not title:
            return None

        vod_id = f"{base_id}||{play_key}" if play_key else base_id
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

    def _ts_to_m3u8_candidates(self, ts_url):
        """依 .ts 路徑推導同目錄可能的 .m3u8 候選位址"""
        candidates = []
        m_res = re.match(
            r"^(https?://[^/]+/\d+/[^/]+/.+?/)([^/]+?_)(\d+p)_\d+\.ts(?:\?.*)?$",
            ts_url,
        )
        if m_res:
            prefix, base_name, res = m_res.group(1), m_res.group(2), m_res.group(3)
            candidates.append(f"{prefix}{base_name}{res}.m3u8")
            candidates.append(f"{prefix}{base_name.rstrip('_')}.m3u8")
            return candidates

        m_base = re.match(
            r"^(https?://[^/]+/\d+/[^/]+/.+?/)([^/]+?)_\d+\.ts(?:\?.*)?$",
            ts_url,
        )
        if m_base:
            prefix, base_name = m_base.group(1), m_base.group(2)
            candidates.append(f"{prefix}{base_name}.m3u8")
        return candidates

    def _rewrite_m3u8(self, m3u8_text, base_url):
        lines = []
        for raw_line in m3u8_text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("#"):
                # 若 #EXT-X-KEY 內有相對 URI 也一併補全
                def _repl_uri(m):
                    u = m.group(1).strip('"')
                    if not u.startswith("http"):
                        u = urljoin(base_url, u.lstrip("/"))
                    return f'URI="{u}"'

                lines.append(re.sub(r'URI=("[^"]+"|[^\s,]+)', _repl_uri, line))
            elif line.startswith("http://") or line.startswith("https://"):
                lines.append(line)
            else:
                lines.append(urljoin(base_url, line.lstrip("/")))
        return "\n".join(lines) + "\n"

    def _build_proxy_url(self, play_source):
        encoded = quote(str(play_source or "").strip(), safe="")
        # 透過 Spider 內建代理介面轉發播放清單，避免 data: URI 與防盜限制
        return f"proxy://do=vv_m3u8&src={encoded}"

    def homeContent(self, filter):
        videos = []
        try:
            res = self.categoryContent("cate:347", "1", filter, {})
            videos = res.get("list", [])
        except Exception as e:
            print(f"homeContent error: {e}")
        return {"class": self.classes, "list": videos}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() else 1
        raw_tid = str(tid)
        if ":" in raw_tid:
            req_type, type_id = raw_tid.split(":", 1)
        else:
            req_type, type_id = "cate", raw_tid

        videos = []
        try:
            params = {
                "page": page,
                "limit": 20,
                "type": req_type,
                "typeId": type_id,
                "channel": self.channel,
            }
            payload = self._api_get("/api/v2/home/public/video/list", params=params)
            for item in self._extract_video_list(payload):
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
        raw_id = str(array[0])
        if "||" in raw_id:
            vod_id, embedded_key = raw_id.split("||", 1)
        else:
            vod_id, embedded_key = raw_id, ""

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
            play_source = embedded_key
            if not play_source:
                for path in [
                    "/api/v2/home/public/video/detail",
                    "/api/v2/home/public/video/long/detail",
                ]:
                    try:
                        info = self._api_get(
                            path, params={"id": vod_id, "channel": self.channel}
                        )
                        if isinstance(info, dict):
                            vod["vod_name"] = str(
                                info.get("title") or info.get("name") or vod_id
                            )
                            vod["vod_pic"] = str(
                                info.get("cover") or info.get("coverUrl") or ""
                            )
                            desc_raw = str(
                                info.get("description") or info.get("content") or ""
                            )
                            vod["vod_content"] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", desc_raw)).strip()
                            candidate = (
                                info.get("playKey")
                                or info.get("m3u8Key")
                                or info.get("hlsKey")
                                or info.get("playUrl")
                                or info.get("videoUrl")
                                or info.get("m3u8")
                                or info.get("url")
                            )
                            if candidate:
                                play_source = str(candidate)
                                break
                    except Exception:
                        continue

            play_url = self._build_proxy_url(play_source or vod_id)
            vod["vod_play_url"] = f"正片${play_url}"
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
        is_direct = bool(
            id.startswith("proxy://")
            or re.search(r"\.(m3u8|mp4|ts)(\?|$)", id, re.IGNORECASE)
        )
        play_headers = {
            "User-Agent": self.headers["User-Agent"],
            "sec-ch-ua": self.headers["sec-ch-ua"],
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "Referer": self.base_url + "/",
            "Origin": self.base_url,
        }
        return {
            "parse": 0 if is_direct else 1,
            "playUrl": "",
            "url": id,
            "header": json.dumps(play_headers, ensure_ascii=False),
        }

    def localProxy(self, param):
        src = unquote(str(param.get("src") or "")).strip()
        if not src:
            return [404, "text/plain; charset=utf-8", "missing src"]

        m3u8_text = ""
        base_ref = "https://ww988.sseyy2.uno/encryption-ts/m3u8_video/go/"

        if src.startswith("http") and ".m3u8" in src:
            base_ref = src.rsplit("/", 1)[0] + "/"
            resp = requests.get(src, headers=self.headers, timeout=15, verify=False)
            resp.encoding = "utf-8"
            m3u8_text = resp.text
        elif src.endswith(".ts"):
            for cand in self._ts_to_m3u8_candidates(src):
                try:
                    resp = requests.get(cand, headers=self.headers, timeout=10, verify=False)
                    if resp.status_code == 200 and "#EXTM3U" in resp.text:
                        base_ref = cand.rsplit("/", 1)[0] + "/"
                        m3u8_text = resp.text
                        break
                except Exception:
                    continue
        else:
            hls_path = f"/api/v2/home/public/video/long/hls/m3u8/{src}"
            payload = self._request_parse(
                self.m338_base, hls_path, params={"cdnId": self.cdn_id}
            )
            if isinstance(payload, dict):
                if payload.get("m3u8_content"):
                    m3u8_text = payload["m3u8_content"]
                else:
                    for k in [
                        "playUrl", "videoUrl", "m3u8", "m3u8Url",
                        "hlsUrl", "url", "m3u8_url", "streamUrl", "link"
                    ]:
                        v = payload.get(k)
                        if isinstance(v, str) and v.strip():
                            if v.strip().startswith("http"):
                                base_ref = v.strip().rsplit("/", 1)[0] + "/"
                                r2 = requests.get(
                                    v.strip(), headers=self.headers, timeout=15, verify=False
                                )
                                r2.encoding = "utf-8"
                                m3u8_text = r2.text
                                break
                            if "#EXTM3U" in v:
                                m3u8_text = v
                                break
            elif isinstance(payload, str) and "#EXTM3U" in payload:
                m3u8_text = payload

        if m3u8_text and "#EXTM3U" in m3u8_text:
            rewritten = self._rewrite_m3u8(m3u8_text, base_ref)
            return [200, "application/vnd.apple.mpegurl; charset=utf-8", rewritten]

        return [404, "text/plain; charset=utf-8", "m3u8 not found"]

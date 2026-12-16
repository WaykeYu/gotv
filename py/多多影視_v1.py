# -*- coding: utf-8 -*-
# ============================================================
#  遮天九秘 · TVBox爬虫脚本（优化版）
#  目标站: 布布追剧 API（接入多多追剧线路合集，见 SITE_HOSTS）
#  注入九秘: 临, 兵, 斗, 者, 皆, 阵, 前
#  解码: 纯Python重建WASM签名（SHA-256 of finger/.../v=1）
# ============================================================
import hashlib
import html as html_module
import os
import re
import threading
import time
from urllib.parse import urlparse

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider:
        pass

try:
    import requests
except ImportError:
    requests = None

# ============================================================
#  WASM解码参数（逆向所得常量）
# ============================================================
DECODE_FINGER = "WF-2c064bc5b3400788f31b848849bc3a60f835423ba2dfe69d7ea93974c216e4f2"
DECODE_ID = "com.web.player"
DECODE_SK = "WEB-50a8e9c84a1dc05669a692ded99a2dac46527229e607a7be15db88dbc59059d1"

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
)

API_HEADERS = {
    "Accept": "application/json",
    "X-Client": "8f3d2a1c7b6e5d4c9a0b1f2e3d4c5b6a",
    "web-sign": "ddtvf65f3a83d6d9ad6f",
    "User-Agent": DEFAULT_UA,
}

SITE_HOSTS = [
    "https://323433ssdfd.top",
    "https://duoduosdf12223234334.top",
    "https://xds2435u23422342342u.top",
    "https://dduotv01.top",
]

FALLBACK_CLASSES = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "剧集"},
    {"type_id": "3", "type_name": "动漫"},
    {"type_id": "4", "type_name": "综艺"},
]

CATE_NAME = {c["type_id"]: c["type_name"] for c in FALLBACK_CLASSES}


class Spider(BaseSpider):
    def __init__(self):
        super().__init__()
        self.hosts = list(SITE_HOSTS)
        self.host = self.hosts[0]
        self.headers = dict(API_HEADERS)
        self.session = None
        if requests is not None and hasattr(requests, "Session"):
            self.session = requests.Session()
            self.session.headers.update(self.headers)
        self.cache = {}
        self._home_cache = {"ts": 0.0, "data": None}
        self._lock = threading.Lock()

    # ---------- 基础 ----------
    def init(self, extend):
        pass

    def getName(self):
        return "BuBuZhuiJu"

    def isVideoFormat(self, url):
        if not url:
            return False
        clean = url.split("?", 1)[0].lower()
        return clean.endswith((".m3u8", ".mp4"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        if self.session is not None:
            try:
                self.session.close()
            except Exception:
                pass
            self.session = None

    def localProxy(self, param):
        return None

    # ---------- 请求与格式化辅助 ----------
    def _http_get(self, url, params=None, timeout=15):
        if self.session is not None:
            return self.session.get(url, params=params, timeout=timeout)
        if requests is not None and hasattr(requests, "get"):
            return requests.get(url, params=params, headers=self.headers, timeout=timeout)
        raise RuntimeError("requests 库不可用，无法请求")

    def _http_post(self, url, data=None, extra_headers=None, timeout=20):
        merged = dict(self.headers)
        if extra_headers:
            merged.update(extra_headers)
        if self.session is not None:
            return self.session.post(url, data=data, headers=merged, timeout=timeout)
        if requests is not None and hasattr(requests, "post"):
            return requests.post(url, data=data, headers=merged, timeout=timeout)
        raise RuntimeError("requests 库不可用，无法请求")

    def _get_json(self, path, params=None):
        last_err = None
        with self._lock:
            ordered_hosts = [self.host] + [h for h in self.hosts if h != self.host]

        for h in ordered_hosts:
            try:
                resp = self._http_get(h + path, params=params, timeout=15)
                if resp.status_code != 200:
                    raise RuntimeError(f"http-status-{resp.status_code}")
                data = resp.json()
                if not isinstance(data, dict):
                    raise RuntimeError("bad-json")
                with self._lock:
                    self.host = h
                return data
            except Exception as e:
                last_err = e

        raise last_err if last_err else RuntimeError("no-host")

    @staticmethod
    def _clean_text(raw):
        if not raw:
            return ""
        text = re.sub(r"<[^>]+>", "", str(raw))
        text = html_module.unescape(text)
        return re.sub(r"\s+", " ", text).strip()

    def _fix_pic(self, url):
        if not url:
            return ""
        url = str(url).strip()
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("/"):
            with self._lock:
                host = self.host
            return host + url
        return url

    def _format_vod_item(self, item):
        vid = item.get("vod_id")
        if vid is None:
            return None
        vid_str = str(vid).strip()
        if not vid_str or vid_str.lower() == "none":
            return None
        return {
            "vod_id": vid_str,
            "vod_name": self._clean_text(item.get("vod_name")) or "未知片名",
            "vod_pic": self._fix_pic(item.get("vod_pic")),
            "vod_remarks": self._clean_text(item.get("vod_remarks")),
        }

    def _fetch_home_payload(self, ttl=60.0):
        now = time.monotonic()
        with self._lock:
            cached = self._home_cache["data"]
            if cached is not None and (now - self._home_cache["ts"]) < ttl:
                return cached
        payload = self._get_json("/api.php/web/index/home")
        with self._lock:
            self._home_cache = {"ts": time.monotonic(), "data": payload}
        return payload

    def _collect_home_videos(self, data):
        videos = []
        seen = set()
        sources = []
        for cat in data.get("categories") or []:
            if isinstance(cat, dict):
                sources.extend(cat.get("videos") or [])
        sources.extend(data.get("recommend") or [])

        for raw_item in sources:
            if not isinstance(raw_item, dict):
                continue
            formatted = self._format_vod_item(raw_item)
            if formatted and formatted["vod_id"] not in seen:
                seen.add(formatted["vod_id"])
                videos.append(formatted)
        return videos

    # ---------- 解码 ----------
    def _ref_host(self, url):
        try:
            if url:
                pr = urlparse(url)
                if pr.scheme and pr.netloc:
                    return f"{pr.scheme}://{pr.netloc}"
        except Exception:
            pass
        with self._lock:
            return self.host

    @staticmethod
    def _varint(n):
        out = bytearray()
        while True:
            b = n & 0x7F
            n >>= 7
            if n:
                out.append(b | 0x80)
            else:
                out.append(b)
                return bytes(out)

    @classmethod
    def _bytes_field(cls, num, data):
        return bytes([(num << 3) | 2]) + cls._varint(len(data)) + data

    @classmethod
    def _varint_field(cls, num, val):
        return bytes([(num << 3) | 0]) + cls._varint(val)

    def _build_decode_request(self, url, flag, now=None, nonce_hex=None):
        if now is None:
            now = int(time.time() * 1000)
        if nonce_hex is None:
            nonce_hex = os.urandom(16).hex()
        sign_src = (
            f"finger={DECODE_FINGER}&id={DECODE_ID}&nonce={nonce_hex}"
            f"&sk={DECODE_SK}&time={now}&v=1"
        )
        sign = hashlib.sha256(sign_src.encode("utf-8")).hexdigest().upper()

        buf = bytearray()
        buf += self._bytes_field(1, str(url).encode("utf-8"))
        buf += self._bytes_field(2, str(flag).encode("utf-8"))
        buf += self._varint_field(3, now)
        buf += self._bytes_field(4, nonce_hex.encode("utf-8"))
        buf += self._bytes_field(5, sign.encode("utf-8"))
        buf += self._bytes_field(6, DECODE_ID.encode("utf-8"))
        buf += self._varint_field(7, 1)
        return bytes(buf)

    @staticmethod
    def _read_varint(data, idx):
        val = 0
        shift = 0
        n = len(data)
        while idx < n:
            b = data[idx]
            idx += 1
            val |= (b & 0x7F) << shift
            if not (b & 0x80):
                return val, idx
            shift += 7
        raise ValueError("truncated varint")

    def _parse_proto(self, data):
        i = 0
        n = len(data)
        fields = {}
        while i < n:
            tag = data[i]
            i += 1
            wt = tag & 0x07
            fno = tag >> 3
            try:
                if wt == 2:
                    ln, i = self._read_varint(data, i)
                    if ln < 0 or i + ln > n:
                        break
                    fields[fno] = data[i:i + ln]
                    i += ln
                elif wt == 0:
                    val, i = self._read_varint(data, i)
                    fields[fno] = val
                else:
                    break
            except ValueError:
                break
        return fields

    def decode_url(self, code, flag):
        key = (str(code), str(flag))
        with self._lock:
            if key in self.cache:
                return self.cache[key]
            ordered_hosts = [self.host] + [h for h in self.hosts if h != self.host]

        body = self._build_decode_request(code, flag)
        last_msg = None

        for h in ordered_hosts:
            try:
                resp = self._http_post(
                    h + "/api.php/web/decode/url",
                    data=body,
                    extra_headers={"Content-Type": "application/x-protobuf"},
                    timeout=20,
                )
                if resp.status_code != 200:
                    raise RuntimeError(f"http-status-{resp.status_code}")

                fields = self._parse_proto(resp.content)
                for val in fields.values():
                    if isinstance(val, bytes) and b"http" in val:
                        idx = val.index(b"http")
                        play_url = val[idx:].decode("utf-8", "replace").rstrip("\x00").strip()
                        if play_url:
                            with self._lock:
                                self.host = h
                                self.cache[key] = play_url
                            return play_url

                err_bytes = fields.get(2) if isinstance(fields.get(2), bytes) else fields.get(3)
                if isinstance(err_bytes, bytes) and err_bytes:
                    last_msg = err_bytes.decode("utf-8", "replace").strip()
            except Exception as e:
                last_msg = str(e)

        if last_msg:
            print(f"[解码失败] {last_msg}")
        return ""

    # ---------- 首页 ----------
    def homeContent(self, filter):
        try:
            d = self._fetch_home_payload()
            data = d.get("data") or {}
            cats = []
            for c in data.get("categories") or []:
                if isinstance(c, dict) and c.get("type_id") is not None and c.get("type_name"):
                    cats.append({
                        "type_id": str(c.get("type_id")),
                        "type_name": self._clean_text(c.get("type_name")),
                    })
            if not cats:
                cats = list(FALLBACK_CLASSES)
            videos = self._collect_home_videos(data)
            return {"class": cats, "list": videos, "filters": {}, "page": 1}
        except Exception as e:
            print(f"[临字秘] homeContent治愈: {e}")
            return {"class": list(FALLBACK_CLASSES), "list": [], "filters": {}, "page": 1}

    def homeVideoContent(self):
        try:
            d = self._fetch_home_payload()
            data = d.get("data") or {}
            return {"list": self._collect_home_videos(data), "page": 1}
        except Exception as e:
            print(f"[前字秘] homeVideoContent治愈: {e}")
            return {"list": []}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1

        try:
            params = {"page": page, "sort": "hits"}
            tname = CATE_NAME.get(str(tid))
            if tname:
                params["type_name"] = tname

            d = self._get_json("/api.php/web/filter/vod", params=params)
            items = d.get("data") or []
            videos = []
            for it in items:
                if isinstance(it, dict):
                    formatted = self._format_vod_item(it)
                    if formatted:
                        videos.append(formatted)

            has_more = len(items) >= 18
            limit = 24
            total = page * limit if has_more else (page - 1) * limit + len(items)
            return {
                "list": videos,
                "page": page,
                "pagecount": page + 1 if has_more else page,
                "limit": limit,
                "total": total,
            }
        except Exception as e:
            print(f"[者字秘] categoryContent治愈: {e}")
            return {"list": [], "page": page, "pagecount": 1, "limit": 0, "total": 0}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        try:
            raw_id = str(ids[0]).strip() if ids and ids[0] is not None else "1"
            if raw_id.startswith("http"):
                m = re.search(r"/(\d+)\.html", raw_id)
                if m:
                    raw_id = m.group(1)

            d = self._get_json("/api.php/web/vod/get_detail", params={"vod_id": raw_id})
            items = d.get("data") or []
            if not items or not isinstance(items[0], dict):
                return {"list": []}
            return {"list": [self._parse_detail(items[0])]}
        except Exception as e:
            print(f"[兵字秘] detailContent治愈: {e}")
            return {"list": []}

    def _parse_detail(self, item):
        return {
            "vod_id": str(item.get("vod_id") or ""),
            "vod_name": self._clean_text(item.get("vod_name")),
            "vod_pic": self._fix_pic(item.get("vod_pic")),
            "vod_remarks": self._clean_text(item.get("vod_remarks")),
            "vod_content": self._clean_text(item.get("vod_content")),
            "vod_year": str(item.get("vod_year") or ""),
            "vod_actor": self._clean_text(item.get("vod_actor")),
            "vod_director": self._clean_text(item.get("vod_director")),
            "vod_area": self._clean_text(item.get("vod_area")),
            "vod_play_from": str(item.get("vod_play_from") or ""),
            "vod_play_url": str(item.get("vod_play_url") or ""),
        }

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        try:
            if not id:
                return {"parse": 0, "url": "", "header": {}}
            m3u8 = self.decode_url(id, flag)
            if not m3u8:
                return {"parse": 0, "url": id, "header": {}}
            hdrs = {"User-Agent": self.headers["User-Agent"]}
            if m3u8.startswith("http"):
                hdrs["Referer"] = self._ref_host(m3u8)
            return {"parse": 0, "url": m3u8, "header": hdrs}
        except Exception as e:
            print(f"[斗字秘] playerContent治愈: {e}")
            return {"parse": 0, "url": id, "header": {}}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1

        try:
            d = self._get_json("/api.php/web/search/index", params={"wd": key, "page": page})
            items = d.get("data") or []
            videos = []
            for it in items:
                if isinstance(it, dict):
                    formatted = self._format_vod_item(it)
                    if formatted:
                        videos.append(formatted)
            return self._normalize_page({"list": videos, "page": page}, page)
        except Exception as e:
            print(f"[皆字秘] searchContent治愈: {e}")
            return self._normalize_page({"list": [], "page": page}, page)

    def _normalize_page(self, data, pg):
        if not isinstance(data, dict):
            data = {"list": data if isinstance(data, list) else []}
        if not isinstance(data.get("list"), list):
            data["list"] = []
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        data["page"] = page
        if not data.get("limit"):
            data["limit"] = len(data["list"])
        if not data.get("pagecount"):
            data["pagecount"] = page + 1 if data["list"] else page
        return data

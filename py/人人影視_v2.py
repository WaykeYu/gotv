# -*- coding: utf-8 -*-
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, unquote, urljoin
from base.spider import Spider as BaseSpider


class Spider(BaseSpider):
    PAGE_SIZE = 10
    CACHE_TTL = 300  # 静态元数据缓存 5 分钟（磁力链不缓存）
    CACHE_MAX_SIZE = 200
    PAN_BATCH_SIZE = 40

    def __init__(self):
        super().__init__()
        self.host = "https://m.yysub.cc"
        self.relay = ""
        self._cache = {}
        self._pool = None
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 10; Mobile) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
            ),
            "Referer": "https://m.yysub.cc/",
            "client": "6",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        self.classes = [
            {"type_id": "", "type_name": "全部"},
            {"type_id": "tv", "type_name": "电视剧"},
            {"type_id": "movie", "type_name": "电影"},
            {"type_id": "openclass", "type_name": "公开课"},
        ]

    def getName(self):
        return "人人影视"

    def getDependence(self):
        return []

    def init(self, extend=""):
        ext = {}
        if isinstance(extend, dict):
            ext = extend
        elif isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                parsed = json.loads(extend)
                if isinstance(parsed, dict):
                    ext = parsed
            except Exception:
                ext = {}

        if ext.get("host"):
            self.host = str(ext["host"]).strip().rstrip("/")
            self.headers["Referer"] = f"{self.host}/"
        if ext.get("ua"):
            self.headers["User-Agent"] = str(ext["ua"]).strip()
        if ext.get("relay"):
            self.relay = str(ext["relay"]).strip().rstrip("/")
        return None

    # ==================== 工具与缓存 ====================
    def _get_pool(self):
        if self._pool is None or getattr(self._pool, "_shutdown", False):
            self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="yysub")
        return self._pool

    def _purge_expired_cache(self, now=None):
        now = time.time() if now is None else now
        expired_keys = [k for k, (ts, _) in self._cache.items() if now - ts >= self.CACHE_TTL]
        for k in expired_keys:
            self._cache.pop(k, None)

    def _get_cache(self, key):
        item = self._cache.get(key)
        if not item:
            return None
        ts, val = item
        if time.time() - ts < self.CACHE_TTL:
            return val
        self._cache.pop(key, None)
        return None

    def _set_cache(self, key, value):
        now = time.time()
        if len(self._cache) >= self.CACHE_MAX_SIZE:
            self._purge_expired_cache(now)
        # 若清理过期后仍达上限，淘汰最早写入的条目（保留热点最新项）
        while len(self._cache) >= self.CACHE_MAX_SIZE:
            oldest_key = next(iter(self._cache))
            self._cache.pop(oldest_key, None)
        self._cache.pop(key, None)
        self._cache[key] = (now, value)

    @staticmethod
    def _safe_int(val, default=1):
        try:
            res = int(val)
            return res if res >= 1 else default
        except Exception:
            return default

    @staticmethod
    def _apply_fields(target, source, mapping):
        for src_k, dst_k in mapping.items():
            v = source.get(src_k)
            if v not in (None, ""):
                target[dst_k] = str(v)

    # ==================== 网络 ====================
    def _api(self, path, params=None):
        url = f"{self.host}/api/{path.lstrip('/')}"
        q = {k: v for k, v in (params or {}).items() if v not in (None, "")} or None

        net = getattr(self, "net", None)
        if net is not None:
            opts = {"headers": self.headers, "timeout": 15000}
            if q:
                opts["params"] = q
            res = net.json(url, opts)
            if not isinstance(res, dict):
                raise ValueError("无效 JSON 响应")
            return res

        rsp = self.fetch(url, params=q, headers=self.headers, timeout=15)
        code = int(getattr(rsp, "status_code", 0) or 0)
        if not (200 <= code < 300):
            raise ValueError(f"HTTP {code}")
        try:
            data = json.loads(rsp.text)
        except Exception:
            raise ValueError("无效 JSON")
        if not isinstance(data, dict):
            raise ValueError("JSON 根节点非对象")
        return data

    def _pic(self, u):
        if not u:
            return ""
        u = str(u).strip()
        if u.startswith(("http://", "https://")):
            return u
        ftp_host = re.sub(r"^(https?://)(?:m\.|www\.)?", r"\1ftp.", self.host)
        return urljoin(f"{ftp_host}/", u.lstrip("/"))

    # ==================== 列表卡片 ====================
    def _card(self, item):
        if not isinstance(item, dict):
            return {}
        if isinstance(item.get("resource_info"), dict):
            item = item["resource_info"]

        rid = item.get("id") or item.get("itemid") or item.get("rid")
        name = str(item.get("cnname") or item.get("title") or "").strip()
        if rid in (None, "") or not name:
            return {}

        poster_map = item.get("poster_map") if isinstance(item.get("poster_map"), dict) else {}
        poster = item.get("poster") or poster_map.get("b") or item.get("poster_b") or ""

        remark = str(item.get("play_status") or "").strip()
        score = item.get("score")
        if score not in (None, "", 0):
            try:
                if float(score) > 0:
                    remark = f"{remark} {score}分".strip()
            except Exception:
                pass

        vod = {
            "vod_id": str(rid),
            "vod_name": name,
            "vod_pic": self._pic(poster),
            "vod_remark": remark,
        }
        self._apply_fields(
            vod,
            item,
            {
                "publish_year": "vod_year",
                "area": "vod_area",
                "category": "vod_class",
            },
        )
        return vod

    def _build_vod_list(self, raw_list):
        if not isinstance(raw_list, list):
            return []
        vods = []
        for item in raw_list:
            vod = self._card(item)
            if vod:
                vods.append(vod)
        return vods

    def _page(self, items, pg):
        return {
            "page": pg,
            "pagecount": pg + 1 if len(items) >= self.PAGE_SIZE else pg,
            "limit": self.PAGE_SIZE,
            "list": items,
        }

    # ==================== 首页 ====================
    def homeContent(self, filter):
        return {"class": self.classes}

    def homeVideoContent(self):
        cached = self._get_cache("home_video")
        if cached is not None:
            return cached

        vods = []
        try:
            data = self._api("index")
            vods = self._build_vod_list(data.get("resource_hot"))
        except Exception:
            vods = []

        if not vods:
            try:
                top = self._api("resource_top", {"channel": "tv_week", "limit": self.PAGE_SIZE})
                vods = self._build_vod_list(top.get("data"))
            except Exception:
                vods = []

        res = {"list": vods[: self.PAGE_SIZE]}
        if vods:
            self._set_cache("home_video", res)
        return res

    # ==================== 分类 ====================
    def categoryContent(self, tid, pg, filter, extend):
        pg_num = self._safe_int(pg, 1)
        data = self._api("resource", {"p": pg_num, "channel": tid})
        vods = self._build_vod_list(data.get("list"))
        return self._page(vods, pg_num)

    # ==================== 搜索 ====================
    def searchContent(self, key, quick, pg="1"):
        pg_num = self._safe_int(pg, 1)
        kw = str(key or "").strip()
        if not kw:
            return self._page([], pg_num)
        data = self._api("search", {"keyword": kw, "type": "resource", "p": pg_num})
        vods = self._build_vod_list(data.get("data"))
        return self._page(vods, pg_num)

    # ==================== 详情 ====================
    @staticmethod
    def _se_tuple(it):
        try:
            return int(it.get("season") or 0), int(it.get("episode") or 0)
        except Exception:
            return 0, 0

    def _ep_name(self, it, channel):
        size = str(it.get("size") or "").strip()
        if channel == "tv":
            s, e = self._se_tuple(it)
            if e > 0:
                name = f"S{s:02d}E{e:02d}"
            else:
                name = (f"S{s:02d} " if s > 0 else "") + "合集"
        else:
            name = str(it.get("format") or "资源").strip()
        return f"{name} {size}".strip()

    def _fetch_pan_map_chunk(self, chunk_ids):
        pan_map = {}
        try:
            resp = self._api(
                "resource_link",
                {"itemid": ",".join(chunk_ids), "way": 9, "action": "batch"},
            )
            pan_data = resp.get("data") or []
            if isinstance(pan_data, list):
                for iid, addr in zip(chunk_ids, pan_data):
                    addr_str = str(addr or "").strip()
                    if addr_str:
                        pan_map[iid] = addr_str
        except Exception:
            pass
        return pan_map

    def _batch_pan_links(self, item_ids):
        if not item_ids:
            return {}
        chunks = [
            item_ids[i : i + self.PAN_BATCH_SIZE]
            for i in range(0, len(item_ids), self.PAN_BATCH_SIZE)
        ]
        pan_map = {}
        if len(chunks) == 1:
            return self._fetch_pan_map_chunk(chunks[0])

        pool = self._get_pool()
        futures = [pool.submit(self._fetch_pan_map_chunk, c) for c in chunks]
        for fut in futures:
            try:
                pan_map.update(fut.result())
            except Exception:
                pass
        return pan_map

    def detailContent(self, ids):
        rid = str(ids[0]).strip() if ids else ""
        if not rid:
            return {"list": []}

        cache_key = f"detail_{rid}"
        cached = self._get_cache(cache_key)
        if cached is not None:
            return cached

        pool = self._get_pool()
        f_det = pool.submit(self._api, f"resource/{rid}")
        f_items = pool.submit(self._api, "resource_item", {"rid": rid})
        det = f_det.result()
        items_resp = f_items.result()

        data = det.get("data") if isinstance(det.get("data"), dict) else {}
        detail_obj = data.get("detail") if isinstance(data.get("detail"), dict) else {}
        poster_map = data.get("poster_map") if isinstance(data.get("poster_map"), dict) else {}
        channel = str(data.get("channel") or "")

        vod = {
            "vod_id": rid,
            "vod_name": str(data.get("cnname") or "").strip(),
            "vod_pic": self._pic(data.get("poster") or poster_map.get("b") or ""),
            "vod_content": str(detail_obj.get("content") or "").strip(),
        }

        self._apply_fields(
            vod,
            data,
            {
                "enname": "vod_en",
                "aliasname": "vod_sub",
                "areas": "vod_area",
                "lang": "vod_lang",
                "category": "vod_class",
                "publish_year": "vod_year",
                "premiere": "vod_time",
                "play_status": "vod_remark",
            },
        )

        sc = det.get("score")
        if isinstance(sc, dict) and sc.get("score") not in (None, ""):
            vod["vod_score"] = str(sc["score"])

        char_list = det.get("character_list") if isinstance(det.get("character_list"), list) else []
        actors = [str(c.get("cnname")).strip() for c in char_list if isinstance(c, dict) and c.get("cnname")]
        if actors:
            vod["vod_actor"] = "/".join(actors[:12])

        items_data = items_resp.get("data") if isinstance(items_resp.get("data"), dict) else {}
        raw_item_list = items_data.get("item_list") if isinstance(items_data.get("item_list"), list) else []
        raw_items = [it for it in raw_item_list if isinstance(it, dict) and it.get("id") not in (None, "")]
        raw_items.sort(key=self._se_tuple)

        item_ids = [str(it["id"]) for it in raw_items]
        pan_map = self._batch_pan_links(item_ids)

        lines = {}
        pan_eps = []
        for it in raw_items:
            iid = str(it["id"])
            fmt = str(it.get("format") or "磁力").strip() or "磁力"
            name = self._ep_name(it, channel)
            lines.setdefault(fmt, []).append(f"{name}${iid}")
            if iid in pan_map:
                pan_eps.append(f"{name}$quark:{iid}|{quote(pan_map[iid], safe='')}")

        sources = []
        urls = []
        for fmt in sorted(lines.keys()):
            sources.append(f"{fmt} 磁力")
            urls.append("#".join(lines[fmt]))
        if pan_eps:
            sources.append("夸克网盘")
            urls.append("#".join(pan_eps))

        vod["vod_play_from"] = "$$$".join(sources) if sources else "磁力"
        vod["vod_play_url"] = "$$$".join(urls)

        res = {"list": [vod]}
        self._set_cache(cache_key, res)
        return res

    # ==================== 播放 ====================
    def _magnet_addrs(self, itemid):
        resp = self._api("resource_item_file", {"itemid": str(itemid)})
        data = resp.get("data") or []
        if not isinstance(data, list):
            return ""
        fallback = ""
        for f in data:
            if not isinstance(f, dict):
                continue
            addr = str(f.get("address") or "").strip()
            if not addr:
                continue
            if str(f.get("way") or "") == "2" and addr.startswith("magnet:"):
                return addr
            if not fallback:
                fallback = addr
        return fallback

    def _pan_addr(self, itemid):
        resp = self._api(
            "resource_link",
            {"itemid": str(itemid), "way": 9, "action": "batch"},
        )
        data = resp.get("data") or []
        if not isinstance(data, list):
            return ""
        for a in data:
            addr = str(a or "").strip()
            if addr:
                return addr
        return ""

    def playerContent(self, flag, id, vipFlags):
        pid = str(id or "").strip()
        ua_header = {"User-Agent": self.headers["User-Agent"]}

        if pid.startswith("quark:"):
            payload = pid[len("quark:") :]
            if "|" in payload:
                itemid, encoded_url = payload.split("|", 1)
                pan_url = unquote(encoded_url).strip() or self._pan_addr(itemid)
            else:
                pan_url = self._pan_addr(payload)
            return {"parse": 1, "url": pan_url, "header": ua_header}

        addr = self._magnet_addrs(pid) if pid else ""
        if self.relay and addr.startswith("magnet:"):
            play_url = f"{self.relay}/play?link={quote(addr, safe='')}"
        else:
            play_url = addr
        return {"parse": 0, "url": play_url, "header": ua_header}

    def localProxy(self, param):
        pass

    def destroy(self):
        self._cache.clear()
        if self._pool is not None:
            try:
                self._pool.shutdown(wait=False)
            except Exception:
                pass
            self._pool = None

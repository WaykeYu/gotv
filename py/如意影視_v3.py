import re
import os
import html
import json
import time
import base64
import threading
import urllib.parse
from urllib.parse import quote, unquote, urljoin

import requests
import urllib3

urllib3.disable_warnings()


class Spider:
    _TIMEOUT = 15
    _PAGE_SIZE = 24
    # 线路名与 chapters.resource_url 的 key：1=普快线路，21=超快线路
    _SOURCES = [("普快线路", "1"), ("超快线路", "21")]
    _SORTS = [("最新", "new"), ("人气", "hot"), ("评分", "score")]
    _FILTER_FIELDS = [
        ("tag", "类型"),
        ("area", "地区"),
        ("year", "年代"),
        ("source", "线路"),
        ("status", "状态"),
    ]
    _CHANNELS = [
        ("2", "电视剧"),
        ("1", "电影"),
        ("3", "综艺"),
        ("4", "动漫"),
        ("32", "纪录片"),
    ]
    _AREA_NAMES = {
        "国产", "欧美", "日本", "香港", "韩国", "泰国",
        "台湾", "英国", "东南亚", "其它", "其他",
    }
    _UA = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36"
    )

    # 预编译常用正则
    _RE_HTML_TAG = re.compile(r"<[^>]+>")
    _RE_SPACES = re.compile(r"\s+")
    # 直接定位包含 /upload/vod/ 的 img 标签
    _RE_VOD_IMG = re.compile(r"<img\b[^>]*?/upload/vod/[^>]*?>", re.I)
    _RE_IMG_URL = re.compile(r'(?:data-src|originalSrc|data-original|src)=["\']([^"\']*?/upload/vod/[^"\']+)["\']', re.I)
    _RE_IMG_ALT = re.compile(r'(?:alt|title)=["\']([^"\']{1,120})["\']', re.I)
    _RE_HREF = re.compile(r'<a\b[^>]*?\bhref=["\']([^"\']+)["\'][^>]*>', re.I)
    _RE_TITLE_ATTR = re.compile(r'\btitle=["\']([^"\']{1,120})["\']', re.I)
    _RE_REMARK = re.compile(
        r'(?:oth-time|pic-text|pack-prb|module-item-note|remarks|score|note)[^>]*>\s*([^<]{1,40})<',
        re.I,
    )

    _RE_DETAIL_NAME = re.compile(r'<(?:div|h1|h2)\b[^>]*class="[^"]*(?:play-name|title|page-title)[^"]*"[^>]*>\s*([^<]{1,80}?)\s*</(?:div|h1|h2)>', re.I)
    _RE_DETAIL_TITLE = re.compile(r"<title>\s*(.*?)\s*(?:-|_|在线观看)", re.S)
    _RE_DETAIL_TAGS = re.compile(r'<div class="GNbox-type"[^>]*>([\s\S]*?)</div>')
    _RE_SPAN = re.compile(r"<span[^>]*>([\s\S]*?)</span>")
    _RE_DETAIL_PIC = re.compile(r'(?:data-src|originalSrc|src)=["\']([^"\']*?/upload/vod/[^"\']+)["\']', re.I)
    _RE_DETAIL_SCORE = re.compile(r'<div class="GNbox-PF"[^>]*>\s*<span>([\d.]+)</span>')
    _RE_PLAYER_AAAA = re.compile(r"var\s+player_aaaa\s*=\s*(\{[\s\S]*?\})\s*;?\s*</script>", re.I)
    _RE_STREAM_INF = re.compile(r"#EXT-X-STREAM-INF[^\n]*\n\s*([^\n#]+)")
    _RE_M3U8_URI = re.compile(r'(URI=")([^"]+)(")')

    def __init__(self):
        self.host = "https://www.rytv.tv"
        self.ua = self._UA
        self.headers = {
            "User-Agent": self.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Sec-Ch-Ua": '"Not_A Brand";v="8", "Chromium";v="154", "Google Chrome";v="154"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Upgrade-Insecure-Requests": "1",
            "Referer": f"{self.host}/",
        }
        self.categories = [{"type_id": cid, "type_name": name} for cid, name in self._CHANNELS]
        self.filters = {cid: [] for cid, _ in self._CHANNELS}
        self._cookie_lock = threading.Lock()
        self._session = None
        self._filter_cache_file = None
        self._filter_cache_data = None
        self._hot_raw = None
        self._mcache = {}

    # ---------- 基础接口 ----------
    def getName(self):
        return "如意视频"

    def getDependence(self):
        return []

    def init(self, extend=""):
        ext = {}
        try:
            if isinstance(extend, str) and extend.strip().startswith("{"):
                ext = json.loads(extend)
            elif isinstance(extend, dict):
                ext = extend
        except Exception:
            ext = {}

        if isinstance(ext, dict):
            if ext.get("host"):
                self.host = str(ext["host"]).strip().rstrip("/")
                self.headers["Referer"] = f"{self.host}/"
            if ext.get("ua"):
                self.ua = str(ext["ua"]).strip()
                self.headers["User-Agent"] = self.ua

        self._mcache.clear()
        self._hot_raw = None
        try:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self._filter_cache_file = os.path.join(base_dir, ".rysp_filter_cache.json")
        except Exception:
            self._filter_cache_file = None
        return None

    # ---------- 会话 ----------
    @property
    def session(self):
        if self._session is None:
            with self._cookie_lock:
                if self._session is None:
                    s = requests.Session()
                    s.headers.update({
                        "User-Agent": self.ua,
                        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                    })
                    s.verify = False
                    self._session = s
        return self._session

    @session.setter
    def session(self, value):
        self._session = value

    def _page_header(self, referer=None):
        ref = str(referer or "").strip()
        if not ref.startswith("http"):
            ref = f"{self.host}/"
        return {
            "User-Agent": self.ua,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": ref,
        }

    def _get(self, path, referer=None, xhr=False):
        raw_path = str(path or "").strip()
        url = raw_path if raw_path.startswith("http") else (self.host + "/" + raw_path.lstrip("/"))

        hd = self._page_header(referer or f"{self.host}/")
        if xhr:
            hd.update({
                "X-Requested-With": "XMLHttpRequest",
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "Sec-Fetch-Dest": "empty",
                "Sec-Fetch-Mode": "cors",
                "Sec-Fetch-Site": "same-origin",
            })
        else:
            hd["Accept"] = self.headers["Accept"]

        last_err = None
        for attempt in range(3):
            try:
                r = self.session.get(url, headers=hd, timeout=self._TIMEOUT, allow_redirects=True)
                r.raise_for_status()
                if not r.encoding or r.encoding.lower() == "iso-8859-1":
                    r.encoding = r.apparent_encoding or "utf-8"
                return r.text
            except Exception as e:
                last_err = e
                time.sleep(0.4 * (attempt + 1))
        raise last_err

    def _json(self, path, referer=None):
        return json.loads(self._get(path, referer=referer, xhr=True))

    def _cate_json(self, **params):
        q = {
            "page_num": 1,
            "page_size": self._PAGE_SIZE,
            "sort": "new",
            "sorttype": "desc",
            "channel_id": "",
            "tag": "",
            "area": "",
            "year": "",
            "source": "",
            "status": "",
        }
        q.update(params)
        cid = str(q.get("channel_id") or 1)
        ref = f"{self.host}/video/list?channel_id={cid}"
        data = self._json("/video/refresh-cate?" + urllib.parse.urlencode(q, doseq=True), referer=ref)
        if isinstance(data, dict):
            if isinstance(data.get("data"), dict):
                return data["data"]
            if isinstance(data.get("list"), list):
                return data
        return {}

    # ---------- 筛选器 ----------
    def _read_filter_box(self, search_box):
        box = {}
        if not isinstance(search_box, (list, tuple)):
            return box
        for grp in search_box:
            if not isinstance(grp, dict):
                continue
            field = grp.get("field")
            if not field or field == "sort" or field in box:
                continue
            lst = grp.get("list")
            if not isinstance(lst, (list, tuple)):
                continue
            vals = []
            for x in lst:
                if not isinstance(x, dict):
                    continue
                disp = str(x.get("display") or "").strip()
                if not disp or disp == "全部":
                    continue
                val = "" if x.get("value") is None else str(x.get("value")).strip()
                vals.append({"n": disp, "v": val})
            if vals:
                box[field] = vals
        return box

    def _build_filters(self, seed_data=None):
        data = seed_data if isinstance(seed_data, dict) else {}
        if not data.get("search_box"):
            try:
                data = self._cate_json(page_size=1)
            except Exception:
                data = {}
        box = self._read_filter_box(data.get("search_box") or [])
        sort_group = {
            "key": "sort",
            "name": "排序",
            "value": [{"n": n, "v": v} for n, v in self._SORTS],
        }
        groups = [sort_group]
        for field, label in self._FILTER_FIELDS:
            values = box.get(field)
            if values:
                groups.append({"key": field, "name": label, "value": values})
        return {cid: list(groups) for cid, _ in self._CHANNELS}

    def _load_filters(self, seed_data=None):
        if self._filter_cache_data is not None:
            return self._filter_cache_data

        today = time.strftime("%Y%m%d")
        path = self._filter_cache_file
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    cached = json.load(f)
                if cached.get("date") == today and isinstance(cached.get("filters"), dict):
                    self._filter_cache_data = cached["filters"]
                    return self._filter_cache_data
            except Exception:
                pass

        out = self._build_filters(seed_data=seed_data)
        self._filter_cache_data = out
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"date": today, "filters": out}, f, ensure_ascii=False)
            except Exception:
                pass
        return out

    # ---------- 首页 ----------
    def _fetch_hot_raw(self):
        if self._hot_raw is None:
            try:
                self._hot_raw = self._cate_json(page_size=self._PAGE_SIZE, sort="hot")
            except Exception:
                self._hot_raw = {}
        return self._hot_raw

    def _get_home_cards(self, raw):
        cards = self._cards(raw.get("list") or [])
        if not cards:
            try:
                cards = self._cards_from_html(self._get("/"))
            except Exception:
                cards = []
        return cards

    def homeContent(self, filter=None):
        raw = self._fetch_hot_raw()
        try:
            self.filters = self._load_filters(seed_data=raw)
        except Exception:
            self.filters = {cid: [] for cid, _ in self._CHANNELS}

        return {
            "class": self.categories,
            "list": self._get_home_cards(raw),
            "filters": self.filters,
        }

    def homeVideoContent(self):
        return {"list": self._get_home_cards(self._fetch_hot_raw())}

    # ---------- 分类列表 ----------
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        if not isinstance(extend, dict):
            extend = {}
        page = self._safe_page(pg, 1)
        tid = str(tid or "").strip()

        try:
            data = self._cate_json(
                channel_id=tid,
                page_num=page,
                sort=self._ext(extend, "sort") or "new",
                tag=self._ext(extend, "tag"),
                area=self._ext(extend, "area"),
                year=self._ext(extend, "year"),
                source=self._ext(extend, "source"),
                status=self._ext(extend, "status"),
            )
        except Exception:
            data = {}

        cards = self._cards(data.get("list") or [])
        if not cards:
            fallback_paths = [
                f"/video/list?channel_id={quote(tid)}&page={page}",
                f"/vodtype/{quote(tid)}-{page}.html",
                f"/vodshow/{quote(tid)}--------{page}---.html",
                f"/vod/type/id/{quote(tid)}/page/{page}.html",
            ]
            for fp in fallback_paths:
                try:
                    cards = self._cards_from_html(self._get(fp))
                    if cards:
                        break
                except Exception:
                    continue

        return {
            "page": self._safe_page(data.get("current_page"), page),
            "pagecount": self._safe_page(data.get("total_page"), page + (1 if len(cards) >= self._PAGE_SIZE else 0)),
            "limit": self._PAGE_SIZE,
            "total": data.get("total_count") or len(cards),
            "list": cards,
        }

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        key = "" if key is None else str(key).strip()
        page = self._safe_page(pg, 1)
        if not key:
            return {"list": [], "page": page, "pagecount": 1, "limit": self._PAGE_SIZE, "total": 0}

        cards = []
        q = urllib.parse.urlencode({
            "keyword": key,
            "page_num": page,
            "page_size": self._PAGE_SIZE,
            "sort": "new",
            "sorttype": "desc",
            "type": "",
        })
        ref = f"{self.host}/video/search-result?keyword={quote(key)}"
        try:
            html_text = self._get(f"/video/refresh-video?{q}", xhr=True, referer=ref)
            cards = self._cards_from_html(html_text)
        except Exception:
            cards = []

        if not cards:
            try:
                jdata = self._json(f"/index.php/ajax/suggest?mid=1&wd={quote(key)}")
                if isinstance(jdata, dict) and isinstance(jdata.get("list"), list):
                    cards = self._cards(jdata["list"])
            except Exception:
                pass

        if not cards:
            for sp in (
                f"/vodsearch/{quote(key)}----------{page}---.html",
                f"/vodsearch/-------------.html?wd={quote(key)}",
                f"/vod/search/page/{page}/wd/{quote(key)}.html",
            ):
                try:
                    cards = self._cards_from_html(self._get(sp))
                    if cards:
                        break
                except Exception:
                    continue

        return {
            "list": cards,
            "page": page,
            "pagecount": page + (1 if len(cards) >= self._PAGE_SIZE else 0),
            "limit": self._PAGE_SIZE,
            "total": len(cards),
        }

    # ---------- 详情 ----------
    def _empty_vod(self, vid):
        return {
            "vod_id": vid, "vod_name": "", "vod_pic": "",
            "vod_remarks": "", "type_name": "", "vod_class": "",
            "vod_year": "", "vod_area": "", "vod_actor": "",
            "vod_director": "", "vod_content": "",
            "vod_play_from": "", "vod_play_url": "",
        }

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids and ids[0] is not None else ""
        else:
            vid = "" if ids is None else str(ids)
        vid = vid.split("$$")[0].strip()
        if not vid:
            return {"list": [self._empty_vod("")]}

        # 若 vod_id 本身是完整路径（例如 /voddetail/123.html），优先直接请求
        if vid.startswith("/") or vid.startswith("http"):
            detail_paths = [vid]
        else:
            detail_paths = [
                f"/video/detail?video_id={quote(vid)}",
                f"/voddetail/{quote(vid)}.html",
                f"/vod/detail/id/{quote(vid)}.html",
            ]

        page = ""
        for dp in detail_paths:
            try:
                page = self._get(dp)
                if page and len(page) > 500:
                    break
            except Exception:
                continue

        if not page:
            return {"list": [self._empty_vod(vid)]}

        info = self._info_of(page, vid)
        chapters = self._chapters_of(page)

        names = []
        groups = []
        if chapters:
            for name, key in self._SOURCES:
                eps = []
                for idx, ch in enumerate(chapters, 1):
                    if not isinstance(ch, dict):
                        continue
                    ru = ch.get("resource_url")
                    if isinstance(ru, dict) and ru.get(key):
                        eps.append(f"{self._ep_name(ch, idx)}${str(ru[key]).strip()}")
                if eps:
                    names.append(name)
                    groups.append("#".join(eps))

        if not names:
            names, groups = self._maccms_playlists(page, vid)

        return {"list": [{
            "vod_id": vid,
            "vod_name": info.get("name", ""),
            "vod_pic": info.get("pic", ""),
            "vod_remarks": info.get("score", ""),
            "type_name": info.get("types", ""),
            "vod_class": info.get("types", ""),
            "vod_year": info.get("year", ""),
            "vod_area": info.get("area", ""),
            "vod_actor": info.get("actor", ""),
            "vod_director": info.get("director", ""),
            "vod_content": info.get("intro", ""),
            "vod_play_from": "$$$".join(names),
            "vod_play_url": "$$$".join(groups),
        }]}

    def _maccms_playlists(self, page, vid):
        names = []
        groups = []
        num_m = re.search(r"(\d+)", str(vid))
        num_id = num_m.group(1) if num_m else re.escape(str(vid))

        ul_blocks = re.findall(r"<ul\b[^>]*>([\s\S]*?)</ul>", page, re.I)
        idx_source = 1
        for ul in ul_blocks:
            links = re.findall(
                rf'<a\b[^>]*href=["\']([^"\']*(?:/vodplay/{num_id}-|/vod/play/id/{num_id}/)[^"\']*)["\'][^>]*>([\s\S]*?)</a>',
                ul,
                re.I,
            )
            if links:
                eps = []
                for href, ep_title in links:
                    t = self._text(ep_title) or "正片"
                    eps.append(f"{t}${self._fix_url(href)}")
                names.append(f"线路{idx_source}")
                groups.append("#".join(eps))
                idx_source += 1
        return names, groups

    def _chapters_of(self, page):
        if not isinstance(page, str) or not page:
            return []
        try:
            i = page.find("// console.log([{")
            if i < 0:
                return []
            start = page.index("[", i)
            end = self._match_bracket(page, start)
            if end <= start:
                return []
            data = json.loads(page[start:end + 1])
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _match_bracket(self, s, start):
        depth = 0
        in_str = False
        esc = False
        for k in range(start, len(s)):
            c = s[k]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c in "[{":
                depth += 1
            elif c in "]}":
                depth -= 1
                if depth == 0:
                    return k
        return -1

    def _info_of(self, page, vid):
        if not isinstance(page, str):
            page = ""
        try:
            m = self._RE_DETAIL_NAME.search(page)
            name = self._text(m.group(1)) if m else ""
            if not name:
                m = self._RE_DETAIL_TITLE.search(page)
                name = self._text(m.group(1)) if m else vid

            tags = []
            m = self._RE_DETAIL_TAGS.search(page)
            if m:
                tags = [t for t in (self._text(x) for x in self._RE_SPAN.findall(m.group(1))) if t]

            year = next((t for t in tags if len(t) == 4 and t.isdigit()), "")
            area = ""
            cls = []
            for t in tags:
                if t == year:
                    continue
                if t in self._AREA_NAMES:
                    area = t
                else:
                    cls.append(t)

            m = self._RE_DETAIL_PIC.search(page)
            pic = self._fix_url(m.group(1)) if m else ""

            m = self._RE_DETAIL_SCORE.search(page)
            score = m.group(1) if m else ""

            return {
                "name": name,
                "pic": pic,
                "score": score,
                "types": " ".join(cls),
                "year": year,
                "area": area,
                "actor": self._field(page, "主演"),
                "director": self._field(page, "导演"),
                "intro": self._field(page, "简介"),
            }
        except Exception:
            return {
                "name": vid, "pic": "", "score": "", "types": "",
                "year": "", "area": "", "actor": "", "director": "", "intro": "",
            }

    def _field(self, page, label):
        m = re.search(rf"{label}[：:]\s*(?:<[^>]+>)*\s*([\s\S]*?)\s*</(?:span|p|div|li)>", page)
        return self._text(m.group(1)) if m else ""

    def _ep_name(self, ch, index):
        if isinstance(ch, dict):
            name = str(ch.get("title") or "").strip()
            if name:
                return name
        try:
            return f"第{int(index):02d}集"
        except Exception:
            return "正片"

    # ---------- 播放与本地代理 ----------
    def getProxyUrl(self, local=True):
        try:
            from com.github.catvod import Proxy as _CatProxy
            try:
                return f"{_CatProxy.getUrl(local)}?do=py"
            except Exception:
                return f"{_CatProxy.getUrl()}?do=py"
        except Exception:
            return "http://127.0.0.1:9978/proxy?do=py"

    def _proxy_url(self, url, kind="media", referer=None):
        root = self.getProxyUrl(True) or "http://127.0.0.1:9978/proxy?do=py"
        sep = "&" if "?" in root else "?"
        u = f"{root}{sep}type={kind}&url={quote(str(url or ''), safe='')}"
        ref = str(referer or "").strip()
        if ref.startswith("http"):
            u += f"&referer={quote(ref, safe='')}"
        return u

    def _media_header(self, referer=""):
        ref = str(referer or "").strip()
        return {
            "User-Agent": self.ua,
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Origin": self.host,
            "Referer": ref if ref.startswith("http") else f"{self.host}/",
        }

    def _fetch_bin(self, url, head, timeout=15):
        for _ in range(3):
            try:
                r = self.session.get(url, headers=head, timeout=timeout)
                if r.status_code == 200 and r.content:
                    return r
            except Exception:
                continue
        return None

    def _sub_url(self, url, body):
        m = self._RE_STREAM_INF.search(body or "")
        if not m:
            return ""
        path = m.group(1).strip()
        return path if path.startswith("http") else urljoin(url, path)

    def _playlist(self, url, head):
        target_url = self._mcache.get(url, url)
        r = self._fetch_bin(target_url, head, 20)
        if r is None:
            return target_url, ""
        text = r.text or ""
        if "#EXTINF" not in text or "#EXT-X-STREAM-INF" not in text:
            return target_url, text

        sub = self._sub_url(target_url, text)
        if not sub:
            return target_url, text
        r2 = self._fetch_bin(sub, head, 20)
        t2 = r2.text if r2 is not None else ""
        if r2 is None or "#EXTINF" not in t2:
            return target_url, text
        if len(self._mcache) > 100:
            self._mcache.clear()
        self._mcache[url] = sub
        return sub, t2

    def _rewrite_m3u8(self, text, base, referer=""):
        root = self.getProxyUrl(True) or "http://127.0.0.1:9978/proxy?do=py"
        sep = "&" if "?" in root else "?"
        ref = str(referer or "").strip()
        ref_suffix = f"&referer={quote(ref, safe='')}" if ref.startswith("http") else ""

        def _rp(m):
            v = m.group(2)
            if not v.startswith("http"):
                v = urljoin(base, v)
            return m.group(1) + self._proxy_url(v, "media", ref if ref_suffix else "") + m.group(3)

        out = []
        for raw in (text or "").splitlines():
            line = raw.strip()
            if not line:
                out.append("")
                continue
            if line.startswith("#"):
                if "URI=" in line:
                    line = self._RE_M3U8_URI.sub(_rp, line)
                out.append(line)
                continue
            seg_url = line if line.startswith("http") else urljoin(base, line)
            out.append(f"{root}{sep}type=ts&url={quote(seg_url, safe='')}{ref_suffix}")

        return "\n".join(out) + "\n"

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or "").strip()
        if url.startswith("//"):
            url = f"https:{url}"

        if "/vodplay/" in url or "/vod/play/" in url:
            try:
                play_html = self._get(url)
                m = self._RE_PLAYER_AAAA.search(play_html)
                if m:
                    pinfo = json.loads(m.group(1))
                    real_url = str(pinfo.get("url") or "").strip()
                    if pinfo.get("encrypt") == 1:
                        real_url = unquote(real_url)
                    elif pinfo.get("encrypt") == 2:
                        real_url = unquote(base64.b64decode(real_url).decode("utf-8", errors="ignore"))
                    if real_url:
                        url = real_url
            except Exception:
                pass

        if not url or not self._is_media(url):
            return {"parse": 1, "jx": 0, "playUrl": "", "url": url, "header": self._media_header()}

        base_ref = f"{self.host}/"
        try:
            base, body = self._playlist(url, self._media_header(base_ref))
        except Exception:
            base, body = url, ""

        target = base if (body and "#EXTINF" in body) else url
        return {
            "parse": 0,
            "jx": 0,
            "playUrl": "",
            "url": self._proxy_url(target, "m3u8", base_ref),
            "header": self._media_header(base_ref),
            "format": "application/x-mpegURL",
        }

    def localProxy(self, param):
        try:
            if isinstance(param, str):
                param = json.loads(param)
            if not isinstance(param, dict):
                param = {}

            kind = self._first_str(param.get("type") or param.get("action") or param.get("do")).lower()
            url = unquote(self._first_str(param.get("url"))).replace("\\/", "/").strip()
            referer = unquote(self._first_str(param.get("referer") or param.get("ref"))).strip()

            if not url:
                return [404, "text/plain", "Not Found"]
            if url.startswith("//"):
                url = f"https:{url}"
            if not url.startswith("http"):
                return [404, "text/plain", "Unsupported"]

            if not kind or kind in ("py", "proxy", "media"):
                kind = "m3u8" if "m3u8" in url.lower() else "ts"

            head = self._media_header(referer)
            if kind == "m3u8" or ".m3u8" in url.lower():
                base, body = self._playlist(url, head)
                if not body:
                    return [404, "text/plain", "Fetch Failed"]
                data = self._rewrite_m3u8(body, base, referer)
                return [200, "application/vnd.apple.mpegurl", data]

            r = self._fetch_bin(url, head, 20)
            if r is None or not r.content:
                return [404, "text/plain", "Fetch Failed"]
            body = r.content
            mime = "video/mp2t" if body[:1] == b"\x47" else "application/octet-stream"
            return [200, mime, body]
        except Exception:
            return [500, "text/plain", "proxy error"]

    def _is_media(self, url):
        low = str(url or "").lower()
        return any(ext in low for ext in (".m3u8", ".mp4", ".flv", ".ts"))

    def isVideoFormat(self, url):
        return self._is_media(url)

    def manualVideoCheck(self):
        return False

    def action(self, action):
        return {}

    def destroy(self):
        with self._cookie_lock:
            if self._session is not None:
                try:
                    self._session.close()
                except Exception:
                    pass
                self._session = None
        self._mcache.clear()
        self._filter_cache_data = None
        self._hot_raw = None
        return None

    # ---------- 辅助 ----------
    @staticmethod
    def _first_str(val):
        if isinstance(val, (list, tuple)):
            val = val[0] if val else ""
        return "" if val is None else str(val).strip()

    def _fix_url(self, url):
        if url is None:
            return ""
        url = str(url).strip()
        if not url:
            return ""
        if url.startswith("//"):
            return f"https:{url}"
        if url.startswith("/"):
            return f"{self.host}{url}"
        return url

    @staticmethod
    def _safe_page(pg, default=1):
        try:
            if pg is None:
                return default
            s = str(pg).strip()
            return max(int(s), 1) if s else default
        except Exception:
            return default

    def _ext(self, extend, key):
        return self._first_str((extend or {}).get(key, ""))

    def liveContent(self, url):
        return ""

    def proxy(self, param):
        return self.localProxy(param)

    def _text(self, s):
        if s is None:
            return ""
        cleaned = self._RE_HTML_TAG.sub(" ", html.unescape(str(s)))
        return self._RE_SPACES.sub(" ", cleaned).strip()

    def _cards(self, items):
        out = []
        seen = set()
        if not isinstance(items, (list, tuple)):
            return out
        for it in items:
            if not isinstance(it, dict):
                continue
            vid = str(it.get("video_id") or it.get("vod_id") or it.get("id") or "").strip()
            if not vid or vid in seen:
                continue
            seen.add(vid)

            name = it.get("video_name") or it.get("vod_name") or it.get("name") or ""
            pic = it.get("cover") or it.get("vod_pic") or it.get("pic") or it.get("img") or ""
            remark = str(it.get("score") or it.get("vod_remarks") or "").strip()
            hot = "" if it.get("play_times") is None else str(it.get("play_times")).strip()

            out.append({
                "vod_id": vid,
                "vod_name": self._text(name),
                "vod_pic": self._fix_url(pic),
                "vod_remarks": f"评分{remark}" if remark and remark.replace(".", "").isdigit() else (remark or hot),
                "vod_class": self._text(it.get("category") or it.get("vod_class") or ""),
                "vod_year": str(it.get("year") or it.get("vod_year") or ""),
                "vod_area": str(it.get("area") or it.get("vod_area") or ""),
                "vod_actor": self._text(it.get("artist") or it.get("vod_actor") or it.get("actor") or "").replace("演员:", "").strip()[:120],
                "vod_director": self._text(it.get("director") or it.get("vod_director") or "").replace("导演:", "").strip()[:60],
                "vod_content": self._text(it.get("intro") or it.get("vod_content") or ""),
            })
        return out

    def _cards_from_html(self, html_str):
        out = []
        seen = set()
        if not isinstance(html_str, str) or not html_str:
            return out

        # 直接锚定所有包含 /upload/vod/ 的 <img> 标签，向前后文回溯匹配链接与片名
        for m in self._RE_VOD_IMG.finditer(html_str):
            img_tag = m.group(0)
            pic_m = self._RE_IMG_URL.search(img_tag)
            if not pic_m:
                continue
            pic_url = pic_m.group(1).strip()

            start = max(0, m.start() - 500)
            end = min(len(html_str), m.end() + 500)
            ctx = html_str[start:end]

            # 寻找上下文中所有 <a> 链接，过滤掉空链接或分类导航链接
            href = ""
            title_from_a = ""
            for a_m in self._RE_HREF.finditer(ctx):
                h = a_m.group(1).strip()
                if not h or h.startswith(("#", "javascript:", "mailto:")):
                    continue
                if any(k in h for k in ("/vodtype/", "/vodshow/", "/video/list", "/label/")):
                    continue
                if re.search(r"\d+", h):
                    href = h
                    t_m = self._RE_TITLE_ATTR.search(a_m.group(0))
                    if t_m:
                        title_from_a = t_m.group(1)
                    break

            if not href:
                continue

            # 优先提取纯数字 ID，否则保留相对路径交由 detailContent 处理
            id_m = re.search(r"(?:video_id=|/id/|/voddetail/|/detail/|/video/|/play/)(\d+)", href)
            vid_str = id_m.group(1) if id_m else href
            if not vid_str or vid_str in seen:
                continue

            alt_m = self._RE_IMG_ALT.search(img_tag)
            vod_name = self._text(alt_m.group(1) if alt_m else title_from_a)
            if not vod_name:
                continue

            seen.add(vid_str)
            remark_m = self._RE_REMARK.search(ctx[max(0, m.start() - start):])
            remark_str = self._text(remark_m.group(1)) if remark_m else ""

            out.append({
                "vod_id": vid_str,
                "vod_name": vod_name,
                "vod_pic": self._fix_url(pic_url),
                "vod_remarks": remark_str,
                "vod_class": "",
                "vod_year": "",
                "vod_area": "",
                "vod_actor": "",
                "vod_director": "",
                "vod_content": "",
            })
        return out

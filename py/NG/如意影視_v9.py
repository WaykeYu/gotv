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
    # 默认频道（MacCMS v10 标准 ID，homeContent 时会自动从首页导航同步真实 ID）
    _DEFAULT_CHANNELS = [
        ("1", "电影"),
        ("2", "电视剧"),
        ("3", "综艺"),
        ("4", "动漫"),
        ("5", "短剧"),
    ]
    _SORTS = [("最新", "time"), ("人气", "hits"), ("评分", "score")]
    _AREAS = ["大陆", "香港", "台湾", "美国", "韩国", "日本", "泰国", "英国", "印度", "其他"]
    _YEARS = ["2026", "2025", "2024", "2023", "2022", "2021", "2020", "2019", "2018"]

    _UA = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36"
    )

    # 预编译常用正则
    _RE_HTML_TAG = re.compile(r"<[^>]+>")
    _RE_SPACES = re.compile(r"\s+")

    # 提取导航栏中的 /index.php/vod/type/id/{tid}.html 真实分类
    _RE_NAV_TYPE = re.compile(
        r'<a\b[^>]*?\bhref=["\'][^"\']*?/index\.php/vod/type/id/(\d+)\.html["\'][^>]*>([\s\S]{1,120}?)</a>',
        re.I,
    )

    _RE_CARD_PAIR = re.compile(
        r'<a\b[^>]*?\bhref=["\']([^"\']*?/vod/(?:detail|play)/id/(\d+)[^"\']*)["\'][^>]*>'
        r'([\s\S]{0,1200}?)'
        r'<img\b[^>]*?(?:data-src|originalSrc|data-original|src)=["\']([^"\']*?/upload/vod/[^"\']+)["\'][^>]*?>',
        re.I,
    )
    _RE_CARD_PAIR_REV = re.compile(
        r'<img\b[^>]*?(?:data-src|originalSrc|data-original|src)=["\']([^"\']*?/upload/vod/[^"\']+)["\'][^>]*?>'
        r'([\s\S]{0,1200}?)'
        r'<a\b[^>]*?\bhref=["\']([^"\']*?/vod/(?:detail|play)/id/(\d+)[^"\']*)["\'][^>]*>',
        re.I,
    )
    _RE_TITLE_ATTR = re.compile(r'\b(?:title|alt)=["\']([^"\']{1,120})["\']', re.I)
    _RE_REMARK = re.compile(
        r'(?:oth-time|pic-text|pack-prb|module-item-note|remarks|score|note|hl-pic-text)[^>]*>\s*([^<]{1,40})<',
        re.I,
    )

    _RE_DETAIL_NAME = re.compile(
        r'<(?:div|h1|h2|h3)\b[^>]*class="[^"]*(?:play-name|title|page-title|hl-dc-title)[^"]*"[^>]*>\s*([^<]{1,80}?)\s*</(?:div|h1|h2|h3)>',
        re.I,
    )
    _RE_DETAIL_TITLE = re.compile(r"<title>\s*(.*?)\s*(?:-|_|在线观看|详情)", re.S)
    _RE_DETAIL_PIC = re.compile(r'(?:data-src|originalSrc|src)=["\']([^"\']*?/upload/vod/[^"\']+)["\']', re.I)
    _RE_PLAYER_AAAA = re.compile(r"var\s+player_aaaa\s*=\s*(\{[^\n;]+\})", re.I)
    _RE_RAW_MEDIA = re.compile(r'["\'](https?://[^"\'\s<>]+?\.(?:m3u8|mp4)(?:\?[^"\'\s<>]*)?)["\']', re.I)
    _RE_STREAM_INF = re.compile(r"#EXT-X-STREAM-INF[^\n]*\n\s*([^\n#]+)")
    _RE_PLAY_SID = re.compile(r"(/sid/)(\d+)(/nid/)", re.I)

    def __init__(self):
        self.host = "https://www.rytv.tv"
        self.ua = self._UA
        self.headers = {
            "User-Agent": self.ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Upgrade-Insecure-Requests": "1",
            "Referer": f"{self.host}/",
        }
        self.categories = [{"type_id": cid, "type_name": name} for cid, name in self._DEFAULT_CHANNELS]
        self.filters = {}
        self._cookie_lock = threading.Lock()
        self._session = None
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
        self.filters = self._build_filters(self.categories)
        return None

    def _build_filters(self, cats):
        base_filter = [
            {
                "key": "by",
                "name": "排序",
                "value": [{"n": n, "v": v} for n, v in self._SORTS],
            },
            {
                "key": "area",
                "name": "地区",
                "value": [{"n": "全部", "v": ""}] + [{"n": a, "v": a} for a in self._AREAS],
            },
            {
                "key": "year",
                "name": "年份",
                "value": [{"n": "全部", "v": ""}] + [{"n": y, "v": y} for y in self._YEARS],
            },
        ]
        return {c["type_id"]: list(base_filter) for c in cats}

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

    def _get(self, path, referer=None, xhr=False):
        raw_path = str(path or "").strip()
        url = raw_path if raw_path.startswith("http") else (self.host + "/" + raw_path.lstrip("/"))

        ref = str(referer or "").strip()
        if not ref.startswith("http"):
            ref = f"{self.host}/"

        hd = {
            "User-Agent": self.ua,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": ref,
            "Accept": "application/json, text/javascript, */*; q=0.01" if xhr else self.headers["Accept"],
        }
        if xhr:
            hd["X-Requested-With"] = "XMLHttpRequest"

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

    # ---------- 首页与动态分类解析 ----------
    def _sync_categories_from_html(self, html_str):
        """从首页导航动态提取 /index.php/vod/type/id/{tid}.html 真实分类"""
        if not html_str:
            return
        found = []
        seen = set()
        for m in self._RE_NAV_TYPE.finditer(html_str):
            tid = m.group(1).strip()
            tname = self._text(m.group(2))
            if not tid or not tname or len(tname) > 10 or tid in seen:
                continue
            if tname in ("首页", "专题", "资讯", "留言", "求片", "APP"):
                continue
            seen.add(tid)
            found.append({"type_id": tid, "type_name": tname})

        if found:
            self.categories = found
            self.filters = self._build_filters(self.categories)

    def homeContent(self, filter=None):
        cards = []
        try:
            html_str = self._get("/")
            if not html_str or "/index.php/vod/" not in html_str:
                html_str = self._get("/index.php")
            self._sync_categories_from_html(html_str)
            cards = self._cards_from_html(html_str)
        except Exception:
            cards = []

        return {"class": self.categories, "list": cards, "filters": self.filters}

    def homeVideoContent(self):
        return {"list": self.homeContent().get("list", [])}

    # ---------- 分类列表（基于 /index.php/vod/type/ 与 /index.php/vod/show/） ----------
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        if not isinstance(extend, dict):
            extend = {}
        page = self._safe_page(pg, 1)
        tid = str(tid or "").strip()

        by = self._ext(extend, "by")
        area = self._ext(extend, "area")
        year = self._ext(extend, "year")
        cls = self._ext(extend, "class")

        candidate_paths = []
        # 1. 若用户选择了筛选条件（排序/地区/年份/类型），走 /index.php/vod/show/ 路由
        if any((by and by != "time", area, year, cls)):
            segs = ["/index.php/vod/show"]
            if area:
                segs.append(f"area/{quote(area)}")
            if by:
                segs.append(f"by/{quote(by)}")
            if cls:
                segs.append(f"class/{quote(cls)}")
            segs.append(f"id/{quote(tid)}")
            if page > 1:
                segs.append(f"page/{page}")
            if year:
                segs.append(f"year/{quote(year)}")
            candidate_paths.append("/".join(segs) + ".html")

        # 2. 标准 /index.php/vod/type/ 路由（第 1 页同时兼容无 page 参数与带 page/1 参数）
        if page == 1:
            candidate_paths.append(f"/index.php/vod/type/id/{quote(tid)}.html")
        candidate_paths.append(f"/index.php/vod/type/id/{quote(tid)}/page/{page}.html")
        candidate_paths.append(f"/index.php/vod/show/id/{quote(tid)}/page/{page}.html")

        cards = []
        for path in candidate_paths:
            try:
                html_str = self._get(path, referer=f"{self.host}/index.php/vod/type/id/{quote(tid)}.html")
                cards = self._cards_from_html(html_str)
                if cards:
                    break
            except Exception:
                continue

        return {
            "page": page,
            "pagecount": page + (1 if len(cards) >= 12 else 0),
            "limit": self._PAGE_SIZE,
            "total": len(cards) * page,
            "list": cards,
        }

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        key = "" if key is None else str(key).strip()
        page = self._safe_page(pg, 1)
        if not key:
            return {"list": [], "page": page, "pagecount": 1, "limit": self._PAGE_SIZE, "total": 0}

        cards = []
        search_paths = [
            f"/index.php/vod/search/page/{page}/wd/{quote(key)}.html",
            f"/index.php/vod/search.html?wd={quote(key)}&page={page}",
        ]
        for sp in search_paths:
            try:
                cards = self._cards_from_html(self._get(sp))
                if cards:
                    break
            except Exception:
                continue

        if not cards:
            try:
                data = json.loads(self._get(f"/index.php/ajax/suggest?mid=1&wd={quote(key)}", xhr=True))
                if isinstance(data, dict) and isinstance(data.get("list"), list):
                    for it in data["list"]:
                        vid = str(it.get("id") or "").strip()
                        if vid:
                            cards.append({
                                "vod_id": vid,
                                "vod_name": self._text(it.get("name") or ""),
                                "vod_pic": self._fix_url(it.get("pic") or ""),
                                "vod_remarks": "",
                            })
            except Exception:
                pass

        return {
            "list": cards,
            "page": page,
            "pagecount": page + (1 if len(cards) >= 12 else 0),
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

        detail_paths = [
            f"/index.php/vod/detail/id/{quote(vid)}.html",
            f"/voddetail/{quote(vid)}.html",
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
        names, groups = self._maccms_playlists(page, vid)

        if not names:
            names = ["默认线路"]
            groups = [f"正片${self.host}/index.php/vod/play/id/{vid}/sid/1/nid/1.html"]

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
        tab_names = re.findall(
            r'<(?:a|li|span|h3|h4|div)\b[^>]*class="[^"]*(?:tab|play-from|hl-tabs-btn|nav-link|from|channel)[^"]*"[^>]*>([\s\S]*?)</(?:a|li|span|h3|h4|div)>',
            page,
            re.I,
        )
        clean_tabs = []
        for t in tab_names:
            txt = self._text(t)
            if 1 <= len(txt) <= 20 and txt not in clean_tabs and txt not in ("播放", "简介", "详情", "评论"):
                clean_tabs.append(txt)

        all_links = re.findall(
            rf'<a\b[^>]*?\bhref=["\']([^"\']*?(?:/vod/play/[^"\']*?id/{re.escape(vid)}[^"\']*|/vodplay/{re.escape(vid)}-\d+-\d+\.html))["\'][^>]*>([\s\S]*?)</a>',
            page,
            re.I,
        )

        grouped = {}
        sid_order = []
        for href, raw_title in all_links:
            ep_title = self._text(raw_title)
            if not ep_title or ep_title in ("立即播放", "播放", "在线观看", "马上播放"):
                continue
            sid_m = re.search(r"(?:/sid/|-)(\d+)(?:/nid/|-)", href)
            sid = sid_m.group(1) if sid_m else "1"
            if sid not in grouped:
                grouped[sid] = []
                sid_order.append(sid)
            full_href = self._fix_url(href)
            entry = f"{ep_title}${full_href}"
            if entry not in grouped[sid]:
                grouped[sid].append(entry)

        names = []
        groups = []
        for idx, sid in enumerate(sid_order):
            if grouped[sid]:
                line_name = clean_tabs[idx] if idx < len(clean_tabs) else f"线路{sid}"
                names.append(line_name)
                groups.append("#".join(grouped[sid]))
        return names, groups

    def _info_of(self, page, vid):
        try:
            m = self._RE_DETAIL_NAME.search(page)
            name = self._text(m.group(1)) if m else ""
            if not name:
                m = self._RE_DETAIL_TITLE.search(page)
                name = self._text(m.group(1)) if m else vid

            m = self._RE_DETAIL_PIC.search(page)
            pic = self._fix_url(m.group(1)) if m else ""

            return {
                "name": name,
                "pic": pic,
                "score": self._field(page, "状态") or self._field(page, "备注"),
                "types": self._field(page, "类型") or self._field(page, "分类"),
                "year": self._field(page, "年份") or self._field(page, "年代"),
                "area": self._field(page, "地区"),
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

    # ---------- 播放与线路有效性校验 ----------
    def _media_header(self, referer=""):
        ref = str(referer or "").strip()
        return {
            "User-Agent": self.ua,
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Origin": self.host,
            "Referer": ref if ref.startswith("http") else f"{self.host}/",
        }

    def _sub_url(self, url, body):
        m = self._RE_STREAM_INF.search(body or "")
        if not m:
            return ""
        path = m.group(1).strip()
        return path if path.startswith("http") else urljoin(url, path)

    def _check_and_resolve_media(self, url, head):
        """验证流媒体直链是否有效（排除 404 死链），并解析 Master M3U8 子列表"""
        if not url:
            return False, ""
        if url in self._mcache:
            return True, self._mcache[url]
        try:
            r = self.session.get(url, headers=head, timeout=8, stream=True)
            if r.status_code != 200:
                r.close()
                return False, ""

            if ".m3u8" in url.lower():
                text = r.text or ""
                r.close()
                if "#EXTM3U" not in text:
                    return False, ""
                final_u = url
                if "#EXT-X-STREAM-INF" in text:
                    sub = self._sub_url(url, text)
                    if sub:
                        final_u = sub
                if len(self._mcache) > 100:
                    self._mcache.clear()
                self._mcache[url] = final_u
                return True, final_u

            r.close()
            return True, url
        except Exception:
            return False, ""

    def _extract_media_from_play_page(self, play_url):
        play_html = self._get(play_url)
        m = self._RE_PLAYER_AAAA.search(play_html)
        if m:
            try:
                pinfo = json.loads(m.group(1))
                real_url = str(pinfo.get("url") or "").strip()
                enc = pinfo.get("encrypt")
                if enc == 1 or str(enc) == "1":
                    real_url = unquote(real_url)
                elif enc == 2 or str(enc) == "2":
                    real_url = unquote(base64.b64decode(real_url).decode("utf-8", errors="ignore"))
                real_url = real_url.replace("\\/", "/").strip()
                if real_url:
                    return real_url, str(pinfo.get("from") or "").strip()
            except Exception:
                pass

        raw_m = self._RE_RAW_MEDIA.search(play_html)
        if raw_m:
            return raw_m.group(1).replace("\\/", "/"), ""
        return "", ""

    def _resolve_single_play_page(self, play_page_url):
        try:
            extracted_url, _ = self._extract_media_from_play_page(play_page_url)
            if not extracted_url:
                return False, "", play_page_url

            ref = play_page_url
            if not self._is_media(extracted_url) and extracted_url.startswith("http"):
                sub_html = self._get(extracted_url, referer=play_page_url)
                sub_m = self._RE_RAW_MEDIA.search(sub_html)
                if sub_m:
                    ref = extracted_url
                    extracted_url = sub_m.group(1).replace("\\/", "/")

            if self._is_media(extracted_url):
                ok, final_url = self._check_and_resolve_media(extracted_url, self._media_header(ref))
                if ok:
                    return True, final_url, ref
        except Exception:
            pass
        return False, "", play_page_url

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or "").strip()
        if url.startswith("//"):
            url = f"https:{url}"

        play_page_ref = f"{self.host}/"
        if "/vod/play/" in url or "/vodplay/" in url:
            play_page_ref = url if url.startswith("http") else self._fix_url(url)

            # 1. 优先解析当前点击的线路
            ok, valid_url, ref = self._resolve_single_play_page(play_page_ref)
            if ok:
                return {
                    "parse": 0,
                    "jx": 0,
                    "playUrl": "",
                    "url": valid_url,
                    "header": self._media_header(ref),
                }

            # 2. 若当前线路返回 404，自动尝试切换同视频其他 sid 线路 (sid 1~4)
            sid_match = self._RE_PLAY_SID.search(play_page_ref)
            if sid_match:
                cur_sid = sid_match.group(2)
                for alt_sid in ("1", "2", "3", "4"):
                    if alt_sid == cur_sid:
                        continue
                    alt_page = self._RE_PLAY_SID.sub(rf"\g<1>{alt_sid}\g<3>", play_page_ref)
                    ok, valid_url, ref = self._resolve_single_play_page(alt_page)
                    if ok:
                        return {
                            "parse": 0,
                            "jx": 0,
                            "playUrl": "",
                            "url": valid_url,
                            "header": self._media_header(ref),
                        }

            return {
                "parse": 1,
                "jx": 0,
                "playUrl": "",
                "url": play_page_ref,
                "header": self._media_header(play_page_ref),
            }

        if not url or not self._is_media(url):
            target = url if url.startswith("http") else play_page_ref
            return {
                "parse": 1,
                "jx": 0,
                "playUrl": "",
                "url": target,
                "header": self._media_header(play_page_ref),
            }

        head = self._media_header(play_page_ref)
        _, final_url = self._check_and_resolve_media(url, head)
        return {
            "parse": 0,
            "jx": 0,
            "playUrl": "",
            "url": final_url or url,
            "header": head,
        }

    def localProxy(self, param):
        return [404, "text/plain", "Disabled"]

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

    def _cards_from_html(self, html_str):
        out = []
        seen = set()
        if not isinstance(html_str, str) or not html_str:
            return out

        for m in self._RE_CARD_PAIR.finditer(html_str):
            vid = m.group(2).strip()
            if not vid or vid in seen:
                continue
            pic = m.group(4).strip()
            full_chunk = m.group(0)
            t_m = self._RE_TITLE_ATTR.search(full_chunk)
            name = self._text(t_m.group(1)) if t_m else ""
            if not name:
                continue

            seen.add(vid)
            after_ctx = html_str[m.end():m.end() + 400]
            rem_m = self._RE_REMARK.search(full_chunk + after_ctx)
            out.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._fix_url(pic),
                "vod_remarks": self._text(rem_m.group(1)) if rem_m else "",
            })

        if not out:
            for m in self._RE_CARD_PAIR_REV.finditer(html_str):
                vid = m.group(4).strip()
                if not vid or vid in seen:
                    continue
                pic = m.group(1).strip()
                full_chunk = m.group(0)
                t_m = self._RE_TITLE_ATTR.search(full_chunk)
                name = self._text(t_m.group(1)) if t_m else ""
                if not name:
                    continue

                seen.add(vid)
                rem_m = self._RE_REMARK.search(full_chunk)
                out.append({
                    "vod_id": vid,
                    "vod_name": name,
                    "vod_pic": self._fix_url(pic),
                    "vod_remarks": self._text(rem_m.group(1)) if rem_m else "",
                })

        return out

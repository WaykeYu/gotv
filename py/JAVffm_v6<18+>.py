# -*- coding: utf-8 -*-
import json
import re
import sys
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlencode
import requests

try:
    from bs4 import BeautifulSoup
except Exception:
    BeautifulSoup = None

sys.path.append("..")
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:
        def init(self, extend=""):
            pass
        def homeContent(self, filter):
            return {}
        def homeVideoContent(self):
            return {}
        def categoryContent(self, tid, pg, filter, extend):
            return {}
        def detailContent(self, array):
            return {}
        def searchContent(self, key, quick, pg="1"):
            return {}
        def playerContent(self, flag, id, vipFlags):
            return {}


class _CardParser(HTMLParser):
    """純標準庫回退解析器，避免部分 TVBox Python 環境缺 bs4 時整站空白。"""
    def __init__(self, base_url):
        super().__init__()
        self.base_url = base_url
        self.cards = []
        self._in_poster = False
        self._poster_depth = 0
        self._cur = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        cls = attr.get("class", "")
        if tag == "div" and "poster" in cls.split():
            self._in_poster = True
            self._poster_depth = 1
            self._cur = {"href": "", "pic": "", "alt": ""}
            return
        if self._in_poster:
            if tag == "div":
                self._poster_depth += 1
            elif tag == "a" and attr.get("href") and not self._cur["href"]:
                self._cur["href"] = urljoin(self.base_url, attr["href"].strip())
            elif tag == "img":
                pic = (
                    attr.get("data-src")
                    or attr.get("data-original")
                    or attr.get("data-lazy-src")
                    or attr.get("src")
                    or ""
                ).strip()
                if pic and not pic.startswith("data:image"):
                    self._cur["pic"] = urljoin(self.base_url, pic)
                if attr.get("alt"):
                    self._cur["alt"] = attr["alt"].strip()

    def handle_endtag(self, tag):
        if self._in_poster and tag == "div":
            self._poster_depth -= 1
            if self._poster_depth <= 0:
                href = (self._cur or {}).get("href", "")
                if "/drama/" in href and "/page/" not in href:
                    self.cards.append({
                        "vod_id": href,
                        "vod_name": self._cur["alt"] or href,
                        "vod_pic": self._cur["pic"],
                        "vod_remarks": "",
                    })
                self._in_poster = False
                self._cur = None


class Spider(BaseSpider):
    BASE_URL = "https://www.javffm.com"
    DRAMA_URL = "https://www.javffm.com/drama/"
    DEFAULT_REFERER = "https://www.javffm.com/"

    TVTYPE_CLASSES = [
        {"type_name": "推薦", "type_id": ""},
        {"type_name": "日本-無碼破解", "type_id": "reducing-mosaic"},
        {"type_name": "日本-素人", "type_id": "amateur"},
        {"type_name": "日本-一本道", "type_id": "9"},
        {"type_name": "無碼破解", "type_id": "7"},
        {"type_name": "亞洲無碼", "type_id": "asian-uncensored"},
    ]

    YEAR_FILTER = {
        "key": "dtyear",
        "name": "年份",
        "value": [
            {"n": "全部", "v": ""},
            {"n": "2026", "v": "2026"},
            {"n": "2025", "v": "2025"},
            {"n": "2024", "v": "2024"},
            {"n": "2023", "v": "2023"},
            {"n": "2022", "v": "2022"},
        ],
    }

    ORDER_FILTER = {
        "key": "orderby",
        "name": "排序",
        "value": [
            {"n": "預設", "v": ""},
            {"n": "按時間", "v": "date"},
            {"n": "總人氣", "v": "view"},
            {"n": "月人氣", "v": "month"},
            {"n": "周人氣", "v": "week"},
            {"n": "日人氣", "v": "day"},
        ],
    }

    def init(self, extend=""):
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            "Referer": self.DRAMA_URL,
            "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
        }
        self.proxies = None
        self._cache = {}
        self._cache_ttl = 120
        self.session = requests.Session()
        self.session.headers.update(self.headers)

        ext = self._normalize_ext(extend)
        base_url = ext.get("base_url") or (
            extend.strip() if isinstance(extend, str) and extend.strip().startswith("http") else ""
        )
        if base_url:
            self.BASE_URL = base_url.rstrip("/")
            self.DRAMA_URL = f"{self.BASE_URL}/drama/"
            self.DEFAULT_REFERER = f"{self.BASE_URL}/"

        cookie = ext.get("cookie")
        if cookie:
            self.session.headers["Cookie"] = str(cookie).strip()

        proxy = ext.get("proxy")
        if proxy:
            self.proxies = {"http": proxy, "https": proxy}

    def _normalize_ext(self, ext):
        if isinstance(ext, dict):
            return dict(ext)
        if isinstance(ext, str) and ext.strip():
            s = ext.strip()
            if s.startswith("{"):
                try:
                    parsed = json.loads(s)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception:
                    pass
            out = {}
            for part in s.split("&"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    out[k.strip()] = v.strip()
            return out
        return {}

    def _is_cf_challenge(self, text):
        if not text:
            return False
        markers = (
            "Just a moment",
            "cf-browser-verification",
            "cf-mitigation",
            "challenge-platform",
            "Enable JavaScript and cookies to continue",
        )
        return any(m in text for m in markers)

    def _fetch_text(self, url, referer=None, timeout=6, retries=1):
        now = time.time()
        cached = self._cache.get(url)
        if cached and (now - cached[0]) < self._cache_ttl:
            return cached[1]

        hdrs = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Upgrade-Insecure-Requests": "1",
        }
        if referer:
            hdrs["Referer"] = referer

        for attempt in range(retries + 1):
            try:
                resp = self.session.get(
                    url,
                    headers=hdrs,
                    proxies=self.proxies,
                    timeout=timeout,
                    allow_redirects=True,
                )
                resp.encoding = resp.apparent_encoding or "utf-8"
                text = resp.text or ""
                if resp.status_code == 200 and not self._is_cf_challenge(text):
                    self._cache[url] = (now, text)
                    return text
                if self._is_cf_challenge(text) or resp.status_code in (403, 404):
                    return ""
                if resp.status_code in (429, 502, 503, 504) and attempt < retries:
                    continue
                return ""
            except Exception:
                if attempt >= retries:
                    return ""
        return ""

    def _post_json(self, url, data, referer=None, timeout=8):
        hdrs = {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
        }
        if referer:
            hdrs["Referer"] = referer
        try:
            resp = self.session.post(
                url,
                data=data,
                headers=hdrs,
                proxies=self.proxies,
                timeout=timeout,
                allow_redirects=True,
            )
            resp.encoding = resp.apparent_encoding or "utf-8"
            text = (resp.text or "").strip()
            if resp.status_code != 200 or self._is_cf_challenge(text):
                return None
            return json.loads(text)
        except Exception:
            return None

    def _parse_dt_ajax_config(self, html):
        cfg = {
            "url": urljoin(self.BASE_URL, "/wp-admin/admin-ajax.php"),
            "url_api": "",
            "play_method": "",
        }
        m_url = re.search(r'["\']?url["\']?\s*:\s*["\']([^"\']+)["\']', html)
        if m_url and "admin-ajax.php" in m_url.group(1):
            cfg["url"] = urljoin(self.BASE_URL, m_url.group(1).replace("\\/", "/"))

        m_api = re.search(r'["\']?url_api["\']?\s*:\s*["\']([^"\']+)["\']', html)
        if m_api:
            cfg["url_api"] = urljoin(self.BASE_URL, m_api.group(1).replace("\\/", "/"))

        m_method = re.search(r'["\']?play_method["\']?\s*:\s*["\']([^"\']+)["\']', html)
        if m_method:
            cfg["play_method"] = m_method.group(1).strip()
        return cfg

    def _format_query(self, pairs):
        parts = []
        for k, v in pairs:
            if v is None or str(v) == "":
                parts.append(k)
            else:
                parts.append(urlencode({k: v}))
        return "&".join(parts)

    def _build_list_urls(self, tid="", pg="1", ext=None):
        ext = self._normalize_ext(ext)
        page = max(1, int(pg or 1))
        tvtype = ext.get("tvtype") or (tid or "")
        year = ext.get("dtyear", "")
        order = ext.get("orderby", "")

        base = self.DRAMA_URL if page == 1 else f"{self.DRAMA_URL}page/{page}/"
        q_raw = self._format_query([("dtyear", year), ("orderby", order), ("tvtype", tvtype)])
        urls = [f"{base}?{q_raw}" if q_raw else base, base]

        if tvtype:
            tv_base = f"{self.BASE_URL}/tvtype/{tvtype}/"
            tv_url = tv_base if page == 1 else f"{tv_base}page/{page}/"
            urls.append(tv_url)

        dedup = []
        for u in urls:
            if u not in dedup:
                dedup.append(u)
        return dedup

    def _extract_pic(self, img):
        if not img:
            return ""
        src = (
            img.get("data-src")
            or img.get("data-original")
            or img.get("data-lazy-src")
            or img.get("src")
            or ""
        ).strip()
        if not src or src.startswith("data:image"):
            return ""
        return urljoin(self.BASE_URL, src)

    def _is_excluded_card(self, el):
        return bool(
            el.find_parent(
                class_=re.compile(r"\b(filters|sidebar|srelacionados|relacion_tab|dtw_content)\b")
            )
        )

    def _parse_cards_html(self, html):
        if not html:
            return []
        videos = []
        seen = set()

        if BeautifulSoup is not None:
            soup = BeautifulSoup(html, "html.parser")
            containers = list(soup.select("div.poster"))
            if not containers:
                containers = list(soup.select("article, div.item, div.box, div.movie-item, div.result-item"))

            for box in containers:
                if self._is_excluded_card(box):
                    continue
                link = box.select_one("a[href*='/drama/']")
                if not link:
                    continue
                vod_url = urljoin(self.BASE_URL, (link.get("href") or "").strip())
                if vod_url.rstrip("/") == self.DRAMA_URL.rstrip("/") or "/page/" in vod_url or vod_url in seen:
                    continue
                img = box.select_one("img") or link.select_one("img")
                title = ((img.get("alt") if img else "") or link.get("title") or "").strip()
                if not title:
                    continue
                seen.add(vod_url)
                videos.append({
                    "vod_id": vod_url,
                    "vod_name": title,
                    "vod_pic": self._extract_pic(img),
                    "vod_remarks": "",
                })

            if not videos:
                for a in soup.select("a[href*='/drama/']"):
                    if self._is_excluded_card(a):
                        continue
                    vod_url = urljoin(self.BASE_URL, (a.get("href") or "").strip())
                    if not re.search(r"/drama/\d+/?$", vod_url) or vod_url in seen:
                        continue
                    img = a.find("img") or (a.parent.find("img") if a.parent else None)
                    title = ((img.get("alt") if img else "") or a.get("title") or a.get_text(" ", strip=True)).strip()
                    if not title:
                        continue
                    seen.add(vod_url)
                    videos.append({
                        "vod_id": vod_url,
                        "vod_name": title,
                        "vod_pic": self._extract_pic(img),
                        "vod_remarks": "",
                    })
        else:
            parser = _CardParser(self.BASE_URL)
            parser.feed(html)
            for item in parser.cards:
                if item["vod_id"] not in seen:
                    seen.add(item["vod_id"])
                    videos.append(item)

        return videos

    def _parse_dramacbox(self, soup):
        meta = {
            "type_name": "JAVFFM",
            "actor": "",
            "director": "",
            "area": "",
            "year": "",
            "updated": "",
        }
        for box in soup.select(".dramacbox .dbl"):
            text = box.get_text(" ", strip=True)
            val_el = box.select_one("a, span")
            val = val_el.get_text(" ", strip=True) if val_el else ""
            if not val and "：" in text:
                val = text.split("：", 1)[1].strip()

            if "類型" in text:
                meta["type_name"] = val or meta["type_name"]
            elif "主演" in text:
                meta["actor"] = val
            elif "導演" in text:
                meta["director"] = val
            elif "地區" in text:
                meta["area"] = val
            elif "年份" in text:
                meta["year"] = val
            elif "更新時間" in text:
                meta["updated"] = val
        return meta

    def _extract_m3u8_candidates(self, text, base_url):
        found = []
        seen = set()
        cleaned = (text or "").replace("\\/", "/").replace("&amp;", "&")

        for m in re.findall(r'https?://[^\s"\'<>\\]+\.m3u8(?:\?[^\s"\'<>\\]*)?', cleaned, re.I):
            if m not in seen:
                seen.add(m)
                found.append(m)

        for m in re.findall(r'(?<!https?:)(?:/|\.\./)[^\s"\'<>\\]+\.m3u8(?:\?[^\s"\'<>\\]*)?', cleaned, re.I):
            full = urljoin(base_url, m)
            if full not in seen:
                seen.add(full)
                found.append(full)

        found.sort(key=lambda u: (0 if ("1080" in u or "2000k" in u) else 1, u))
        return found

    def _collect_dooplay_options(self, vod_url, html, soup=None):
        options = []
        if soup is None or BeautifulSoup is None:
            return options
        for li in soup.select("li.dooplay_player_option"):
            post = (li.get("data-post") or "").strip()
            nume = (li.get("data-nume") or "").strip()
            ptype = (li.get("data-type") or "").strip()
            label = li.get_text(" ", strip=True) or f"線路{nume or len(options) + 1}"
            if post and nume:
                payload = json.dumps({
                    "vod_url": vod_url,
                    "post": post,
                    "nume": nume,
                    "type": ptype,
                }, ensure_ascii=False)
                options.append(f"{label}${payload}")
        return options

    def _collect_sources(self, vod_url, html, soup=None):
        sources = []
        seen_urls = set()

        def add_source(label, url):
            if url and url not in seen_urls:
                seen_urls.add(url)
                sources.append(f"{label}${url}")

        # 0. DooPlay AJAX 播放器選項優先
        for opt in self._collect_dooplay_options(vod_url, html, soup=soup):
            sources.append(opt)

        # 1. 頁面內直接出現的 m3u8
        for idx, m3u8 in enumerate(self._extract_m3u8_candidates(html, vod_url), start=1):
            label = "1080P直連" if ("1080" in m3u8 or "2000k" in m3u8) else f"M3U8線路{idx}"
            add_source(label, m3u8)

        # 2. iframe / video / source
        iframe_urls = []
        if soup is not None:
            for iframe in soup.select("iframe"):
                src = (iframe.get("data-src") or iframe.get("src") or "").strip()
                if not src:
                    continue
                full_src = urljoin(vod_url, src)
                if any(k in full_src.lower() for k in ("facebook.com", "twitter.com", "pinterest.com", "whatsapp.com", "google.com")):
                    continue
                iframe_urls.append(full_src)

            for idx, media in enumerate(soup.select("video, source"), start=1):
                src = (media.get("src") or "").strip()
                if src:
                    add_source(f"媒體直連{idx}", urljoin(vod_url, src))
        else:
            for src in re.findall(r'<iframe[^>]+src="([^"]+)"', html, re.I):
                full_src = urljoin(vod_url, src.strip())
                if not any(k in full_src.lower() for k in ("facebook.com", "twitter.com", "pinterest.com", "whatsapp.com", "google.com")):
                    iframe_urls.append(full_src)

        for idx, frame_url in enumerate(iframe_urls, start=1):
            if ".m3u8" in frame_url.lower():
                add_source(f"HLS線路{idx}", frame_url)
                continue
            frame_html = self._fetch_text(frame_url, referer=vod_url, timeout=6, retries=0)
            m3u8_list = self._extract_m3u8_candidates(frame_html, frame_url)
            if m3u8_list:
                for j, m3u8 in enumerate(m3u8_list, start=1):
                    add_source(f"播放器{idx}-{j}", m3u8)
            else:
                add_source(f"播放器{idx}", frame_url)

        if not sources:
            add_source("網頁嗅探", vod_url)

        return sources

    def homeContent(self, filter):
        filters = {c["type_id"]: [self.YEAR_FILTER, self.ORDER_FILTER] for c in self.TVTYPE_CLASSES}
        return {"class": self.TVTYPE_CLASSES, "filters": filters}

    def homeVideoContent(self):
        for url in self._build_list_urls(tid="", pg="1")[:2]:
            html = self._fetch_text(url, referer=self.DRAMA_URL, timeout=6, retries=1)
            videos = self._parse_cards_html(html)
            if videos:
                return {"list": videos[:24]}
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        videos = []
        for url in self._build_list_urls(tid=tid, pg=pg, ext=extend)[:2]:
            html = self._fetch_text(url, referer=self.DRAMA_URL, timeout=6, retries=1)
            if not html:
                continue
            videos = self._parse_cards_html(html)
            if videos:
                break
        page = int(pg or 1)
        return {
            "page": page,
            "pagecount": page + 1 if videos else page,
            "limit": len(videos),
            "total": 9999,
            "list": videos,
        }

    def detailContent(self, array):
        vod_url = array[0]
        html = self._fetch_text(vod_url, referer=self.DRAMA_URL, timeout=8, retries=1)

        if BeautifulSoup is not None:
            soup = BeautifulSoup(html, "html.parser")
            single = soup.select_one("#single.dtsingle") or soup
            title_el = single.select_one(".sheader .data h1") or single.select_one("h1")
            title = title_el.get_text(strip=True) if title_el else vod_url
            pic = self._extract_pic(single.select_one(".sheader .poster img"))
            meta = self._parse_dramacbox(single)
            rating_el = single.select_one(".dt_rating_vgs")
            rating = rating_el.get_text(strip=True) if rating_el else ""
            remarks = " / ".join(x for x in (meta["updated"], f"{rating}分" if rating else "") if x)
            desc_el = single.select_one(".wp-content p")
            content = desc_el.get_text(" ", strip=True) if desc_el else title
            sources = self._collect_sources(vod_url, html, soup=soup)
        else:
            title_m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
            title = re.sub(r"<[^>]+>", "", title_m.group(1)).strip() if title_m else vod_url
            pic_m = re.search(r'class="poster"[^>]*>.*?<img[^>]+src="([^"]+)"', html, re.S | re.I)
            pic = urljoin(self.BASE_URL, pic_m.group(1).strip()) if pic_m else ""
            meta = {"type_name": "JAVFFM", "actor": "", "director": "", "area": "", "year": "", "updated": ""}
            remarks = ""
            content = title
            sources = self._collect_sources(vod_url, html, soup=None)

        return {
            "list": [{
                "vod_id": vod_url,
                "vod_name": title,
                "vod_pic": pic,
                "type_name": meta["type_name"],
                "vod_year": meta["year"],
                "vod_area": meta["area"],
                "vod_actor": meta["actor"],
                "vod_director": meta["director"],
                "vod_remarks": remarks,
                "vod_content": content,
                "vod_play_from": "JAVFFM",
                "vod_play_url": "#".join(sources),
            }]
        }

    def searchContent(self, key, quick, pg="1"):
        page = max(1, int(pg or 1))
        base = self.BASE_URL if page == 1 else f"{self.BASE_URL}/page/{page}/"
        url = f"{base}?{urlencode({'s': key})}"
        html = self._fetch_text(url, referer=self.DRAMA_URL, timeout=6, retries=1)
        return {"list": self._parse_cards_html(html), "page": page}

    def _resolve_ajax_embed(self, payload_obj):
        vod_url = payload_obj.get("vod_url") or self.DRAMA_URL
        post = payload_obj.get("post")
        nume = payload_obj.get("nume")
        ptype = payload_obj.get("type")

        page_html = self._fetch_text(vod_url, referer=self.DRAMA_URL, timeout=8, retries=0)
        cfg = self._parse_dt_ajax_config(page_html)

        data = None
        if cfg.get("play_method") == "wp_json" and cfg.get("url_api"):
            api_url = f"{cfg['url_api']}{post}?type={ptype}&source={nume}"
            raw = self._fetch_text(api_url, referer=vod_url, timeout=8, retries=0)
            try:
                data = json.loads(raw) if raw else None
            except Exception:
                data = None
        else:
            data = self._post_json(
                cfg["url"],
                data={
                    "action": "doo_player_ajax",
                    "post": post,
                    "nume": nume,
                    "type": ptype,
                },
                referer=vod_url,
            )

        if not isinstance(data, dict):
            return vod_url, 1

        embed_url = (data.get("embed_url") or "").strip()
        if data.get("type") == "dtshcode" and embed_url:
            m_src = re.search(r'src=["\']([^"\']+)["\']', embed_url, re.I)
            if m_src:
                embed_url = urljoin(vod_url, m_src.group(1))
            m3u8s = self._extract_m3u8_candidates(embed_url, vod_url)
            if m3u8s:
                return m3u8s[0], 0
            return embed_url or vod_url, 1

        if embed_url:
            embed_url = urljoin(vod_url, embed_url)
            if re.search(r"\.(m3u8|mp4)(\?|$)", embed_url, re.I):
                return embed_url, 0
            frame_html = self._fetch_text(embed_url, referer=vod_url, timeout=8, retries=0)
            m3u8s = self._extract_m3u8_candidates(frame_html, embed_url)
            if m3u8s:
                return m3u8s[0], 0
            return embed_url, 1

        return vod_url, 1

    def playerContent(self, flag, id, vipFlags):
        raw_id = (id or "").strip()
        play_url = raw_id
        parse = 0 if re.search(r"\.(m3u8|mp4)(\?|$)", raw_id, re.I) else 1

        if raw_id.startswith("{"):
            try:
                obj = json.loads(raw_id)
                if isinstance(obj, dict):
                    play_url, parse = self._resolve_ajax_embed(obj)
            except Exception:
                pass
        elif parse == 1 and play_url.startswith("http"):
            html = self._fetch_text(play_url, referer=self.DRAMA_URL, timeout=8, retries=0)
            m3u8s = self._extract_m3u8_candidates(html, play_url)
            if m3u8s:
                play_url = m3u8s[0]
                parse = 0
            else:
                m = re.search(r'https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*', html, re.I)
                if m:
                    play_url = m.group(0).replace("\\/", "/")
                    parse = 0

        return {
            "parse": parse,
            "playUrl": "",
            "url": play_url,
            "header": {
                "User-Agent": self.headers["User-Agent"],
                "Referer": self.DEFAULT_REFERER,
                "Origin": self.BASE_URL,
            },
        }

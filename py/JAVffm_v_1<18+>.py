# -*- coding: utf-8 -*-
import json
import re
import sys
from urllib.parse import urljoin, urlencode
import requests
from bs4 import BeautifulSoup

sys.path.append("..")
try:
    from base.spider import Spider
except Exception:
    class Spider:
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


class Spider(Spider):
    BASE_URL = "https://www.javffm.com"
    DRAMA_URL = "https://www.javffm.com/drama/"
    DEFAULT_REFERER = "https://www.javffm.com/"

    TVTYPE_CLASSES = [
        {"type_name": "全部", "type_id": ""},
        {"type_name": "無碼破解", "type_id": "7"},
        {"type_name": "日本-素人", "type_id": "amateur"},
        {"type_name": "日本-無碼破解", "type_id": "reducing-mosaic"},
        {"type_name": "日本-一本道", "type_id": "9"},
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
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        if extend and str(extend).startswith("http"):
            self.BASE_URL = str(extend).rstrip("/")
            self.DRAMA_URL = f"{self.BASE_URL}/drama/"
            self.DEFAULT_REFERER = f"{self.BASE_URL}/"

    def _fetch_text(self, url, referer=None, timeout=15):
        hdrs = {}
        if referer:
            hdrs["Referer"] = referer
        resp = self.session.get(url, headers=hdrs, timeout=timeout)
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text

    def _fetch_soup(self, url, referer=None, timeout=15):
        html = self._fetch_text(url, referer=referer, timeout=timeout)
        return BeautifulSoup(html, "html.parser")

    def _normalize_ext(self, ext):
        if isinstance(ext, dict):
            return dict(ext)
        if isinstance(ext, str) and ext.strip():
            try:
                parsed = json.loads(ext)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
            out = {}
            for part in ext.split("&"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    out[k.strip()] = v.strip()
            return out
        return {}

    def _build_list_url(self, tid="", pg="1", ext=None):
        ext = self._normalize_ext(ext)
        page = max(1, int(pg or 1))
        params = {
            "dtyear": ext.get("dtyear", ""),
            "orderby": ext.get("orderby", ""),
            "tvtype": ext.get("tvtype") or (tid or ""),
        }
        query = urlencode(params)
        base = self.DRAMA_URL if page == 1 else f"{self.DRAMA_URL}page/{page}/"
        return f"{base}?{query}" if query else base

    def _is_excluded_card(self, el):
        return bool(
            el.find_parent(
                class_=re.compile(r"\b(filters|sidebar|srelacionados|relacion_tab|dtw_content)\b")
            )
        )

    def _extract_pic(self, img):
        if not img:
            return ""
        src = (
            img.get("data-src")
            or img.get("data-original")
            or img.get("src")
            or ""
        ).strip()
        if not src or src.startswith("data:image"):
            return ""
        return urljoin(self.BASE_URL, src)

    def _parse_cards(self, soup):
        videos = []
        seen = set()

        for poster in soup.select("div.poster"):
            if self._is_excluded_card(poster):
                continue
            link = poster.select_one("a[href*='/drama/']")
            if not link:
                continue
            vod_url = urljoin(self.BASE_URL, (link.get("href") or "").strip())
            if vod_url.rstrip("/") == self.DRAMA_URL.rstrip("/") or vod_url in seen:
                continue

            img = poster.select_one("img")
            pic = self._extract_pic(img)
            title = (
                (img.get("alt") if img else "")
                or link.get("title")
                or poster.get_text(" ", strip=True)
            ).strip()
            if not title:
                continue

            seen.add(vod_url)
            videos.append({
                "vod_id": vod_url,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": "",
            })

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
        cleaned = text.replace("\\/", "/").replace("&amp;", "&")

        # 1. 直接匹配 m3u8 連結（含 qrtuv / tsbfzy 等 CDN）
        for m in re.findall(r'https?://[^\s"\'<>\\]+\.m3u8(?:\?[^\s"\'<>\\]*)?', cleaned, re.I):
            if m not in seen:
                seen.add(m)
                found.append(m)

        # 2. 匹配相對路徑 m3u8
        for m in re.findall(r'(?<!https?:)(?:/|\.\./)[^\s"\'<>\\]+\.m3u8(?:\?[^\s"\'<>\\]*)?', cleaned, re.I):
            full = urljoin(base_url, m)
            if full not in seen:
                seen.add(full)
                found.append(full)

        # 優先把 1080 / 2000k 排在前面
        found.sort(key=lambda u: (0 if ("1080" in u or "2000k" in u) else 1, u))
        return found

    def _collect_sources(self, vod_url, soup):
        raw_html = str(soup)
        sources = []
        seen_urls = set()

        def add_source(label, url):
            if url and url not in seen_urls:
                seen_urls.add(url)
                sources.append(f"{label}${url}")

        # A. 詳情頁直接內嵌或腳本裡的 m3u8
        for idx, m3u8 in enumerate(self._extract_m3u8_candidates(raw_html, vod_url), start=1):
            label = "1080P直連" if ("1080" in m3u8 or "2000k" in m3u8) else f"M3U8線路{idx}"
            add_source(label, m3u8)

        # B. 掃描 iframe / video / source 並嘗試二級嗅探 m3u8
        iframe_urls = []
        for iframe in soup.select("iframe"):
            src = (iframe.get("data-src") or iframe.get("src") or "").strip()
            if not src:
                continue
            full_src = urljoin(vod_url, src)
            if any(k in full_src.lower() for k in ("facebook.com", "twitter.com", "pinterest.com", "whatsapp.com", "google.com")):
                continue
            iframe_urls.append(full_src)

        for idx, frame_url in enumerate(iframe_urls, start=1):
            if ".m3u8" in frame_url.lower():
                add_source(f"HLS線路{idx}", frame_url)
                continue
            try:
                frame_html = self._fetch_text(frame_url, referer=vod_url, timeout=10)
                m3u8_list = self._extract_m3u8_candidates(frame_html, frame_url)
                if m3u8_list:
                    for j, m3u8 in enumerate(m3u8_list, start=1):
                        add_source(f"播放器{idx}-{j}", m3u8)
                else:
                    add_source(f"播放器{idx}", frame_url)
            except Exception:
                add_source(f"播放器{idx}", frame_url)

        for idx, media in enumerate(soup.select("video, source"), start=1):
            src = (media.get("src") or "").strip()
            if src:
                add_source(f"媒體直連{idx}", urljoin(vod_url, src))

        if not sources:
            add_source("網頁嗅探", vod_url)

        return sources

    def homeContent(self, filter):
        filters = {}
        for c in self.TVTYPE_CLASSES:
            filters[c["type_id"]] = [self.YEAR_FILTER, self.ORDER_FILTER]
        return {"class": self.TVTYPE_CLASSES, "filters": filters}

    def homeVideoContent(self):
        soup = self._fetch_soup(self._build_list_url(tid="", pg="1"))
        return {"list": self._parse_cards(soup)[:24]}

    def categoryContent(self, tid, pg, filter, extend):
        url = self._build_list_url(tid=tid, pg=pg, ext=extend)
        soup = self._fetch_soup(url)
        videos = self._parse_cards(soup)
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
        soup = self._fetch_soup(vod_url, referer=self.DRAMA_URL)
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

        sources = self._collect_sources(vod_url, soup)

        vod = {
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
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        page = max(1, int(pg or 1))
        base = self.BASE_URL if page == 1 else f"{self.BASE_URL}/page/{page}/"
        url = f"{base}?{urlencode({'s': key})}"
        soup = self._fetch_soup(url)
        return {"list": self._parse_cards(soup), "page": page}

    def playerContent(self, flag, id, vipFlags):
        play_url = (id or "").strip()
        is_direct = bool(re.search(r"\.(m3u8|mp4)(\?|$)", play_url, re.I))
        parse = 0 if is_direct else 1

        if not is_direct and play_url.startswith("http"):
            try:
                html = self._fetch_text(play_url, referer=self.DRAMA_URL, timeout=12)
                candidates = self._extract_m3u8_candidates(html, play_url)
                if candidates:
                    play_url = candidates[0]
                    parse = 0
                else:
                    m = re.search(r'https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*', html, re.I)
                    if m:
                        play_url = m.group(0).replace("\\/", "/")
                        parse = 0
            except Exception:
                pass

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

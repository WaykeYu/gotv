# coding=utf-8
import re
import json
from html import unescape
from urllib.parse import urljoin, urlparse, quote
import requests
from base.spider import Spider


class Spider(Spider):
    def getName(self):
        return "JavFFM"

    def init(self, extend=""):
        super().init(extend)
        self.site_url = "https://www.javffm.com"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/128.0.0.0 Safari/537.36"
            ),
            "Referer": f"{self.site_url}/",
            "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)

    def _origin_referer(self, url):
        p = urlparse(url)
        if p.scheme and p.netloc:
            return f"{p.scheme}://{p.netloc}/"
        return f"{self.site_url}/"

    def _fetch(self, url, referer=None):
        try:
            hdrs = dict(self.headers)
            hdrs["Referer"] = referer or self._origin_referer(url)
            resp = self.session.get(url, headers=hdrs, timeout=12)
            resp.encoding = resp.apparent_encoding or "utf-8"
            return resp.text
        except Exception:
            return ""

    def _page_url(self, base_url, pg):
        pg = int(pg)
        if pg <= 1:
            return base_url
        return f"{base_url.rstrip('/')}/page/{pg}/"

    def _clean_text(self, text):
        text = re.sub(r"<[^>]+>", " ", text or "")
        text = unescape(text)
        return re.sub(r"\s+", " ", text).strip()

    def _extract_code(self, title):
        m = re.match(r"^([A-Z]{2,6}-\d{2,5})", title or "", re.I)
        return m.group(1).upper() if m else ""

    def _extract_post_id(self, url, html=""):
        for pat in (
            r"/drama/(\d+)/?",
            r'id=["\']post-(\d+)["\']',
            r'rel=["\']shortlink["\'][^>]+href=["\'][^"\']*[?&]p=(\d+)',
        ):
            target = url if "/drama/" in pat else html
            m = re.search(pat, target or "", re.I)
            if m:
                return m.group(1)
        return ""

    def _attr(self, tag_or_seg, names):
        for name in names:
            m = re.search(rf'\b{re.escape(name)}=["\']([^"\']*)["\']', tag_or_seg, re.I)
            if m:
                return m.group(1).strip()
        return ""

    def homeContent(self, filter):
        classes = [
            {"type_name": "日本-無碼破解", "type_id": "https://www.javffm.com/tvtype/reducing-mosaic/"},
            {"type_name": "日本-素人", "type_id": "https://www.javffm.com/tvtype/amateur/"},
            {"type_name": "日本-一本道", "type_id": "https://www.javffm.com/tvtype/9/"},
            {"type_name": "中文字幕", "type_id": "https://www.mvffm.net/category/chinese-subtitles/"},
            {"type_name": "AI成人短劇", "type_id": "https://infshorts.net/tvtype/10/"},
            {"type_name": "電影", "type_id": "https://www.mvffm.net/home/"},
            {"type_name": "連續劇", "type_id": "https://www.mvffm.net/drama/"},
            {"type_name": "韓劇TV", "type_id": "https://korffm.net/"},
        ]
        return {"class": classes}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg)
        target_url = self._page_url(tid, pg)
        html = self._fetch(target_url, referer=tid)
        videos = self._parse_video_list(html, base_url=target_url)
        return {
            "list": videos,
            "page": pg,
            "pagecount": pg + 1 if videos else pg,
            "limit": len(videos),
            "total": 9999,
        }

    def _parse_video_list(self, html, base_url=None):
        base_url = base_url or self.site_url
        videos = []
        seen = set()
        if not html:
            return videos

        # 1. 優先解析 <div class="poster">（切段避免內層多餘 </div> 提早截斷）
        poster_chunks = re.split(
            r'<div[^>]+class=["\'][^"\']*\bposter\b[^"\']*["\'][^>]*>',
            html,
            flags=re.I,
        )
        for chunk in poster_chunks[1:]:
            seg = chunk[:2000]
            a_m = re.search(r'<a[^>]+href=["\']([^"\']+)["\']', seg, re.I)
            img_m = re.search(r'<img\b[^>]*>', seg, re.I)
            if not a_m or not img_m:
                continue

            href = a_m.group(1).strip()
            if not href or href.startswith(("#", "javascript:")):
                continue

            vod_id = urljoin(base_url, href)
            if vod_id in seen:
                continue

            img_tag = img_m.group(0)
            pic = self._attr(img_tag, ("data-src", "data-original", "src"))
            title = self._clean_text(self._attr(img_tag, ("alt", "title")))

            if not title:
                data_m = re.search(
                    r'<div[^>]+class=["\'][^"\']*\bdata\b[^"\']*["\'][^>]*>.*?<a[^>]*>(.*?)</a>',
                    seg,
                    re.S | re.I,
                )
                if data_m:
                    title = self._clean_text(data_m.group(1))
            if not title:
                continue

            upd_m = re.search(
                r'<div[^>]+class=["\'][^"\']*\bupdate\b[^"\']*["\'][^>]*>(.*?)</div>',
                seg,
                re.S | re.I,
            )
            remarks = self._clean_text(upd_m.group(1)) if upd_m else self._extract_code(title)

            seen.add(vod_id)
            videos.append({
                "vod_id": vod_id,
                "vod_name": title,
                "vod_pic": urljoin(base_url, pic) if pic else "",
                "vod_remarks": remarks,
            })

        if videos:
            return videos

        # 2. 備援：解析 <article class="item">
        art_chunks = re.split(
            r'<article[^>]+class=["\'][^"\']*\bitem\b[^"\']*["\'][^>]*>',
            html,
            flags=re.I,
        )
        for chunk in art_chunks[1:]:
            seg = chunk[:3000]
            a_m = (
                re.search(r'<div[^>]+class=["\'][^"\']*\bdata\b[^"\']*["\'][^>]*>.*?<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', seg, re.S | re.I)
                or re.search(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', seg, re.S | re.I)
            )
            if not a_m:
                continue
            href = a_m.group(1).strip()
            if not href or href.startswith(("#", "javascript:")):
                continue
            vod_id = urljoin(base_url, href)
            if vod_id in seen:
                continue

            img_m = re.search(r'<img\b[^>]*>', seg, re.I)
            pic = ""
            alt_title = ""
            if img_m:
                img_tag = img_m.group(0)
                pic = self._attr(img_tag, ("data-src", "data-original", "src"))
                alt_title = self._clean_text(self._attr(img_tag, ("alt", "title")))

            title = self._clean_text(a_m.group(2)) or alt_title
            if not title:
                continue

            upd_m = re.search(
                r'<div[^>]+class=["\'][^"\']*\bupdate\b[^"\']*["\'][^>]*>(.*?)</div>',
                seg,
                re.S | re.I,
            )
            remarks = self._clean_text(upd_m.group(1)) if upd_m else self._extract_code(title)

            seen.add(vod_id)
            videos.append({
                "vod_id": vod_id,
                "vod_name": title,
                "vod_pic": urljoin(base_url, pic) if pic else "",
                "vod_remarks": remarks,
            })

        if videos:
            return videos

        # 3. 最終備援：通用包含圖片的連結
        for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.S | re.I):
            href = m.group(1).strip()
            inner = m.group(2)
            if not href or href.startswith(("#", "javascript:")):
                continue
            if any(x in href for x in ("/page/", "/tag/", "/category/", "/genre/", "/tvtype/", "/login", "/search")):
                continue
            img_m = re.search(r'<img\b[^>]*>', inner, re.I)
            if not img_m:
                continue
            img_tag = img_m.group(0)
            pic = self._attr(img_tag, ("data-src", "data-original", "src"))
            title = self._clean_text(self._attr(img_tag, ("alt", "title")) or inner)
            vod_id = urljoin(base_url, href)
            if not title or vod_id in seen:
                continue
            seen.add(vod_id)
            videos.append({
                "vod_id": vod_id,
                "vod_name": title,
                "vod_pic": urljoin(base_url, pic) if pic else "",
                "vod_remarks": self._extract_code(title),
            })

        return videos

    def _extract_dbl(self, html, label):
        for m in re.finditer(
            r'<div[^>]+class=["\'][^"\']*\bdbl\b[^"\']*["\'][^>]*>(.*?)</div>',
            html,
            re.S | re.I,
        ):
            raw = m.group(1)
            if label in raw:
                cleaned = re.sub(rf"^.*?{re.escape(label)}[：:]\s*", "", raw, count=1, flags=re.S)
                return self._clean_text(cleaned)
        return ""

    def detailContent(self, array):
        vod_url = array[0]
        html = self._fetch(vod_url)

        h1_m = (
            re.search(r'<div[^>]+class=["\'][^"\']*\bdata\b[^"\']*["\'][^>]*>.*?<h1[^>]*>(.*?)</h1>', html, re.S | re.I)
            or re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S | re.I)
        )
        title = self._clean_text(h1_m.group(1)) if h1_m else ""
        if not title:
            t_m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
            title = self._clean_text(t_m.group(1)) if t_m else "影片"

        og_m = re.search(
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            html,
            re.I,
        )
        pic = urljoin(vod_url, og_m.group(1).strip()) if og_m else ""

        code = self._extract_dbl(html, "番號") or self._extract_code(title)
        genre = self._extract_dbl(html, "類型")
        actor = self._extract_dbl(html, "主演")
        director = self._extract_dbl(html, "導演")
        area = self._extract_dbl(html, "地區")
        year = self._extract_dbl(html, "年份")
        updated = self._extract_dbl(html, "更新時間")

        api_m = re.search(r'"url_api"\s*:\s*"([^"]+)"', html)
        api_base = (
            unescape(api_m.group(1)).replace(r"\/", "/")
            if api_m
            else urljoin(vod_url, "/wp-json/dooplayer/v1/post/")
        )
        post_id = self._extract_post_id(vod_url, html)

        tab_m = re.search(
            r'<ul[^>]+class=["\'][^"\']*idTabs[^"\']*["\'][^>]*>.*?<a[^>]*>(.*?)</a>',
            html,
            re.S | re.I,
        )
        source_label = self._clean_text(tab_m.group(1)) if tab_m else "FLV 1"

        opts = list(
            re.finditer(
                r'<a\b[^>]*class=["\'][^"\']*dooplay_player_option[^"\']*["\'][^>]*>(.*?)</a>',
                html,
                re.S | re.I,
            )
        )
        play_items = []
        if opts and post_id:
            for idx, om in enumerate(opts, start=1):
                tag = om.group(0)
                label = self._clean_text(om.group(1)) or f"HD-{idx}"
                nume = self._attr(tag, ("data-nume",)) or str(idx)
                ptype = self._attr(tag, ("data-type",)) or "drama"
                direct = self._attr(tag, ("data-url", "data-src", "data-href"))
                if direct:
                    play_items.append(f"{label}${urljoin(vod_url, direct)}")
                else:
                    payload = json.dumps({
                        "mode": "wp_json",
                        "page": vod_url,
                        "api": api_base,
                        "post": post_id,
                        "nume": nume,
                        "type": ptype,
                    }, ensure_ascii=False)
                    play_items.append(f"{label}${payload}")
        elif post_id:
            payload = json.dumps({
                "mode": "wp_json",
                "page": vod_url,
                "api": api_base,
                "post": post_id,
                "nume": "1",
                "type": "drama",
            }, ensure_ascii=False)
            play_items.append(f"HD${payload}")
        else:
            play_items.append(f"網頁嗅探${vod_url}")

        vod = {
            "vod_id": vod_url,
            "vod_name": title,
            "vod_pic": pic,
            "type_name": genre,
            "vod_actor": actor,
            "vod_director": director,
            "vod_area": area,
            "vod_year": year,
            "vod_remarks": " | ".join(x for x in (code, updated) if x),
            "vod_play_from": source_label,
            "vod_play_url": "#".join(play_items),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        search_url = f"{self.site_url}/?s={quote(key)}"
        html = self._fetch(search_url)
        videos = self._parse_video_list(html, base_url=search_url)
        return {"list": videos, "page": int(pg)}

    def playerContent(self, flag, id, vipFlags):
        raw = (id or "").strip()
        if raw.startswith("{"):
            page_ref = f"{self.site_url}/"
            try:
                info = json.loads(raw)
                page_ref = info.get("page") or page_ref
                api_base = (
                    info.get("api") or urljoin(page_ref, "/wp-json/dooplayer/v1/post/")
                ).rstrip("/")
                post_id = info.get("post", "")
                ptype = info.get("type", "drama")
                nume = info.get("nume", "1")

                endpoint = f"{api_base}/{post_id}"
                hdrs = dict(self.headers)
                hdrs["Referer"] = page_ref
                resp = self.session.get(
                    endpoint,
                    params={"type": ptype, "nume": nume},
                    headers=hdrs,
                    timeout=12,
                )
                txt = resp.text.replace(r"\/", "/")
                embed_url = ""
                if txt.lstrip().startswith("{"):
                    data = json.loads(txt)
                    if isinstance(data, dict):
                        for k in ("embed_url", "url", "src", "player_url"):
                            v = data.get(k)
                            if isinstance(v, str) and v.startswith("http"):
                                embed_url = unescape(v)
                                break
                if not embed_url:
                    m = re.search(
                        r'(https?://[^\s"\'<>]+(?:\.m3u8|\.mp4|embed|player)[^\s"\'<>]*)',
                        txt,
                        re.I,
                    )
                    if m:
                        embed_url = unescape(m.group(1))

                if embed_url:
                    is_direct = bool(re.search(r"\.(?:m3u8|mp4)(?:\?|$)", embed_url, re.I))
                    return {
                        "parse": 0 if is_direct else 1,
                        "playUrl": "",
                        "url": embed_url,
                        "header": json.dumps(
                            {"User-Agent": self.headers["User-Agent"], "Referer": page_ref},
                            ensure_ascii=False,
                        ),
                    }
            except Exception:
                pass

            return {
                "parse": 1,
                "playUrl": "",
                "url": page_ref,
                "header": json.dumps(
                    {"User-Agent": self.headers["User-Agent"], "Referer": page_ref},
                    ensure_ascii=False,
                ),
            }

        page_ref = self._origin_referer(raw)
        is_direct = bool(re.search(r"\.(?:m3u8|mp4)(?:\?|$)", raw, re.I))
        return {
            "parse": 0 if is_direct else 1,
            "playUrl": "",
            "url": raw,
            "header": json.dumps(
                {"User-Agent": self.headers["User-Agent"], "Referer": page_ref},
                ensure_ascii=False,
            ),
        }

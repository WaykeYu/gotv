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
        base = base_url.rstrip("/")
        return f"{base}/page/{pg}/"

    def _clean_text(self, text):
        text = re.sub(r"<[^>]+>", " ", text or "")
        text = unescape(text)
        return re.sub(r"\s+", " ", text).strip()

    def _extract_post_id(self, url, html=""):
        for pat in (
            r'rel=["\']shortlink["\'][^>]+href=["\'][^"\']*[?&]p=(\d+)',
            r'/drama/(\d+)/?',
            r'id=["\']post-(\d+)["\']',
        ):
            m = re.search(pat, html if "shortlink" in pat or "post-" in pat else url, re.I)
            if m:
                return m.group(1)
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

        article_re = re.compile(
            r'<article[^>]+class=["\'][^"\']*\bitem\b[^"\']*["\'][^>]*>(.*?)</article>',
            re.S | re.I,
        )
        for m in article_re.finditer(html):
            block = m.group(1)
            href_m = (
                re.search(r'<div[^>]+class=["\'][^"\']*\bdata\b[^"\']*["\'][^>]*>.*?<a[^>]+href=["\']([^"\']+)["\']', block, re.S | re.I)
                or re.search(r'<a[^>]+href=["\']([^"\']+)["\']', block, re.S | re.I)
            )
            if not href_m:
                continue
            vod_id = urljoin(base_url, href_m.group(1).strip())
            if vod_id in seen:
                continue

            img_m = re.search(
                r'<img[^>]+(?:data-src|data-original|src)=["\']([^"\']+)["\']',
                block,
                re.I,
            )
            pic_url = urljoin(base_url, img_m.group(1).strip()) if img_m else ""

            remark_m = re.search(
                r'<div[^>]+class=["\'][^"\']*\bupdate\b[^"\']*["\'][^>]*>(.*?)</div>',
                block,
                re.S | re.I,
            )
            remarks = self._clean_text(remark_m.group(1)) if remark_m else ""

            title_m = (
                re.search(r'<div[^>]+class=["\'][^"\']*\bdata\b[^"\']*["\'][^>]*>.*?<a[^>]*>(.*?)</a>', block, re.S | re.I)
                or re.search(r'<img[^>]+alt=["\']([^"\']+)["\']', block, re.I)
            )
            title = self._clean_text(title_m.group(1)) if title_m else ""
            if not title:
                continue

            seen.add(vod_id)
            videos.append({
                "vod_id": vod_id,
                "vod_name": title,
                "vod_pic": pic_url,
                "vod_remarks": remarks,
            })

        if videos:
            return videos

        card_pattern = re.compile(
            r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
            re.S | re.I,
        )
        for m in card_pattern.finditer(html):
            href = m.group(1).strip()
            inner = m.group(2)
            if not href or href.startswith(("#", "javascript:")):
                continue
            if any(x in href for x in ("/page/", "/tag/", "/category/", "/genre/", "/tvtype/", "/login", "/search")):
                continue
            img_m = re.search(
                r'(?:data-src|data-original|src)=["\']([^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']',
                inner,
                re.I,
            )
            if not img_m:
                continue
            full_url = urljoin(base_url, href)
            if full_url in seen:
                continue
            alt_m = re.search(r'alt=["\']([^"\']+)["\']', inner, re.I)
            title = self._clean_text(alt_m.group(1) if alt_m else inner)
            if not title:
                continue
            seen.add(full_url)
            videos.append({
                "vod_id": full_url,
                "vod_name": title,
                "vod_pic": urljoin(base_url, img_m.group(1).strip()),
                "vod_remarks": "",
            })
        return videos

    def _extract_dbl(self, html, label):
        m = re.search(
            rf'<div[^>]+class=["\'][^"\']*\bdbl\b[^"\']*["\'][^>]*>\s*{re.escape(label)}[：:]\s*(.*?)</div>',
            html,
            re.S | re.I,
        )
        return self._clean_text(m.group(1)) if m else ""

    def detailContent(self, array):
        vod_url = array[0]
        html = self._fetch(vod_url)

        h1_m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S | re.I)
        title_m = re.search(r'<title[^>]*>(.*?)</title>', html, re.S | re.I)
        title = self._clean_text(h1_m.group(1) if h1_m else (title_m.group(1) if title_m else "影片"))

        pic_m = re.search(
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            html,
            re.I,
        )
        pic = urljoin(vod_url, pic_m.group(1).strip()) if pic_m else ""

        code = self._extract_dbl(html, "番號")
        genre = self._extract_dbl(html, "類型")
        actor = self._extract_dbl(html, "主演")
        director = self._extract_dbl(html, "導演")
        area = self._extract_dbl(html, "地區")
        year = self._extract_dbl(html, "年份")
        updated = self._extract_dbl(html, "更新時間")

        api_m = re.search(r'"url_api"\s*:\s*"([^"]+)"', html)
        api_base = unescape(api_m.group(1)).replace(r"\/", "/") if api_m else urljoin(vod_url, "/wp-json/dooplayer/v1/post/")
        post_id = self._extract_post_id(vod_url, html)

        tab_m = re.search(r'<ul[^>]+class=["\'][^"\']*idTabs[^"\']*["\'][^>]*>(.*?)</ul>', html, re.S | re.I)
        source_label = self._clean_text(tab_m.group(1)) if tab_m else "FLV 1"

        opts = list(re.finditer(r'<a[^>]+class=["\'][^"\']*dooplay_player_option[^"\']*["\'][^>]*>(.*?)</a>', html, re.S | re.I))
        play_items = []
        if opts and post_id:
            for idx, om in enumerate(opts, start=1):
                tag = om.group(0)
                label = self._clean_text(om.group(1)) or f"HD-{idx}"
                nume = (re.search(r'data-nume=["\']([^"\']+)["\']', tag, re.I) or [None, str(idx)])[1]
                ptype = (re.search(r'data-type=["\']([^"\']+)["\']', tag, re.I) or [None, "drama"])[1]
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
            "vod_play_from": source_label or "JavFFM",
            "vod_play_url": "#".join(play_items),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        search_url = f"{self.site_url}/?s={quote(key)}"
        html = self._fetch(search_url)
        videos = self._parse_video_list(html, base_url=search_url)
        return {"list": videos, "page": int(pg)}

    def playerContent(self, flag, id, vipFlags):
        raw = id.strip()
        if raw.startswith("{"):
            try:
                info = json.loads(raw)
                page_ref = info.get("page") or f"{self.site_url}/"
                api_base = (info.get("api") or urljoin(page_ref, "/wp-json/dooplayer/v1/post/")).rstrip("/")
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
                data = resp.json() if resp.text.lstrip().startswith("{") else {}
                embed_url = ""
                if isinstance(data, dict):
                    for k in ("embed_url", "url", "src", "player_url"):
                        v = data.get(k)
                        if isinstance(v, str) and v.startswith("http"):
                            embed_url = unescape(v).replace(r"\/", "/")
                            break

                if embed_url:
                    is_direct = bool(re.search(r"\.(?:m3u8|mp4)(?:\?|$)", embed_url, re.I))
                    return {
                        "parse": 0 if is_direct else 1,
                        "playUrl": "",
                        "url": embed_url,
                        "header": json.dumps({"User-Agent": self.headers["User-Agent"], "Referer": page_ref}, ensure_ascii=False),
                    }
            except Exception:
                pass

            page_ref = json.loads(raw).get("page") or f"{self.site_url}/"
            return {
                "parse": 1,
                "playUrl": "",
                "url": page_ref,
                "header": json.dumps({"User-Agent": self.headers["User-Agent"], "Referer": page_ref}, ensure_ascii=False),
            }

        page_ref = self._origin_referer(raw)
        is_direct = bool(re.search(r"\.(?:m3u8|mp4)(?:\?|$)", raw, re.I))
        return {
            "parse": 0 if is_direct else 1,
            "playUrl": "",
            "url": raw,
            "header": json.dumps({"User-Agent": self.headers["User-Agent"], "Referer": page_ref}, ensure_ascii=False),
        }

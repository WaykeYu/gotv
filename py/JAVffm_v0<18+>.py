# coding=utf-8
import re
import json
from html import unescape
from urllib.parse import urljoin, urlparse, quote
import requests
from bs4 import BeautifulSoup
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

    def _make_soup(self, html):
        try:
            return BeautifulSoup(html, "lxml")
        except Exception:
            return BeautifulSoup(html, "html.parser")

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

        soup = self._make_soup(html)

        # 1. 優先解析 <div class="poster">（相容多層 div 結構）
        for poster in soup.select("div.poster"):
            a = poster.find("a", href=True)
            img = poster.find("img")
            if not a or not img:
                continue

            href = a["href"].strip()
            if not href or href.startswith(("#", "javascript:")):
                continue

            vod_id = urljoin(base_url, href)
            if vod_id in seen:
                continue

            pic = img.get("data-src") or img.get("data-original") or img.get("src") or ""
            title = self._clean_text(img.get("alt") or "")
            if not title:
                parent = poster.parent
                title_el = parent.select_one(".data h3 a, .data a, h3 a") if parent else None
                title = self._clean_text(title_el.get_text(" ") if title_el else "")
            if not title:
                continue

            update_el = poster.select_one(".update")
            remarks = self._clean_text(update_el.get_text(" ")) if update_el else self._extract_code(title)

            seen.add(vod_id)
            videos.append({
                "vod_id": vod_id,
                "vod_name": title,
                "vod_pic": urljoin(base_url, pic.strip()) if pic else "",
                "vod_remarks": remarks,
            })

        if videos:
            return videos

        # 2. 備援：解析 <article class="item">
        for art in soup.select("article.item"):
            a = art.select_one(".data h3 a, .data a, .poster a[href], a[href]")
            if not a or not a.get("href"):
                continue
            vod_id = urljoin(base_url, a["href"].strip())
            if vod_id in seen:
                continue

            img = art.select_one(".poster img, img")
            pic = ""
            alt_title = ""
            if img:
                pic = img.get("data-src") or img.get("data-original") or img.get("src") or ""
                alt_title = self._clean_text(img.get("alt") or "")

            title = self._clean_text(a.get_text(" ")) or alt_title
            if not title:
                continue

            update_el = art.select_one(".update")
            remarks = self._clean_text(update_el.get_text(" ")) if update_el else self._extract_code(title)

            seen.add(vod_id)
            videos.append({
                "vod_id": vod_id,
                "vod_name": title,
                "vod_pic": urljoin(base_url, pic.strip()) if pic else "",
                "vod_remarks": remarks,
            })

        if videos:
            return videos

        # 3. 最終備援：通用連結卡片
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href or href.startswith(("#", "javascript:")):
                continue
            if any(x in href for x in ("/page/", "/tag/", "/category/", "/genre/", "/tvtype/", "/login", "/search")):
                continue
            img = a.find("img")
            if not img:
                continue
            pic = img.get("data-src") or img.get("data-original") or img.get("src") or ""
            title = self._clean_text(img.get("alt") or a.get_text(" "))
            vod_id = urljoin(base_url, href)
            if not title or vod_id in seen:
                continue
            seen.add(vod_id)
            videos.append({
                "vod_id": vod_id,
                "vod_name": title,
                "vod_pic": urljoin(base_url, pic.strip()) if pic else "",
                "vod_remarks": self._extract_code(title),
            })

        return videos

    def _extract_dbl(self, soup, label):
        for box in soup.select("div.dramacbox div.dbl"):
            txt = box.get_text(" ", strip=True)
            if label in txt:
                cleaned = re.sub(rf"^.*?{re.escape(label)}[：:]\s*", "", txt, count=1)
                return self._clean_text(cleaned)
        return ""

    def detailContent(self, array):
        vod_url = array[0]
        html = self._fetch(vod_url)
        soup = self._make_soup(html)

        h1 = soup.select_one(".data h1, h1")
        title = self._clean_text(h1.get_text(" ") if h1 else "")
        if not title:
            title_el = soup.find("title")
            title = self._clean_text(title_el.get_text(" ") if title_el else "影片")

        og_img = soup.find("meta", attrs={"property": "og:image"})
        pic = urljoin(vod_url, og_img["content"].strip()) if og_img and og_img.get("content") else ""

        code = self._extract_dbl(soup, "番號") or self._extract_code(title)
        genre = self._extract_dbl(soup, "類型")
        actor = self._extract_dbl(soup, "主演")
        director = self._extract_dbl(soup, "導演")
        area = self._extract_dbl(soup, "地區")
        year = self._extract_dbl(soup, "年份")
        updated = self._extract_dbl(soup, "更新時間")

        api_m = re.search(r'"url_api"\s*:\s*"([^"]+)"', html)
        api_base = unescape(api_m.group(1)).replace(r"\/", "/") if api_m else urljoin(vod_url, "/wp-json/dooplayer/v1/post/")
        post_id = self._extract_post_id(vod_url, html)

        tab_el = soup.select_one(".jujilist .single_tabs ul.idTabs li a, ul.idTabs li a")
        source_label = self._clean_text(tab_el.get_text(" ") if tab_el else "") or "FLV 1"

        opts = soup.select("a.dooplay_player_option")
        play_items = []
        if opts and post_id:
            for idx, opt in enumerate(opts, start=1):
                label = self._clean_text(opt.get_text(" ")) or f"HD-{idx}"
                nume = (opt.get("data-nume") or str(idx)).strip()
                ptype = (opt.get("data-type") or "drama").strip()
                direct = (opt.get("data-url") or opt.get("data-src") or opt.get("data-href") or "").strip()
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
                    m = re.search(r'(https?://[^\s"\'<>]+(?:\.m3u8|\.mp4|embed|player)[^\s"\'<>]*)', txt, re.I)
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

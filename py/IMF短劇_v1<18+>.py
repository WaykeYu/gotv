# coding=utf-8
# !/usr/bin/python
import sys
import re
import urllib.parse
import requests
from bs4 import BeautifulSoup

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):
    def getName(self):
        return "INF短劇"

    def init(self, extend=""):
        self.host = "https://infshorts.net"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Referer": self.host + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)

    def _get_html(self, url, timeout=15):
        # 1. 優先嘗試 Spider 內建 fetch
        try:
            rsp = self.fetch(url, headers=self.headers, timeout=timeout)
            text = getattr(rsp, "text", "") or ""
            if len(text) > 200 and "<html" in text.lower():
                return text
        except Exception:
            pass

        # 2. 備援改用 requests.Session
        try:
            resp = self.session.get(url, headers=self.headers, timeout=timeout, allow_redirects=True)
            resp.encoding = resp.apparent_encoding or "utf-8"
            return resp.text or ""
        except Exception:
            return ""

    def isVideoFormat(self, url):
        return any(ext in (url or "").lower() for ext in [".m3u8", ".mp4", ".flv", ".mkv"])

    def manualVideoCheck(self):
        pass

    def homeContent(self, filter):
        classes = [{"type_name": "全部短劇", "type_id": "drama"}]

        tvtype_values = [
            {"n": "全部", "v": ""},
            {"n": "腦洞懸疑短劇", "v": "7"},
            {"n": "穿越短劇", "v": "4"},
            {"n": "現代短劇", "v": "3"},
            {"n": "擦邊短劇", "v": "5"},
            {"n": "戀愛短劇", "v": "1"},
            {"n": "古裝短劇", "v": "6"},
            {"n": "反轉短劇", "v": "2"},
            {"n": "AI漫劇", "v": "8"},
            {"n": "AI成人短劇", "v": "10"},
        ]

        year_values = [
            {"n": "全部", "v": ""},
            {"n": "2026", "v": "2026"},
            {"n": "2025", "v": "2025"},
            {"n": "2024", "v": "2024"},
            {"n": "2023", "v": "2023"},
        ]

        order_values = [
            {"n": "預設", "v": ""},
            {"n": "按更新", "v": "modified"},
            {"n": "總人氣", "v": "view"},
            {"n": "月人氣", "v": "month"},
            {"n": "周人氣", "v": "week"},
            {"n": "日人氣", "v": "day"},
        ]

        filters = {
            "drama": [
                {"key": "tvtype", "name": "類型", "value": tvtype_values},
                {"key": "dtyear", "name": "年份", "value": year_values},
                {"key": "orderby", "name": "排序", "value": order_values},
            ]
        }

        html = self._get_html(f"{self.host}/drama/")
        videos = self._parse_list(html)

        return {
            "class": classes,
            "filters": filters,
            "list": videos,
        }

    def homeVideoContent(self):
        html = self._get_html(f"{self.host}/drama/")
        return {"list": self._parse_list(html)}

    def _build_drama_url(self, tid, pg, dtyear="", orderby="", tvtype=""):
        pg_str = str(pg or "1")
        base = f"{self.host}/{tid}/" if pg_str == "1" else f"{self.host}/{tid}/page/{pg_str}/"
        query_parts = []
        for k, v in (("dtyear", dtyear), ("orderby", orderby), ("tvtype", tvtype)):
            if v:
                query_parts.append(f"{k}={urllib.parse.quote(str(v))}")
            else:
                query_parts.append(k)
        return f"{base}?{'&'.join(query_parts)}"

    def categoryContent(self, tid, pg, filter, extend):
        ext = extend if isinstance(extend, dict) else {}
        dtyear = ext.get("dtyear", "")
        orderby = ext.get("orderby", "")
        tvtype = ext.get("tvtype", "")

        url = self._build_drama_url(tid, pg, dtyear=dtyear, orderby=orderby, tvtype=tvtype)
        html = self._get_html(url)
        videos = self._parse_list(html)

        # 若帶篩選參數抓不到，嘗試不帶空參數的純分頁網址
        if not videos and not any([dtyear, orderby, tvtype]):
            pg_str = str(pg or "1")
            fallback_url = f"{self.host}/{tid}/" if pg_str == "1" else f"{self.host}/{tid}/page/{pg_str}/"
            videos = self._parse_list(self._get_html(fallback_url))

        return {
            "list": videos,
            "page": int(pg or 1),
            "pagecount": 9999,
            "limit": len(videos) if videos else 20,
            "total": 999999,
        }

    def _clean_pic(self, img):
        if not img:
            return ""
        for attr in ("data-src", "data-lazy-src", "src"):
            val = (img.get(attr) or "").strip()
            if val and not val.startswith("data:image/"):
                return urllib.parse.urljoin(self.host, val)
        return ""

    def detailContent(self, array):
        ids = array[0]
        url = ids if ids.startswith("http") else urllib.parse.urljoin(self.host, ids)
        html = self._get_html(url)
        if not html:
            return {"list": []}

        soup = BeautifulSoup(html, "html.parser")
        container = soup.select_one(".content.right") or soup

        h1 = container.find("h1")
        title = h1.get_text(strip=True) if h1 else ""
        if not title and soup.title:
            title = soup.title.get_text(strip=True).split("-")[0].strip()

        pic = ""
        poster_img = container.select_one(".sheader .poster img")
        if poster_img:
            pic = self._clean_pic(poster_img)
        if not pic:
            og_img = soup.find("meta", property="og:image")
            if og_img and og_img.get("content"):
                pic = og_img["content"].strip()

        meta_info = {}
        for dbl in container.select(".dramacbox .dbl"):
            text = dbl.get_text(" ", strip=True)
            if "：" in text:
                k, v = text.split("：", 1)
                meta_info[k.strip()] = v.strip()

        remarks = meta_info.get("狀態", "")
        area = meta_info.get("地區", "")
        year = meta_info.get("上映", "")
        dtype = meta_info.get("類型", "")
        update_time = meta_info.get("更新時間", "")

        actors = ""
        for sg in container.select("#cast .sgeneros"):
            sg_text = sg.get_text(" ", strip=True)
            if "演員" in sg_text:
                actors = re.sub(r"^演員\s*[:：]?\s*", "", sg_text).strip()
                break
        if not actors:
            actors = meta_info.get("主演", "")

        director = meta_info.get("導演", "")

        desc_p = container.select_one(".wp-content p")
        content = desc_p.get_text(strip=True) if desc_p else ""
        if not content:
            og_desc = soup.find("meta", property="og:description")
            if og_desc and og_desc.get("content"):
                content = og_desc["content"].strip()

        if update_time:
            content = f"更新時間：{update_time}\n{content}".strip()

        play_list = []
        ep_links = soup.select(
            'a[href*="/episode/"], a[href*="/ep/"], .episode-list a, .playlist a, .video-list a, .wp-block-button a'
        )
        if ep_links:
            seen_urls = set()
            for a in ep_links:
                href = (a.get("href") or "").strip()
                name = a.get_text(strip=True)
                if not href or href.startswith("#") or href in seen_urls:
                    continue
                full_href = urllib.parse.urljoin(self.host, href)
                if full_href == url:
                    continue
                seen_urls.add(full_href)
                if not name:
                    name = f"第{len(play_list) + 1}集"
                play_list.append(f"{name}${full_href}")

        if not play_list:
            play_list.append(f"{remarks or '播放全集'}${url}")

        vod = {
            "vod_id": url,
            "vod_name": title or "未命名短劇",
            "vod_pic": pic,
            "vod_remarks": remarks,
            "vod_year": year,
            "vod_area": area,
            "type_name": dtype,
            "vod_actor": actors,
            "vod_director": director,
            "vod_content": content,
            "vod_play_from": "INF短劇",
            "vod_play_url": "#".join(play_list),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        encoded_key = urllib.parse.quote(key)
        url = f"{self.host}/?s={encoded_key}" if str(pg) == "1" else f"{self.host}/page/{pg}/?s={encoded_key}"
        html = self._get_html(url)
        return {"list": self._parse_list(html), "page": int(pg or 1)}

    def _proxy_prefix(self):
        get_proxy = getattr(self, "getProxyUrl", None)
        if callable(get_proxy):
            try:
                prefix = get_proxy()
                if prefix:
                    return prefix.rstrip("/")
            except Exception:
                pass
        return "http://127.0.0.1:9978/proxy?do=py"

    def _proxy_url(self, action, target_url, referer=""):
        prefix = self._proxy_prefix()
        sep = "&" if "?" in prefix else "?"
        payload = urllib.parse.quote(target_url, safe="")
        ref = urllib.parse.quote(referer or (self.host + "/"), safe="")
        return f"{prefix}{sep}action={action}&url={payload}&ref={ref}"

    def _build_stream_headers(self, url):
        parsed = urllib.parse.urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else self.host
        return {
            "User-Agent": self.headers["User-Agent"],
            "Referer": self.host + "/",
            "Origin": origin,
        }

    def playerContent(self, flag, id, vipFlags):
        url = (id or "").strip()
        if not url:
            return {"parse": 0, "url": "", "header": self.headers}

        if self.isVideoFormat(url):
            headers = self._build_stream_headers(url)
            try:
                rsp = self.fetch(url, headers=headers, timeout=10)
                text = getattr(rsp, "text", "") or ""
                if "#EXTM3U" in text and "EXT-X-KEY" in text:
                    key_match = re.search(r'URI="([^"]+)"', text)
                    if key_match:
                        key_url = urllib.parse.urljoin(url, key_match.group(1))
                        key_rsp = self.fetch(key_url, headers=headers, timeout=8)
                        if getattr(key_rsp, "status_code", 200) != 200 or not getattr(key_rsp, "content", b""):
                            return {
                                "parse": 0,
                                "url": self._proxy_url("m3u8", url, self.host + "/"),
                                "header": headers,
                            }
            except Exception:
                pass

            return {"parse": 0, "url": url, "header": headers}

        html = self._get_html(url)
        if html:
            m3u8_match = re.search(r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', html)
            if m3u8_match:
                return self.playerContent(flag, m3u8_match.group(1).replace("\\/", "/"), vipFlags)

            mp4_match = re.search(r'(https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*)', html)
            if mp4_match:
                mp4_url = mp4_match.group(1).replace("\\/", "/")
                return {"parse": 0, "url": mp4_url, "header": self._build_stream_headers(mp4_url)}

            soup = BeautifulSoup(html, "html.parser")
            source = soup.find("source", src=True) or soup.find("video", src=True)
            if source:
                return self.playerContent(flag, urllib.parse.urljoin(self.host, source["src"]), vipFlags)

            iframe = soup.find("iframe", src=True)
            if iframe:
                return {
                    "parse": 1,
                    "url": urllib.parse.urljoin(self.host, iframe["src"]),
                    "header": self.headers,
                }

        return {"parse": 1, "url": url, "header": self.headers}

    def localProxy(self, param):
        action = param.get("action", "")
        target_url = urllib.parse.unquote(param.get("url", ""))
        referer = urllib.parse.unquote(param.get("ref", "")) or (self.host + "/")
        if not target_url:
            return [404, "text/plain", "", ""]

        parsed = urllib.parse.urlparse(target_url)
        headers = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": referer,
            "Origin": f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else self.host,
        }

        if action == "key":
            rsp = self.session.get(target_url, headers=headers, timeout=10)
            return [rsp.status_code, "application/octet-stream", rsp.content, ""]

        if action == "m3u8":
            rsp = self.session.get(target_url, headers=headers, timeout=12)
            lines = []
            for line in (rsp.text or "").splitlines():
                stripped = line.strip()
                if stripped.startswith("#EXT-X-KEY:") and "URI=" in stripped:
                    m = re.search(r'URI="([^"]+)"', stripped)
                    if m:
                        abs_key = urllib.parse.urljoin(target_url, m.group(1))
                        proxied_key = self._proxy_url("key", abs_key, referer)
                        line = re.sub(r'URI="[^"]+"', f'URI="{proxied_key}"', line)
                lines.append(line)
            return [200, "application/vnd.apple.mpegurl", "\n".join(lines), ""]

        return [200, "video/MP2T", "", target_url]

    def _parse_list(self, html):
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")
        videos = []
        seen_urls = set()

        posters = [
            p for p in soup.select(".poster")
            if not p.find_parent(class_="sheader")
        ]

        for poster in posters:
            try:
                link = poster.select_one('a[href*="/drama/"]') or poster.find("a", href=True)
                if not link:
                    continue
                href = urllib.parse.urljoin(self.host, (link.get("href") or "").strip())
                if not href or href in seen_urls or "/page/" in href:
                    continue

                img = poster.find("img")
                pic = self._clean_pic(img)
                title = ""
                if img:
                    title = (img.get("alt") or img.get("title") or "").strip()
                if not title:
                    title = (link.get("title") or link.get_text(strip=True) or "").strip()
                if not title:
                    continue

                upinfo = poster.select_one(".upinfo")
                dramatype = poster.select_one(".dramaleixing")
                upyear = poster.select_one(".update.upyear")

                remarks_parts = [
                    el.get_text(strip=True)
                    for el in (upinfo, dramatype, upyear)
                    if el and el.get_text(strip=True)
                ]

                seen_urls.add(href)
                videos.append({
                    "vod_id": href,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": " / ".join(remarks_parts),
                })
            except Exception:
                continue

        # 備援：若頁面沒有 .poster 片卡，改抓包含圖片的 /drama/ 連結
        if not videos:
            for a in soup.select('a[href*="/drama/"]'):
                href = urllib.parse.urljoin(self.host, (a.get("href") or "").strip())
                if not href or href in seen_urls or "/page/" in href or href.rstrip("/").endswith("/drama"):
                    continue
                img = a.find("img")
                title = ((img.get("alt") if img else "") or a.get("title") or a.get_text(strip=True) or "").strip()
                if not title:
                    continue
                seen_urls.add(href)
                videos.append({
                    "vod_id": href,
                    "vod_name": title,
                    "vod_pic": self._clean_pic(img),
                    "vod_remarks": "",
                })

        return videos

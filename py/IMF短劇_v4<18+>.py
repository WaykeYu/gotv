# coding=utf-8
# !/usr/bin/python
import sys
import re
import json
import base64
import urllib.parse
import requests
from bs4 import BeautifulSoup

sys.path.append('..')
from base.spider import Spider

try:
    requests.packages.urllib3.disable_warnings()
except Exception:
    pass


class Spider(Spider):
    def getName(self):
        return "INF短劇"

    def init(self, extend=""):
        self.host = "https://infshorts.net"
        cookie = ""
        if isinstance(extend, str) and "cookie=" in extend.lower():
            cookie = extend.split("=", 1)[1].strip()
        elif isinstance(extend, dict):
            cookie = (extend.get("cookie") or "").strip()

        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Referer": self.host + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        if cookie:
            self.headers["Cookie"] = cookie

        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self._last_debug = ""

    def _debug_card(self, msg):
        return [{
            "vod_id": "",
            "vod_name": f"[除錯] {msg}",
            "vod_pic": "",
            "vod_remarks": "請檢查Cookie或網路",
        }]

    def _get_html(self, url, timeout=15):
        errors = []
        for verify in (True, False):
            try:
                resp = self.session.get(url, headers=self.headers, timeout=timeout, allow_redirects=True, verify=verify)
                resp.encoding = resp.apparent_encoding or "utf-8"
                text = resp.text or ""
                if resp.status_code == 200 and len(text) > 500:
                    self._last_debug = f"req ok ({resp.status_code}, len={len(text)})"
                    return text
                errors.append(f"req:{resp.status_code}/len={len(text)}")
                break
            except Exception as e:
                errors.append(f"req_err({verify}):{type(e).__name__}")

        try:
            rsp = self.fetch(url, headers=self.headers, timeout=timeout)
            text = getattr(rsp, "text", "") or ""
            code = getattr(rsp, "status_code", "?")
            if len(text) > 500:
                self._last_debug = f"fetch ok ({code}, len={len(text)})"
                return text
            errors.append(f"fetch:{code}/len={len(text)}")
        except Exception as e:
            errors.append(f"fetch_err:{type(e).__name__}")

        self._last_debug = " | ".join(errors)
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
        if not videos:
            videos = self._debug_card(self._last_debug or "empty")

        return {"class": classes, "filters": filters, "list": videos}

    def homeVideoContent(self):
        html = self._get_html(f"{self.host}/drama/")
        return {"list": self._parse_list(html)}

    def _build_drama_url(self, tid, pg, dtyear="", orderby="", tvtype=""):
        pg_str = str(pg or "1")
        base = f"{self.host}/{tid}/" if pg_str == "1" else f"{self.host}/{tid}/page/{pg_str}/"
        query_parts = [
            f"{k}={urllib.parse.quote(str(v))}" if v else k
            for k, v in (("dtyear", dtyear), ("orderby", orderby), ("tvtype", tvtype))
        ]
        return f"{base}?{'&'.join(query_parts)}"

    def categoryContent(self, tid, pg, filter, extend):
        ext = extend if isinstance(extend, dict) else {}
        url = self._build_drama_url(
            tid,
            pg,
            dtyear=ext.get("dtyear", ""),
            orderby=ext.get("orderby", ""),
            tvtype=ext.get("tvtype", ""),
        )
        html = self._get_html(url)
        videos = self._parse_list(html)
        if not videos:
            videos = self._debug_card(self._last_debug or "empty")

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

    def _decode_b64_url(self, val):
        raw = (val or "").strip()
        if not raw:
            return ""
        if raw.startswith("http://") or raw.startswith("https://"):
            return raw
        # 補齊 padding 並解碼 Base64
        padded = raw + "=" * (-len(raw) % 4)
        for decoder in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                decoded = decoder(padded).decode("utf-8", errors="ignore").strip()
                if decoded.startswith("http://") or decoded.startswith("https://"):
                    return decoded
            except Exception:
                continue
        return ""

    def _extract_js_array(self, html, key):
        m = re.search(rf'\b{re.escape(key)}\s*:\s*(\[[\s\S]*?\])(?=\s*,\s*(?:tables|tbcur|postid|pkey|theme|prvimg|videourl|vcactive|username|watch|\}}))', html or "")
        if not m:
            m = re.search(rf'\b{re.escape(key)}\s*:\s*(\[[\s\S]*?\])', html or "")
        if not m:
            return None
        arr_str = m.group(1)
        # 移除尾逗號以利 json.loads
        arr_str_clean = re.sub(r',\s*([\]}])', r'\1', arr_str)
        try:
            return json.loads(arr_str_clean)
        except Exception:
            return None

    def _extract_sources_from_vue(self, html):
        sources = []
        videourls = self._extract_js_array(html, "videourls")
        if not isinstance(videourls, list) or not videourls:
            return []

        tables = self._extract_js_array(html, "tables")
        table_names = []
        if isinstance(tables, list):
            for i, t in enumerate(tables, start=1):
                if isinstance(t, dict):
                    name = (t.get("ht") or t.get("name") or f"片源 {i}").strip()
                else:
                    name = f"片源 {i}"
                table_names.append(name)

        for idx, ep_group in enumerate(videourls):
            if not isinstance(ep_group, list) or not ep_group:
                continue
            from_name = table_names[idx] if idx < len(table_names) else f"片源 {idx + 1}"
            ep_items = []
            for ep_idx, ep in enumerate(ep_group, start=1):
                if not isinstance(ep, dict):
                    continue
                ep_name = (ep.get("name") or f"{ep_idx:02d}").strip()
                ep_url = self._decode_b64_url(ep.get("url") or "")
                if ep_url:
                    ep_items.append(f"{ep_name}${ep_url}")
            if ep_items:
                sources.append((from_name, "#".join(ep_items)))
        return sources

    def detailContent(self, array):
        ids = array[0]
        if not ids:
            return {"list": []}
        url = ids if ids.startswith("http") else urllib.parse.urljoin(self.host, ids)
        html = self._get_html(url)
        if not html:
            return {"list": []}

        soup = BeautifulSoup(html, "html.parser")
        container = soup.select_one(".content.right") or soup

        h1 = container.find("h1")
        title = h1.get_text(strip=True) if h1 else ""
        if not title:
            m_title = re.search(r'title\s*:\s*["\']([^"\']+)["\']', html)
            if m_title:
                title = m_title.group(1).strip()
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
        content = ""
        desc_p = container.select_one(".wp-content p")
        if desc_p:
            content = desc_p.get_text(strip=True)

        sources = self._extract_sources_from_vue(html)
        if sources:
            play_from = "$$$".join(name for name, _ in sources)
            play_url = "$$$".join(urls for _, urls in sources)
        else:
            play_from = "INF短劇"
            options = soup.select(".sourcelist .jujiepisodios a.dooplay_player_option, .dooplay_player_option")
            if options:
                ep_list = []
                for idx, a in enumerate(options, start=1):
                    name = re.sub(r"\s+", " ", a.get_text(" ", strip=True) or "").strip() or f"{idx:02d}"
                    ep_list.append(f"{name}${url}")
                play_url = "#".join(ep_list)
            else:
                play_url = f"{remarks or '播放全集'}${url}"

        vod = {
            "vod_id": url,
            "vod_name": title or "未命名短劇",
            "vod_pic": pic,
            "vod_remarks": remarks,
            "vod_year": meta_info.get("上映", ""),
            "vod_area": meta_info.get("地區", ""),
            "type_name": meta_info.get("類型", ""),
            "vod_content": content,
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        encoded_key = urllib.parse.quote(key)
        url = f"{self.host}/?s={encoded_key}" if str(pg) == "1" else f"{self.host}/page/{pg}/?s={encoded_key}"
        return {"list": self._parse_list(self._get_html(url)), "page": int(pg or 1)}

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

        # 若傳入的是殘留 Base64，先嘗試解碼
        decoded = self._decode_b64_url(url)
        if decoded:
            url = decoded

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
            sources = self._extract_sources_from_vue(html)
            if sources and sources[0][1]:
                first_url = sources[0][1].split("#", 1)[0].split("$", 1)[-1]
                return self.playerContent(flag, first_url, vipFlags)

            m3u8_match = re.search(r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)', html)
            if m3u8_match:
                return self.playerContent(flag, m3u8_match.group(1).replace("\\/", "/"), vipFlags)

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

        posters = [p for p in soup.select(".poster") if not p.find_parent(class_="sheader")]
        for poster in posters:
            link = poster.select_one('a[href*="/drama/"]') or poster.find("a", href=True)
            if not link:
                continue
            href = urllib.parse.urljoin(self.host, (link.get("href") or "").strip())
            if not href or href in seen_urls or "/page/" in href:
                continue
            img = poster.find("img")
            title = ((img.get("alt") if img else "") or link.get("title") or link.get_text(strip=True) or "").strip()
            if not title:
                continue
            remarks_parts = [
                el.get_text(strip=True)
                for el in (
                    poster.select_one(".upinfo"),
                    poster.select_one(".dramaleixing"),
                    poster.select_one(".update.upyear"),
                )
                if el and el.get_text(strip=True)
            ]
            seen_urls.add(href)
            videos.append({
                "vod_id": href,
                "vod_name": title,
                "vod_pic": self._clean_pic(img),
                "vod_remarks": " / ".join(remarks_parts),
            })
        return videos

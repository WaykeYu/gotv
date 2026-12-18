# coding=utf-8
# !/usr/bin/python
import sys
import re
import json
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

    def _detect_post_id(self, soup, html, page_url):
        # 1. 從選項屬性抓
        opt = soup.select_one(".sourcelist .dooplay_player_option[data-post]")
        if opt and opt.get("data-post"):
            return opt["data-post"].strip()

        # 2. 從 shortlink / body class / 腳本變數抓
        shortlink = soup.find("link", rel="shortlink")
        if shortlink and shortlink.get("href"):
            m = re.search(r"[?&]p=(\d+)", shortlink["href"])
            if m:
                return m.group(1)

        body = soup.find("body")
        if body and body.get("class"):
            for cls in body.get("class", []):
                m = re.match(r"^postid-(\d+)$", cls)
                if m:
                    return m.group(1)

        for pat in (r'"post_id"\s*[:=]\s*["\']?(\d+)', r'postid\s*[:=]\s*["\']?(\d+)', r'var\s+post_id\s*=\s*(\d+)'):
            m = re.search(pat, html or "")
            if m:
                return m.group(1)

        # 3. 退回網址尾端數字（例如 /drama/136003/）
        m = re.search(r"/(\d+)/?$", page_url or "")
        return m.group(1) if m else ""

    def _extract_episodes(self, soup, html, page_url):
        play_list = []
        options = soup.select(".sourcelist .jujiepisodios a.dooplay_player_option, .jujiepisodios a.dooplay_player_option")
        if options:
            post_id = self._detect_post_id(soup, html, page_url)
            for idx, a in enumerate(options, start=1):
                name = re.sub(r"\s+", " ", a.get_text(" ", strip=True) or "").strip() or f"{idx:02d}"
                ep_post = (a.get("data-post") or post_id or "").strip()
                ep_nume = (a.get("data-nume") or str(idx)).strip()
                ep_type = (a.get("data-type") or "tv").strip()
                ep_url = (a.get("href") or a.get("data-url") or "").strip()
                if ep_url:
                    full_ep_url = urllib.parse.urljoin(self.host, ep_url)
                    play_list.append(f"{name}${full_ep_url}")
                else:
                    payload = f"dooplay|{page_url}|{ep_post}|{ep_nume}|{ep_type}"
                    play_list.append(f"{name}${payload}")
            return play_list

        # 備援：一般連結型分集
        seen = set()
        for a in soup.select('.episodios a, .episodes a, .episode-list a, .playlist a, a[href*="/episode/"], a[href*="/ep/"]'):
            href = (a.get("href") or a.get("data-url") or "").strip()
            if not href or href.startswith("#"):
                continue
            full_url = urllib.parse.urljoin(self.host, href)
            if full_url == page_url or full_url in seen:
                continue
            seen.add(full_url)
            name = re.sub(r"\s+", " ", a.get_text(" ", strip=True) or "").strip() or f"第{len(play_list) + 1}集"
            play_list.append(f"{name}${full_url}")
        return play_list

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

        play_list = self._extract_episodes(soup, html, url)
        if not play_list:
            play_list = [f"{remarks or '播放全集'}${url}"]

        vod = {
            "vod_id": url,
            "vod_name": title or "未命名短劇",
            "vod_pic": pic,
            "vod_remarks": remarks,
            "vod_year": meta_info.get("上映", ""),
            "vod_area": meta_info.get("地區", ""),
            "type_name": meta_info.get("類型", ""),
            "vod_content": content,
            "vod_play_from": "INF短劇",
            "vod_play_url": "#".join(play_list),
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

    def _resolve_dooplay_ajax(self, page_url, post_id, nume, ep_type):
        if not post_id:
            return ""
        ajax_url = f"{self.host}/wp-admin/admin-ajax.php"
        headers = dict(self.headers)
        headers["Referer"] = page_url
        headers["X-Requested-With"] = "XMLHttpRequest"

        for action_name in ("doo_player_ajax", "get_player_ajax"):
            for t in (ep_type, "tv", "movie"):
                try:
                    resp = self.session.post(
                        ajax_url,
                        data={"action": action_name, "post": post_id, "nume": nume, "type": t},
                        headers=headers,
                        timeout=10,
                    )
                    txt = resp.text or ""
                    if not txt or txt == "0":
                        continue
                    try:
                        data = json.loads(txt)
                        embed_url = (data.get("embed_url") or data.get("url") or "").strip()
                        if embed_url:
                            return embed_url.replace("\\/", "/")
                    except Exception:
                        pass
                    m = re.search(r'(https?://[^\s"\'<>]+(?:\.m3u8|\.mp4)[^\s"\'<>]*)', txt)
                    if m:
                        return m.group(1).replace("\\/", "/")
                    m_iframe = re.search(r'<iframe[^>]+src=["\']([^"\']+)["\']', txt, re.I)
                    if m_iframe:
                        return urllib.parse.urljoin(self.host, m_iframe.group(1))
                except Exception:
                    continue
        return ""

    def playerContent(self, flag, id, vipFlags):
        raw = (id or "").strip()
        if not raw:
            return {"parse": 0, "url": "", "header": self.headers}

        url = raw
        if raw.startswith("dooplay|"):
            parts = raw.split("|")
            page_url = parts[1] if len(parts) > 1 else self.host + "/"
            post_id = parts[2] if len(parts) > 2 else ""
            nume = parts[3] if len(parts) > 3 else "1"
            ep_type = parts[4] if len(parts) > 4 else "tv"
            resolved = self._resolve_dooplay_ajax(page_url, post_id, nume, ep_type)
            url = resolved or page_url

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

# coding=utf-8
import re
import sys
import json
import base64
import urllib.parse
import requests

sys.path.append("..")
from base.spider import Spider


class Spider(Spider):
    def __init__(self):
        super().__init__()
        self.site_url = "https://www.hongguoapp.cn"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            "Referer": self.site_url + "/",
        }

    def init(self, extend=""):
        pass

    def getName(self):
        return "紅果短劇"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", url, re.I))

    def manualVideoCheck(self):
        return False

    def _abs_url(self, url):
        if not url:
            return ""
        url = url.strip().replace("\\/", "/")
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("http"):
            return url
        return urllib.parse.urljoin(self.site_url, url)

    def _fetch_html(self, url):
        resp = requests.get(url, headers=self.headers, timeout=12)
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text

    def _clean_text(self, text):
        text = re.sub(r"<[^>]+>", "", text or "")
        text = text.replace("&nbsp;", " ")
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def _extract_json_after_var(self, html, var_name):
        """精準擷取 var player_aaaa = {...} 完整 JSON（支援巢狀大括號）"""
        m = re.search(rf"var\s+{re.escape(var_name)}\s*=\s*\{{", html)
        if not m:
            return None
        start_idx = m.end() - 1
        depth = 0
        in_str = False
        escape = False

        for i in range(start_idx, len(html)):
            ch = html[i]
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        raw_json = html[start_idx : i + 1]
                        return json.loads(raw_json)
        return None

    def _parse_hg_grid(self, html):
        """解析 <div class="hg-grid"> 內的 <a class="hg-card"> 片卡"""
        videos = []
        seen = set()

        grid_m = re.search(
            r'<div[^>]*class=["\'][^"\']*hg-grid[^"\']*["\'][^>]*>(.*?)</div>\s*(?:<|$)',
            html,
            re.S | re.I,
        )
        scope = grid_m.group(1) if grid_m else html

        raw_cards = re.findall(
            r'<a[^>]*class=["\'][^"\']*hg-card[^"\']*["\'][^>]*>(.*?)</a>',
            scope,
            re.S | re.I,
        )
        open_tags = re.findall(
            r'<a[^>]*class=["\'][^"\']*hg-card[^"\']*["\'][^>]*>',
            scope,
            re.I,
        )

        for tag, inner in zip(open_tags, raw_cards):
            href_m = re.search(r'href=["\']([^"\']+)["\']', tag, re.I)
            if not href_m:
                continue

            full_url = self._abs_url(href_m.group(1))
            if full_url in seen:
                continue
            seen.add(full_url)

            title_p = re.search(
                r'<p[^>]*class=["\'][^"\']*hg-title[^"\']*["\'][^>]*>(.*?)</p>',
                inner,
                re.S | re.I,
            )
            title_attr = re.search(r'title=["\']([^"\']+)["\']', tag, re.I)
            title = self._clean_text(title_p.group(1)) if title_p else ""
            if not title and title_attr:
                title = self._clean_text(title_attr.group(1))
            if not title:
                continue

            data_orig_m = re.search(r'<img[^>]*data-original=["\']([^"\']+)["\']', inner, re.I)
            src_m = re.search(r'<img[^>]*src=["\']([^"\']+)["\']', inner, re.I)

            pic = ""
            if data_orig_m and "load.gif" not in data_orig_m.group(1):
                pic = self._abs_url(data_orig_m.group(1))
            elif src_m and "load.gif" not in src_m.group(1):
                pic = self._abs_url(src_m.group(1))
            elif data_orig_m:
                pic = self._abs_url(data_orig_m.group(1))

            ep_m = re.search(
                r'<p[^>]*class=["\'][^"\']*hg-episode[^"\']*["\'][^>]*>(.*?)</p>',
                inner,
                re.S | re.I,
            )
            remarks = self._clean_text(ep_m.group(1)) if ep_m else ""

            videos.append({
                "vod_id": full_url,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": remarks,
            })

        return videos

    def homeContent(self, filter):
        result = {"class": [], "list": []}
        try:
            html = self._fetch_html(self.site_url)
            nav_items = re.findall(
                r'<a[^>]+href=["\'](/(?:vodshow|vodtype)/[^"\']+\.html)["\'][^>]*>(.*?)</a>',
                html,
                re.S | re.I,
            )
            seen_tid = set()
            for href, name_html in nav_items:
                name = self._clean_text(name_html)
                if not name or len(name) > 12 or name in ("首頁", "首页", "留言", "求片", "排行", "最新"):
                    continue
                tid_m = re.search(r"/(?:vodshow|vodtype)/(\d+)", href)
                if not tid_m:
                    continue
                tid = tid_m.group(1)
                if tid not in seen_tid:
                    seen_tid.add(tid)
                    result["class"].append({"type_id": tid, "type_name": name})

            if not result["class"]:
                result["class"] = [{"type_id": "51", "type_name": "短劇"}]

            result["list"] = self._parse_hg_grid(html)
        except Exception as e:
            print("homeContent error:", e)
        return result

    def categoryContent(self, tid, pg, filter, extend):
        videos = []
        pg_str = "" if str(pg) == "1" else str(pg)
        url = f"{self.site_url}/vodshow/{tid}--------{pg_str}---.html"

        try:
            html = self._fetch_html(url)
            videos = self._parse_hg_grid(html)
        except Exception as e:
            print("categoryContent error:", e)

        return {
            "page": int(pg),
            "pagecount": 99,
            "limit": len(videos) if videos else 24,
            "total": 2400,
            "list": videos,
        }

    def _extract_meta_field(self, html, label):
        """從 <li ...><em class="hl-text-muted">欄位：</em>...</li> 提取欄位值"""
        m = re.search(
            r'<li[^>]*>\s*<em[^>]*class=["\'][^"\']*hl-text-muted[^"\']*["\'][^>]*>\s*'
            + re.escape(label)
            + r'\s*</em>(.*?)</li>',
            html,
            re.S | re.I,
        )
        if not m:
            return ""
        raw = m.group(1)
        links = re.findall(r"<a[^>]*>(.*?)</a>", raw, re.S | re.I)
        if links:
            cleaned_links = [self._clean_text(x) for x in links if self._clean_text(x)]
            return " / ".join(cleaned_links)
        return self._clean_text(raw)

    def detailContent(self, ids):
        vod_url = self._abs_url(ids[0])
        vod = {
            "vod_id": vod_url,
            "vod_name": "",
            "vod_pic": "",
            "type_name": "",
            "vod_year": "",
            "vod_area": "",
            "vod_remarks": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": "",
            "vod_play_from": "",
            "vod_play_url": "",
        }
        try:
            html = self._fetch_html(vod_url)

            title_m = re.search(
                r'<h2[^>]*class=["\'][^"\']*hl-dc-title[^"\']*["\'][^>]*>(.*?)</h2>',
                html,
                re.S | re.I,
            )
            if title_m:
                vod["vod_name"] = self._clean_text(title_m.group(1))

            pic_m = re.search(
                r'class=["\'][^"\']*hl-item-thumb[^"\']*["\'][^>]*data-original=["\']([^"\']+)["\']',
                html,
                re.I,
            )
            if pic_m:
                vod["vod_pic"] = self._abs_url(pic_m.group(1))

            vod["vod_remarks"] = self._extract_meta_field(html, "状态：")
            vod["vod_actor"] = self._extract_meta_field(html, "主演：")
            vod["vod_director"] = self._extract_meta_field(html, "导演：")
            vod["vod_year"] = self._extract_meta_field(html, "年份：")
            vod["vod_area"] = self._extract_meta_field(html, "地区：")
            vod["type_name"] = self._extract_meta_field(html, "类型：")
            vod["vod_content"] = self._extract_meta_field(html, "简介：")

            route_names = {}
            route_first_url = {}
            from_items = re.findall(
                r'<li[^>]*data-href=["\'](/vodplay/(\d+)-(\d+)-(\d+)\.html)["\'][^>]*>(.*?)</li>',
                html,
                re.S | re.I,
            )
            for href, vid, sid, nid, inner in from_items:
                rname = self._clean_text(inner) or f"線路{sid}"
                route_names[sid] = rname
                route_first_url[sid] = self._abs_url(href)

            ep_matches = re.findall(
                r'<a[^>]+href=["\'](/vodplay/(\d+)-(\d+)-(\d+)\.html)["\'][^>]*>(.*?)</a>',
                html,
                re.S | re.I,
            )

            routes_eps = {}
            seen_ep = set()
            for ep_href, vid, sid, nid, ep_text in ep_matches:
                ep_full = self._abs_url(ep_href)
                if ep_full in seen_ep:
                    continue
                seen_ep.add(ep_full)
                ep_name = self._clean_text(ep_text)
                if "立即" in ep_name and "播放" in ep_name:
                    continue
                ep_name = ep_name or f"第{nid}集"
                routes_eps.setdefault(sid, []).append(f"{ep_name}${ep_full}")

            play_from = []
            play_url = []

            all_sids = list(dict.fromkeys(list(route_names.keys()) + list(routes_eps.keys())))
            for sid in all_sids:
                r_title = route_names.get(sid, f"線路{sid}")
                eps = routes_eps.get(sid, [])
                if not eps and sid in route_first_url:
                    eps = [f"{r_title}${route_first_url[sid]}"]
                if eps:
                    play_from.append(r_title)
                    play_url.append("#".join(eps))

            if not play_from:
                btn_m = re.search(
                    r'<a[^>]*class=["\'][^"\']*hl-play-btn[^"\']*["\'][^>]*href=["\']([^"\']+)["\']',
                    html,
                    re.I,
                )
                fallback_play = self._abs_url(btn_m.group(1)) if btn_m else vod_url
                play_from = ["預設線路"]
                play_url = [f"立即播放${fallback_play}"]

            vod["vod_play_from"] = "$$$".join(play_from)
            vod["vod_play_url"] = "$$$".join(play_url)
        except Exception as e:
            print("detailContent error:", e)

        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        videos = []
        try:
            encoded_key = urllib.parse.quote(key)
            search_url = f"{self.site_url}/vodsearch/{encoded_key}----------{pg}---.html"
            html = self._fetch_html(search_url)
            videos = self._parse_hg_grid(html)
        except Exception as e:
            print("searchContent error:", e)
        return {"list": videos}

    def playerContent(self, flag, id, vipFlags):
        play_page = self._abs_url(id)
        final_url = play_page
        parse = 1

        try:
            if self.isVideoFormat(play_page):
                return {
                    "parse": 0,
                    "playUrl": "",
                    "url": play_page,
                    "header": json.dumps(self.headers, ensure_ascii=False),
                }

            html = self._fetch_html(play_page)

            pdata = self._extract_json_after_var(html, "player_aaaa")
            if isinstance(pdata, dict):
                raw_url = str(pdata.get("url", "") or "").strip()
                encrypt = pdata.get("encrypt", 0)
                if encrypt == 1 or str(encrypt) == "1":
                    raw_url = urllib.parse.unquote(raw_url)
                elif encrypt == 2 or str(encrypt) == "2":
                    raw_url = urllib.parse.unquote(
                        base64.b64decode(raw_url).decode("utf-8", "ignore")
                    )

                raw_url = raw_url.replace("\\/", "/").strip()
                if raw_url.startswith("http"):
                    final_url = raw_url
                    parse = 0 if self.isVideoFormat(final_url) else 1

            if parse == 1:
                media_m = re.search(
                    r'(https?:\\/\\/[^"\'\s<>]+\.(?:m3u8|mp4)[^"\'\s<>]*|https?://[^"\'\s<>]+\.(?:m3u8|mp4)[^"\'\s<>]*)',
                    html,
                    re.I,
                )
                if media_m:
                    final_url = media_m.group(1).replace("\\/", "/")
                    parse = 0
        except Exception as e:
            print("playerContent error:", e)

        return {
            "parse": parse,
            "playUrl": "",
            "url": final_url,
            "header": json.dumps(self.headers, ensure_ascii=False),
        }

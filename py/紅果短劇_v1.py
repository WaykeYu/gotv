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
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        self.sort_options = [
            {"n": "按最新", "v": "time"},
            {"n": "按最热", "v": "hits"},
            {"n": "按评分", "v": "score"},
        ]
        self.type_51_options = [
            {"n": "全部", "v": ""},
            {"n": "古装", "v": urllib.parse.quote("古装")},
            {"n": "战争", "v": urllib.parse.quote("战争")},
            {"n": "青春偶像", "v": urllib.parse.quote("青春偶像")},
            {"n": "喜剧", "v": urllib.parse.quote("喜剧")},
            {"n": "家庭", "v": urllib.parse.quote("家庭")},
            {"n": "犯罪", "v": urllib.parse.quote("犯罪")},
            {"n": "动作", "v": urllib.parse.quote("动作")},
            {"n": "奇幻", "v": urllib.parse.quote("奇幻")},
            {"n": "剧情", "v": urllib.parse.quote("剧情")},
            {"n": "历史", "v": urllib.parse.quote("历史")},
            {"n": "经典", "v": urllib.parse.quote("经典")},
            {"n": "乡村", "v": urllib.parse.quote("乡村")},
            {"n": "情景", "v": urllib.parse.quote("情景")},
            {"n": "商战", "v": urllib.parse.quote("商战")},
            {"n": "网剧", "v": urllib.parse.quote("网剧")},
            {"n": "其他", "v": urllib.parse.quote("其他")},
        ]
        self.lang_51_options = [
            {"n": "全部", "v": ""},
            {"n": "国语", "v": urllib.parse.quote("国语")},
            {"n": "英语", "v": urllib.parse.quote("英语")},
        ]
        self.letter_51_options = (
            [{"n": "全部", "v": ""}]
            + [{"n": ch, "v": ch} for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
            + [{"n": "0-9", "v": "0-9"}]
        )
        self.res_51_options = [
            {"n": "全部", "v": ""},
            {"n": "正片", "v": urllib.parse.quote("正片")},
            {"n": "预告片", "v": urllib.parse.quote("预告片")},
            {"n": "花絮", "v": urllib.parse.quote("花絮")},
        ]
        self.year_51_options = [
            {"n": "全部", "v": ""},
            {"n": "2026", "v": "2026"},
            {"n": "2025", "v": "2025"},
            {"n": "2024", "v": "2024"},
            {"n": "2023", "v": "2023"},
            {"n": "2022", "v": "2022"},
            {"n": "2021", "v": "2021"},
            {"n": "2020", "v": "2020"},
            {"n": "2019", "v": "2019"},
            {"n": "2018", "v": "2018"},
            {"n": "2017", "v": "2017"},
            {"n": "2016", "v": "2016"},
            {"n": "2015", "v": "2015"},
            {"n": "2014", "v": "2014"},
            {"n": "2013", "v": "2013"},
            {"n": "2012", "v": "2012"},
            {"n": "2011", "v": "2011"},
            {"n": "2010", "v": "2010"},
            {"n": "2009", "v": "2009"},
            {"n": "2008", "v": "2008"},
            {"n": "2006", "v": "2006"},
            {"n": "2005", "v": "2005"},
            {"n": "2004", "v": "2004"},
            {"n": "2003", "v": "2003"},
            {"n": "2002", "v": "2002"},
            {"n": "2001", "v": "2001"},
            {"n": "2000", "v": "2000"},
        ]

    def _build_51_filters(self):
        return [
            {"key": "by", "name": "排序", "value": self.sort_options},
            {"key": "class", "name": "类型", "value": self.type_51_options},
            {"key": "lang", "name": "语言", "value": self.lang_51_options},
            {"key": "letter", "name": "字母", "value": self.letter_51_options},
            {"key": "resource", "name": "资源", "value": self.res_51_options},
            {"key": "year", "name": "年份", "value": self.year_51_options},
        ]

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
        resp = requests.get(url, headers=self.headers, timeout=15, allow_redirects=True)
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text

    def _clean_text(self, text):
        text = re.sub(r"<[^>]+>", "", text or "")
        text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def _extract_json_after_var(self, html, var_name):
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
                        return json.loads(html[start_idx : i + 1])
        return None

    def _extract_pic(self, block):
        data_orig_m = re.search(r'data-original=["\']([^"\']+)["\']', block, re.I)
        src_m = re.search(r'<img[^>]*src=["\']([^"\']+)["\']', block, re.I)
        if data_orig_m and "load.gif" not in data_orig_m.group(1):
            return self._abs_url(data_orig_m.group(1))
        if src_m and "load.gif" not in src_m.group(1):
            return self._abs_url(src_m.group(1))
        if data_orig_m:
            return self._abs_url(data_orig_m.group(1))
        return ""

    def _parse_hg_grid(self, html):
        """同時支援 <a class="hg-card"> 與 <li class="hl-list-item">（hl-vod-list）兩種片卡結構"""
        videos = []
        seen = set()

        # 1. 解析 <li class="hl-list-item">（hl-vod-list 結構）
        for li_m in re.finditer(r"<li\b([^>]*)>(.*?)</li>", html, re.S | re.I):
            li_attrs, li_inner = li_m.group(1), li_m.group(2)
            li_cls_m = re.search(r'class=["\']([^"\']*)["\']', li_attrs, re.I)
            li_cls = li_cls_m.group(1) if li_cls_m else ""
            if "hl-list-item" not in li_cls:
                continue

            href_m = re.search(r'href=["\']([^"\']+)["\']', li_inner, re.I)
            if not href_m:
                continue
            full_url = self._abs_url(href_m.group(1))
            if full_url in seen:
                continue

            title_m = re.search(
                r'<div[^>]*class=["\'][^"\']*hl-item-title[^"\']*["\'][^>]*>(.*?)</div>',
                li_inner,
                re.S | re.I,
            )
            thumb_title_m = re.search(
                r'<a[^>]*class=["\'][^"\']*hl-item-thumb[^"\']*["\'][^>]*title=["\']([^"\']+)["\']',
                li_inner,
                re.I,
            )
            title = ""
            if title_m:
                title = self._clean_text(title_m.group(1))
            if not title and thumb_title_m:
                title = self._clean_text(thumb_title_m.group(1))
            if not title:
                continue

            seen.add(full_url)
            pic = self._extract_pic(li_inner)
            rem_m = re.search(
                r'<span[^>]*class=["\'][^"\']*remarks[^"\']*["\'][^>]*>(.*?)</span>',
                li_inner,
                re.S | re.I,
            )
            remarks = self._clean_text(rem_m.group(1)) if rem_m else ""

            videos.append({
                "vod_id": full_url,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": remarks,
            })

        # 2. 解析 <a class="hg-card"> 或其他含 /voddetail/ 的卡片
        for a_match in re.finditer(r"<a\b([^>]*)>(.*?)</a>", html, re.S | re.I):
            attrs, inner = a_match.group(1), a_match.group(2)
            class_m = re.search(r'class=["\']([^"\']*)["\']', attrs, re.I)
            cls = class_m.group(1) if class_m else ""

            href_m = re.search(r'href=["\']([^"\']+)["\']', attrs, re.I)
            if not href_m:
                continue
            href = href_m.group(1)
            if "hg-card" not in cls and "/voddetail/" not in href:
                continue

            full_url = self._abs_url(href)
            if full_url in seen:
                continue

            title_p = re.search(
                r'<p[^>]*class=["\'][^"\']*hg-title[^"\']*["\'][^>]*>(.*?)</p>',
                inner,
                re.S | re.I,
            )
            title_attr = re.search(r'title=["\']([^"\']+)["\']', attrs, re.I)
            alt_attr = re.search(r'<img[^>]*alt=["\']([^"\']+)["\']', inner, re.I)

            title = ""
            if title_p:
                title = self._clean_text(title_p.group(1))
            if not title and title_attr:
                title = self._clean_text(title_attr.group(1))
            if not title and alt_attr:
                title = self._clean_text(alt_attr.group(1))

            if not title or len(title) > 80:
                continue

            seen.add(full_url)
            pic = self._extract_pic(inner)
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
        classes = [{"type_id": "51", "type_name": "短劇"}]
        seen_tid = {"51"}
        home_list = []
        filters = {"51": self._build_51_filters()}

        try:
            html = self._fetch_html(self.site_url)

            for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', html, re.S | re.I):
                attrs, inner = m.group(1), m.group(2)
                href_m = re.search(r'href=["\'](/(?:vodshow|vodtype)/[^"\']+\.html)["\']', attrs, re.I)
                if not href_m:
                    continue
                tid_m = re.search(r"/(?:vodshow|vodtype)/(\d+)", href_m.group(1))
                if not tid_m:
                    continue
                tid = tid_m.group(1)
                name = self._clean_text(inner)
                if not name or len(name) > 12 or name in ("首頁", "首页", "留言", "求片", "排行", "最新", "全部"):
                    continue
                if tid not in seen_tid:
                    seen_tid.add(tid)
                    classes.append({"type_id": tid, "type_name": name})
                    if tid not in filters:
                        filters[tid] = self._build_51_filters()

            home_list = self._parse_hg_grid(html)
        except Exception as e:
            print("homeContent error:", e)

        if not home_list:
            try:
                cat_html = self._fetch_html(f"{self.site_url}/vodshow/51-----------.html")
                home_list = self._parse_hg_grid(cat_html)
            except Exception as e:
                print("homeContent fallback error:", e)

        return {
            "class": classes,
            "filters": filters,
            "list": home_list,
        }

    def _encode_filter_val(self, val):
        s = str(val or "").strip()
        if s and "%" not in s:
            return urllib.parse.quote(s)
        return s

    def categoryContent(self, tid, pg, filter, extend):
        videos = []
        ext = extend if isinstance(extend, dict) else {}

        by_param = str(ext.get("by", "") or "").strip()
        cls_param = self._encode_filter_val(ext.get("class", ""))
        lang_param = self._encode_filter_val(ext.get("lang", ""))
        letter_param = str(ext.get("letter", "") or "").strip()
        res_param = self._encode_filter_val(ext.get("resource", ""))
        year_param = str(ext.get("year", "") or "").strip()
        pg_str = "" if str(pg) == "1" else str(pg)

        # 完整 vodshow 路由：/vodshow/{tid}--{by_param}-{cls_param}-{lang_param}-{letter_param}--{pg_str}-{res_param}-{year_param}.html
        url = (
            f"{self.site_url}/vodshow/{tid}--{by_param}-{cls_param}-{lang_param}-{letter_param}--"
            f"{pg_str}-{res_param}-{year_param}.html"
        )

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

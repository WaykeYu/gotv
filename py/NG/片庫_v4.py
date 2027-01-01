# -*- coding: utf-8 -*-
import json
import re
from urllib.parse import parse_qs, unquote, urlencode, urljoin, urlparse
import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


MOVIE_FILTERS = [
    {
        "key": "tid",
        "name": "分类",
        "value": [
            {"n": "全部", "v": "20"},
            {"n": "动作片", "v": "21"},
            {"n": "喜剧片", "v": "22"},
            {"n": "爱情片", "v": "23"},
            {"n": "科幻片", "v": "24"},
            {"n": "恐怖片", "v": "25"},
            {"n": "剧情片", "v": "26"},
            {"n": "战争片", "v": "27"},
            {"n": "惊悚片", "v": "28"},
            {"n": "犯罪片", "v": "29"},
            {"n": "冒险篇", "v": "30"},
            {"n": "动画片", "v": "31"},
            {"n": "悬疑片", "v": "32"},
            {"n": "武侠片", "v": "33"},
            {"n": "奇幻片", "v": "34"},
            {"n": "纪录片", "v": "35"},
            {"n": "其他片", "v": "36"},
        ],
    }
]

SERIES_FILTERS = [
    {
        "key": "sub",
        "name": "子分类",
        "value": [
            {"n": "全部", "v": ""},
            {"n": "内地剧", "v": "内地剧"},
            {"n": "欧美剧", "v": "欧美剧"},
            {"n": "日剧", "v": "日剧"},
            {"n": "韩剧", "v": "韩剧"},
            {"n": "香港剧", "v": "香港剧"},
            {"n": "东南亚剧", "v": "东南亚剧"},
            {"n": "台湾剧", "v": "台湾剧"},
            {"n": "其他剧集", "v": "其他剧集"},
            {"n": "拉美剧", "v": "拉美剧"},
            {"n": "印度剧", "v": "印度剧"},
            {"n": "土耳其剧", "v": "土耳其剧"},
            {"n": "国产剧", "v": "国产剧"},
        ],
    }
]

SHORT_FILTERS = [
    {
        "key": "sub",
        "name": "子分类",
        "value": [
            {"n": "全部", "v": ""},
            {"n": "其他短剧", "v": "其他短剧"},
            {"n": "现代都市短剧", "v": "现代都市短剧"},
            {"n": "古装仙侠短剧", "v": "古装仙侠短剧"},
            {"n": "女频恋爱短剧", "v": "女频恋爱短剧"},
            {"n": "反转爽剧", "v": "反转爽剧"},
            {"n": "年代穿越短剧", "v": "年代穿越短剧"},
            {"n": "脑洞悬疑短剧", "v": "脑洞悬疑短剧"},
        ],
    }
]

AI_COMIC_FILTERS = [
    {
        "key": "sub",
        "name": "子分类",
        "value": [
            {"n": "全部", "v": ""},
            {"n": "AI漫剧", "v": "AI漫剧"},
            {"n": "AI短剧", "v": "AI短剧"},
            {"n": "AI动态漫画", "v": "AI动态漫画"},
        ],
    }
]

ANIME_FILTERS = [
    {
        "key": "sub",
        "name": "子分类",
        "value": [
            {"n": "全部", "v": ""},
            {"n": "中国动漫", "v": "中国动漫"},
            {"n": "日本动漫", "v": "日本动漫"},
            {"n": "其他动漫", "v": "其他动漫"},
            {"n": "欧美动漫", "v": "欧美动漫"},
            {"n": "少儿动漫", "v": "少儿动漫"},
            {"n": "韩国动漫", "v": "韩国动漫"},
            {"n": "东南亚动漫", "v": "东南亚动漫"},
        ],
    }
]

VARIETY_FILTERS = [
    {
        "key": "sub",
        "name": "子分类",
        "value": [
            {"n": "全部", "v": ""},
            {"n": "大陆综艺", "v": "大陆综艺"},
            {"n": "欧美综艺", "v": "欧美综艺"},
            {"n": "中国综艺", "v": "中国综艺"},
            {"n": "韩国综艺", "v": "韩国综艺"},
            {"n": "香港综艺", "v": "香港综艺"},
            {"n": "其他综艺", "v": "其他综艺"},
            {"n": "台湾综艺", "v": "台湾综艺"},
            {"n": "演唱会", "v": "演唱会"},
            {"n": "日本综艺", "v": "日本综艺"},
            {"n": "东南亚综艺", "v": "东南亚综艺"},
        ],
    }
]

DOC_FILTERS = [
    {
        "key": "sub",
        "name": "子分类",
        "value": [
            {"n": "全部", "v": ""},
            {"n": "纪录电影", "v": "纪录电影"},
            {"n": "纪录剧集", "v": "纪录剧集"},
        ],
    }
]

SPORTS_FILTERS = [
    {
        "key": "sub",
        "name": "子分类",
        "value": [
            {"n": "全部", "v": ""},
            {"n": "足球", "v": "足球"},
            {"n": "篮球", "v": "篮球"},
            {"n": "台球", "v": "台球"},
            {"n": "网球", "v": "网球"},
            {"n": "其他赛事", "v": "其他赛事"},
        ],
    }
]

SHOW_CATEGORIES = {
    "show_tv": {"kind": "电视剧", "sort": "updated"},
    "show_anime": {"kind": "动漫", "sort": "updated"},
    "show_variety": {"kind": "综艺", "sort": "updated"},
    "show_short": {"kind": "普通短剧", "sort": "updated"},
    "show_ai_comic": {"kind": "AI漫剧", "sort": "updated"},
    "show_doc": {"kind": "纪录片", "sort": "updated"},
    "show_sports": {"kind": "体育赛事", "sort": "updated"},
}

# 需跳轉網頁的長影音平台，預設排除避免在播放器跳出網頁播放提示
WEB_ONLY_PLAYERS = {"qq", "bilibili", "qiyi", "youku"}
SKIP_WEB_PLAYERS = True

# 自營與資源站最優先
PLAYER_PRIORITY = {
    "jlm3u8": 0,
    "jlplayer": 1,
    "qq": 90,
    "qiyi": 91,
    "youku": 92,
    "bilibili": 93,
}

BOOT_SOURCE_ORDER = {
    "smart": 10,
    "line1": 11,
    "line2": 12,
    "line3": 13,
}


class Spider:
    def __init__(self):
        self.site_url = "https://4k01.pianku.online"
        self.ext = ""
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            "Referer": self.site_url + "/",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)

    def init(self, extend=""):
        self.ext = extend or ""
        if isinstance(extend, str) and extend.startswith("http"):
            self.site_url = extend.rstrip("/")
            self.headers["Referer"] = self.site_url + "/"
            self.session.headers.update(self.headers)

    def getName(self):
        return "片庫"

    def _fetch_html(self, url, params=None, referer=None):
        req_headers = dict(self.headers)
        if referer is not None:
            req_headers["Referer"] = referer
        for verify in (True, False):
            for _ in range(2):
                try:
                    resp = self.session.get(
                        url,
                        params=params,
                        headers=req_headers,
                        timeout=12,
                        verify=verify,
                    )
                    if resp.status_code == 200 and resp.text:
                        resp.encoding = resp.apparent_encoding or "utf-8"
                        return resp.text
                except requests.exceptions.SSLError:
                    break
                except Exception:
                    continue
        return ""

    def _get_soup(self, url, params=None):
        html = self._fetch_html(url, params=params)
        return BeautifulSoup(html or "", "html.parser"), html

    def _parse_srcset(self, srcset):
        if not srcset:
            return ""
        parts = [p.strip().split(" ")[0] for p in srcset.split(",") if p.strip()]
        return parts[-1] if parts else ""

    def _extract_pic(self, container, anchor):
        img = (anchor.find("img") if anchor else None) or (
            container.find("img") if container else None
        )
        if not img:
            return ""
        for val in (
            img.get("data-poster-origin"),
            img.get("data-original"),
            img.get("data-src"),
            img.get("data-echo"),
            img.get("data-layzr"),
            self._parse_srcset(img.get("srcset")),
            img.get("src"),
        ):
            v = (val or "").strip()
            if v and not v.startswith("data:image"):
                return urljoin(self.site_url, v)
        return ""

    def _extract_remarks(self, container, anchor):
        for scope in (anchor, container):
            if not scope:
                continue
            for sel in (
                ".remarks",
                ".pic-text",
                ".module-item-note",
                ".vod-remarks",
                ".label",
                ".badge",
            ):
                el = scope.select_one(sel)
                if el:
                    txt = el.get_text(" ", strip=True)
                    if txt:
                        return txt
        return ""

    def _find_detail_href(self, card, anchor):
        if anchor:
            href = (anchor.get("href") or "").strip()
            if href and href != "#":
                return href
        if card:
            a = card.select_one(
                'a[href*="/work/"], a[href*="/voddetail/"], a[href*="/detail/"], a[href*="/vod/"], a[href]'
            )
            if a:
                href = (a.get("href") or "").strip()
                if href and href != "#":
                    return href
            for attr in ("data-href", "data-url", "href"):
                val = (card.get(attr) or "").strip()
                if val and val != "#":
                    return val
        return ""

    def _parse_vod_cards(self, soup, raw_html=""):
        vod_list = []
        seen = set()

        anchors = soup.select(
            '.vod-item a[href*="/work/"], a[href*="/work/"], '
            'a[href*="/voddetail/"], a[href*="/detail/"], a[href*="/vod/"]'
        )
        items = [(a.find_parent(["li", "div", "article", "figure"]), a) for a in anchors]

        if not items:
            for img in soup.select('img[data-poster-origin], img[src*="/posters-v1/"]'):
                card = img.find_parent(["li", "div", "article", "figure", "a"])
                anchor = (
                    card
                    if (card and card.name == "a")
                    else (card.find("a") if card else None)
                )
                items.append((card, anchor))

        for card, a in items:
            href = self._find_detail_href(card, a)
            img = (a.find("img") if a else None) or (
                card.find("img") if card else None
            )
            pic = self._extract_pic(card, a)

            title = ""
            if card:
                title_el = card.select_one(
                    ".vod-info .title, .title, .name, .vod-title, h2, h3, h4"
                )
                if title_el:
                    title = title_el.get_text(" ", strip=True)
            if not title and a:
                title = (a.get("title") or "").strip()
            if not title and img:
                title = (img.get("alt") or img.get("title") or "").strip()
            if not title and a:
                title = a.get_text(" ", strip=True)

            if not title and not pic:
                continue
            if not title:
                title = "未命名影片"

            full_url = urljoin(self.site_url, href) if href else pic
            if not full_url or full_url in seen:
                continue
            seen.add(full_url)

            vod_list.append({
                "vod_id": full_url,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": self._extract_remarks(card, a),
            })

        return vod_list

    def homeContent(self, filter_flag):
        classes = [
            {"type_id": "20", "type_name": "电影"},
            {"type_id": "show_tv", "type_name": "电视剧"},
            {"type_id": "show_anime", "type_name": "动漫"},
            {"type_id": "show_variety", "type_name": "综艺"},
            {"type_id": "show_short", "type_name": "普通短剧"},
            {"type_id": "show_ai_comic", "type_name": "AI漫剧"},
            {"type_id": "show_doc", "type_name": "纪录片"},
            {"type_id": "show_sports", "type_name": "体育赛事"},
        ]
        filters = {
            "20": MOVIE_FILTERS,
            "show_tv": SERIES_FILTERS,
            "show_anime": ANIME_FILTERS,
            "show_variety": VARIETY_FILTERS,
            "show_short": SHORT_FILTERS,
            "show_ai_comic": AI_COMIC_FILTERS,
            "show_doc": DOC_FILTERS,
            "show_sports": SPORTS_FILTERS,
        }
        soup, html = self._get_soup(self.site_url)
        return {
            "class": classes,
            "filters": filters,
            "list": self._parse_vod_cards(soup, html)[:30],
        }

    def categoryContent(self, tid, pg, filter_flag, extend):
        ext = extend or {}
        target_tid = str(ext.get("tid") or tid)
        sub_kind = str(ext.get("sub") or "").strip()
        page = str(pg or "1")
        page_num = int(page) if str(page).isdigit() else 1

        if target_tid in SHOW_CATEGORIES:
            cfg = SHOW_CATEGORIES[target_tid]
            params = {"page": page_num, "kind": cfg["kind"]}
            if sub_kind:
                params["sub"] = sub_kind
            if cfg["sort"]:
                params["sort"] = cfg["sort"]
            soup, html = self._get_soup(f"{self.site_url}/show", params=params)
            vod_list = self._parse_vod_cards(soup, html)
            return {
                "list": vod_list,
                "page": page_num,
                "pagecount": 999 if vod_list else page_num,
                "limit": len(vod_list),
                "total": 9999 if vod_list else 0,
            }

        candidates = (
            [
                f"{self.site_url}/vodtype/{target_tid}.html",
                f"{self.site_url}/vodshow/{target_tid}-----------.html",
                f"{self.site_url}/category/{target_tid}",
                f"{self.site_url}/type/{target_tid}",
            ]
            if page == "1"
            else [
                f"{self.site_url}/vodtype/{target_tid}-{page}.html",
                f"{self.site_url}/vodshow/{target_tid}---{page}--------.html",
                f"{self.site_url}/category/{target_tid}/page/{page}",
                f"{self.site_url}/type/{target_tid}/{page}",
            ]
        )
        vod_list = []
        for url in candidates:
            soup, html = self._get_soup(url)
            vod_list = self._parse_vod_cards(soup, html)
            if vod_list:
                break
        return {
            "list": vod_list,
            "page": page_num,
            "pagecount": 999 if vod_list else page_num,
            "limit": len(vod_list),
            "total": 9999 if vod_list else 0,
        }

    def _extract_work_id(self, url):
        m = re.search(r"/(?:work|play|voddetail|detail|vod)/(\d+)", url or "")
        return m.group(1) if m else ""

    def _is_direct_media(self, url):
        return bool(
            url
            and url.startswith("http")
            and not url.startswith("blob:")
            and re.search(r"\.(?:m3u8|mp4)(?:\?|$)", url, re.I)
        )

    def _extract_boot_sources(self, text):
        if not text:
            return []
        m = re.search(
            r'"contract"\s*:\s*"emp\.share-boot\.v1".*?"sources"\s*:\s*\[.*?\]',
            text,
            re.S,
        )
        if not m:
            return []
        start = text.rfind("{", 0, m.start() + 1)
        if start == -1:
            return []
        depth = 0
        end = -1
        for i in range(start, len(text)):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        if end == -1:
            return []
        try:
            data = json.loads(text[start:end])
            raw_sources = data.get("sources") or []
            result = []
            for s in raw_sources:
                if not isinstance(s, dict):
                    continue
                sid = str(s.get("id") or "line").strip()
                label = str(s.get("label") or sid).strip()
                url = str(s.get("url") or "").replace("\\/", "/").strip()
                res = str((s.get("hints") or {}).get("declaredResolution") or "").strip()
                if self._is_direct_media(url):
                    name = (
                        f"{label}({res})"
                        if res and res not in label
                        else f"{label}({sid})"
                    )
                    result.append((BOOT_SOURCE_ORDER.get(sid, 50), name, url))
            result.sort(key=lambda x: x[0])
            return [(prio, name, url) for prio, name, url in result]
        except Exception:
            return []

    def _build_line_play_url(self, work_url, work_id, line_id, ep_num, player, href=""):
        if work_id and line_id:
            base = urljoin(self.site_url, f"/play/{work_id}/{line_id}/{ep_num}")
        elif href:
            base = urljoin(self.site_url, href)
        else:
            base = work_url
        query = urlencode({k: v for k, v in (("line", line_id), ("player", player)) if v})
        return f"{base}?{query}" if query else base

    def detailContent(self, ids):
        raw_url = ids[0] if ids else ""
        if not raw_url:
            return {"list": []}
        full_url = (
            raw_url if raw_url.startswith("http") else urljoin(self.site_url, raw_url)
        )

        work_id = self._extract_work_id(full_url)
        work_url = (
            urljoin(self.site_url, f"/work/{work_id}")
            if work_id and "/play/" in full_url
            else full_url
        )

        soup, html = self._get_soup(work_url)

        title_el = (
            soup.select_one("#nowPlayingLabel")
            or soup.select_one(".detail-info .detail-title")
            or soup.find("h1")
        )
        remarks_el = title_el.select_one(".detail-remarks") if title_el else None
        vod_remarks = remarks_el.get_text(strip=True) if remarks_el else ""
        if remarks_el:
            remarks_el.extract()
        vod_name = (
            re.sub(r"\s*-\s*播放\s*$", "", title_el.get_text(strip=True))
            if title_el
            else "未知影片"
        )

        meta_map = {}
        for span in soup.select(".detail-info .detail-meta span"):
            text = span.get_text(" ", strip=True)
            if "：" in text:
                k, v = text.split("：", 1)
                meta_map[k.strip()] = v.strip()

        desc_el = soup.select_one(".detail-info .detail-desc p:not(:empty)")
        vod_content = desc_el.get_text(" ", strip=True) if desc_el else ""

        ep_buttons = soup.select("#epGrid .ep-btn, #workEpisodes .ep-btn")
        ep_entries = []
        for idx, btn in enumerate(ep_buttons, start=1):
            ep_name = (
                btn.get("title") or btn.get_text(" ", strip=True) or f"第{idx}集"
            ).strip()
            href = (btn.get("href") or "").strip()
            ep_entries.append((ep_name, str(idx), href))
        if not ep_entries:
            ep_entries.append(("第1集", "1", ""))

        sources = []

        line_buttons = soup.select(
            "#lineTabs .source-tab.line-tab, .source-tabs .source-tab.line-tab"
        )
        for btn in line_buttons:
            line_id = (btn.get("data-line") or "").strip()
            player = (btn.get("data-player") or "").strip()
            if SKIP_WEB_PLAYERS and player in WEB_ONLY_PLAYERS:
                continue

            span_el = btn.find("span")
            label = (
                (btn.get("title") or "").strip()
                or (span_el.get_text(" ", strip=True) if span_el else "")
                or player
                or "默认线路"
            )
            line_name = (
                f"{label}({player})" if (player and player not in label) else label
            )

            ep_items = []
            for ep_name, ep_num, href in ep_entries:
                play_url = self._build_line_play_url(
                    work_url, work_id, line_id, ep_num, player, href
                )
                ep_items.append(f"{ep_name}${play_url}")

            sources.append((
                PLAYER_PRIORITY.get(player, 30),
                line_name,
                "#".join(ep_items),
            ))

        for prio, label, stream_url in self._extract_boot_sources(html):
            ep_str = "#".join(f"{name}${stream_url}" for name, _, _ in ep_entries)
            sources.append((prio, label, ep_str))

        if not sources:
            raw_link = soup.select_one("#rawSourceLink")
            raw_href = (raw_link.get("href") or "").strip() if raw_link else ""
            if self._is_direct_media(raw_href):
                sources.append((0, "自营直连", f"第1集${urljoin(self.site_url, raw_href)}"))
            elif work_id:
                sources.append((
                    0,
                    "默认线路",
                    "#".join(
                        f"{name}${urljoin(self.site_url, href or f'/play/{work_id}/10391690/{num}')}"
                        for name, num, href in ep_entries
                    ),
                ))

        sources.sort(key=lambda x: x[0])

        seen_from = set()
        play_from_list = []
        play_url_list = []
        for _, line_name, ep_str in sources:
            if not line_name or not ep_str or line_name in seen_from:
                continue
            seen_from.add(line_name)
            play_from_list.append(line_name)
            play_url_list.append(ep_str)

        return {
            "list": [{
                "vod_id": work_url,
                "vod_name": vod_name,
                "vod_remarks": vod_remarks,
                "vod_area": meta_map.get("地区", ""),
                "vod_year": meta_map.get("年份", ""),
                "vod_director": meta_map.get("导演", ""),
                "vod_actor": meta_map.get("主演", ""),
                "vod_content": vod_content,
                "vod_play_from": "$$$".join(play_from_list),
                "vod_play_url": "$$$".join(play_url_list),
            }]
        }

    def searchContent(self, key, quick, pg="1"):
        soup, html = self._get_soup(
            f"{self.site_url}/vodsearch/-------------.html",
            params={"wd": key, "page": pg},
        )
        return {"list": self._parse_vod_cards(soup, html)}

    def _unwrap_jx_url(self, url):
        parsed = urlparse(url or "")
        qs = parse_qs(parsed.query)
        if "url" in qs and qs["url"]:
            candidate = unquote(qs["url"][0]).strip()
            if self._is_direct_media(candidate):
                return candidate
        return ""

    def _extract_stream_candidates(self, html):
        urls = []
        if not html:
            return urls

        for _, _, u in self._extract_boot_sources(html):
            if u not in urls:
                urls.append(u)

        soup = BeautifulSoup(html, "html.parser")

        for el in soup.select("video source[src], source[src]"):
            src = (el.get("src") or "").strip()
            if self._is_direct_media(src) and src not in urls:
                urls.append(src)

        raw_link = soup.select_one("#rawSourceLink")
        if raw_link:
            href = (raw_link.get("href") or "").strip()
            if self._is_direct_media(href) and href not in urls:
                urls.append(href)

        iframe = soup.select_one("#playerViewport iframe, iframe[src]")
        if iframe:
            src = (iframe.get("src") or "").strip()
            unwrapped = self._unwrap_jx_url(src)
            if unwrapped and unwrapped not in urls:
                urls.append(unwrapped)

        m_player = re.search(
            r"var\s+player_aaaa\s*=\s*(\{.*?\})\s*</script>", html, re.S
        )
        if m_player:
            try:
                data = json.loads(m_player.group(1))
                play_url = (data.get("url") or "").replace("\\/", "/").strip()
                if self._is_direct_media(play_url) and play_url not in urls:
                    urls.append(play_url)
            except Exception:
                pass

        for m in re.findall(
            r'(https?://[^\s\'"<>\\]+\.(?:m3u8|mp4)[^\s\'"<>\\]*)', html, re.I
        ):
            clean = m.replace("\\/", "/").strip()
            if self._is_direct_media(clean) and clean not in urls:
                urls.append(clean)

        return urls

    def _probe_media_url(self, url, referer):
        try:
            resp = self.session.get(
                url,
                headers={
                    "User-Agent": self.headers["User-Agent"],
                    "Referer": referer,
                },
                stream=True,
                timeout=6,
                verify=False,
            )
            ctype = (resp.headers.get("Content-Type") or "").lower()
            head = resp.raw.read(64) if resp.raw else b""
            resp.close()
            if resp.status_code in (200, 206):
                if "text/html" in ctype and b"#extm3u" not in head.lower():
                    return False
                return True
        except Exception:
            pass
        return False

    def playerContent(self, flag, id, vipFlags):
        raw_id = (id or "").strip()
        play_header = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": "https://jimaoys97.com/",
        }

        unwrapped_id = self._unwrap_jx_url(raw_id)
        if unwrapped_id:
            return {
                "parse": 0,
                "playUrl": "",
                "url": unwrapped_id,
                "header": play_header,
            }

        if self._is_direct_media(raw_id):
            return {
                "parse": 0,
                "playUrl": "",
                "url": raw_id,
                "header": play_header,
            }

        target_url = (
            raw_id if raw_id.startswith("http") else urljoin(self.site_url, raw_id)
        )

        html = self._fetch_html(target_url, referer=self.site_url + "/")
        candidates = self._extract_stream_candidates(html)

        if not candidates and html:
            soup = BeautifulSoup(html, "html.parser")
            iframe = soup.select_one("#playerViewport iframe, iframe[src]")
            if iframe:
                iframe_src = (iframe.get("src") or "").strip()
                if iframe_src.startswith("http"):
                    iframe_html = self._fetch_html(iframe_src, referer=target_url)
                    candidates = self._extract_stream_candidates(iframe_html)

        for stream_url in candidates:
            if self._probe_media_url(stream_url, play_header["Referer"]):
                return {
                    "parse": 0,
                    "playUrl": "",
                    "url": stream_url,
                    "header": play_header,
                }

        if candidates:
            return {
                "parse": 0,
                "playUrl": "",
                "url": candidates[0],
                "header": play_header,
            }

        return {
            "parse": 1,
            "playUrl": "",
            "url": target_url,
            "header": {
                "User-Agent": self.headers["User-Agent"],
                "Referer": self.site_url + "/",
            },
        }

# -*- coding: utf-8 -*-
import json
import re
from urllib.parse import parse_qs, urlencode, urljoin, urlparse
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
        "key": "tid",
        "name": "分类",
        "value": [
            {"n": "全部", "v": "37"},
            {"n": "国产剧", "v": "38"},
            {"n": "港台剧", "v": "39"},
            {"n": "欧美剧", "v": "40"},
            {"n": "日韩剧", "v": "41"},
            {"n": "其他剧", "v": "42"},
        ],
    }
]

PLAYER_PRIORITY = {
    "jlm3u8": 0,
    "jlplayer": 1,
    "rrmj": 2,
    "qq": 3,
    "qiyi": 4,
    "youku": 5,
    "mgtv": 6,
    "bilibili": 7,
}

# 額外補齊的播放源（若頁面已存在同 data-line 會以頁面按鈕為準）
EXTRA_LINE_SOURCES = [
    {"line": "4623670", "player": "rrmj", "title": "人人"},
    {"line": "10392580", "player": "mgtv", "title": "芒果"},
]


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

    def _fetch_html(self, url, params=None):
        for verify in (True, False):
            for _ in range(2):
                try:
                    resp = self.session.get(
                        url, params=params, timeout=12, verify=verify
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
                ".pic-text",
                ".module-item-note",
                ".remarks",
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
                'a[href*="/voddetail/"], a[href*="/detail/"], a[href*="/vod/"], '
                'a[href*="/movie/"], a[href*="/tv/"], a[href]'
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

    def _extract_json_vods(self, html, seen):
        vod_list = []
        if not html:
            return vod_list

        m_next = re.search(
            r'<script[^>]*id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
            html,
            re.S,
        )
        if not m_next:
            return vod_list

        def walk(obj):
            if isinstance(obj, dict):
                title = (
                    obj.get("vod_name")
                    or obj.get("title")
                    or obj.get("name")
                    or ""
                )
                vid = (
                    obj.get("vod_id")
                    or obj.get("id")
                    or obj.get("slug")
                    or obj.get("url")
                    or ""
                )
                pic = (
                    obj.get("vod_pic")
                    or obj.get("poster")
                    or obj.get("poster_path")
                    or obj.get("img")
                    or ""
                )
                if isinstance(title, str) and title.strip() and vid:
                    vid_str = str(vid).strip()
                    if not vid_str.startswith("http"):
                        vid_str = (
                            urljoin(self.site_url, vid_str)
                            if vid_str.startswith("/")
                            else urljoin(self.site_url + "/voddetail/", vid_str)
                        )
                    if vid_str not in seen and any(
                        k in vid_str
                        for k in ("/voddetail/", "/detail/", "/vod/", "/movie/", "/tv/")
                    ):
                        seen.add(vid_str)
                        pic_str = str(pic).strip()
                        if pic_str and not pic_str.startswith("http"):
                            pic_str = urljoin(self.site_url, pic_str)
                        vod_list.append({
                            "vod_id": vid_str,
                            "vod_name": title.strip(),
                            "vod_pic": pic_str,
                            "vod_remarks": str(
                                obj.get("vod_remarks") or obj.get("remarks") or ""
                            ),
                        })
                for v in obj.values():
                    walk(v)
            elif isinstance(obj, list):
                for item in obj:
                    walk(item)

        try:
            walk(json.loads(m_next.group(1)))
        except Exception:
            pass
        return vod_list

    def _parse_vod_cards(self, soup, raw_html=""):
        vod_list = []
        seen = set()

        anchors = soup.select(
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

            title = (a.get("title") or "").strip() if a else ""
            if not title and img:
                title = (img.get("alt") or img.get("title") or "").strip()
            if not title and a:
                title = a.get_text(" ", strip=True)
            if not title and card:
                title_el = card.select_one(
                    ".title, .name, .vod-title, .module-poster-item-title, h2, h3, h4"
                )
                if title_el:
                    title = title_el.get_text(" ", strip=True)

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

        if not vod_list and raw_html:
            vod_list.extend(self._extract_json_vods(raw_html, seen))

        return vod_list

    def homeContent(self, filter_flag):
        classes = [
            {"type_id": "20", "type_name": "电影"},
            {"type_id": "37", "type_name": "剧集"},
            {"type_id": "43", "type_name": "动漫"},
            {"type_id": "45", "type_name": "综艺"},
        ]
        filters = {"20": MOVIE_FILTERS, "37": SERIES_FILTERS}
        soup, html = self._get_soup(self.site_url)
        return {
            "class": classes,
            "filters": filters,
            "list": self._parse_vod_cards(soup, html)[:30],
        }

    def categoryContent(self, tid, pg, filter_flag, extend):
        target_tid = str((extend or {}).get("tid") or tid)
        page = str(pg or "1")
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
        page_num = int(page) if str(page).isdigit() else 1
        return {
            "list": vod_list,
            "page": page_num,
            "pagecount": 999 if vod_list else page_num,
            "limit": len(vod_list),
            "total": 9999 if vod_list else 0,
        }

    def _parse_play_path(self, href):
        m = re.search(r"/play/([^/]+)/([^/]+)/([^/?#]+)", href or "")
        if not m:
            return None
        return m.group(1), m.group(2), m.group(3)

    def _build_play_url_with_line(self, detail_url, vid, line_id, ep_num, player):
        if vid and line_id:
            base = urljoin(self.site_url, f"/play/{vid}/{line_id}/{ep_num or '1'}")
        else:
            base = detail_url
        sep = "&" if "?" in base else "?"
        return f"{base}{sep}{urlencode({'line': line_id, 'player': player})}"

    def _format_source_name(self, label, player):
        label = (label or player or "默认线路").strip()
        player = (player or "").strip()
        return f"{label}({player})" if (player and player not in label) else label

    def detailContent(self, ids):
        detail_url = ids[0] if ids else ""
        if not detail_url:
            return {"list": []}
        if not detail_url.startswith("http"):
            detail_url = urljoin(self.site_url, detail_url)

        soup, _ = self._get_soup(detail_url)

        title_el = soup.select_one(".detail-info .detail-title") or soup.find("h1")
        remarks_el = title_el.select_one(".detail-remarks") if title_el else None
        vod_remarks = remarks_el.get_text(strip=True) if remarks_el else ""
        if remarks_el:
            remarks_el.extract()
        vod_name = title_el.get_text(strip=True) if title_el else "未知影片"

        meta_map = {}
        for span in soup.select(".detail-info .detail-meta span"):
            text = span.get_text(" ", strip=True)
            if "：" in text:
                k, v = text.split("：", 1)
                meta_map[k.strip()] = v.strip()

        desc_el = soup.select_one(".detail-info .detail-desc p:not(:empty)")
        vod_content = desc_el.get_text(" ", strip=True) if desc_el else ""

        ep_anchors = soup.select(
            '#workEpisodes a.ep-btn[href*="/play/"], '
            '#episodes .ep-grid a[href*="/play/"], '
            'a[href*="/play/"]'
        )
        active_episodes = []
        default_vid = ""
        active_line = ""

        for a in ep_anchors:
            href = (a.get("href") or "").strip()
            if not href:
                continue
            ep_name = (a.get("title") or a.get_text(strip=True) or "正片").strip()
            parsed_path = self._parse_play_path(href)
            if parsed_path:
                vid, line_id, ep_num = parsed_path
                if not default_vid:
                    default_vid = vid
                if not active_line:
                    active_line = line_id
                active_episodes.append((ep_name, ep_num, urljoin(self.site_url, href)))
            else:
                active_episodes.append((ep_name, "1", urljoin(self.site_url, href)))

        if not default_vid:
            m_vid = re.search(r"/(?:voddetail|detail|vod)/(\d+)", detail_url)
            if m_vid:
                default_vid = m_vid.group(1)

        line_buttons = soup.select(
            "#lineOptions .source-tabs .source-tab.line-tab, "
            ".source-tabs .source-tab.line-tab, "
            ".source-tabs .source-tab"
        )
        line_entries = []
        seen_lines = set()

        for btn in line_buttons:
            line_id = (btn.get("data-line") or "").strip()
            player = (btn.get("data-player") or "").strip()
            span_el = btn.find("span")
            label = (
                (btn.get("title") or "").strip()
                or (span_el.get_text(strip=True) if span_el else "")
                or player
                or "默认线路"
            )
            key = line_id or player
            if key and key in seen_lines:
                continue
            if key:
                seen_lines.add(key)
            line_entries.append((line_id, player, self._format_source_name(label, player)))

        for extra in EXTRA_LINE_SOURCES:
            line_id = extra["line"]
            player = extra["player"]
            if line_id in seen_lines or player in seen_lines:
                continue
            seen_lines.add(line_id)
            line_entries.append((
                line_id,
                player,
                self._format_source_name(extra["title"], player),
            ))

        sources = []
        for line_id, player, source_name in line_entries:
            ep_items = []
            if active_episodes and (line_id == active_line or not default_vid):
                for ep_name, _, full_ep_url in active_episodes:
                    sep = "&" if "?" in full_ep_url else "?"
                    ep_items.append(
                        f"{ep_name}${full_ep_url}{sep}{urlencode({'line': line_id, 'player': player})}"
                    )
            elif active_episodes and default_vid and line_id:
                for ep_name, ep_num, _ in active_episodes:
                    play_url = self._build_play_url_with_line(
                        detail_url, default_vid, line_id, ep_num, player
                    )
                    ep_items.append(f"{ep_name}${play_url}")
            else:
                play_url = self._build_play_url_with_line(
                    detail_url, default_vid, line_id, "1", player
                )
                ep_items.append(f"正片${play_url}")

            sources.append((
                PLAYER_PRIORITY.get(player, 99),
                source_name,
                "#".join(ep_items),
            ))

        sources.sort(key=lambda x: x[0])
        play_from_list = [s[1] for s in sources]
        play_url_list = [s[2] for s in sources]

        if not play_from_list and active_episodes:
            play_from_list.append("默认线路")
            play_url_list.append(
                "#".join(f"{name}${url}" for name, _, url in active_episodes)
            )

        if not play_from_list:
            ep_items = []
            for a in soup.select('a[href*="/vodplay/"]'):
                ep_name = (
                    a.get("title") or a.get_text(strip=True) or "正片"
                ).strip()
                ep_url = urljoin(self.site_url, (a.get("href") or "").strip())
                ep_items.append(f"{ep_name}${ep_url}")
            if ep_items:
                play_from_list.append("默认线路")
                play_url_list.append("#".join(ep_items))

        return {
            "list": [{
                "vod_id": detail_url,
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

    def playerContent(self, flag, id, vipFlags):
        target_url = id if id.startswith("http") else urljoin(self.site_url, id)
        parsed = urlparse(target_url)
        qs = parse_qs(parsed.query)
        line_id = (qs.get("line") or [""])[0]
        player = (qs.get("player") or [""])[0]

        path_info = self._parse_play_path(parsed.path)
        vid = path_info[0] if path_info else ""
        if not line_id and path_info:
            line_id = path_info[1]
        ep_num = path_info[2] if path_info else "1"

        clean_play_url = (
            f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
            if parsed.scheme
            else target_url
        )
        play_header = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": self.site_url + "/",
        }

        if re.search(r"\.(?:m3u8|mp4)(?:\?|$)", target_url, re.I):
            return {
                "parse": 0,
                "playUrl": "",
                "url": target_url,
                "header": play_header,
            }

        if line_id:
            for api_url in (
                f"{self.site_url}/api/play",
                f"{self.site_url}/vodplay/source",
            ):
                try:
                    resp = self.session.get(
                        api_url,
                        params={
                            "id": vid,
                            "line": line_id,
                            "ep": ep_num,
                            "player": player,
                        },
                        timeout=8,
                        verify=False,
                    )
                    if resp.status_code == 200 and resp.text.lstrip().startswith("{"):
                        data = resp.json()
                        stream = (
                            data.get("url")
                            or (data.get("data") or {}).get("url")
                            or ""
                        )
                        if isinstance(stream, str) and re.search(
                            r"\.(?:m3u8|mp4)", stream, re.I
                        ):
                            return {
                                "parse": 0,
                                "playUrl": "",
                                "url": stream.replace("\\/", "/"),
                                "header": play_header,
                            }
                except Exception:
                    continue

        html = self._fetch_html(clean_play_url)
        if html:
            m_player = re.search(
                r"var\s+player_aaaa\s*=\s*(\{.*?\})\s*</script>", html, re.S
            )
            if m_player:
                try:
                    data = json.loads(m_player.group(1))
                    play_url = (data.get("url") or "").replace("\\/", "/")
                    if play_url.startswith("http") and re.search(
                        r"\.(?:m3u8|mp4)", play_url, re.I
                    ):
                        return {
                            "parse": 0,
                            "playUrl": "",
                            "url": play_url,
                            "header": play_header,
                        }
                except Exception:
                    pass

            m = re.search(
                r'(https?://[^\s\'"<>\\]+\.(?:m3u8|mp4)[^\s\'"<>\\]*)',
                html,
                re.I,
            )
            if m:
                return {
                    "parse": 0,
                    "playUrl": "",
                    "url": m.group(1).replace("\\/", "/"),
                    "header": play_header,
                }

        return {
            "parse": 1,
            "playUrl": "",
            "url": clean_play_url,
            "header": play_header,
        }

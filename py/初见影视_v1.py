# coding=utf-8
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import base64
import json
import re
import sys
import time
import urllib.parse
from urllib.parse import quote
from lxml import etree
import requests

sys.path.append("..")
try:
    from base.spider import Spider
except ImportError:
    class Spider(object):
        pass

try:
    requests.packages.urllib3.disable_warnings()
except Exception:
    pass


VIDEO_EXTS = (
    ".m3u8", ".mp4", ".flv", ".ts",
    ".mkv", ".avi", ".mov", ".webm", ".mpd"
)

OFFICIAL_PLATFORMS = (
    "bilibili.com",
    "b23.tv",
    "iqiyi.com",
    "v.qq.com",
    "youku.com",
    "mgtv.com",
    "sohu.com",
    "le.com",
    "pptv.com",
)

COMMON_LETTERS = [
    {"n": "全部", "v": ""},
    *[{"n": ch, "v": ch} for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"],
    {"n": "0-9", "v": "0"},
]

COMMON_YEARS = [
    {"n": "全部", "v": ""},
    *[{"n": str(y), "v": str(y)} for y in range(2026, 2013, -1)],
]

COMMON_SORT = [
    {"n": "时间", "v": "time"},
    {"n": "人气", "v": "hits"},
    {"n": "评分", "v": "score"},
]

COMMON_LANGS = [
    {"n": "全部", "v": ""},
    {"n": "国语", "v": "国语"},
    {"n": "英语", "v": "英语"},
    {"n": "粤语", "v": "粤语"},
    {"n": "闽南语", "v": "闽南语"},
    {"n": "韩语", "v": "韩语"},
    {"n": "日语", "v": "日语"},
    {"n": "法语", "v": "法语"},
    {"n": "德语", "v": "德语"},
    {"n": "其它", "v": "其它"},
]

COMMON_AREAS_MOVIE_DOC = [
    {"n": "全部", "v": ""},
    {"n": "大陆", "v": "大陆"},
    {"n": "香港", "v": "香港"},
    {"n": "台湾", "v": "台湾"},
    {"n": "美国", "v": "美国"},
    {"n": "法国", "v": "法国"},
    {"n": "英国", "v": "英国"},
    {"n": "日本", "v": "日本"},
    {"n": "韩国", "v": "韩国"},
    {"n": "德国", "v": "德国"},
    {"n": "泰国", "v": "泰国"},
    {"n": "印度", "v": "印度"},
    {"n": "意大利", "v": "意大利"},
    {"n": "西班牙", "v": "西班牙"},
    {"n": "加拿大", "v": "加拿大"},
    {"n": "其他", "v": "其他"},
]


class Spider(Spider):
    CLS_EXACT = '//*[contains(concat(" ", normalize-space(@class), " "), " %s ")]'

    FILTERS = {
        "1": [
            {
                "key": "tid",
                "name": "类型",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "动作片", "v": "2"},
                    {"n": "喜剧片", "v": "3"},
                    {"n": "爱情片", "v": "4"},
                    {"n": "科幻片", "v": "5"},
                    {"n": "恐怖片", "v": "6"},
                    {"n": "剧情片", "v": "7"},
                    {"n": "战争片", "v": "8"},
                    {"n": "悬疑片", "v": "10"},
                    {"n": "动画片", "v": "11"},
                    {"n": "犯罪片", "v": "12"},
                    {"n": "奇幻片", "v": "13"},
                    {"n": "其他片", "v": "67"},
                ],
            },
            {"key": "area", "name": "地区", "value": COMMON_AREAS_MOVIE_DOC},
            {"key": "lang", "name": "语言", "value": COMMON_LANGS},
            {"key": "year", "name": "年份", "value": COMMON_YEARS},
            {"key": "letter", "name": "字母", "value": COMMON_LETTERS},
            {"key": "by", "name": "排序", "value": COMMON_SORT},
        ],
        "15": [
            {
                "key": "tid",
                "name": "类型",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "国产剧", "v": "16"},
                    {"n": "香港剧", "v": "17"},
                    {"n": "台湾剧", "v": "18"},
                    {"n": "美国剧", "v": "19"},
                    {"n": "韩国剧", "v": "20"},
                    {"n": "日本剧", "v": "21"},
                    {"n": "海外剧", "v": "22"},
                    {"n": "泰剧", "v": "23"},
                    {"n": "其他剧", "v": "68"},
                ],
            },
            {
                "key": "area",
                "name": "地区",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "内地", "v": "内地"},
                    {"n": "韩国", "v": "韩国"},
                    {"n": "香港", "v": "香港"},
                    {"n": "台湾", "v": "台湾"},
                    {"n": "日本", "v": "日本"},
                    {"n": "美国", "v": "美国"},
                    {"n": "泰国", "v": "泰国"},
                    {"n": "英国", "v": "英国"},
                    {"n": "新加坡", "v": "新加坡"},
                    {"n": "其他", "v": "其他"},
                ],
            },
            {
                "key": "lang",
                "name": "语言",
                "value": [x for x in COMMON_LANGS if x["v"] not in ("法语", "德语")],
            },
            {"key": "year", "name": "年份", "value": COMMON_YEARS},
            {"key": "letter", "name": "字母", "value": COMMON_LETTERS},
            {"key": "by", "name": "排序", "value": COMMON_SORT},
        ],
        "30": [
            {
                "key": "tid",
                "name": "类型",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "国产动漫", "v": "31"},
                    {"n": "日韩动漫", "v": "32"},
                    {"n": "欧美动漫", "v": "33"},
                    {"n": "港台动漫", "v": "34"},
                    {"n": "海外动漫", "v": "35"},
                ],
            },
            {
                "key": "area",
                "name": "地区",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "内地", "v": "内地"},
                    {"n": "日本", "v": "日本"},
                    {"n": "欧美", "v": "欧美"},
                    {"n": "其他", "v": "其他"},
                ],
            },
            {
                "key": "lang",
                "name": "语言",
                "value": [x for x in COMMON_LANGS if x["v"] not in ("法语", "德语")],
            },
            {"key": "year", "name": "年份", "value": COMMON_YEARS},
            {"key": "letter", "name": "字母", "value": COMMON_LETTERS},
            {"key": "by", "name": "排序", "value": COMMON_SORT},
        ],
        "47": [
            {
                "key": "tid",
                "name": "类型",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "有声动漫", "v": "48"},
                    {"n": "女频恋爱", "v": "49"},
                    {"n": "反转爽剧", "v": "50"},
                    {"n": "脑洞悬疑", "v": "51"},
                    {"n": "年代穿越", "v": "52"},
                    {"n": "古装仙侠", "v": "53"},
                    {"n": "现代都市", "v": "54"},
                    {"n": "漫剧", "v": "66"},
                ],
            },
            {"key": "year", "name": "年份", "value": COMMON_YEARS},
            {"key": "letter", "name": "字母", "value": COMMON_LETTERS},
            {"key": "by", "name": "排序", "value": COMMON_SORT},
        ],
        "24": [
            {
                "key": "tid",
                "name": "类型",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "大陆综艺", "v": "25"},
                    {"n": "日韩综艺", "v": "26"},
                    {"n": "港台综艺", "v": "27"},
                    {"n": "欧美综艺", "v": "28"},
                    {"n": "演唱会", "v": "29"},
                ],
            },
            {
                "key": "area",
                "name": "地区",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "内地", "v": "内地"},
                    {"n": "港台", "v": "港台"},
                    {"n": "日韩", "v": "日韩"},
                    {"n": "欧美", "v": "欧美"},
                ],
            },
            {
                "key": "lang",
                "name": "语言",
                "value": [x for x in COMMON_LANGS if x["v"] not in ("法语", "德语")],
            },
            {"key": "year", "name": "年份", "value": COMMON_YEARS},
            {"key": "letter", "name": "字母", "value": COMMON_LETTERS},
            {"key": "by", "name": "排序", "value": COMMON_SORT},
        ],
        "63": [
            {"key": "area", "name": "地区", "value": COMMON_AREAS_MOVIE_DOC},
            {"key": "lang", "name": "语言", "value": COMMON_LANGS},
            {"key": "year", "name": "年份", "value": COMMON_YEARS},
            {"key": "letter", "name": "字母", "value": COMMON_LETTERS},
            {"key": "by", "name": "排序", "value": COMMON_SORT},
        ],
    }

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.name = "初8影视"
        self.host = "https://cjysw.cc"
        self.header = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.host + "/",
        }
        self._player_list = None
        self._session = None
        self._last = {}

    # ================= 基础 =================

    def getName(self):
        return self.name

    def init(self, extend=""):
        return

    def isVideoFormat(self, url):
        if not url:
            return False
        path = urllib.parse.urlsplit(str(url).strip()).path.lower()
        return any(path.endswith(ext) for ext in VIDEO_EXTS)

    def manualVideoCheck(self):
        return False

    def destroy(self):
        if self._session is not None:
            try:
                self._session.close()
            except Exception:
                pass
            self._session = None

    def localProxy(self, params):
        return [200, "video/MP2T", {}, ""]

    # ================= 工具 =================

    def _sess(self):
        if self._session is None:
            s = requests.Session()
            s.trust_env = False
            self._session = s
        return self._session

    def _get(self, url, timeout=15, headers=None, retry=2):
        req_headers = headers or self.header
        for i in range(retry + 1):
            try:
                resp = self._sess().get(
                    url, headers=req_headers, timeout=timeout, verify=False
                )
                resp.encoding = "utf-8"
                if resp.status_code == 404:
                    return ""
                if resp.status_code == 200 and resp.text:
                    return resp.text
            except Exception:
                pass
            if i < retry:
                time.sleep(0.6 * (i + 1))
        return ""

    def _fix(self, url):
        if not url:
            return ""
        u = str(url).strip()
        if not u:
            return ""
        if u.startswith(("http://", "https://")):
            return u
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.host.rstrip("/") + u
        return self.host.rstrip("/") + "/" + u

    @staticmethod
    def _txt(el):
        if el is None:
            return ""
        return "".join(el.itertext()).strip()

    def _pic(self, el):
        if el is None:
            return ""
        imgs = [el] if el.tag == "img" else el.xpath(".//img")
        if not imgs:
            return ""
        img = imgs[0]
        pic = (
            img.get("data-original")
            or img.get("data-src")
            or img.get("data-echo")
            or img.get("src")
            or ""
        )
        if pic.startswith("data:image") or "load.gif" in pic:
            pic = img.get("data-original") or img.get("data-src") or ""
        return self._fix(pic)

    @staticmethod
    def _is_limited(html):
        if not html:
            return False
        return ("mx-mac_msg_jump" in html) or ("请不要频繁操作" in html)

    @staticmethod
    def _is_official_platform(url):
        if not url:
            return False
        host = urllib.parse.urlsplit(str(url).strip()).netloc.lower()
        return any(host == p or host.endswith("." + p) for p in OFFICIAL_PLATFORMS)

    def _throttle(self, key="search", gap=3.2):
        now = time.time()
        last = self._last.get(key, 0.0)
        wait = gap - (now - last)
        if wait > 0:
            time.sleep(wait)
        self._last[key] = time.time()

    @staticmethod
    def _parse_root(html):
        if not html:
            return None
        try:
            return etree.HTML(html)
        except Exception:
            return None

    def _fetch_list(self, url, tries=3, key=None):
        html = ""
        for i in range(tries):
            if key:
                self._throttle(key)
            html = self._get(url)
            if self._is_limited(html):
                time.sleep(3.3)
                continue
            root = self._parse_root(html)
            vlist = self._parse_list_from_root(root)
            if vlist:
                return html, root, vlist
            if i < tries - 1:
                time.sleep(0.8 * (i + 1))
        if self._is_limited(html):
            return "", None, []
        root = self._parse_root(html)
        return html, root, self._parse_list_from_root(root)

    def _pagecount(self, html, default=1, root=None):
        total = 0
        try:
            if html:
                for m in re.finditer(r"/vod(?:show|search)/[^\"']*?-(\d+)-", html):
                    total = max(total, int(m.group(1)))
            tree = root if root is not None else self._parse_root(html)
            if tree is not None:
                for a in tree.xpath('//a[contains(@class,"page-link")]'):
                    t = self._txt(a)
                    if t.isdigit():
                        total = max(total, int(t))
        except Exception:
            pass
        return total or default

    @staticmethod
    def _extract_json_object(text, pattern):
        if not text:
            return None
        match = re.search(pattern, text)
        if not match:
            return None
        start = text.find("{", match.end())
        if start == -1:
            return None

        depth = 0
        in_str = False
        quote_char = ""
        escaped = False

        for idx in range(start, len(text)):
            ch = text[idx]
            if in_str:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == quote_char:
                    in_str = False
            else:
                if ch in ('"', "'"):
                    in_str = True
                    quote_char = ch
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        raw = text[start : idx + 1]
                        try:
                            return json.loads(raw)
                        except Exception:
                            return None
        return None

    # ================= 列表解析 =================

    def _parse_item(self, node):
        a = None
        if node.tag == "a":
            a = node
        else:
            for xp in (
                './/a[contains(@class,"module-card-item-poster")]',
                './/a[contains(@class,"module-item-poster")]',
                './/a[contains(@href,"/voddetail/")]',
            ):
                got = node.xpath(xp)
                if got:
                    a = got[0]
                    break
        if a is None:
            return None

        m = re.search(r"/voddetail/(\d+)\.html", a.get("href", ""))
        if not m:
            return None
        vid = m.group(1)

        name = (a.get("title") or "").strip()
        if not name:
            for xp in (
                './/div[contains(@class,"module-poster-item-title")]',
                './/div[contains(@class,"module-card-item-title")]',
            ):
                got = node.xpath(xp)
                if got:
                    name = self._txt(got[0])
                    break
        if not name:
            imgs = a.xpath(".//img")
            if imgs:
                name = (imgs[0].get("alt") or "").strip()
        if not name:
            return None

        pic = self._pic(a) or self._pic(node)
        note = node.xpath('.//div[contains(@class,"module-item-note")]/text()')
        remark = note[0].strip() if note else ""

        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": remark,
        }

    def _parse_list_from_root(self, root):
        out, seen = [], set()
        if root is None:
            return out
        try:
            nodes = root.xpath(self.CLS_EXACT % "module-card-item")
            if not nodes:
                nodes = root.xpath(self.CLS_EXACT % "module-item")
            if not nodes:
                nodes = root.xpath('//a[contains(@href,"/voddetail/")]')
            for node in nodes:
                try:
                    item = self._parse_item(node)
                    if item and item["vod_id"] not in seen:
                        seen.add(item["vod_id"])
                        out.append(item)
                except Exception:
                    continue
        except Exception:
            pass
        return out

    def _parse_list(self, html):
        return self._parse_list_from_root(self._parse_root(html))

    # ================= 首页 =================

    def homeContent(self, filter):
        classes = [
            {"type_name": "电影", "type_id": "1"},
            {"type_name": "剧集", "type_id": "15"},
            {"type_name": "动漫", "type_id": "30"},
            {"type_name": "短剧", "type_id": "47"},
            {"type_name": "综艺", "type_id": "24"},
            {"type_name": "纪录片", "type_id": "63"},
        ]
        home_items = self.homeVideoContent().get("list", [])
        return {
            "class": classes,
            "filters": self.FILTERS,
            "list": home_items,
            "parse": 0,
            "jx": 0,
        }

    def homeVideoContent(self):
        _, _, vlist = self._fetch_list(self.host + "/", tries=2)
        if not vlist:
            _, _, vlist = self._fetch_list(
                self.host + "/vodshow/1-----------.html", tries=2
            )
        return {"list": vlist[:60], "parse": 0, "jx": 0}

    # ================= 分类 =================

    @staticmethod
    def _normalize_extend(extend):
        if isinstance(extend, str) and extend:
            try:
                extend = json.loads(extend)
            except Exception:
                return {}
        return extend if isinstance(extend, dict) else {}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() and int(pg) > 0 else 1
        try:
            ext = self._normalize_extend(extend)
            real_tid = str(ext.get("tid") or tid)

            segs = [""] * 12
            segs[0] = real_tid
            segs[1] = quote(str(ext.get("area", "")))
            segs[2] = str(ext.get("by", "") or "time")
            segs[3] = quote(str(ext.get("class", "")))
            segs[4] = quote(str(ext.get("lang", "")))
            segs[5] = quote(str(ext.get("letter", "")))
            segs[8] = str(page)
            segs[11] = quote(str(ext.get("year", "")))

            url = "%s/vodshow/%s.html" % (self.host, "-".join(segs))
            html, root, vlist = self._fetch_list(url)
            pc = self._pagecount(html, 1 if not vlist else page, root=root)
            limit = len(vlist) or 45

            return {
                "list": vlist,
                "page": page,
                "pagecount": pc,
                "limit": limit,
                "total": (pc * len(vlist)) if vlist else 0,
            }
        except Exception:
            return {"list": [], "page": page, "pagecount": 1, "limit": 45, "total": 0}

    # ================= 详情 =================

    def detailContent(self, ids):
        try:
            vid = ids[0] if isinstance(ids, (list, tuple)) else ids
            vid = str(vid).split("/")[-1].replace(".html", "")
            html = self._get("%s/voddetail/%s.html" % (self.host, vid))
            root = self._parse_root(html)
            if root is None:
                return {"list": [], "parse": 0, "jx": 0}

            name = ""
            h1 = root.xpath('//div[contains(@class,"module-info-heading")]/h1')
            if h1:
                name = self._txt(h1[0])
            if not name:
                title_nodes = root.xpath("//title/text()")
                if title_nodes:
                    name = re.split(r"[-_|]", title_nodes[0])[0].strip()

            pic = ""
            poster_box = root.xpath('//div[contains(@class,"module-info-poster")]')
            if poster_box:
                pic = self._pic(poster_box[0])

            year = area = vclass = ""
            for a in root.xpath('//div[contains(@class,"module-info-tag")]//a'):
                t = self._txt(a)
                href = a.get("href", "")
                if re.match(r"^\d{4}$", t):
                    year = year or t
                elif re.search(r"/vodshow/\d+-[^-]+-", href):
                    area = area or t
                elif re.search(r"/vodshow/\d+---[^-]+-", href):
                    vclass = vclass or t
                elif not area and t:
                    area = t

            director = actor = remarks = ""
            for item in root.xpath('//div[contains(@class,"module-info-item")]'):
                key_nodes = item.xpath(
                    './span[contains(@class,"module-info-item-title")]/text()'
                )
                key = key_nodes[0].strip() if key_nodes else ""
                cont = item.xpath(
                    './/div[contains(@class,"module-info-item-content")]'
                ) or item.xpath('.//p[contains(@class,"module-info-item-content")]')
                if not cont:
                    continue
                links = [x.strip() for x in cont[0].xpath(".//a/text()") if x.strip()]
                val = ",".join(links) if links else self._txt(cont[0])
                if "导演" in key:
                    director = val
                elif "主演" in key:
                    actor = val
                elif "备注" in key or "更新" in key:
                    remarks = remarks or val

            content = ""
            desc = root.xpath('//div[contains(@class,"module-info-introduction-content")]')
            if desc:
                content = re.sub(r"\s*展开\s*$", "", self._txt(desc[0])).strip()

            froms = root.xpath(
                '//div[contains(@class,"module-tab-item")]/@data-dropdown-value'
            )
            if not froms:
                froms = [
                    x.strip()
                    for x in root.xpath(
                        '//div[contains(@class,"module-tab-item")]//span/text()'
                    )
                ]
            froms = [f.strip() for f in froms if f and f.strip()]

            boxes, seen_boxes = [], set()
            for box in root.xpath(self.CLS_EXACT % "module-play-list"):
                links = box.xpath('.//a[contains(@href,"/vodplay/")]')
                if not links:
                    continue
                first_href = links[0].get("href", "")
                if first_href in seen_boxes:
                    continue
                seen_boxes.add(first_href)
                boxes.append(links)

            play_from, play_url = [], []
            for idx, links in enumerate(boxes):
                eps = []
                for a in links:
                    ep = self._txt(a)
                    href = a.get("href", "")
                    if not ep or not href:
                        continue
                    safe_ep = ep.replace("$", " ").replace("#", " ")
                    eps.append("%s$%s" % (safe_ep, self._fix(href)))
                if not eps:
                    continue
                play_from.append(
                    froms[idx] if idx < len(froms) else ("线路%d" % (idx + 1))
                )
                play_url.append("#".join(eps))

            detail = {
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": pic,
                "type_name": vclass,
                "vod_year": year,
                "vod_area": area,
                "vod_remarks": remarks,
                "vod_actor": actor,
                "vod_director": director,
                "vod_content": content,
                "vod_play_from": "$$$".join(play_from) if play_from else "默认",
                "vod_play_url": "$$$".join(play_url),
            }
            return {"list": [detail], "parse": 0, "jx": 0}
        except Exception:
            return {"list": [], "parse": 0, "jx": 0}

    # ================= 播放 =================

    def _player_conf(self):
        if self._player_list is not None:
            return self._player_list
        js = self._get(self.host + "/static/js/playerconfig.js")
        parsed = self._extract_json_object(js, r"player_list\s*=\s*")
        self._player_list = parsed if isinstance(parsed, dict) else {}
        return self._player_list

    def _player_aaaa(self, html):
        parsed = self._extract_json_object(html, r"player_aaaa\s*=\s*")
        return parsed if isinstance(parsed, dict) else None

    @staticmethod
    def _decode_player_url(raw_url, enc):
        if not raw_url:
            return ""
        url = str(raw_url)
        if enc == 1:
            url = urllib.parse.unquote(url)
        elif enc == 2:
            try:
                decoded = base64.b64decode(url).decode("utf-8")
                url = urllib.parse.unquote(decoded)
            except Exception:
                pass
        url = url.replace("\\/", "/")
        if "%2F" in url or "%3A" in url:
            url = urllib.parse.unquote(url)
        return url

    def _resolve_parse_api(self, api_base, video_url, play_page):
        api = self._fix(str(api_base).replace("&player", ""))
        if not api:
            return ""
        sep = "&" if "?" in api else ""
        target = api + sep + quote(video_url, safe=":/?=&") if sep else api + video_url
        req_headers = {
            "User-Agent": self.header["User-Agent"],
            "Referer": play_page,
            "Accept": "application/json, text/plain, */*",
        }
        try:
            resp = self._sess().get(
                target, headers=req_headers, timeout=20, verify=False
            )
            resp.encoding = "utf-8"
            text = resp.text or ""
            if not text.strip():
                return ""

            try:
                payload = json.loads(text)
                if isinstance(payload, dict):
                    data_obj = payload.get("data")
                    got = (
                        payload.get("url")
                        or payload.get("play_url")
                        or (data_obj.get("url") if isinstance(data_obj, dict) else "")
                        or ""
                    )
                    if got and str(payload.get("code", 200)) in ("1", "200", "0"):
                        return str(got).replace("\\/", "/")
            except Exception:
                pass

            m = re.search(
                r"""['"](https?:\\?/\\?/[^'"<>\\\s]+?\.(?:m3u8|mp4|flv|webm)(?:\?[^'"<>\\\s]*)?)['"]""",
                text,
                re.I,
            )
            if m:
                return m.group(1).replace("\\/", "/")
        except Exception:
            pass
        return ""

    def playerContent(self, flag, id, vipFlags):
        play_page = id if str(id).startswith("http") else self._fix(id)
        headers = {
            "User-Agent": self.header["User-Agent"],
            "Referer": self.host + "/",
        }
        result = {
            "parse": 1,
            "url": play_page,
            "playUrl": "",
            "header": json.dumps(headers),
        }
        try:
            html = self._get(play_page)
            data = self._player_aaaa(html) or {}
            raw_url = data.get("url", "")
            enc = data.get("encrypt", 0)
            src = (data.get("from") or "").strip()

            url = self._decode_player_url(raw_url, enc)

            if url and not self.isVideoFormat(url):
                conf = self._player_conf()
                info = conf.get(src) or conf.get(flag) or {}
                parse_api = info.get("parse", "")
                if parse_api:
                    resolved = self._resolve_parse_api(parse_api, url, play_page)
                    if resolved:
                        url = resolved

            if not url or not self.isVideoFormat(url):
                found = re.findall(
                    r"""['"](https?:\\?/\\?/[^'"<>\\\s]+?\.(?:m3u8|mp4|flv|webm)(?:\?[^'"<>\\\s]*)?)['"]""",
                    html,
                    re.I,
                )
                if found:
                    url = found[0].replace("\\/", "/")

            if url:
                fixed_url = self._fix(url)
                result["url"] = fixed_url
                if self.isVideoFormat(fixed_url):
                    result["parse"] = 0
                else:
                    if self._is_official_platform(fixed_url):
                        headers["Referer"] = (
                            "https://www.bilibili.com/"
                            if "bilibili" in fixed_url
                            else play_page
                        )
                    else:
                        headers["Referer"] = play_page
                    result["header"] = json.dumps(headers)
                    result["parse"] = 1
        except Exception:
            pass
        return result

    # ================= 搜索 =================

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if str(pg).isdigit() and int(pg) > 0 else 1
        try:
            segs = [""] * 14
            segs[0] = quote(str(key))
            segs[10] = str(page)
            url = "%s/vodsearch/%s.html" % (self.host, "-".join(segs))
            html, root, vlist = self._fetch_list(url, key="search")
            pc = self._pagecount(html, page if vlist else 1, root=root)

            if not vlist and page == 1:
                try:
                    api = "%s/index.php/ajax/suggest?mid=1&wd=%s&limit=30" % (
                        self.host,
                        quote(str(key)),
                    )
                    raw_api = self._get(api)
                    if raw_api:
                        payload = json.loads(raw_api)
                        for item in payload.get("list") or []:
                            vlist.append(
                                {
                                    "vod_id": str(item.get("id", "")),
                                    "vod_name": item.get("name", ""),
                                    "vod_pic": self._fix(item.get("pic", "")),
                                    "vod_remarks": "",
                                }
                            )
                        pc = 1
                except Exception:
                    pass

            limit = len(vlist) or 16
            return {
                "list": vlist,
                "page": page,
                "pagecount": pc,
                "limit": limit,
                "total": pc * limit,
            }
        except Exception:
            return {"list": [], "page": page, "pagecount": 1, "limit": 16, "total": 0}

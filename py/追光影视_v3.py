# -*- coding: utf-8 -*-
"""
top3.zgtv.online (追光影视) 爬虫 - 优化版
- MX Pro CMS模板
- 分类: /vodshow/{catId}---{area}--{letter}----{page}---.html
- 详情: /voddetail/{id}.html
- 播放: /vodplay/{id}-{sid}-{nid}.html -> player_aaaa JS变量
- 搜索: /vodsearch/{keyword}-------------.html
"""
import sys
import re
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote, urljoin
import requests as rq

sys.path.append("..")
try:
    from base.spider import Spider
except ImportError:
    class Spider:
        def fetch(self, url, headers=None, **kw):
            kw.pop("timeout", None)
            r = rq.get(url, headers=headers, timeout=10, **kw)
            r.encoding = "utf-8"
            return r


def _(x):
    return x


HOST = "https://top3.zgtv.online"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
DEFAULT_TIMEOUT = 10

FROM_NAMES = {
    "qq": "腾讯",
    "qiyi": "奇艺",
    "youku": "优酷",
    "mgtv": "芒果",
    "bilibili": "B站",
    "wsym3u8": "自营线路",
    "bfzym3u8": "暴风资源",
    "360zy": "无广告",
    "mtm3u8": "芒果资源",
    "mjzy": "自营蓝光",
    "dplayer": "DPlayer",
    "videojs": "VideoJS",
}

NEED_PARSE_FROM = {"qq", "qiyi", "youku", "mgtv", "bilibili"}

CLASS_MAP = {
    "20": "电影",
    "37": "连续剧",
    "43": "动漫",
    "45": "综艺",
}

# 预编译常用正则，避免每次调用重复编译
RE_TITLE_CLS = re.compile(r'<h1[^>]*class="[^"]*page-title[^"]*"[^>]*>([^<]+)</h1>')
RE_TITLE_ANY = re.compile(r"<h1[^>]*>([^<]+)</h1>")
RE_COVER = re.compile(r'data-original="([^"]+\.(?:jpg|png|webp))"')
RE_PLAY_LINK_STRICT = re.compile(
    r'class="module-play-list-link"[^>]+href="(/vodplay/(\d+)-(\d+)-(\d+)\.html)"[^>]*>.*?<span>([^<]+)</span>',
    re.DOTALL,
)
RE_PLAY_LINK_LOOSE = re.compile(
    r'href="(/vodplay/(\d+)-(\d+)-(\d+)\.html)"[^>]*>.*?<span>([^<]+)</span>',
    re.DOTALL,
)
RE_SOURCE_BLOCK = re.compile(r'id="y-playList"[^>]*>(.*?)</div>\s*</div>\s*</div>', re.DOTALL)
RE_SOURCE_ITEM = re.compile(r'data-dropdown-value="([^"]+)">\s*<span>([^<]+)</span>')
RE_PLAYER_AAAA = re.compile(r"player_aaaa\s*=\s*(\{.*?\})\s*;?\s*</script>", re.DOTALL)

LIST_PATTERNS = [
    # MX Pro: <a href="/voddetail/{id}.html" title="名称">...<img data-original="封面">
    (
        re.compile(
            r'<a\s+href="/voddetail/(\d+)\.html"[^>]+title="([^"]+)"[^>]*>.*?<img[^>]+data-original="([^"]+\.(?:jpg|png|webp))"',
            re.DOTALL,
        ),
        "vtc",
    ),
    # 搜索结果: data-original 在 alt 前
    (
        re.compile(
            r'<a\s+href="/voddetail/(\d+)\.html"[^>]*>.*?<img[^>]+data-original="([^"]+\.(?:jpg|png|webp))"[^>]+alt="([^"]+)"',
            re.DOTALL,
        ),
        "vct",
    ),
    # alt 在 data-original 前
    (
        re.compile(
            r'<a\s+href="/voddetail/(\d+)\.html"[^>]*>.*?<img[^>]+alt="([^"]+)"[^>]+data-original="([^"]+\.(?:jpg|png|webp))"',
            re.DOTALL,
        ),
        "vtc",
    ),
    # 首页/推荐页: /vodplay/{id}-1-1.html
    (
        re.compile(
            r'<a\s+href="/vodplay/(\d+)-\d+-\d+\.html"[^>]+title="([^"]+)"[^>]*>.*?<img[^>]+data-original="([^"]+\.(?:jpg|png|webp))"',
            re.DOTALL,
        ),
        "vtc",
    ),
]


class Spider(Spider):
    def init(self, extend=""):
        self._session = rq.Session()
        adapter = rq.adapters.HTTPAdapter(pool_connections=16, pool_maxsize=16)
        self._session.mount("https://", adapter)
        self._session.mount("http://", adapter)
        self._session.headers.update({"User-Agent": UA})
        try:
            self._session.get(HOST, timeout=DEFAULT_TIMEOUT)
        except rq.RequestException:
            pass

    def getName(self):
        return "zgtv"

    def isVideoFormat(self, url):
        return ".m3u8" in url or ".mp4" in url

    def manualVideoCheck(self):
        return False

    def homeContent(self, filter=False):
        return {
            "class": [{"type_id": tid, "type_name": name} for tid, name in CLASS_MAP.items()]
        }

    def homeVideoContent(self):
        try:
            items = self._fetch_list(f"{HOST}/vodtype/20.html")
            return {"list": items}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        try:
            pn = max(int(str(pg)), 1)
            url = f"{HOST}/vodshow/{tid}--------{pn}---.html"
            items = self._fetch_list(url)
            return {"list": items, "page": pn, "pagecount": pn + 10, "limit": 24, "total": 0}
        except Exception:
            return {"list": [], "page": pg, "pagecount": 1, "limit": 24, "total": 0}

    def detailContent(self, ids):
        try:
            vid = str(ids[0]).strip() if ids else ""
            if not vid:
                return {"list": []}

            url = f"{HOST}/voddetail/{vid}.html"
            html = self._get_text(url)
            if not html:
                return {"list": []}

            m_title = RE_TITLE_CLS.search(html) or RE_TITLE_ANY.search(html)
            title = m_title.group(1).strip() if m_title else ""
            if not title:
                return {"list": []}

            m_cover = RE_COVER.search(html)
            cover = urljoin(HOST, m_cover.group(1)) if m_cover else ""

            all_links = RE_PLAY_LINK_STRICT.findall(html) or RE_PLAY_LINK_LOOSE.findall(html)
            by_sid = defaultdict(list)
            for href, v, sid, nid, name in all_links:
                if v == vid:
                    by_sid[sid].append((int(nid), name.strip(), href))

            if not by_sid:
                return {"list": []}

            source_names = []
            m_heading = RE_SOURCE_BLOCK.search(html)
            if m_heading:
                source_names = RE_SOURCE_ITEM.findall(m_heading.group(1))

            sorted_sids = sorted(by_sid.keys(), key=lambda x: int(x) if x.isdigit() else x)

            # 并发获取各线路第一集的 player_aaaa.from
            from_map = {}
            max_workers = min(len(sorted_sids), 8)
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                future_to_sid = {
                    pool.submit(self._get_from_source, vid, sid): sid
                    for sid in sorted_sids
                }
                for fut in as_completed(future_to_sid):
                    sid = future_to_sid[fut]
                    try:
                        from_map[sid] = fut.result()
                    except Exception:
                        from_map[sid] = ""

            pf_list = []
            pu_list = []
            for idx, sid in enumerate(sorted_sids):
                sid_from = from_map.get(sid, "")
                if sid_from in NEED_PARSE_FROM:
                    continue

                if idx < len(source_names):
                    friendly_name = source_names[idx][1].strip()
                else:
                    friendly_name = FROM_NAMES.get(sid_from, f"线路{idx + 1}")

                eps = sorted(by_sid[sid], key=lambda item: item[0])
                ep_list = [f"{name}${href}|{sid_from}" for _, name, href in eps]
                if ep_list:
                    pf_list.append(friendly_name)
                    pu_list.append("#".join(ep_list))

            if not pf_list:
                return {"list": []}

            vod = {
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": cover,
                "vod_play_from": "$$$".join(pf_list),
                "vod_play_url": "$$$".join(pu_list),
            }
            return {"list": [vod]}
        except Exception:
            return {"list": []}

    def searchContent(self, key, quick=False, pg=1):
        try:
            pn = max(int(str(pg)), 1)
            url = f"{HOST}/vodsearch/{quote(str(key))}-------------.html"
            items = self._fetch_list(url)
            return {"list": items, "page": pn}
        except Exception:
            return {"list": [], "page": 1}

    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id) if id else str(flag)
        if not raw:
            return {"url": ""}

        if "$" in raw:
            raw = raw.split("$", 1)[1]

        if raw.startswith("http") and self.isVideoFormat(raw):
            return {"url": raw}

        path = raw.split("|", 1)[0]
        if path.startswith("/vodplay/"):
            play_data = self._extract_player_data(path)
            if isinstance(play_data, dict):
                play_url = str(play_data.get("url", "") or "").strip()
                if not play_url:
                    return {"url": ""}
                if self.isVideoFormat(play_url):
                    return {"url": play_url}
                if play_url.startswith("http"):
                    return {"url": play_url, "parse": 1, "header": {"User-Agent": UA}}
            return {"url": ""}

        return {"url": raw}

    def _get_text(self, url, timeout=DEFAULT_TIMEOUT):
        try:
            r = self._session.get(url, timeout=timeout)
            r.raise_for_status()
            if not r.encoding or r.encoding.lower() == "iso-8859-1":
                r.encoding = "utf-8"
            return r.text
        except rq.RequestException:
            return ""

RE_CARD_BLOCK = re.compile(
    r'<a\b[^>]*\bhref="/(?:vodplay|voddetail)/(\d+)(?:-\d+-\d+)?\.html"[^>]*>(.*?)</a>',
    re.DOTALL,
)
RE_ATTR_TITLE = re.compile(r'\btitle="([^"]+)"')
RE_ATTR_ALT = re.compile(r'\balt="([^"]+)"')
RE_IMG_DATA_ORIG = re.compile(r'<img\b[^>]*\bdata-original="([^"]+)"')
RE_IMG_SRC = re.compile(r'<img\b[^>]*\bsrc="(?!data:image)([^"]+)"')
RE_REMARKS = re.compile(r'class="module-item-note"[^>]*>(.*?)</div>', re.DOTALL)
RE_STRIP_TAGS = re.compile(r"<[^>]+>")

import html as html_lib
from urllib.parse import urljoin

RE_CARD_ITEM = re.compile(
    r'<a\b[^>]*\bhref="(/vod(?:play|detail)/(\d+)(?:-\d+-\d+)?\.html)"[^>]*\btitle="([^"]*)"[^>]*>(.*?)</a>',
    re.DOTALL,
)
RE_DATA_ORIG_ANY = re.compile(r'\bdata-original="([^"]*)"')
RE_NOTE_TEXT = re.compile(r'<div\b[^>]*class="[^"]*module-item-note[^"]*"[^>]*>(.*?)</div>', re.DOTALL)
RE_TAGS = re.compile(r"<[^>]+>")
RE_LAST_PAGE = re.compile(r'/vodshow/\d+-+[^-]*-+(\d+)-+\.html"[^>]*>尾页</a>')


def _clean_cover(raw_url: str, base_host: str = HOST) -> str:
    val = html_lib.unescape((raw_url or "").strip())
    if not val or val == "/" or val.endswith("/"):
        return ""
    if val.startswith("//"):
        return f"https:{val}"
    if val.startswith("http://") or val.startswith("https://"):
        return val
    return urljoin(base_host, val)


def _fetch_list(self, url):
    html_str = self._get_text(url)
    if not html_str:
        return []

    items = []
    seen = set()

    for href, vid, title, inner in RE_CARD_ITEM.findall(html_str):
        vid = vid.strip()
        if not vid or vid in seen:
            continue

        clean_title = html_lib.unescape(title).strip()
        if not clean_title:
            continue

        m_img = RE_DATA_ORIG_ANY.search(inner)
        cover = _clean_cover(m_img.group(1) if m_img else "", HOST)

        m_note = RE_NOTE_TEXT.search(inner)
        remarks = ""
        if m_note:
            remarks = html_lib.unescape(RE_TAGS.sub("", m_note.group(1))).strip()

        seen.add(vid)
        items.append({
            "vod_id": vid,
            "vod_name": clean_title,
            "vod_pic": cover,
            "vod_remarks": remarks,
        })

    return items
    def _extract_player_data(self, path):
        html = self._get_text(urljoin(HOST, path))
        if not html:
            return None
        m = RE_PLAYER_AAAA.search(html)
        if not m:
            return None
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            return None

    def _get_from_source(self, vid, sid):
        data = self._extract_player_data(f"/vodplay/{vid}-{sid}-1.html")
        if isinstance(data, dict):
            return str(data.get("from", "") or "").strip()
        return ""

    def localProxy(self, param):
        pass

# -*- coding: utf-8 -*-
import json, re
from urllib.parse import parse_qs, unquote, urlencode, urljoin, urlparse
import requests
from bs4 import BeautifulSoup

try:
    from base.spider import Spider as BaseSpider
except Exception:
    BaseSpider = object

SITE = "https://4k01.pianku.online"
SKIP_WEB_PLAYERS = True
WEB_ONLY = {"qq", "bilibili", "qiyi", "youku"}
PRIO = {"jlm3u8": 0, "jlplayer": 1, "smart": 10, "line1": 11, "line2": 12, "line3": 13}

SHOW_MAP = {
    "show_tv": ("电视剧", "updated"),
    "show_anime": ("动漫", "updated"),
    "show_variety": ("综艺", "updated"),
    "show_short": ("普通短剧", "updated"),
    "show_ai_comic": ("AI漫剧", "updated"),
    "show_doc": ("纪录片", "updated"),
    "show_sports": ("体育赛事", "updated"),
}

def _sub_filter(items):
    return [{"key": "sub", "name": "子分类", "value": [{"n": "全部", "v": ""}] + [{"n": x, "v": x} for x in items]}]

FILTERS = {
    "20": [{"key": "tid", "name": "分类", "value": [
        {"n": "全部", "v": "20"}, {"n": "动作片", "v": "21"}, {"n": "喜剧片", "v": "22"},
        {"n": "爱情片", "v": "23"}, {"n": "科幻片", "v": "24"}, {"n": "恐怖片", "v": "25"},
        {"n": "剧情片", "v": "26"}, {"n": "战争片", "v": "27"}, {"n": "惊悚片", "v": "28"},
        {"n": "犯罪片", "v": "29"}, {"n": "冒险篇", "v": "30"}, {"n": "动画片", "v": "31"},
        {"n": "悬疑片", "v": "32"}, {"n": "武侠片", "v": "33"}, {"n": "奇幻片", "v": "34"},
        {"n": "纪录片", "v": "35"}, {"n": "其他片", "v": "36"},
    ]}],
    "show_tv": _sub_filter(["内地剧", "欧美剧", "日剧", "韩剧", "香港剧", "东南亚剧", "台湾剧", "其他剧集", "拉美剧", "印度剧", "土耳其剧", "国产剧"]),
    "show_anime": _sub_filter(["中国动漫", "日本动漫", "其他动漫", "欧美动漫", "少儿动漫", "韩国动漫", "东南亚动漫"]),
    "show_variety": _sub_filter(["大陆综艺", "欧美综艺", "中国综艺", "韩国综艺", "香港综艺", "其他综艺", "台湾综艺", "演唱会", "日本综艺", "东南亚综艺"]),
    "show_short": _sub_filter(["其他短剧", "现代都市短剧", "古装仙侠短剧", "女频恋爱短剧", "反转爽剧", "年代穿越短剧", "脑洞悬疑短剧"]),
    "show_ai_comic": _sub_filter(["AI漫剧", "AI短剧", "AI动态漫画"]),
    "show_doc": _sub_filter(["纪录电影", "纪录剧集"]),
    "show_sports": _sub_filter(["足球", "篮球", "台球", "网球", "其他赛事"]),
}

class Spider(BaseSpider):
    def __init__(self):
        self.site = SITE
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Referer": SITE + "/",
        }
        self.s = requests.Session()
        self.s.headers.update(self.headers)

    def init(self, extend=""):
        if isinstance(extend, str) and extend.startswith("http"):
            self.site = extend.rstrip("/")
            self.headers["Referer"] = self.site + "/"
            self.s.headers.update(self.headers)

    def getName(self):
        return "片庫"

    def _html(self, url, params=None, ref=None):
        h = dict(self.headers)
        if ref is not None:
            h["Referer"] = ref
        for verify in (True, False):
            try:
                r = self.s.get(url, params=params, headers=h, timeout=12, verify=verify)
                if r.status_code == 200 and r.text:
                    r.encoding = r.apparent_encoding or "utf-8"
                    return r.text
            except Exception:
                continue
        return ""

    def _is_media(self, u):
        return bool(u and u.startswith("http") and not u.startswith("blob:") and re.search(r"\.(?:m3u8|mp4)(?:\?|$)", u, re.I))

    def _pic(self, img):
        if not img:
            return ""
        for k in ("data-poster-origin", "data-original", "data-src", "src"):
            v = (img.get(k) or "").strip()
            if v and not v.startswith("data:image"):
                return urljoin(self.site, v)
        return ""

    def _cards(self, html):
        soup = BeautifulSoup(html or "", "html.parser")
        out, seen = [], set()
        for a in soup.select('.vod-item a[href*="/work/"], a[href*="/work/"], a[href*="/voddetail/"]'):
            href = (a.get("href") or "").strip()
            if not href or href == "#":
                continue
            uid = urljoin(self.site, href)
            if uid in seen:
                continue
            card = a.find_parent(["li", "div", "article"]) or a
            img = card.find("img")
            t_el = card.select_one(".vod-info .title, .title, .name, h3, h4")
            title = (t_el.get_text(strip=True) if t_el else "") or (a.get("title") or "") or (img.get("alt") if img else "") or ""
            if not title.strip():
                continue
            rem_el = card.select_one(".remarks, .pic-text, .badge")
            seen.add(uid)
            out.append({
                "vod_id": uid,
                "vod_name": title.strip(),
                "vod_pic": self._pic(img),
                "vod_remarks": rem_el.get_text(strip=True) if rem_el else "",
            })
        return out

    def _boot_sources(self, text):
        m = re.search(r'"contract"\s*:\s*"emp\.share-boot\.v1".*?"sources"\s*:\s*\[.*?\]', text or "", re.S)
        if not m:
            return []
        start = text.rfind("{", 0, m.start() + 1)
        if start < 0:
            return []
        depth = end = 0
        for i in range(start, len(text)):
            depth += (text[i] == "{") - (text[i] == "}")
            if depth == 0:
                end = i + 1
                break
        if not end:
            return []
        try:
            data = json.loads(text[start:end])
            res = []
            for s in data.get("sources") or []:
                u = str(s.get("url") or "").replace("\\/", "/").strip()
                if self._is_media(u):
                    sid = str(s.get("id") or "line")
                    res.append((PRIO.get(sid, 50), f"{s.get('label') or sid}({sid})", u))
            res.sort(key=lambda x: x[0])
            return [(n, u) for _, n, u in res]
        except Exception:
            return []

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
        return {"class": classes, "filters": FILTERS, "list": self._cards(self._html(self.site))[:30]}

    def categoryContent(self, tid, pg, filter_flag, extend):
        ext = extend if isinstance(extend, dict) else {}
        target = str(ext.get("tid") or tid)
        page = int(str(pg)) if str(pg).isdigit() else 1
        if target in SHOW_MAP:
            kind, sort = SHOW_MAP[target]
            params = {"page": page, "kind": kind, "sort": sort}
            if ext.get("sub"):
                params["sub"] = ext["sub"]
            vods = self._cards(self._html(f"{self.site}/show", params=params))
        else:
            url = f"{self.site}/vodtype/{target}.html" if page == 1 else f"{self.site}/vodtype/{target}-{page}.html"
            vods = self._cards(self._html(url))
        return {"list": vods, "page": page, "pagecount": 999 if vods else page, "limit": len(vods), "total": 9999 if vods else 0}

    def detailContent(self, ids):
        raw = ids[0] if ids else ""
        if not raw:
            return {"list": []}
        full = raw if raw.startswith("http") else urljoin(self.site, raw)
        m_id = re.search(r"/(?:work|play|voddetail)/(\d+)", full)
        wid = m_id.group(1) if m_id else ""
        work_url = urljoin(self.site, f"/work/{wid}") if (wid and "/play/" in full) else full

        html = self._html(work_url)
        soup = BeautifulSoup(html or "", "html.parser")
        h = soup.select_one("#nowPlayingLabel") or soup.find("h1")
        name = re.sub(r"\s*-\s*播放\s*$", "", h.get_text(strip=True)) if h else "未知影片"

        eps = [(b.get("title") or b.get_text(strip=True) or f"第{i}集", str(i), (b.get("href") or "").strip())
               for i, b in enumerate(soup.select("#epGrid .ep-btn, #workEpisodes .ep-btn"), 1)] or [("第1集", "1", "")]

        sources = []
        for b in soup.select("#lineTabs .source-tab.line-tab, .source-tabs .source-tab.line-tab"):
            lid = (b.get("data-line") or "").strip()
            plr = (b.get("data-player") or "").strip()
            if SKIP_WEB_PLAYERS and plr in WEB_ONLY:
                continue
            sp = b.find("span")
            label = (b.get("title") or "").strip() or (sp.get_text(strip=True) if sp else "") or plr or "线路"
            title = f"{label}({plr})" if (plr and plr not in label) else label
            items = []
            for en, num, href in eps:
                if wid and lid:
                    u = urljoin(self.site, f"/play/{wid}/{lid}/{num}")
                    q = urlencode({k: v for k, v in (("line", lid), ("player", plr)) if v})
                    u = f"{u}?{q}" if q else u
                else:
                    u = urljoin(self.site, href) if href else work_url
                items.append(f"{en}${u}")
            sources.append((PRIO.get(plr, 30), title, "#".join(items)))

        for n, u in self._boot_sources(html):
            sources.append((PRIO.get(n.split("(")[-1].rstrip(")"), 20), n, "#".join(f"{en}${u}" for en, _, _ in eps)))

        if not sources and wid:
            sources.append((0, "默认线路", "#".join(f"{en}${urljoin(self.site, href or f'/play/{wid}/10391690/{num}')}" for en, num, href in eps)))

        sources.sort(key=lambda x: x[0])
        seen, p_from, p_url = set(), [], []
        for _, n, s in sources:
            if n and s and n not in seen:
                seen.add(n)
                p_from.append(n)
                p_url.append(s)

        return {"list": [{
            "vod_id": work_url,
            "vod_name": name,
            "vod_play_from": "$$$".join(p_from),
            "vod_play_url": "$$$".join(p_url),
        }]}

    def searchContent(self, key, quick, pg="1"):
        return {"list": self._cards(self._html(f"{self.site}/vodsearch/-------------.html", params={"wd": key, "page": pg}))}

    def playerContent(self, flag, id, vipFlags):
        raw = (id or "").strip()
        hdr = {"User-Agent": self.headers["User-Agent"], "Referer": "https://jimaoys97.com/"}
        qs = parse_qs(urlparse(raw).query)
        if qs.get("url"):
            u = unquote(qs["url"][0]).strip()
            if self._is_media(u):
                return {"parse": 0, "playUrl": "", "url": u, "header": hdr}
        if self._is_media(raw):
            return {"parse": 0, "playUrl": "", "url": raw, "header": hdr}

        target = raw if raw.startswith("http") else urljoin(self.site, raw)
        html = self._html(target, ref=self.site + "/")
        cands = [u for _, u in self._boot_sources(html)]
        soup = BeautifulSoup(html or "", "html.parser")
        for el in soup.select("video source[src], source[src], #rawSourceLink[href]"):
            u = (el.get("src") or el.get("href") or "").strip()
            if self._is_media(u) and u not in cands:
                cands.append(u)
        for m in re.findall(r'(https?://[^\s\'"<>\\]+\.(?:m3u8|mp4)[^\s\'"<>\\]*)', html or "", re.I):
            u = m.replace("\\/", "/")
            if self._is_media(u) and u not in cands:
                cands.append(u)
        if cands:
            return {"parse": 0, "playUrl": "", "url": cands[0], "header": hdr}
        return {"parse": 1, "playUrl": "", "url": target, "header": {"User-Agent": self.headers["User-Agent"], "Referer": self.site + "/"}}

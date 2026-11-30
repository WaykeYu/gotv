# -*- coding: utf-8 -*-
# 仙腾影院 m.slwgb.com — OK影视 / TvBox / Yumilo Python 源
# 优化版 v9:
#   - 还原纯净 3 段式剧集参数 (vod_id___sid___nid)，避免路径斜线被播放器转义破坏
#   - 自动兼容 m.slwgb.com 与 www.slwgb.com 以及 /pianduo/、/play/ 路径
#   - 强制处理重定向并提取 player_aaaa 直链 (parse=0)，绕过外部解析接口

import sys
sys.path.append('..')
from base.spider import Spider
import json
import re
import base64
import html as html_mod
import time
from collections import OrderedDict
from urllib.parse import quote, unquote


def bounded_cache(ttl=300, maxsize=128):
    def decorator(func):
        cache_data = OrderedDict()

        def wrapper(*args, **kwargs):
            key = (args[1:], tuple(sorted(kwargs.items())))
            now = time.time()
            if key in cache_data:
                data, timestamp = cache_data[key]
                if now - timestamp < ttl:
                    cache_data.move_to_end(key)
                    return data
                del cache_data[key]

            result = func(*args, **kwargs)
            if result:
                cache_data[key] = (result, now)
                if len(cache_data) > maxsize:
                    cache_data.popitem(last=False)
            return result

        return wrapper
    return decorator


class Spider(Spider):

    HOST = "https://m.slwgb.com"
    PC_HOST = "https://www.slwgb.com"
    USE_IMG_PROXY = False

    CATE = {
        "电影": "dianying",
        "电视剧": "dianshiju",
        "综艺": "zongyi",
        "动漫": "dongman",
        "短剧": "xiaoshipin",
    }

    SUB_CATE = {
        "dianying": [
            {"n": "全部", "v": ""}, {"n": "喜剧", "v": "喜剧"}, {"n": "爱情", "v": "爱情"},
            {"n": "恐怖", "v": "恐怖"}, {"n": "动作", "v": "动作"}, {"n": "科幻", "v": "科幻"},
            {"n": "剧情", "v": "剧情"}, {"n": "战争", "v": "战争"}, {"n": "警匪", "v": "警匪"},
            {"n": "犯罪", "v": "犯罪"}, {"n": "动画", "v": "动画"}, {"n": "奇幻", "v": "奇幻"},
            {"n": "武侠", "v": "武侠"}, {"n": "冒险", "v": "冒险"}, {"n": "枪战", "v": "枪战"},
            {"n": "悬疑", "v": "悬疑"}, {"n": "惊悚", "v": "惊悚"}, {"n": "经典", "v": "经典"},
            {"n": "青春", "v": "青春"}, {"n": "文艺", "v": "文艺"}, {"n": "微电影", "v": "微电影"},
            {"n": "古装", "v": "古装"}, {"n": "历史", "v": "历史"}, {"n": "运动", "v": "运动"},
            {"n": "农村", "v": "农村"}, {"n": "儿童", "v": "儿童"}, {"n": "网络电影", "v": "网络电影"},
        ],
        "dianshiju": [
            {"n": "全部", "v": ""}, {"n": "古装", "v": "古装"}, {"n": "战争", "v": "战争"},
            {"n": "青春偶像", "v": "青春偶像"}, {"n": "喜剧", "v": "喜剧"}, {"n": "家庭", "v": "家庭"},
            {"n": "犯罪", "v": "犯罪"}, {"n": "动作", "v": "动作"}, {"n": "奇幻", "v": "奇幻"},
            {"n": "剧情", "v": "剧情"}, {"n": "历史", "v": "历史"}, {"n": "经典", "v": "经典"},
            {"n": "乡村", "v": "乡村"}, {"n": "情景", "v": "情景"}, {"n": "商战", "v": "商战"},
            {"n": "网剧", "v": "网剧"}, {"n": "其他", "v": "其他"},
        ],
        "zongyi": [
            {"n": "全部", "v": ""}, {"n": "选秀", "v": "选秀"}, {"n": "美食", "v": "美食"},
            {"n": "旅游", "v": "旅游"}, {"n": "娱乐", "v": "娱乐"}, {"n": "生活", "v": "生活"},
            {"n": "脱口秀", "v": "脱口秀"}, {"n": "音乐", "v": "音乐"}, {"n": "时尚", "v": "时尚"},
            {"n": "访谈", "v": "访谈"}, {"n": "情感", "v": "情感"}, {"n": "游戏互动", "v": "游戏互动"},
            {"n": "晚会", "v": "晚会"}, {"n": "播报", "v": "播报"}, {"n": "其他", "v": "其他"},
        ],
        "dongman": [
            {"n": "全部", "v": ""}, {"n": "热血", "v": "热血"}, {"n": "科幻", "v": "科幻"},
            {"n": "搞笑", "v": "搞笑"}, {"n": "冒险", "v": "冒险"}, {"n": "校园", "v": "校园"},
            {"n": "动作", "v": "动作"}, {"n": "机战", "v": "机战"}, {"n": "运动", "v": "运动"},
            {"n": "战争", "v": "战争"}, {"n": "少年", "v": "少年"}, {"n": "少女", "v": "少女"},
            {"n": "社会", "v": "社会"}, {"n": "原创", "v": "原创"}, {"n": "亲子", "v": "亲子"},
            {"n": "益智", "v": "益智"}, {"n": "励志", "v": "励志"}, {"n": "其他", "v": "其他"},
        ],
        "xiaoshipin": [
            {"n": "全部", "v": ""}, {"n": "短剧", "v": "短剧"}, {"n": "微电影", "v": "微电影"},
        ],
    }

    YEAR_FILTERS = [
        {"n": "全部", "v": ""},
        {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"},
        {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"},
        {"n": "2022", "v": "2022"}, {"n": "2021", "v": "2021"},
        {"n": "2020", "v": "2020"}, {"n": "2019", "v": "2019"},
        {"n": "2018", "v": "2018"}, {"n": "2017", "v": "2017"},
        {"n": "2016", "v": "2016"}, {"n": "2015", "v": "2015"},
        {"n": "更早", "v": "2014"},
    ]

    UA = "Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36"
    PC_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"

    # ── 片卡与图片正则 ──
    RE_VOD_IMG_URL = re.compile(
        r'((?:https?:)?//[^\s"\'<>()]+/upload/vod/[^\s"\'<>()]+\.(?:webp|jpg|jpeg|png|gif))',
        re.I
    )
    RE_VOD_IMG_REL = re.compile(
        r'["\'\(](/upload/vod/[^\s"\'<>()]+\.(?:webp|jpg|jpeg|png|gif))',
        re.I
    )
    RE_DETAIL_LINK = re.compile(
        r'<a\b[^>]*href=["\']([^"\']*?/(?:pian|vod|detail|movie|video|show)/(\d+)\.html|/\d+\.html)["\'][^>]*>(.*?)</a>',
        re.S | re.I
    )
    RE_ANY_DETAIL_HREF = re.compile(
        r'href=["\']([^"\']*?(?:/(?:pian|vod|detail|movie|video|show)/)?(\d+)\.html)["\']',
        re.I
    )
    RE_ATTR_TITLE = re.compile(r'\b(?:title|alt)=["\']([^"\']+)["\']', re.I)
    RE_PIC_TEXT = re.compile(r'(?:pic-text|remarks|note|tag|state)[^>]*>([^<]+)<', re.I)
    RE_TEXT_ITEM = re.compile(
        r'top-line-dot[^>]*?href=["\']([^"\']*)["\'][^>]*?title=["\']([^"\']*)["\'][^>]*>'
        r'(?:<span[^>]*>([^<]*)</span>)?([^<]*)</a>', re.S
    )

    # ── 详情页字段正则 ──
    RE_H1_TITLE = re.compile(r'<h1[^>]*>(.*?)</h1>', re.S)
    RE_SCORE = re.compile(r'class=["\']score[^"\']*["\'][^>]*>([\d.]+)</span>')
    RE_DESC_SHORT = re.compile(r'简介[：:]\s*</span>(.*?)(?:<a|</p>|</div>)', re.S)
    RE_DESC_FULL = re.compile(r'id=["\']desc["\'].*?<p[^>]*>(.*?)</p>', re.S)
    RE_OG_IMAGE = re.compile(r'<meta[^>]*og:image[^>]*content=["\']([^"\']+)["\']', re.I)
    RE_TITLE_TAG = re.compile(r'<title>([^<]*)</title>')

    # ── 播放列表正则 ──
    RE_PLAY_TAB = re.compile(r'href=["\']#playlist(\d+)["\'][^>]*>\s*([^<]*)\s*</a>', re.S)
    RE_PLAY_EP = re.compile(
        r'href=["\']/(?:pianduo|play|vodplay|bofang|video)/(\d+)-(\d+)-(\d+)\.html["\'][^>]*>\s*([^<]*)\s*</a>',
        re.S | re.I
    )
    RE_PLAY_LIST = re.compile(r'<div[^>]*id=["\']playlist(\d+)["\'][^>]*>(.*?)</div>', re.S)
    RE_PLAY_ITEM = re.compile(
        r'<a[^>]*href=["\']/(?:pianduo|play|vodplay|bofang|video)/(\d+)-(\d+)-(\d+)\.html["\'][^>]*>([^<]*)</a>',
        re.S | re.I
    )

    # ── 分页与杂项正则 ──
    RE_PAGECOUNT = re.compile(r'/prew/\w+--------(\d+)---[\w.]*\.html')
    RE_PAGECOUNT2 = re.compile(r'(\d+)/(\d+)')
    REM_TAG = re.compile(r'<[^>]+>')
    RE_DATA_BLOCK = re.compile(r'<p class=["\']data[^"\']*["\']>(.*?)</p>', re.S)
    RE_AES_KEY = re.compile(r'key\s*[:=]\s*["\']([A-Za-z0-9]{16})["\']')
    RE_VID = re.compile(r'(\d+)\.html')

    def __init__(self):
        super().__init__()
        self._last_debug = ""

    def getName(self):
        return "仙腾影院"

    def init(self, extend=""):
        pass

    # ════════════ 首页 ════════════

    def homeContent(self, filter):
        classes = [{'type_name': n, 'type_id': self.CATE[n]} for n in self.CATE]
        result = {'class': classes}
        if filter:
            filters = {}
            for _, cid in self.CATE.items():
                filter_list = []
                if cid in self.SUB_CATE:
                    filter_list.append({
                        "key": "genre",
                        "name": "按剧情",
                        "value": self.SUB_CATE[cid]
                    })
                filter_list.append({
                    "key": "year",
                    "name": "年份",
                    "value": self.YEAR_FILTERS
                })
                filters[cid] = filter_list
            result['filters'] = filters
        return result

    def homeVideoContent(self):
        try:
            html = self._fetch_html(self.HOST + "/prew/dianying-----------.html")
            videos = self._parse_list_html(html)
            if not videos:
                html_home = self._fetch_html(self.HOST + "/")
                videos = self._parse_list_html(html_home)
            return {'list': videos[:30]}
        except Exception:
            return {'list': []}

    # ════════════ 分类列表 ════════════

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if pg else 1
        result = {'list': [], 'page': page, 'pagecount': 1, 'limit': 30, 'total': 0}
        try:
            year = extend.get('year', '') if extend else ''
            genre = extend.get('genre', '') if extend else ''

            if genre and year:
                url = "{0}/prew/{1}---{2}--------{3}---{4}.html".format(
                    self.HOST, tid, quote(genre), page, year)
            elif genre:
                url = "{0}/prew/{1}---{2}--------{3}---.html".format(
                    self.HOST, tid, quote(genre), page)
            elif year:
                url = "{0}/prew/{1}-----------{2}.html".format(
                    self.HOST, tid, year)
            else:
                url = "{0}/prew/{1}-----------.html".format(self.HOST, tid)

            html = self._fetch_html(url)
            result['list'] = self._parse_list_html(html)
            pagecount = self._parse_pagecount(html)
            result['pagecount'] = pagecount if pagecount else 9999
            result['total'] = 999999
        except Exception:
            pass
        return result

    # ════════════ 详情 ════════════

    @bounded_cache(ttl=600, maxsize=128)
    def _get_detail_html(self, vod_id):
        return self._fetch_html("{0}/pian/{1}.html".format(self.HOST, vod_id))

    def detailContent(self, array):
        try:
            return self._detail_inner(array)
        except Exception as e:
            vod_id = str(array[0]) if array else ""
            return {'list': [{
                "vod_id": vod_id, "vod_name": "解析异常", "vod_pic": "",
                "type_name": "", "vod_year": "", "vod_area": "",
                "vod_remarks": "", "vod_actor": "", "vod_director": "",
                "vod_content": str(e)[:200],
                "vod_play_from": "默认线路",
                "vod_play_url": "播放$" + vod_id + "___1___1"
            }]}

    def _detail_inner(self, array):
        vod_id = str(array[0])
        html = self._get_detail_html(vod_id)
        if not html or len(html) < 200:
            raise Exception("详情页获取失败")

        m = self.RE_H1_TITLE.search(html)
        title = html_mod.unescape(self.REM_TAG.sub('', m.group(1))).strip() if m else ""
        if not title:
            m = self.RE_TITLE_TAG.search(html)
            title = html_mod.unescape(m.group(1)).strip() if m else ""

        m = self.RE_SCORE.search(html)
        score = m.group(1) if m else ""

        data = self._extract_all_data(html)
        content = self._extract_content(html)
        if self._last_debug:
            content = "[调试] " + self._last_debug + "\n" + content

        pic = self._extract_detail_pic(html)
        play_from, play_url = self._parse_play_list(html, vod_id)

        return {'list': [{
            "vod_id": vod_id,
            "vod_name": title,
            "vod_pic": pic,
            "type_name": data.get('类型', ''),
            "vod_year": data.get('年份', ''),
            "vod_area": data.get('地区', ''),
            "vod_remarks": data.get('更新', ''),
            "vod_actor": data.get('主演', ''),
            "vod_director": data.get('导演', ''),
            "vod_content": content,
            "vod_score": score,
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        }]}

    # ════════════ 搜索 ════════════

    @bounded_cache(ttl=300, maxsize=64)
    def _get_search_html(self, key, page):
        if page <= 1:
            url = "{0}/vod-search-wd-{1}.html".format(self.HOST, quote(key))
        else:
            url = "{0}/vod-search-wd-{1}-page-{2}.html".format(
                self.HOST, quote(key), page)
        return self._fetch_html(url)

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if pg else 1
        try:
            html = self._get_search_html(key, page)
            return {'list': self._parse_list_html(html)}
        except Exception:
            return {'list': []}

    # ════════════ 播放解析（多域名与重定向兼容） ════════════

    def _fetch_with_redirect(self, url, headers):
        """强制跟踪 301/302 重定向，防止沙盒 fetch 不自动跳转"""
        current_url = url
        for _ in range(4):
            rsp = self.fetch(current_url, headers=headers, timeout=10, allow_redirects=True)
            status = getattr(rsp, 'status_code', 200)
            if status in (301, 302, 303, 307, 308):
                loc = rsp.headers.get('Location') or rsp.headers.get('location')
                if loc:
                    current_url = self._fix_url(loc)
                    continue
            if not getattr(rsp, 'encoding', None):
                rsp.encoding = 'utf-8'
            return rsp.text or "", status, current_url
        return "", 0, current_url

    def _get_play_html(self, vod_id, sid, nid):
        candidates = [
            ("{0}/pianduo/{1}-{2}-{3}.html".format(self.HOST, vod_id, sid, nid), self.UA, self.HOST),
            ("{0}/pianduo/{1}-{2}-{3}.html".format(self.PC_HOST, vod_id, sid, nid), self.PC_UA, self.PC_HOST),
            ("{0}/play/{1}-{2}-{3}.html".format(self.HOST, vod_id, sid, nid), self.UA, self.HOST),
        ]
        last_status = "no_response"
        for play_url, ua, host_base in candidates:
            headers = {
                "User-Agent": ua,
                "Referer": "{0}/pian/{1}.html".format(host_base, vod_id),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Cookie": "js_on=1",
            }
            try:
                text, status, final_url = self._fetch_with_redirect(play_url, headers)
                if "player_aaaa" in text or ".m3u8" in text or ".mp4" in text:
                    return text
                snippet = re.sub(r'\s+', ' ', self.REM_TAG.sub('', text))[:80]
                last_status = "st={0}, u={1}, len={2}, txt={3}".format(
                    status, final_url, len(text), snippet)
            except Exception as e:
                last_status = str(e)[:80]
                continue

        self._last_debug = last_status
        return ""

    def _extract_balanced_json(self, html, var_name):
        m = re.search(r'\b' + re.escape(var_name) + r'\s*=\s*\{', html)
        if not m:
            return {}
        start = m.end() - 1
        depth = 0
        in_str = False
        quote_char = ''
        escape = False

        for i in range(start, min(len(html), start + 15000)):
            ch = html[i]
            if escape:
                escape = False
                continue
            if ch == '\\':
                escape = True
                continue
            if in_str:
                if ch == quote_char:
                    in_str = False
                continue
            if ch in ('"', "'"):
                in_str = True
                quote_char = ch
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    raw_obj = html[start:i + 1]
                    try:
                        return json.loads(raw_obj)
                    except Exception:
                        url_m = re.search(r'["\']url["\']\s*:\s*["\']([^"\']+)["\']', raw_obj)
                        enc_m = re.search(r'["\']encrypt["\']\s*:\s*(\d+)', raw_obj)
                        if url_m:
                            return {
                                "url": url_m.group(1),
                                "encrypt": int(enc_m.group(1)) if enc_m else 0
                            }
                    break
        return {}

    def _extract_player_data(self, html):
        for var_name in ("player_aaaa", "player_data", "player_config"):
            data = self._extract_balanced_json(html, var_name)
            if data and data.get("url"):
                return data
        return {}

    def _decode_play_url(self, raw_url, encrypt, html):
        url = str(raw_url).replace('\\/', '/').strip()
        if encrypt == 1:
            url = unquote(url)
        elif encrypt == 2:
            url = unquote(self._aes_decrypt(url, html))
        elif encrypt == 3:
            try:
                url = unquote(base64.b64decode(url).decode('utf-8', errors='ignore'))
            except Exception:
                pass

        if url.startswith("aHR0c"):
            try:
                url = unquote(base64.b64decode(url).decode('utf-8', errors='ignore'))
            except Exception:
                pass

        return url.replace('\\/', '/').strip()

    def _extract_media_url(self, html):
        m = re.search(
            r'(https?:(?:\\/|/){2}[^\s"\'<>]+?\.(?:m3u8|mp4|flv)(?:[^\s"\'<>]*))',
            html,
            re.I
        )
        if m:
            return m.group(1).replace('\\/', '/')
        return ""

    def playerContent(self, flag, id, vipFlags):
        try:
            if id.startswith("http"):
                return {"parse": 0, "playUrl": "", "url": id}

            parts = id.split("___")
            if len(parts) < 3:
                return {"parse": 0, "playUrl": "", "url": id}

            vod_id, sid, nid = parts[0], parts[1], parts[2]
            html = self._get_play_html(vod_id, sid, nid)

            # 1. 解析 player_aaaa
            player_json = self._extract_player_data(html)
            if player_json and player_json.get('url', ''):
                encrypt = int(player_json.get('encrypt', 0) or 0)
                real_url = self._decode_play_url(player_json['url'], encrypt, html)
                if real_url.startswith('//'):
                    real_url = 'https:' + real_url

                if re.search(r'\.(?:m3u8|mp4|flv|ts)(?:\?|#|$)', real_url, re.I):
                    return {
                        "parse": 0,
                        "playUrl": "",
                        "url": real_url
                    }

                if real_url.startswith('http'):
                    return {
                        "parse": 0,
                        "playUrl": "",
                        "url": real_url
                    }

            # 2. 兜底提取页面内媒体直链
            media_url = self._extract_media_url(html)
            if media_url:
                return {
                    "parse": 0,
                    "playUrl": "",
                    "url": media_url
                }

            # 3. 避免触发外部解析接口报错，直接返回空并记录诊断信息
            return {"parse": 0, "playUrl": "", "url": ""}
        except Exception as e:
            self._last_debug = "playerContent err: " + str(e)[:100]
            return {"parse": 0, "playUrl": "", "url": ""}

    # ════════════ 网络请求 ════════════

    def _headers(self):
        return {
            "User-Agent": self.UA,
            "Referer": self.HOST + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
            "Cookie": "js_on=1",
        }

    def _play_header(self):
        return {"User-Agent": self.UA, "Referer": self.HOST + "/"}

    def _fetch_html(self, url):
        for timeout in (8, 12):
            try:
                rsp = self.fetch(url, headers=self._headers(), timeout=timeout)
                if not getattr(rsp, 'encoding', None):
                    rsp.encoding = 'utf-8'
                if rsp.text:
                    return rsp.text
            except Exception:
                continue
        return ""

    # ════════════ 列表解析 ════════════

    @staticmethod
    def _clean_title(raw_text):
        text = html_mod.unescape(raw_text).strip()
        if text.endswith("海报"):
            text = text[:-2].strip()
        return text

    def _format_pic(self, raw_url):
        url = self._fix_url(raw_url)
        if not url:
            return ""
        if self.USE_IMG_PROXY:
            return "{0}&type=img&url={1}".format(self.getProxyUrl(), quote(url))
        return url

    def _parse_list_html(self, html):
        if not html:
            return []

        videos = []
        seen = set()

        img_matches = list(self.RE_VOD_IMG_URL.finditer(html))
        if not img_matches:
            img_matches = list(self.RE_VOD_IMG_REL.finditer(html))

        for m in img_matches:
            pic = self._format_pic(m.group(1))
            if not pic:
                continue

            start = max(0, m.start() - 450)
            end = min(len(html), m.end() + 450)
            ctx = html[start:end]

            vid = ""
            for hm in self.RE_ANY_DETAIL_HREF.finditer(ctx):
                href = hm.group(1)
                if '/prew/' in href or 'search' in href or '/pianduo/' in href or '/play/' in href:
                    continue
                vid = hm.group(2)
                if vid:
                    break
            if not vid or vid in seen:
                continue

            title = ""
            for am in self.RE_ATTR_TITLE.finditer(ctx):
                cand = self._clean_title(am.group(1))
                if cand and len(cand) >= 1 and not cand.startswith("http"):
                    title = cand
                    break

            if not title:
                for lm in self.RE_DETAIL_LINK.finditer(ctx):
                    if vid in lm.group(1):
                        inner_text = self.REM_TAG.sub('', lm.group(3)).strip()
                        cand = self._clean_title(inner_text)
                        if cand:
                            title = cand
                            break

            if not title:
                continue

            rm = self.RE_PIC_TEXT.search(ctx)
            remarks = html_mod.unescape(rm.group(1)).strip() if rm else ""

            seen.add(vid)
            videos.append({
                "vod_id": str(vid),
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": remarks
            })

        if not videos:
            for m in self.RE_TEXT_ITEM.finditer(html):
                href = m.group(1)
                title = html_mod.unescape(m.group(2)).strip()
                remarks = html_mod.unescape(m.group(3)).strip() if m.group(3) else ""
                vm = self.RE_VID.search(href)
                vid = vm.group(1) if vm else ""
                if not vid or vid in seen or not title:
                    continue
                seen.add(vid)
                videos.append({
                    "vod_id": str(vid),
                    "vod_name": title,
                    "vod_pic": "",
                    "vod_remarks": remarks
                })

        return videos

    def _fix_url(self, url):
        if not url:
            return ""
        url = url.strip()
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('http'):
            return url
        if url.startswith('/'):
            return self.HOST + url
        return self.HOST + '/' + url

    def _parse_pagecount(self, html):
        pages = self.RE_PAGECOUNT.findall(html)
        if pages:
            nums = [int(p) for p in pages if int(p) > 0]
            if nums:
                return max(nums)
        m = self.RE_PAGECOUNT2.search(html)
        if m:
            return int(m.group(2))
        return 0

    # ════════════ 详情页解析 ════════════

    _FIELD_STOPS = ('类型', '地区', '年份', '主演', '导演',
                    '更新', '编剧', '语言', '状态', '频道')

    def _extract_all_data(self, html):
        result = {}
        for m in self.RE_DATA_BLOCK.finditer(html):
            block = m.group(1)
            text = html_mod.unescape(
                self.REM_TAG.sub('', block)
            ).replace('\xa0', ' ').replace('&nbsp;', ' ')

            for keyword in self._FIELD_STOPS:
                if keyword in result:
                    continue
                for sep in ('：', ':'):
                    label = keyword + sep
                    idx = text.find(label)
                    if idx == -1:
                        continue
                    value = text[idx + len(label):]
                    for stop in self._FIELD_STOPS:
                        if stop == keyword:
                            continue
                        pos = value.find(stop)
                        if pos != -1 and pos < len(value):
                            value = value[:pos]
                    value = value.strip()
                    if value:
                        result[keyword] = value
                    break
        return result

    def _extract_content(self, html):
        m = self.RE_DESC_FULL.search(html)
        if m:
            content = html_mod.unescape(self.REM_TAG.sub('', m.group(1))).strip()
            if content and len(content) > 10:
                return content[:500]
        m = self.RE_DESC_SHORT.search(html)
        if m:
            content = html_mod.unescape(self.REM_TAG.sub('', m.group(1))).strip()
            if content:
                return content[:500]
        return ""

    def _extract_detail_pic(self, html):
        m = self.RE_VOD_IMG_URL.search(html) or self.RE_VOD_IMG_REL.search(html)
        if m:
            return self._format_pic(m.group(1))
        m = self.RE_OG_IMAGE.search(html)
        if m:
            return self._format_pic(m.group(1))
        return ""

    # ════════════ 播放列表解析（纯净 3 段式参数） ════════════

    def _parse_play_list(self, html, vod_id):
        tab_matches = self.RE_PLAY_TAB.findall(html)
        ep_matches = self.RE_PLAY_EP.findall(html)

        if not tab_matches or not ep_matches:
            return self._parse_play_list_alternative(html, vod_id)

        seen_ep = {}
        for vodid, sid, nid, raw_name in ep_matches:
            key = (vodid, sid, nid)
            ep_name = html_mod.unescape(raw_name).strip()
            if not ep_name:
                ep_name = "第" + str(int(nid)).zfill(2) + "集"
            seen_ep[key] = (vodid, sid, nid, ep_name)
        ep_list = list(seen_ep.values())

        if tab_matches and ep_list:
            tabs = [(tid, html_mod.unescape(tn).strip() or ("线路" + tid))
                    for tid, tn in tab_matches]
            play_from_list = []
            play_url_list = []

            for tab_id, tab_name in tabs:
                sid_expected = int(tab_id) - 1
                if sid_expected < 0:
                    sid_expected = int(tab_id)
                items = [
                    "{0}${1}___{2}___{3}".format(ep_name, vodid, sid, nid)
                    for vodid, sid, nid, ep_name in ep_list
                    if int(sid) == sid_expected
                ]
                if items:
                    play_from_list.append(tab_name)
                    play_url_list.append("#".join(items))

            if play_from_list:
                return "$$$".join(play_from_list), "$$$".join(play_url_list)

        if ep_list:
            items = [
                "{0}${1}___{2}___{3}".format(ep_name, vodid, sid, nid)
                for vodid, sid, nid, ep_name in ep_list
            ]
            if items:
                return "默认线路", "#".join(items)

        return "默认线路", "播放$" + vod_id + "___1___1"

    def _parse_play_list_alternative(self, html, vod_id):
        play_from_list = []
        play_url_list = []

        for m in self.RE_PLAY_LIST.finditer(html):
            tab_id = m.group(1)
            content = m.group(2)

            tab_name = "线路" + tab_id
            name_match = re.search(r'<h3[^>]*>([^<]*)</h3>', content, re.S)
            if name_match:
                tab_name = html_mod.unescape(name_match.group(1).strip())

            items = []
            for item in self.RE_PLAY_ITEM.finditer(content):
                vodid, sid, nid, ep_name = item.groups()
                ep_name = html_mod.unescape(ep_name.strip())
                if not ep_name:
                    ep_name = "第" + str(int(nid)).zfill(2) + "集"
                items.append("{0}${1}___{2}___{3}".format(ep_name, vodid, sid, nid))

            if items:
                play_from_list.append(tab_name)
                play_url_list.append("#".join(items))

        if play_from_list:
            return "$$$".join(play_from_list), "$$$".join(play_url_list)

        return "默认线路", "播放$" + vod_id + "___1___1"

    # ════════════ AES 解密与代理 ════════════

    def _aes_decrypt(self, encrypted, html):
        try:
            key_match = self.RE_AES_KEY.search(html)
            key = key_match.group(1) if key_match else "28fd7d0f7dac4156"
            from Crypto.Cipher import AES
            cipher = AES.new(key.encode(), AES.MODE_ECB)
            decrypted = cipher.decrypt(base64.b64decode(encrypted))
            pad = decrypted[-1]
            return decrypted[:-pad].decode('utf-8', errors='ignore')
        except Exception:
            return encrypted

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def localProxy(self, param):
        if param.get("type") == "img":
            img_url = unquote(param.get("url", ""))
            if img_url:
                try:
                    rsp = self.fetch(img_url, headers=self._play_header(), timeout=8)
                    ctype = rsp.headers.get("Content-Type", "image/webp")
                    return [200, ctype, "", rsp.content]
                except Exception:
                    pass
        return [200, "video/MP2T", "", ""]

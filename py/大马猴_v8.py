# -*- coding: utf-8 -*-
# 大马猴影视 - 方式 A：优先走 /api.php/app/ 签名接口，失败再回退 web 接口

import sys
sys.path.append('..')

import json
import re
import time
import random
import hashlib
from urllib.parse import urlencode, quote, urljoin, unquote
from html.parser import HTMLParser
from base.spider import Spider


UA_WEB = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36'
UA_APP = 'okhttp/4.12.0'

VIDEO_EXT_RE = re.compile(r'\.(m3u8|mp4|flv|mkv|avi|ts)(\?|#|$|\s)', re.I)
BIG_SITE_RE = re.compile(r'(v\.qq\.com|youku\.com|iqiyi\.com|mgtv\.com|bilibili\.com)', re.I)
HTML_TAG_RE = re.compile(r'<[^>]+>')
MULTI_SPACE_RE = re.compile(r'\s+')

GROUP_CARD_RE = re.compile(
    r'<a\b([^>]*href=["\'][^"\']*(?:/play/|/detail/|/voddetail/)\d+[^"\']*["\'][^>]*)>(.*?)</a>',
    re.I | re.S,
)
H4_TEXT_RE = re.compile(r'<h4\b[^>]*>(.*?)</h4>', re.I | re.S)
IMG_TAG_RE = re.compile(r'<img\b([^>]+)>', re.I | re.S)
ATTR_RE = re.compile(r'([\w-]+)\s*=\s*["\']([^"\']*)["\']', re.I)
VOD_ID_IN_URL_RE = re.compile(r'(?:/play/|/detail/|/voddetail/)(\d+)', re.I)

DEFAULT_HOST = 'https://dmhyy.com'
DEFAULT_CLASSES = [
    {'type_id': '23', 'type_name': '电影'},
    {'type_id': '22', 'type_name': '剧集'},
    {'type_id': '24', 'type_name': '动漫'},
    {'type_id': '25', 'type_name': '综艺'},
]

TID_MAP = {'1': '23', '2': '22', '3': '24', '4': '25'}

CATEGORY_KEYWORDS = {
    '23': ('电影', '动作片', '剧情片', '喜剧片', '科幻片', '爱情片', '恐怖片', '战争片'),
    '22': ('剧集', '电视剧', '国产剧', '连续剧', '韩剧', '陆剧', '欧美剧', '日剧', '台剧', '港剧'),
    '24': ('动漫', '动画', '国产动漫', '日韩动漫', '剧场版'),
    '25': ('综艺', '真人秀', '晚会'),
}

MAX_CACHE_SIZE = 200


class _HTMLTextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self._text = []

    def handle_data(self, data):
        self._text.append(data)

    def get_text(self):
        return ''.join(self._text)


class Spider(Spider):
    def __init__(self):
        self.host = DEFAULT_HOST
        self.classes = [dict(c) for c in DEFAULT_CLASSES]
        self.web_sign = ''
        self.x_client = 'YOUR_PUBLIC_CLIENT_ID'
        self._use_pic_proxy = False
        self._app_device_id = self._gen_hex_id(16)
        self._detail_cache = {}
        self._cache_ttl = 120
        self._empty_cache_ttl = 10

    @staticmethod
    def _gen_hex_id(length=16):
        return ''.join(random.choice('0123456789abcdef') for _ in range(length))

    @staticmethod
    def _join_field(val, sep=','):
        if isinstance(val, list):
            return sep.join(str(x).strip() for x in val if x is not None and str(x).strip())
        return str(val or '').strip()

    @staticmethod
    def _safe_int(val, default=0):
        try:
            if val is None or val == '':
                return default
            return int(float(str(val).strip()))
        except Exception:
            return default

    def init(self, extend=''):
        try:
            if extend:
                if isinstance(extend, dict):
                    ext = extend
                else:
                    text = str(extend).strip()
                    ext = json.loads(text) if text.startswith('{') else {'site': text}
                if isinstance(ext, dict):
                    site = ext.get('site') or ext.get('host') or ''
                    if site:
                        self.host = str(site).split(',')[0].strip().rstrip('/')
                    self.web_sign = str(ext.get('web-sign') or ext.get('web_sign') or self.web_sign).strip()
                    self.x_client = str(ext.get('x-client') or ext.get('x-client') or ext.get('x_client') or self.x_client).strip()
                    if 'pic_proxy' in ext:
                        self._use_pic_proxy = bool(ext.get('pic_proxy'))
        except Exception:
            pass
        self._ensure_ready()
        return None

    def _ensure_ready(self):
        if not getattr(self, 'host', ''):
            self.host = DEFAULT_HOST
        self.host = str(self.host).strip().rstrip('/')

    def getName(self):
        return '大马猴影视'

    def destroy(self):
        self._detail_cache.clear()

    def isVideoFormat(self, url):
        return bool(VIDEO_EXT_RE.search(str(url or '')))

    def manualVideoCheck(self):
        return False

    def _pic_proxy_url(self, pic_url):
        if not pic_url:
            return ''
        if not self._use_pic_proxy:
            return pic_url
        return f"proxy://do=pic&url={quote(pic_url, safe='')}"

    def localProxy(self, param):
        if not isinstance(param, dict) or param.get('do') != 'pic':
            return None
        raw_url = unquote(str(param.get('url') or '').strip())
        if not raw_url.startswith(('http://', 'https://')):
            return None
        try:
            headers = {
                'User-Agent': UA_WEB,
                'Accept': 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8',
            }
            r = self.fetch(raw_url, headers=headers, timeout=10)
            content = getattr(r, 'content', None)
            if not content:
                return None
            content_type = 'image/jpeg'
            resp_headers = getattr(r, 'headers', None) or {}
            if isinstance(resp_headers, dict):
                content_type = resp_headers.get('Content-Type') or resp_headers.get('content-type') or content_type
            return [200, content_type, content]
        except Exception:
            return None

    def _normalize_pic(self, pic):
        p = str(pic or '').strip()
        if not p or p.startswith('data:image'):
            return ''
        if p.startswith('//'):
            full = 'https:' + p
        elif p.startswith('/'):
            self._ensure_ready()
            full = urljoin(self.host + '/', p.lstrip('/'))
        elif not p.startswith('http'):
            self._ensure_ready()
            full = urljoin(self.host + '/', p)
        else:
            full = p
        return self._pic_proxy_url(full)

    def _web_headers(self, referer=''):
        self._ensure_ready()
        headers = {
            'User-Agent': UA_WEB,
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': referer or (self.host + '/'),
            'x-client': self.x_client,
            'x-platform': 'web',
            'x-requested-with': 'XMLHttpRequest',
        }
        if self.web_sign:
            headers['web-sign'] = self.web_sign
        return headers

    def _html_headers(self, referer=''):
        self._ensure_ready()
        return {
            'User-Agent': UA_WEB,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': referer or (self.host + '/'),
        }

    def _play_headers(self, referer=''):
        self._ensure_ready()
        return {
            'User-Agent': UA_WEB,
            'Referer': referer or (self.host + '/'),
        }

    def _app_headers(self):
        timestamp = str(int(time.time()))
        nonce = f"{random.randint(0, 999):03d}"
        pkg = 'com.sunshine.tv'
        ver = '4'
        finger = 'SF-C3B2B41F6EFFFF9869176CF68F6790E8F07506FC88632C94B4F5F0430D5498CA'
        sign_str = f"finger={finger}&id={pkg}&nonce={nonce}&sk=SK-thanks&time={timestamp}&v={ver}"
        sign = hashlib.sha256(sign_str.encode('utf-8')).hexdigest().upper()

        if not self._app_device_id or len(self._app_device_id) != 16:
            self._app_device_id = self._gen_hex_id(16)

        return {
            'User-Agent': UA_APP,
            'Accept': 'application/json',
            'x-aid': pkg,
            'x-ave': ver,
            'x-time': timestamp,
            'x-nonc': nonce,
            'x-sign': sign,
            'x-device-id': self._app_device_id,
            'x-device-brand': 'vivo',
            'x-device-model': 'V2309A',
            'x-update-id': '0245861b-2ebf-5524-389d-f983830651ec',
        }

    def _call_fetch(self, url, headers, timeout=12):
        try:
            return self.fetch(url, headers=headers, timeout=timeout)
        except TypeError:
            return self.fetch(url, headers=headers)

    def _fetch_text(self, url, headers, timeout=12):
        try:
            r = self._call_fetch(url, headers=headers, timeout=timeout)
            raw = getattr(r, 'text', None)
            if raw is None:
                raw = getattr(r, 'content', b'')
            if isinstance(raw, bytes):
                raw = raw.decode('utf-8', errors='ignore')
            return str(raw or '')
        except Exception:
            return ''

    def _fetch_json(self, url, headers, timeout=12):
        raw = self._fetch_text(url, headers=headers, timeout=timeout)
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, (dict, list)) else {}
        except Exception:
            return {}

    def _build_url(self, path, params=None):
        self._ensure_ready()
        clean_params = {k: v for k, v in (params or {}).items() if v is not None and str(v) != ''}
        qs = urlencode(clean_params, doseq=True)
        return f"{self.host}{path}?{qs}" if qs else f"{self.host}{path}"

    def _app_get(self, path, params=None):
        url = self._build_url(path, params=params)
        return self._fetch_json(url, self._app_headers(), timeout=12)

    def _api_get(self, path, params=None, referer=''):
        url = self._build_url(path, params=params)
        return self._fetch_json(url, self._web_headers(referer), timeout=12)

    def _fetch_first_non_empty(self, calls):
        """依序嘗試多組 (mode, path, params, referer)，回傳第一份有有效資料的回應"""
        last_resp = {}
        for mode, path, params, referer in calls:
            resp = self._app_get(path, params) if mode == 'app' else self._api_get(path, params, referer)
            if isinstance(resp, dict) and resp:
                last_resp = resp
            if self._as_list(resp):
                return resp
        return last_resp

    def _clean_text(self, s):
        s = HTML_TAG_RE.sub(' ', str(s or '')).replace('&nbsp;', ' ')
        return MULTI_SPACE_RE.sub(' ', s).strip()

    def _html2text(self, html):
        try:
            parser = _HTMLTextExtractor()
            parser.feed(str(html or ''))
            return self._clean_text(parser.get_text())
        except Exception:
            return self._clean_text(html)

    def _parse_html_cards(self, html_text):
        if not html_text:
            return []
        seen = set()
        results = []

        for link_attrs, inner in GROUP_CARD_RE.findall(html_text):
            a_attrs = dict((k.lower(), v) for k, v in ATTR_RE.findall(link_attrs))
            href = a_attrs.get('href', '')
            m_id = VOD_ID_IN_URL_RE.search(href)
            if not m_id:
                continue
            vid = m_id.group(1)
            if vid in seen:
                continue

            pic = ''
            img_alt = ''
            img_match = IMG_TAG_RE.search(inner)
            if img_match:
                i_attrs = dict((k.lower(), v) for k, v in ATTR_RE.findall(img_match.group(1)))
                pic = (
                    i_attrs.get('data-original')
                    or i_attrs.get('data-src')
                    or i_attrs.get('data-echo')
                    or i_attrs.get('src')
                    or ''
                )
                img_alt = i_attrs.get('alt') or i_attrs.get('title') or ''

            h4_match = H4_TEXT_RE.search(inner)
            h4_text = self._clean_text(h4_match.group(1)) if h4_match else ''
            name = h4_text or self._clean_text(img_alt)
            if not name:
                continue

            seen.add(vid)
            results.append({
                'vod_id': vid,
                'vod_name': name,
                'vod_pic': self._normalize_pic(pic),
                'vod_remarks': '',
                'vod_year': '',
                'type_name': '',
                'vod_area': '',
            })

        return results

    def _as_list(self, data):
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for k in ('data', 'list', 'items', 'records', 'rows', 'vod_list'):
                v = data.get(k)
                if isinstance(v, list):
                    return v
                if isinstance(v, dict):
                    nested = self._as_list(v)
                    if nested:
                        return nested
        return []

    def _vod_item(self, item):
        if not isinstance(item, dict):
            return None
        vid = item.get('vod_id') or item.get('id') or item.get('vodId')
        name = item.get('vod_name') or item.get('name') or item.get('title')
        if not vid or not name:
            return None

        cls_text = self._join_field(item.get('vod_class', ''))
        area_text = self._join_field(item.get('vod_area', ''))
        remarks = (
            item.get('vod_remarks')
            or item.get('remarks')
            or item.get('vod_douban_score')
            or item.get('vod_year')
            or ''
        )
        raw_pic = (
            item.get('vod_pic')
            or item.get('pic')
            or item.get('cover')
            or item.get('poster')
            or item.get('img')
            or item.get('thumb')
            or item.get('data-original')
            or ''
        )
        return {
            'vod_id': str(vid).strip(),
            'vod_name': self._clean_text(name),
            'vod_pic': self._normalize_pic(raw_pic),
            'vod_remarks': str(remarks).strip(),
            'vod_year': str(item.get('vod_year') or '').strip(),
            'type_name': self._clean_text(item.get('type_name') or cls_text),
            'vod_area': self._clean_text(area_text),
        }

    def _vod_list(self, data):
        seen = set()
        out = []
        for item in self._as_list(data):
            vod = self._vod_item(item)
            if vod and vod['vod_id'] not in seen:
                seen.add(vod['vod_id'])
                out.append(vod)
        return out

    def _category_match(self, item, real_tid):
        if not isinstance(item, dict):
            return False
        real_tid = str(real_tid)
        item_tid = str(item.get('type_id') or item.get('typeId') or item.get('tid') or '')
        if item_tid == real_tid:
            return True

        text = f"{item.get('type_name') or ''},{self._join_field(item.get('vod_class', ''))}"
        keywords = CATEGORY_KEYWORDS.get(real_tid)
        if not keywords:
            return True
        matched = any(kw in text for kw in keywords)
        if real_tid == '23':
            return matched and ('电视剧' not in text)
        return matched

    def _filter_items_by_category(self, data, real_tid):
        return [x for x in self._as_list(data) if self._category_match(x, real_tid)]

    def homeContent(self, filter):
        return {'class': [dict(c) for c in DEFAULT_CLASSES]}

    def homeVideoContent(self):
        self._ensure_ready()
        referer = f"{self.host}/type/23"
        resp = self._fetch_first_non_empty([
            ('app', '/api.php/app/filter/vod', {'type_id': '23', 'page': '1', 'sort': 'hits'}, referer),
            ('app', '/api.php/app/vod/list', {'type_id': '23', 'page': '1', 'sort': 'hits'}, referer),
            ('web', '/api.php/web/filter/vod', {'type_id': '23', 'page': '1', 'sort': 'hits'}, referer),
        ])
        videos = self._vod_list(resp)
        if not videos:
            html = self._fetch_text(self.host + '/', self._html_headers())
            videos = self._parse_html_cards(html)
        return {'list': videos}

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_ready()
        cur_page = max(1, self._safe_int(pg, 1))
        sort = 'hits'
        if isinstance(extend, dict):
            sort = str(extend.get('sort') or extend.get('by') or 'hits').strip() or 'hits'

        real_tid = TID_MAP.get(str(tid), str(tid))
        referer = f"{self.host}/type/{real_tid}"
        params = {'type_id': real_tid, 'page': str(cur_page), 'sort': sort}

        resp = self._fetch_first_non_empty([
            ('app', '/api.php/app/filter/vod', params, referer),
            ('app', '/api.php/app/vod/list', params, referer),
            ('web', '/api.php/web/filter/vod', params, referer),
        ])
        filtered_items = self._filter_items_by_category(resp, real_tid)

        if len(filtered_items) < 8 and self._as_list(resp):
            seen_ids = {
                str(x.get('vod_id') or x.get('id') or '')
                for x in filtered_items
                if isinstance(x, dict)
            }
            for extra_page in range(cur_page + 1, cur_page + 3):
                extra_params = {'type_id': real_tid, 'page': str(extra_page), 'sort': sort}
                extra_resp = self._fetch_first_non_empty([
                    ('app', '/api.php/app/filter/vod', extra_params, referer),
                    ('app', '/api.php/app/vod/list', extra_params, referer),
                    ('web', '/api.php/web/filter/vod', extra_params, referer),
                ])
                for item in self._filter_items_by_category(extra_resp, real_tid):
                    vid = str(item.get('vod_id') or item.get('id') or '')
                    if vid and vid not in seen_ids:
                        seen_ids.add(vid)
                        filtered_items.append(item)
                if len(filtered_items) >= 24:
                    break

        videos = self._vod_list(filtered_items)

        if not videos:
            html_candidates = [
                f"{self.host}/type/{real_tid}?page={cur_page}",
                f"{self.host}/vodtype/{real_tid}-{cur_page}.html",
                f"{self.host}/type/{real_tid}",
            ]
            for page_url in html_candidates:
                html = self._fetch_text(page_url, self._html_headers(referer))
                videos = self._parse_html_cards(html)
                if videos:
                    break

        pagecount = cur_page + 1 if videos else cur_page
        total = len(videos)
        limit = max(24, len(videos)) if videos else 24

        if isinstance(resp, dict):
            pagecount = max(pagecount, self._safe_int(resp.get('pageCount') or resp.get('pagecount'), pagecount))
            total = max(total, self._safe_int(resp.get('total'), total))
            limit = max(limit, self._safe_int(resp.get('limit'), limit))

        return {
            'list': videos,
            'page': cur_page,
            'pagecount': pagecount,
            'limit': limit,
            'total': total,
        }

    def searchContent(self, key, quick, pg='1'):
        self._ensure_ready()
        wd = str(key or '').strip()
        cur_page = max(1, self._safe_int(pg, 1))
        if not wd:
            return {'list': [], 'page': cur_page}

        referer = f"{self.host}/search?keyword={quote(wd)}"
        calls = [
            ('app', '/api.php/app/search/vod', {'wd': wd, 'page': str(cur_page)}, referer),
            ('app', '/api.php/app/vod/search', {'wd': wd, 'page': str(cur_page)}, referer),
            ('app', '/api.php/app/search', {'wd': wd, 'page': str(cur_page)}, referer),
            ('app', '/api.php/app/filter/vod', {'keyword': wd, 'page': str(cur_page), 'sort': 'hits'}, referer),
            ('web', '/api.php/web/search/vod', {'wd': wd, 'page': str(cur_page)}, referer),
            ('web', '/api.php/web/vod/search', {'wd': wd, 'page': str(cur_page)}, referer),
            ('web', '/api.php/web/search', {'wd': wd, 'page': str(cur_page)}, referer),
            ('web', '/api.php/web/filter/vod', {'keyword': wd, 'page': str(cur_page), 'sort': 'hits'}, referer),
        ]
        for mode, path, params, ref in calls:
            resp = self._app_get(path, params) if mode == 'app' else self._api_get(path, params, ref)
            videos = self._vod_list(resp)
            if videos:
                return {'list': videos, 'page': cur_page}

        html = self._fetch_text(referer, self._html_headers())
        videos = self._parse_html_cards(html)
        return {'list': videos, 'page': cur_page}

    def _first_detail(self, vid):
        referer = f"{self.host}/play/{vid}"
        params = {'vod_id': str(vid)}
        resp = self._fetch_first_non_empty([
            ('app', '/api.php/app/vod/get_detail', params, referer),
            ('app', '/api.php/app/vod/detail', params, referer),
            ('web', '/api.php/web/vod/get_detail', params, referer),
        ])
        arr = self._as_list(resp)
        if not arr and isinstance(resp, dict) and (resp.get('vod_id') or resp.get('vod_name')):
            return resp, resp
        return (arr[0] if arr and isinstance(arr[0], dict) else {}), resp

    def _aggregate_sources(self, vid):
        referer = f"{self.host}/play/{vid}"
        params = {'vod_id': str(vid)}
        paths = (
            ('app', '/api.php/app/internal/search_aggregate'),
            ('app', '/api.php/app/search_aggregate'),
            ('web', '/api.php/web/internal/search_aggregate'),
            ('web', '/api.php/web/search_aggregate'),
        )
        for mode, path in paths:
            resp = self._app_get(path, params) if mode == 'app' else self._api_get(path, params, referer)
            arr = self._as_list(resp)
            if arr:
                return [x for x in arr if isinstance(x, dict)]
        return []

    def _prune_cache_if_needed(self):
        if len(self._detail_cache) <= MAX_CACHE_SIZE:
            return
        oldest_keys = sorted(
            self._detail_cache.keys(),
            key=lambda k: self._detail_cache[k].get('ts', 0),
        )[: len(self._detail_cache) - MAX_CACHE_SIZE]
        for k in oldest_keys:
            self._detail_cache.pop(k, None)

    def _get_cached_bundle(self, vid):
        vid = str(vid)
        now = time.time()
        cached = self._detail_cache.get(vid)
        if cached:
            ttl = self._cache_ttl if cached.get('detail') else self._empty_cache_ttl
            if (now - cached.get('ts', 0)) < ttl:
                return cached['detail'], cached['raw'], cached['agg']

        detail, raw = self._first_detail(vid)
        agg_sources = self._aggregate_sources(vid)
        if not detail and agg_sources:
            detail = agg_sources[0]

        self._detail_cache[vid] = {
            'ts': now,
            'detail': detail,
            'raw': raw,
            'agg': agg_sources,
        }
        self._prune_cache_if_needed()
        return detail, raw, agg_sources

    def _parse_episodes(self, urls_str, show_code, need_parse):
        episodes = []
        for idx, url_item in enumerate(str(urls_str or '').split('#'), start=1):
            item = url_item.strip()
            if not item:
                continue
            if '$' in item:
                ep, raw_url = item.split('$', 1)
                ep = ep.strip() or f"第{idx}集"
                raw_url = raw_url.strip()
            else:
                ep = f"第{idx}集"
                raw_url = item
            if raw_url:
                episodes.append(f"{ep}${show_code}@{need_parse}@{raw_url}")
        return episodes

    def detailContent(self, ids):
        self._ensure_ready()
        if not ids:
            return {'list': []}
        vid = str(ids[0]).strip()
        if not vid:
            return {'list': []}

        detail, raw, agg_sources = self._get_cached_bundle(vid)
        if not detail:
            return {'list': []}

        player_map = {}
        if isinstance(raw, dict):
            for p in raw.get('vodplayer') or []:
                if isinstance(p, dict) and p.get('from'):
                    player_map[str(p['from']).strip()] = p

        shows = []
        play_urls = []

        if agg_sources:
            sorted_agg = sorted(
                agg_sources,
                key=lambda s: (
                    0 if self.isVideoFormat(s.get('vod_play_url', '')) else 1,
                    str(s.get('site_name', '')),
                ),
            )
            for idx, src in enumerate(sorted_agg[:4], start=1):
                play_url = str(src.get('vod_play_url') or '').strip()
                if not play_url:
                    continue
                site_name = str(src.get('site_name') or src.get('external_display_name') or f"聚合线路{idx}").strip()
                need_parse = 0 if (play_url.startswith('http') and self.isVideoFormat(play_url)) else 1
                shows.append(site_name)
                play_urls.append(f"第1集${site_name}@{need_parse}@{play_url}")

        pf = str(detail.get('vod_play_from') or '').strip()
        pu = str(detail.get('vod_play_url') or '').strip()
        if pf and pu:
            pf_list = [x.strip() for x in pf.split('$$$')]
            pu_list = [x.strip() for x in pu.split('$$$')]
            for show_code, urls_str in zip(pf_list, pu_list):
                if not show_code or not urls_str:
                    continue
                need_parse = 1
                show_name = show_code
                player = player_map.get(show_code)
                if player:
                    need_parse = 1 if self._safe_int(player.get('decode_status', 1), 1) != 0 else 0
                    p_show = str(player.get('show') or '').strip()
                    if p_show and p_show.lower() != show_code.lower():
                        show_name = f"{p_show}\u2005({show_code})"
                else:
                    sample_url = urls_str.split('#')[0].split('$')[-1].strip()
                    if sample_url.startswith('http') and self.isVideoFormat(sample_url):
                        need_parse = 0

                episodes = self._parse_episodes(urls_str, show_code, need_parse)
                if episodes:
                    shows.append(show_name)
                    play_urls.append('#'.join(episodes))

        raw_pic = detail.get('vod_pic') or detail.get('pic') or detail.get('cover') or ''
        vod = {
            'vod_id': vid,
            'vod_name': self._clean_text(detail.get('vod_name') or ''),
            'vod_pic': self._normalize_pic(raw_pic),
            'vod_remarks': str(detail.get('vod_remarks') or '').strip(),
            'type_name': self._clean_text(detail.get('type_name') or self._join_field(detail.get('vod_class', ''))),
            'vod_year': str(detail.get('vod_year') or '').strip(),
            'vod_area': self._clean_text(self._join_field(detail.get('vod_area', ''))),
            'vod_actor': self._clean_text(detail.get('vod_actor') or ''),
            'vod_director': self._clean_text(detail.get('vod_director') or ''),
            'vod_content': self._html2text(detail.get('vod_content') or ''),
            'vod_play_from': '$$$'.join(shows),
            'vod_play_url': '$$$'.join(play_urls),
        }
        return {'list': [vod]}

    def _direct_play_result(self, url):
        return {
            'parse': 0,
            'jx': 0,
            'url': url,
            'header': self._play_headers(),
        }

    def _fallback_play_result(self, url):
        if str(url).startswith('http') and not BIG_SITE_RE.search(str(url)) and self.isVideoFormat(url):
            return self._direct_play_result(url)
        return {'parse': 1, 'jx': 1, 'url': url}

    def playerContent(self, flag, id, vipFlags):
        self._ensure_ready()
        url = str(id or '').strip()
        if not url:
            return {'parse': 0, 'url': ''}

        if '@' in url and not url.startswith('http'):
            parts = url.split('@', 2)
            if len(parts) == 3:
                play_from, need_parse, raw_url = parts
                raw_url = raw_url.strip()
                if not raw_url:
                    return {'parse': 0, 'url': ''}

                if need_parse == '0':
                    if raw_url.startswith('http'):
                        return self._direct_play_result(raw_url)
                    return {'parse': 1, 'jx': 1, 'url': raw_url}

                decoded = self._try_decode(raw_url, play_from)
                if decoded:
                    return self._direct_play_result(decoded)
                return self._fallback_play_result(raw_url)

        if url.startswith('http') and self.isVideoFormat(url) and not BIG_SITE_RE.search(url):
            return self._direct_play_result(url)

        decoded = self._try_decode(url, None)
        if decoded:
            return self._direct_play_result(decoded)

        return self._fallback_play_result(url)

    def _try_decode(self, raw_url, play_from=None):
        """优先使用 app 解码接口，失败再尝试 web 接口"""
        if play_from:
            app_url = f"{self.host}/api.php/app/decode/url/?url={quote(raw_url)}&vodFrom={quote(str(play_from))}"
            data = self._fetch_json(app_url, self._app_headers(), timeout=10)
            link = self._extract_url(data)
            if link:
                return link

        for key in ('url', 'play_url', 'vod_url'):
            resp = self._api_get('/api.php/web/decode/url', {key: raw_url}, f"{self.host}/play")
            link = self._extract_url(resp)
            if link:
                return link
        return None

    def _extract_url(self, resp_data):
        """从解码响应中提取直链"""
        if isinstance(resp_data, str):
            s = resp_data.strip()
            return s if s.startswith('http') else None
        if isinstance(resp_data, dict):
            data = resp_data.get('data')
            if isinstance(data, str):
                s = data.strip()
                if s.startswith('http'):
                    return s
            elif isinstance(data, dict):
                for k in ('url', 'play_url', 'playUrl', 'real_url'):
                    val = data.get(k)
                    if isinstance(val, str) and val.strip().startswith('http'):
                        return val.strip()
            for k in ('url', 'play_url', 'playUrl', 'real_url'):
                val = resp_data.get(k)
                if isinstance(val, str) and val.strip().startswith('http'):
                    return val.strip()
        return None

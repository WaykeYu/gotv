# -*- coding: utf-8 -*-
# 大马猴影视 - 整合 bubutv 线路解析逻辑，实现直接播放（无需外置解析）

import sys
sys.path.append('..')

import json
import re
import time
import random
import hashlib
from urllib.parse import urlencode, quote
from html.parser import HTMLParser
from base.spider import Spider


VIDEO_EXT_RE = re.compile(r'\.(m3u8|mp4|flv|mkv|avi)(\?|#|$|\s)', re.I)
BIG_SITE_RE = re.compile(r'(v\.qq\.com|youku\.com|iqiyi\.com|mgtv\.com|bilibili\.com)', re.I)
HTML_TAG_RE = re.compile(r'<[^>]+>')
MULTI_SPACE_RE = re.compile(r'\s+')

CATEGORY_KEYWORDS = {
    '23': ('电影', '动作片', '剧情片', '喜剧片'),
    '22': ('剧集', '电视剧', '国产剧', '连续剧', '韩剧', '陆剧', '欧美剧', '日剧'),
    '24': ('动漫', '动画', '国产动漫', '日韩动漫'),
    '25': ('综艺', '真人秀'),
}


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
        self.host = 'https://dmhyy.com'
        self.classes = [
            {'type_id': '23', 'type_name': '电影'},
            {'type_id': '22', 'type_name': '剧集'},
            {'type_id': '24', 'type_name': '动漫'},
            {'type_id': '25', 'type_name': '综艺'},
        ]
        self.web_sign = ''
        self.x_client = 'YOUR_PUBLIC_CLIENT_ID'
        self._app_device_id = self._gen_hex_id(16)
        self._detail_cache = {}
        self._cache_ttl = 120

    @staticmethod
    def _gen_hex_id(length=16):
        return ''.join(random.choice('0123456789abcdef') for _ in range(length))

    @staticmethod
    def _join_field(val, sep=','):
        if isinstance(val, list):
            return sep.join(str(x).strip() for x in val if x)
        return str(val or '').strip()

    def init(self, extend=''):
        try:
            if extend:
                if isinstance(extend, dict):
                    ext = extend
                else:
                    text = str(extend).strip()
                    ext = json.loads(text) if text.startswith('{') else {'site': text}
                site = ext.get('site') or ext.get('host') or ''
                if site:
                    self.host = str(site).split(',')[0].strip().rstrip('/')
                self.web_sign = ext.get('web-sign') or ext.get('web_sign') or self.web_sign
                self.x_client = ext.get('x-client') or ext.get('x_client') or self.x_client
        except Exception:
            pass
        return None

    def _ensure_ready(self):
        if not getattr(self, 'host', ''):
            self.host = 'https://dmhyy.com'
        self.host = self.host.rstrip('/')

    def getName(self):
        return '大马猴影视'

    def destroy(self):
        self._detail_cache.clear()

    def isVideoFormat(self, url):
        return bool(VIDEO_EXT_RE.search(str(url or '')))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return None

    def _web_headers(self, referer=''):
        self._ensure_ready()
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36',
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

    def _play_headers(self, referer=''):
        self._ensure_ready()
        return {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36',
            'Referer': referer or (self.host + '/'),
        }

    def _app_headers(self):
        """生成 app 接口需要的签名头（与 bubutv 一致）"""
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
            'User-Agent': 'okhttp/4.12.0',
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

    def _fetch_json(self, url, headers, timeout=12, tag='请求'):
        try:
            r = self.fetch(url, headers=headers, timeout=timeout)
            raw = getattr(r, 'text', None)
            if raw is None:
                raw = getattr(r, 'content', b'')
            if isinstance(raw, bytes):
                raw = raw.decode('utf-8', errors='ignore')
            return json.loads(raw) if raw else {}
        except Exception as e:
            print(f'大马猴{tag}失败: {url} | {e}')
            return {}

    def _api_get(self, path, params=None, referer=''):
        self._ensure_ready()
        qs = urlencode(params or {}, doseq=True)
        url = f"{self.host}{path}?{qs}" if qs else f"{self.host}{path}"
        return self._fetch_json(url, self._web_headers(referer), timeout=12, tag='接口')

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
        return {
            'vod_id': str(vid),
            'vod_name': self._clean_text(name),
            'vod_pic': str(item.get('vod_pic') or item.get('pic') or item.get('cover') or ''),
            'vod_remarks': str(remarks),
            'vod_year': str(item.get('vod_year') or ''),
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
        return {'class': self.classes}

    def homeVideoContent(self):
        resp = self._api_get(
            '/api.php/web/filter/vod',
            {'type_id': '23', 'page': '1', 'sort': 'hits'},
            f"{self.host}/type/23",
        )
        return {'list': self._vod_list(resp)}

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_ready()
        page = str(pg or '1')
        sort = extend.get('sort') or extend.get('by') or 'hits' if isinstance(extend, dict) else 'hits'

        tid_map = {'1': '23', '2': '22', '3': '24', '4': '25'}
        real_tid = tid_map.get(str(tid), str(tid))
        referer = f"{self.host}/type/{real_tid}"

        resp = self._api_get(
            '/api.php/web/filter/vod',
            {'type_id': real_tid, 'page': page, 'sort': sort},
            referer,
        )
        filtered_items = self._filter_items_by_category(resp, real_tid)

        try:
            cur_page = int(page)
        except Exception:
            cur_page = 1

        if len(filtered_items) < 8:
            seen_ids = {
                str(x.get('vod_id') or x.get('id') or '')
                for x in filtered_items
                if isinstance(x, dict)
            }
            for extra_page in range(cur_page + 1, cur_page + 3):
                extra_resp = self._api_get(
                    '/api.php/web/filter/vod',
                    {'type_id': real_tid, 'page': str(extra_page), 'sort': sort},
                    referer,
                )
                for item in self._filter_items_by_category(extra_resp, real_tid):
                    vid = str(item.get('vod_id') or item.get('id') or '')
                    if vid and vid not in seen_ids:
                        seen_ids.add(vid)
                        filtered_items.append(item)
                if len(filtered_items) >= 24:
                    break

        videos = self._vod_list(filtered_items)
        pagecount = cur_page + 1 if videos else cur_page
        total = len(videos)
        limit = 24
        if isinstance(resp, dict):
            pagecount = int(resp.get('pageCount') or resp.get('pagecount') or pagecount)
            total = int(resp.get('total') or total)
            limit = int(resp.get('limit') or limit)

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
        try:
            cur_page = int(str(pg or '1'))
        except Exception:
            cur_page = 1
        if not wd:
            return {'list': [], 'page': cur_page}

        referer = f"{self.host}/search?keyword={quote(wd)}"
        paths = [
            ('/api.php/web/search/vod', {'wd': wd, 'page': str(cur_page)}),
            ('/api.php/web/vod/search', {'wd': wd, 'page': str(cur_page)}),
            ('/api.php/web/search', {'wd': wd, 'page': str(cur_page)}),
            ('/api.php/web/filter/vod', {'keyword': wd, 'page': str(cur_page), 'sort': 'hits'}),
        ]
        for path, params in paths:
            resp = self._api_get(path, params, referer)
            videos = self._vod_list(resp)
            if videos:
                return {'list': videos, 'page': cur_page}
        return {'list': [], 'page': cur_page}

    def _first_detail(self, vid):
        referer = f"{self.host}/play/{vid}"
        resp = self._api_get('/api.php/web/vod/get_detail', {'vod_id': str(vid)}, referer)
        arr = self._as_list(resp)
        return (arr[0] if arr else {}), resp

    def _aggregate_sources(self, vid):
        referer = f"{self.host}/play/{vid}"
        for path in ('/api.php/web/internal/search_aggregate', '/api.php/web/search_aggregate'):
            resp = self._api_get(path, {'vod_id': str(vid)}, referer)
            arr = self._as_list(resp)
            if arr:
                return arr
        return []

    def _get_cached_bundle(self, vid):
        now = time.time()
        cached = self._detail_cache.get(vid)
        if cached and (now - cached['ts']) < self._cache_ttl:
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
        return detail, raw, agg_sources

    def detailContent(self, ids):
        self._ensure_ready()
        if not ids:
            return {'list': []}
        vid = str(ids[0])
        detail, raw, agg_sources = self._get_cached_bundle(vid)
        if not detail:
            return {'list': []}

        player_map = {}
        if isinstance(raw, dict):
            for p in raw.get('vodplayer') or []:
                if isinstance(p, dict) and p.get('from'):
                    player_map[str(p['from'])] = p

        shows = []
        play_urls = []

        # 1. 聚合接口直链（优先，need_parse=0）
        if agg_sources:
            sorted_agg = sorted(
                agg_sources,
                key=lambda s: (
                    0 if self.isVideoFormat(s.get('vod_play_url', '')) else 1,
                    str(s.get('site_name', '')),
                ),
            )
            for src in sorted_agg[:4]:
                play_url = str(src.get('vod_play_url') or '').strip()
                if not play_url:
                    continue
                site_name = str(src.get('site_name') or src.get('external_display_name') or '聚合线路')
                shows.append(site_name)
                play_urls.append(f"1${site_name}@0@{play_url}")

        # 2. 详情自带线路
        pf = str(detail.get('vod_play_from') or '')
        pu = str(detail.get('vod_play_url') or '')
        if pf and pu:
            for show_code, urls_str in zip(pf.split('$$$'), pu.split('$$$')):
                need_parse = 1
                show_name = show_code
                player = player_map.get(show_code)
                if player:
                    need_parse = int(player.get('decode_status', 1))
                    p_show = str(player.get('show') or '')
                    if p_show and p_show.lower() != show_code.lower():
                        show_name = f"{p_show}\u2005({show_code})"
                else:
                    sample_url = urls_str.split('#')[0].split('$')[-1] if urls_str else ''
                    if sample_url.startswith('http') and self.isVideoFormat(sample_url):
                        need_parse = 0

                episodes = []
                for url_item in urls_str.split('#'):
                    if '$' in url_item:
                        ep, raw_url = url_item.split('$', 1)
                        episodes.append(f"{ep}${show_code}@{need_parse}@{raw_url}")
                if episodes:
                    shows.append(show_name)
                    play_urls.append('#'.join(episodes))

        # 3. 兜底聚合线路
        if not shows and agg_sources:
            for src in agg_sources[:2]:
                play_url = str(src.get('vod_play_url') or '').strip()
                if play_url:
                    name = str(src.get('site_name') or '线路')
                    shows.append(name)
                    play_urls.append(f"1${name}@0@{play_url}")

        vod = {
            'vod_id': vid,
            'vod_name': self._clean_text(detail.get('vod_name') or ''),
            'vod_pic': str(detail.get('vod_pic') or ''),
            'vod_remarks': str(detail.get('vod_remarks') or ''),
            'type_name': self._clean_text(detail.get('type_name') or self._join_field(detail.get('vod_class', ''))),
            'vod_year': str(detail.get('vod_year') or ''),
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

    def playerContent(self, flag, id, vipFlags):
        self._ensure_ready()
        url = str(id or '').strip()
        if not url:
            return {'parse': 0, 'url': ''}

        if '@' in url and not url.startswith('http'):
            parts = url.split('@', 2)
            if len(parts) == 3:
                play_from, need_parse, raw_url = parts
                if need_parse == '0':
                    if raw_url.startswith('http'):
                        return self._direct_play_result(raw_url)
                    return {'parse': 1, 'jx': 1, 'url': raw_url}

                decoded = self._try_decode(raw_url, play_from)
                if decoded:
                    return self._direct_play_result(decoded)
                if raw_url.startswith('http'):
                    return self._direct_play_result(raw_url)
                return {'parse': 1, 'jx': 1, 'url': raw_url}

        if url.startswith('http') and self.isVideoFormat(url):
            return self._direct_play_result(url)

        decoded = self._try_decode(url, None)
        if decoded:
            return self._direct_play_result(decoded)

        return {'parse': 1, 'jx': 1, 'url': url}

    def _try_decode(self, raw_url, play_from=None):
        """优先使用 app 解码接口，失败再尝试 web 接口"""
        if play_from:
            app_url = f"{self.host}/api.php/app/decode/url/?url={quote(raw_url)}&vodFrom={quote(str(play_from))}"
            data = self._fetch_json(app_url, self._app_headers(), timeout=10, tag='App解码')
            link = data.get('data', '') if isinstance(data, dict) else ''
            if isinstance(link, str) and link.startswith('http'):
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
            return resp_data if resp_data.startswith('http') else None
        if isinstance(resp_data, dict):
            data = resp_data.get('data')
            if isinstance(data, str) and data.startswith('http'):
                return data
            if isinstance(data, dict):
                url = data.get('url') or data.get('play_url') or data.get('playUrl') or ''
                if isinstance(url, str) and url.startswith('http'):
                    return url
            url = resp_data.get('url') or resp_data.get('play_url') or ''
            if isinstance(url, str) and url.startswith('http'):
                return url
        return None

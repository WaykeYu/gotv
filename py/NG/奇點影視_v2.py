# -*- coding: utf-8 -*-
# 奇点影视 (go4321.top / qdys2.cc / qdys1.cc)
# 兼容 FongMi/TV 与 WebHomeTV/PeekPro 的 Python Spider

import sys
import re
import json
import base64
import time
from html import unescape
from urllib.parse import quote, unquote, urljoin

try:
    from concurrent.futures import ThreadPoolExecutor, as_completed
except Exception:
    ThreadPoolExecutor = None
    as_completed = None

sys.path.append('..')

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    import requests as rq

    class BaseSpider:
        def fetch(self, url, headers=None, **kw):
            timeout = kw.pop('timeout', 15)
            r = rq.get(url, headers=headers, timeout=timeout, **kw)
            r.encoding = 'utf-8'
            return r


class Spider(BaseSpider):
    _RE_SCRIPT_STYLE = re.compile(r'(?is)<script.*?</script>|<style.*?</style>')
    _RE_BR = re.compile(r'(?is)<br\s*/?>')
    _RE_TAGS = re.compile(r'(?is)<.*?>')
    _RE_SPACES = re.compile(r'\s+')
    _RE_PLAYER_AAAA = re.compile(r'(?:var\s+)?player_aaaa\s*=\s*(\{.*?\})\s*(?:</script>|;)', re.S)
    _RE_M3U8_URL = re.compile(r'https?://[^\s"\'<>\\]+\.m3u8(?:\\?[^\s"\'<>\\]*)?', re.I)

    _RE_ARTICLE_CARD = re.compile(r'<article[^>]+class=["\'][^"\']*home-feed-card[^"\']*["\'][^>]*>(.*?)</article>', re.S)
    _RE_VOD_ITEM = re.compile(r'<div[^>]+class=["\'][^"\']*vod-item[^"\']*["\'][^>]*>(.*?)</div>\s*</a>\s*</div>', re.S)
    _RE_CARD_LINK = re.compile(r'(<a[^>]+href=["\']/(?:v|html)/[^"\']+\.html["\'][\s\S]{0,1600}?</a>)', re.S)
    _RE_HREF_PATH = re.compile(r'href=["\'](/(?:v|html)/([^"\']+)\.html)["\']')

    DEFAULT_HOSTS = [
        'https://go4321.top',
        'https://www.qdys2.cc',
        'https://www.qdys1.cc',
    ]

    PREFERRED_IMG_HOSTS = (
        'okzyw',
        'wsyzy',
        'xiguazypic',
        'zuidapic',
        'youkupic',
        'jinyingimage',
    )

    def getName(self):
        return '奇点影视'

    def init(self, extend=''):
        self.hosts = list(self.DEFAULT_HOSTS)
        if isinstance(extend, str) and extend.startswith('http'):
            custom = extend.rstrip('/')
            if custom in self.hosts:
                self.hosts.remove(custom)
            self.hosts.insert(0, custom)

        self.host = self.hosts[0]
        self._home_cache = []
        self._home_cache_time = 0
        self.header = {
            'User-Agent': (
                'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
                '(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36'
            ),
            'Referer': self.host + '/',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Cookie': 'qd_route_verified=1',
        }

    # ---------- 基础工具 ----------
    def _clean(self, text):
        if not text:
            return ''
        text = self._RE_SCRIPT_STYLE.sub('', text)
        text = self._RE_BR.sub(' ', text)
        text = self._RE_TAGS.sub('', text)
        text = unescape(text).replace('\xa0', ' ')
        return self._RE_SPACES.sub(' ', text).strip()

    def _match(self, pattern, text, default='', flags=re.S):
        if not text:
            return default
        m = re.search(pattern, text, flags)
        return self._clean(m.group(1)) if m else default

    def _raw_match(self, pattern, text, default='', flags=re.S):
        if not text:
            return default
        m = re.search(pattern, text, flags)
        return unescape(m.group(1)).strip() if m else default

    def _url(self, path, host=None):
        base = (host or self.host).rstrip('/')
        if not path:
            return ''
        path = path.strip()
        if path.startswith('data:'):
            return ''
        if path.startswith('//'):
            return 'https:' + path
        if path.startswith('http'):
            return path
        return urljoin(base + '/', path)

    def _headers(self, referer=None):
        h = dict(self.header)
        h['Referer'] = referer or (self.host + '/')
        return h

    def _candidate_urls(self, url):
        full = self._url(url)
        urls = [full]
        for h in self.hosts:
            if h in full:
                for alt in self.hosts:
                    if alt != h:
                        cand = full.replace(h, alt, 1)
                        if cand not in urls:
                            urls.append(cand)
                break
        return urls

    def _fetch_text(self, url, headers=None, timeout=12):
        rsp = self.fetch(url, headers=headers or self._headers(url), timeout=timeout)
        try:
            rsp.encoding = 'utf-8'
        except Exception:
            pass
        return rsp.text or ''

    def _txt(self, url, referer=None, timeout=12):
        for cand in self._candidate_urls(url):
            try:
                text = self._fetch_text(cand, headers=self._headers(referer or cand), timeout=timeout)
                if (
                    len(text) > 1500
                    and '页面不存在' not in text
                    and 'Cloudflare' not in text
                    and 'Just a moment' not in text
                ):
                    for h in self.hosts:
                        if cand.startswith(h) and h != self.host:
                            self.host = h
                            self.header['Referer'] = h + '/'
                            break
                    return text
            except Exception:
                continue
        return ''

    def _pick_best_fallback(self, fb_list):
        valid = [u.strip() for u in fb_list if isinstance(u, str) and u.strip().startswith('http')]
        if not valid:
            return ''
        for host_kw in self.PREFERRED_IMG_HOSTS:
            for u in valid:
                if host_kw in u:
                    return u
        return valid[0]

    def _extract_pic(self, block, prefer_poster=False):
        if not block:
            return self.host + '/assets/brand/share-card.png'

        target_block = block
        if prefer_poster:
            m_poster = re.search(
                r'<img[^>]+(?:width=["\']240["\'][^>]+height=["\']360["\']|data-movie-image)[^>]*>',
                block,
                re.I,
            )
            if m_poster:
                target_block = m_poster.group(0)

        for attr in ('data-original', 'data-src', 'src'):
            val = self._raw_match(r'<img[^>]+%s=["\']([^"\']+)["\']' % attr, target_block)
            if val and not val.startswith('data:'):
                return self._url(val)

        fb_raw = self._raw_match(r'data-image-fallbacks=["\']([^"\']+)["\']', target_block)
        if fb_raw:
            try:
                fb_list = json.loads(fb_raw)
                best = self._pick_best_fallback(fb_list)
                if best:
                    return self._url(best)
            except Exception:
                pass

        if target_block is not block:
            return self._extract_pic(block, prefer_poster=False)

        return self.host + '/assets/brand/share-card.png'

    def _json_player(self, html):
        if not html:
            return {}
        m = self._RE_PLAYER_AAAA.search(html)
        if not m:
            return {}
        raw = m.group(1)
        for candidate in (raw, raw.replace('\\/', '/')):
            try:
                return json.loads(candidate)
            except Exception:
                continue
        return {}

    def _decode_play_url(self, data):
        url = data.get('url') or ''
        enc = str(data.get('encrypt', '0'))
        try:
            if enc == '1':
                url = unquote(url)
            elif enc == '2':
                url = unquote(base64.b64decode(url).decode('utf-8'))
        except Exception:
            pass
        return (url or '').replace('\\/', '/')

    def _is_direct_media(self, url):
        lower = (url or '').lower()
        return any(ext in lower for ext in ('.m3u8', '.mp4', '.flv', '.mkv'))

    def _extract_m3u8_from_html(self, html):
        if not html:
            return ''
        unescaped = html.replace('\\/', '/')
        for m in self._RE_M3U8_URL.finditer(unescaped):
            candidate = unescape(m.group(0)).strip()
            lower = candidate.lower()
            if 'example.com' in lower or 'localhost' in lower:
                continue
            return candidate
        return ''

    def _resolve_sniff_to_media(self, url):
        if not url or self._is_direct_media(url):
            return url
        lower = url.lower()
        if not any(k in lower for k in ('v.youku.com', 'youku', 'iqiyi.com', 'qiyi.com', 'v.qq.com', 'mgtv.com', 'bilibili.com')):
            return ''
        try:
            page_url = 'https://svip.qlplayer.cyou/?url=' + quote(url, safe='')
            html = self._fetch_text(page_url, headers=self._headers(self.host + '/'), timeout=10)
            token = ''
            for pattern in (
                r'apiToken\s*[:=]\s*["\']([^"\']+)["\']',
                r'["\']apiToken["\']\s*:\s*["\']([^"\']+)["\']',
            ):
                m = re.search(pattern, html)
                if m:
                    token = m.group(1)
                    break
            if not token:
                return ''

            api = 'https://svip.qlplayer.cyou/api/resolve.php?token=' + quote(token, safe='')
            api_headers = {
                'User-Agent': self.header['User-Agent'],
                'Referer': page_url,
                'Origin': 'https://svip.qlplayer.cyou',
                'Accept': '*/*',
                'X-Requested-With': 'mark.via',
            }
            res_text = self._fetch_text(api, headers=api_headers, timeout=10)
            data = json.loads(res_text or '{}')
            media = (data.get('url') or '').replace('\\/', '/')
            if media and self._is_direct_media(media):
                if '.m3u8' in media.lower():
                    media = self._resolve_m3u8_child(media, referer=page_url)
                return media
        except Exception:
            pass
        return ''

    def _resolve_m3u8_child(self, m3u8_url, referer=''):
        try:
            text = self._fetch_text(m3u8_url, headers=self._headers(referer or self.host + '/'), timeout=8)
            if not text or '#EXTM3U' not in text:
                return m3u8_url
            lines = [x.strip() for x in text.splitlines() if x.strip()]
            for i, line in enumerate(lines):
                if line.startswith('#EXT-X-STREAM-INF'):
                    for nxt in lines[i + 1:]:
                        if nxt and not nxt.startswith('#'):
                            return urljoin(m3u8_url, nxt)
            return m3u8_url
        except Exception:
            return m3u8_url

    # ---------- 首页与分类配置 ----------
    def homeContent(self, filter):
        classes = [
            {'type_id': '1', 'type_name': '电影'},
            {'type_id': '2', 'type_name': '电视剧'},
            {'type_id': '3', 'type_name': '综艺'},
            {'type_id': '4', 'type_name': '动漫'},
            {'type_id': '7', 'type_name': '纪录片'},
            {'type_id': '39', 'type_name': '短剧'},
        ]
        return {'class': classes}

    def _build_category_urls(self, tid, pg='1'):
        tid = str(tid or '1')
        pg = str(pg or '1')
        if pg == '1':
            return [
                f'{self.host}/t/{tid}/',
                f'{self.host}/list/{tid}.html',
            ]
        return [
            f'{self.host}/t/{tid}/{pg}/',
            f'{self.host}/t/{tid}/?page={pg}',
            f'{self.host}/list/{tid}-{pg}.html',
        ]

    def homeVideoContent(self):
        now = int(time.time())
        if self._home_cache and now - self._home_cache_time < 300:
            return {'list': self._home_cache}

        videos = self._parse_cards(self._txt(self.host + '/', timeout=10))

        if len(videos) < 24:
            seen = {v['vod_id'] for v in videos}
            tids = ('1', '2', '3', '4', '7', '39')

            def load_cat(tid):
                for u in self._build_category_urls(tid, '1'):
                    cards = self._parse_cards(self._txt(u, timeout=8))
                    if cards:
                        return cards
                return []

            try:
                if ThreadPoolExecutor and as_completed:
                    pool = ThreadPoolExecutor(max_workers=6)
                    futures = [pool.submit(load_cat, t) for t in tids]
                    try:
                        for fu in as_completed(futures, timeout=14):
                            for v in fu.result() or []:
                                vid = v.get('vod_id')
                                if vid and vid not in seen:
                                    seen.add(vid)
                                    videos.append(v)
                                if len(videos) >= 72:
                                    break
                            if len(videos) >= 72:
                                break
                    finally:
                        try:
                            pool.shutdown(wait=False)
                        except Exception:
                            pass
                else:
                    for t in tids:
                        for v in load_cat(t):
                            vid = v.get('vod_id')
                            if vid and vid not in seen:
                                seen.add(vid)
                                videos.append(v)
                            if len(videos) >= 72:
                                break
            except Exception:
                pass

        if videos:
            self._home_cache = videos[:72]
            self._home_cache_time = now
        return {'list': videos[:72]}

    # ---------- 列表解析 ----------
    def _parse_cards(self, html):
        if not html:
            return []
        videos, seen = [], set()

        blocks = self._RE_ARTICLE_CARD.findall(html)
        if not blocks:
            blocks = self._RE_VOD_ITEM.findall(html)
        if not blocks:
            blocks = [m[0] for m in self._RE_CARD_LINK.findall(html)]

        for block in blocks:
            if '/go/ad/' in block:
                continue
            m = self._RE_HREF_PATH.search(block)
            if not m:
                continue

            full_path = m.group(1)
            if full_path in seen:
                continue
            seen.add(full_path)

            name = (
                self._match(r'<h3[^>]+class=["\'][^"\']*home-feed-card-title[^"\']*["\'][^>]*>(.*?)</h3>', block)
                or self._match(r'alt=["\']([^"\']+)["\']', block)
                or self._match(r'<div[^>]+class=["\'][^"\']*vod-title[^"\']*["\'][^>]*>(.*?)</div>', block)
                or self._match(r'<span[^>]+class=["\'][^"\']*hot-name[^"\']*["\'][^>]*>(.*?)</span>', block)
            )
            if not name or '广告' in name:
                continue

            pic = self._extract_pic(block, prefer_poster=False)

            remarks = (
                self._match(r'<span[^>]+class=["\'][^"\']*home-feed-card-status[^"\']*["\'][^>]*>(.*?)</span>', block)
                or self._match(r'<div[^>]+class=["\'][^"\']*poster-remarks[^"\']*["\'][^>]*>(.*?)</div>', block)
                or self._match(r'<span[^>]+class=["\'][^"\']*pic-text[^"\']*["\'][^>]*>(.*?)</span>', block)
            )
            if not remarks:
                remarks = self._match(r'<p[^>]+class=["\'][^"\']*home-feed-card-meta[^"\']*["\'][^>]*>(.*?)</p>', block)

            videos.append({
                'vod_id': full_path,
                'vod_name': name,
                'vod_pic': pic,
                'vod_remarks': remarks,
            })

        return videos

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        pg_num = int(pg or 1)
        videos = []
        for url in self._build_category_urls(tid, str(pg_num)):
            html = self._txt(url, timeout=14)
            videos = self._parse_cards(html)
            if videos:
                break

        pagecount = pg_num + 1 if videos else pg_num
        limit = len(videos) or 30
        return {
            'list': videos,
            'page': pg_num,
            'pagecount': pagecount,
            'limit': limit,
            'total': pagecount * limit,
        }

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg='1'):
        key = (key or '').strip()
        if not key:
            return {'list': []}

        pg_str = str(pg or '1')
        encoded_key = quote(key)
        if pg_str == '1':
            candidates = [
                f'{self.host}/search/?wd={encoded_key}',
                f'{self.host}/search/{encoded_key}-------------.html',
            ]
        else:
            candidates = [
                f'{self.host}/search/?wd={encoded_key}&page={pg_str}',
                f'{self.host}/search/{encoded_key}-------------{pg_str}---.html',
            ]

        html = ''
        for u in candidates:
            html = self._txt(u, timeout=14)
            if html:
                break

        videos = self._parse_cards(html)
        if videos:
            return {'list': videos}

        seen = set()
        for m in re.finditer(
            r'<h3[^>]*>\s*<a[^>]+href=["\'](/(?:v|html)/[^"\']+\.html|/play/(\d+)-\d+-\d+\.html)["\'][^>]*>(.*?)</a>\s*</h3>',
            html,
            re.S,
        ):
            raw_href = m.group(1)
            play_vid = m.group(2)
            vid = f'/html/{play_vid}.html' if play_vid else raw_href
            if not vid or vid in seen:
                continue
            block = html[max(0, m.start() - 500):m.end() + 800]
            if '/go/ad/' in block:
                continue
            name = self._clean(m.group(3)) or self._match(r'alt=["\']([^"\']+)["\']', block)
            if not name:
                continue
            seen.add(vid)
            videos.append({
                'vod_id': vid,
                'vod_name': name,
                'vod_pic': self._extract_pic(block, prefer_poster=False),
                'vod_remarks': self._match(r'<span[^>]+class=["\'][^"\']*(?:pic-text|home-feed-card-status)[^"\']*["\'][^>]*>(.*?)</span>', block),
            })

        return {'list': videos}

    def searchContentPage(self, key, quick, pg):
        return self.searchContent(key, quick, pg)

    # ---------- 详情 ----------
    def detailContent(self, ids):
        raw_id = ids[0] if isinstance(ids, list) else ids
        raw_id = str(raw_id or '').strip()
        if not raw_id:
            return {'list': []}

        if raw_id.startswith('/'):
            detail_path = raw_id
        elif raw_id.startswith('http'):
            detail_path = '/' + raw_id.split('/', 3)[-1]
        elif '-' in raw_id:
            detail_path = f'/v/{raw_id}.html' if not raw_id.endswith('.html') else f'/v/{raw_id}'
        else:
            num_id = re.sub(r'\D', '', raw_id)
            detail_path = f'/v/{num_id}-v.html'

        num_match = re.search(r'(\d+)', detail_path)
        vid = num_match.group(1) if num_match else raw_id

        detail_url = self.host + detail_path
        html = self._txt(detail_url, timeout=15)
        if not html and detail_path.startswith('/v/'):
            alt_path = f'/html/{vid}.html'
            html = self._txt(self.host + alt_path, timeout=15)
            if html:
                detail_url = self.host + alt_path

        name = (
            self._match(r'<h1[^>]*>(.*?)</h1>', html)
            or self._match(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', html)
        )
        if ' - ' in name:
            name = name.split(' - ')[0].strip()

        pic = self._match(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html)
        if not pic or 'share-card.png' in pic or pic.startswith('data:'):
            pic = self._extract_pic(html, prefer_poster=True)

        sub = self._match(r'<div[^>]+class=["\'][^"\']*(?:knowledge-sub|home-feed-card-meta)[^"\']*["\'][^>]*>(.*?)</div>', html)
        parts = [x.strip() for x in re.split(r'[·/]', sub) if x.strip()]
        type_name = parts[0] if len(parts) > 0 else ''
        year = parts[1] if len(parts) > 1 else ''
        area = parts[2] if len(parts) > 2 else ''
        lang = parts[3] if len(parts) > 3 else ''
        remarks = parts[4] if len(parts) > 4 else ''

        director = self._match(r'<b>\s*导演\s*</b>\s*<span>(.*?)</span>', html)
        actor = self._match(r'<b>\s*主演\s*</b>\s*<span>(.*?)</span>', html)
        content = ''
        if name:
            content = self._match(r'<h2>\s*%s剧情介绍\s*</h2>\s*<p[^>]*>(.*?)</p>' % re.escape(name), html)
        if not content:
            content = self._match(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']', html)

        direct_m3u8 = self._extract_m3u8_from_html(html)

        first_play = (
            self._match(r'href=["\'](/(?:play|p)/%s-\d+-\d+\.html)["\']' % vid, html)
            or f'/play/{vid}-1-1.html'
        )
        play_html = self._txt(self.host + first_play, referer=detail_url, timeout=15) or html

        sources = []
        source_links = re.findall(
            r'<a[^>]+class=["\'][^"\']*source-flat[^"\']*["\'][^>]+href=["\'](/(?:play|p)/%s-(\d+)-\d+\.html)["\'][^>]*>(.*?)</a>' % vid,
            play_html,
            re.S,
        )
        if not source_links:
            source_links = re.findall(
                r'<a[^>]+href=["\'](/(?:play|p)/%s-(\d+)-\d+\.html)["\'][^>]*>(.*?)</a>' % vid,
                play_html,
                re.S,
            )

        for _, sid, title in source_links:
            title = self._clean(title)
            if not title or '第' in title or title in ('正片', 'HD') or title.isdigit():
                continue
            if not (('线路' in title) or ('高清' in title) or ('4K' in title.upper())):
                continue
            if (sid, title) not in sources:
                sources.append((sid, title))

        def source_rank(item):
            sname = item[1]
            if '4K' in sname or '高清' in sname:
                return 0
            if '①' in sname or '1' in sname:
                return 1
            if '②' in sname or '2' in sname:
                return 2
            if '⑨' in sname or '9' in sname:
                return 9
            return 5

        sources.sort(key=source_rank)

        eps = []
        for _, nid_text, title in re.findall(
            r'<a[^>]+href=["\'](/(?:play|p)/%s-\d+-(\d+)\.html)["\'][^>]*>(.*?)</a>' % vid,
            play_html,
            re.S,
        ):
            title = self._clean(title)
            if not title or ('线路' in title) or ('高清' in title) or ('4K' in title.upper()):
                continue
            if not (('第' in title) or title.isdigit() or title in ('正片', 'HD')):
                continue
            nid = int(nid_text)
            if title.isdigit():
                title = f'第{title}集'
            item = (nid, title)
            if item not in eps:
                eps.append(item)
        eps.sort(key=lambda x: x[0])

        if not sources:
            sources = [('1', '默认')]
        if not eps:
            eps = [(1, '正片')]

        play_from = [sname for _, sname in sources]
        play_urls = []
        for sid, _ in sources:
            ep_items = []
            for nid, title in eps:
                ep_flag = f'{vid}-{sid}-{nid}'
                if direct_m3u8 and sid == sources[0][0] and nid == eps[0][0]:
                    ep_flag = f'{ep_flag}@@@{direct_m3u8}'
                ep_items.append(f'{title}${ep_flag}')
            play_urls.append('#'.join(ep_items))

        return {
            'list': [{
                'vod_id': raw_id,
                'vod_name': name,
                'vod_pic': self._url(pic),
                'type_name': type_name,
                'vod_year': year,
                'vod_area': area,
                'vod_lang': lang,
                'vod_remarks': remarks,
                'vod_actor': actor,
                'vod_director': director,
                'vod_content': content,
                'vod_play_from': '$$$'.join(play_from),
                'vod_play_url': '$$$'.join(play_urls),
            }]
        }

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags):
        raw_play = str(id or '').strip()
        default_header = {
            'User-Agent': self.header['User-Agent'],
            'Referer': self.host + '/',
        }
        if raw_play == '__NO_DIRECT__':
            return {'parse': 0, 'playUrl': '', 'url': '', 'header': default_header}

        embedded_media = ''
        if '@@@' in raw_play:
            play_id, embedded_media = raw_play.split('@@@', 1)
        else:
            play_id = raw_play

        if self._is_direct_media(play_id):
            media_url = self._resolve_m3u8_child(play_id, referer=self.host + '/') if '.m3u8' in play_id.lower() else play_id
            return {
                'parse': 0,
                'playUrl': '',
                'url': media_url,
                'header': default_header,
                'format': 'application/x-mpegURL' if '.m3u8' in media_url.lower() else '',
                'contentType': 'application/x-mpegURL' if '.m3u8' in media_url.lower() else '',
            }

        if play_id.startswith('/'):
            path = play_id
        elif play_id.startswith(('play/', 'p/')):
            path = '/' + play_id
        else:
            path = f'/play/{play_id}.html'
        if not path.endswith('.html'):
            path += '.html'

        play_url = self.host + path
        html = self._txt(play_url, referer=self.host + '/', timeout=15)
        data = self._json_player(html)
        url = self._decode_play_url(data)

        if not self._is_direct_media(url):
            found_m3u8 = self._extract_m3u8_from_html(html) or embedded_media
            if found_m3u8:
                url = found_m3u8

        parse = 0
        if url and not self._is_direct_media(url):
            resolved = self._resolve_sniff_to_media(url)
            if resolved:
                url = resolved
            else:
                parse = 1
        if url and '.m3u8' in url.lower():
            url = self._resolve_m3u8_child(url, referer=play_url)

        final_url = url or play_url
        is_m3u8 = '.m3u8' in final_url.lower()
        return {
            'parse': parse,
            'playUrl': '',
            'url': final_url,
            'header': default_header,
            'format': 'application/x-mpegURL' if is_m3u8 else '',
            'contentType': 'application/x-mpegURL' if is_m3u8 else '',
        }

    def localProxy(self, params):
        return [404, 'text/plain', {}, b'not found']

# coding=utf-8
# =============================================================================
# 面包網（v.aiwule.com）四壳 Python Spider（本機快取 / 中轉優先版）
# =============================================================================

import base64
import gzip
import hashlib
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlencode, urlsplit

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as _BaseSpider
    _HAS_BASE = True
except Exception:
    try:
        from base.spider import BaseSpider as _BaseSpider
        _HAS_BASE = True
    except Exception:
        _HAS_BASE = False

        class _BaseSpider:
            pass


HOST = 'https://v.aiwule.com'
HOME = HOST

UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36')

PAGE_SIZE = 24
DEFAULT_CACHE_TTL = 1800  # 本機快取預設 30 分鐘

CLASSES = [
    ('new', '最新上架', '/'),
    ('20', '电影', '/vodtype/20.html'),
    ('21', '电视剧', '/vodtype/21.html'),
    ('23', '动漫', '/vodtype/23.html'),
    ('22', '综艺', '/vodtype/22.html'),
    ('47', '短剧', '/vodtype/47.html'),
    ('label_new', '最近更新', '/label/new.html'),
    ('label_ranking', '排行榜', '/label/ranking.html'),
]

_MINOR_KEYWORDS = (
    '未成年', '稚子', '幼童', '儿童', '兒童', '幼女', '萝莉', '小學生', '小学生',
    '中學生', '中学生', '國中', '国中',
    'loli', 'lolita', 'teen', 'schoolgirl', 'child', 'underage', 'shota',
)

_PROXY_CONFIG_PATHS = (
    os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'proxy_config.json'),
    os.path.expanduser('~/.deepseek/skills/zaka-video-site-build/assets/proxy_config.json'),
    os.path.expanduser('~/.super_doubao/super-doubao-runtime/workspace/.user_skills/tvbox-dev/assets/proxy_config.json'),
)
_DEFAULT_PROXY_FALLBACK = 'https://gotv-proxy.wayke-yu.workers.dev'

_pic_proxy_port = None
_proxy_lock = threading.Lock()
_pic_cache = {}


def _load_default_proxy():
    for path in _PROXY_CONFIG_PATHS:
        try:
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                proxy = (data.get('default_proxy') or '').strip()
                if proxy:
                    return proxy
        except Exception:
            continue
    return _DEFAULT_PROXY_FALLBACK


def desensitize(text):
    if text is None:
        return ''
    return str(text)


def _is_minor_content(text):
    if not text:
        return False
    low = str(text).lower()
    for kw in _MINOR_KEYWORDS:
        if kw.lower() in low:
            return True
    return False


def _sanitize_classes(classes):
    out = []
    for c in classes or []:
        name = desensitize(c.get('type_name') or '')
        if not name or _is_minor_content(name):
            continue
        out.append({'type_id': str(c.get('type_id')), 'type_name': name})
    return out


def _sanitize_list(items):
    out = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        name = desensitize(it.get('vod_name') or '')
        if not name or _is_minor_content(name):
            continue
        it = dict(it)
        it['vod_name'] = name
        out.append(it)
    return out


def _sanitize_vod(vod):
    if not isinstance(vod, dict):
        return None
    name = desensitize(vod.get('vod_name') or '')
    if not name or _is_minor_content(name):
        return None
    vod = dict(vod)
    vod['vod_name'] = name
    for k in ('vod_content', 'vod_actor', 'vod_director', 'vod_area'):
        if k in vod:
            vod[k] = desensitize(vod[k] or '')
    return vod


def _b64e(text):
    try:
        return base64.urlsafe_b64encode(str(text).encode('utf-8')).decode('ascii')
    except Exception:
        return ''


def _b64d(text):
    try:
        pad = '=' * (-len(text) % 4)
        return base64.urlsafe_b64decode(str(text) + pad).decode('utf-8', 'ignore')
    except Exception:
        return ''


def _mime(data):
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if data[:2] == b'\xff\xd8':
        return 'image/jpeg'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return 'image/gif'
    if data[:4] == b'RIFF':
        return 'image/webp'
    return 'application/octet-stream'


class _LocalProxyHandler(BaseHTTPRequestHandler):
    spider = None

    def log_message(self, *a):
        pass

    def do_GET(self):
        parsed = urlsplit(self.path)
        target_url = ''
        for kv in parsed.query.split('&'):
            if kv.startswith('url='):
                target_url = unquote(kv[4:])
                break

        if not target_url:
            self.send_response(400)
            self.end_headers()
            return

        data = self.spider._fetch_pic(target_url)
        if not data:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', _mime(data))
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(data)


class Spider(_BaseSpider):
    """面包網（v.aiwule.com）四壳标准接口爬虫（本機快取 / 中轉優先版）"""

    def __init__(self):
        self.session = requests.Session() if requests is not None else None
        if self.session is not None:
            self.session.headers.update({'User-Agent': UA})
        self._cache = {}
        self.rawSite = HOST
        self.siteUrl = HOST
        self.HOST = HOST
        self._use_proxy = True
        self._default_proxy = _load_default_proxy()
        self._cookie = ''
        self._ua = UA
        self._relay_url = ''
        self._cache_ttl = DEFAULT_CACHE_TTL
        self._cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.mianbao_cache')

    def getName(self):
        return '面包網'

    def init(self, extend=''):
        config = {}
        if isinstance(extend, dict):
            config = extend
        elif extend:
            try:
                config = json.loads(extend)
            except Exception:
                try:
                    import ast
                    config = ast.literal_eval(extend)
                except Exception:
                    config = {}

        raw = config.get('host') or config.get('rawSite') or HOST
        if not str(raw).startswith('http'):
            raw = 'https://' + str(raw)
        self.rawSite = str(raw).rstrip('/')

        direct = str(config.get('direct', '')).lower() in ('1', 'true', 'yes', 'on')
        ext_proxy = str(config.get('proxy') or config.get('siteUrl') or '').strip()
        if direct:
            self._use_proxy = False
            self.siteUrl = self.rawSite
        elif ext_proxy:
            self._use_proxy = True
            self.siteUrl = ext_proxy.rstrip('/')
        else:
            self._use_proxy = True
            self.siteUrl = self._default_proxy
        self.HOST = self.siteUrl

        self._cookie = str(config.get('cookie') or os.environ.get('MIANBAO_COOKIE') or '').strip()
        self._ua = str(config.get('ua') or os.environ.get('MIANBAO_UA') or UA).strip()
        self._relay_url = str(config.get('relay') or os.environ.get('MIANBAO_RELAY') or '').strip().rstrip('/')
        try:
            self._cache_ttl = int(config.get('cache_ttl') or os.environ.get('MIANBAO_CACHE_TTL') or DEFAULT_CACHE_TTL)
        except Exception:
            self._cache_ttl = DEFAULT_CACHE_TTL

        custom_dir = str(config.get('cache_dir') or os.environ.get('MIANBAO_CACHE_DIR') or '').strip()
        if custom_dir:
            self._cache_dir = custom_dir
        try:
            os.makedirs(self._cache_dir, exist_ok=True)
        except Exception:
            pass

        if self.session is not None:
            self.session.headers.update({'User-Agent': self._ua})

    # ==================== 本機快取與中轉層 ====================
    def _cache_file_path(self, path):
        key = hashlib.md5(f'{self.rawSite}{path}'.encode('utf-8')).hexdigest()
        return os.path.join(self._cache_dir, f'{key}.json')

    def _read_disk_cache(self, path, allow_expired=False):
        fpath = self._cache_file_path(path)
        try:
            if not os.path.exists(fpath):
                return ''
            with open(fpath, 'r', encoding='utf-8') as f:
                payload = json.load(f)
            ts = float(payload.get('ts') or 0)
            html = payload.get('html') or ''
            if not html or self._is_blocked(html):
                return ''
            if allow_expired or (time.time() - ts <= self._cache_ttl):
                return html
        except Exception:
            return ''
        return ''

    def save_cache(self, path, html):
        """可供外部腳本或本機工具直接寫入合法 HTML 到本機快取"""
        if not html or self._is_blocked(html):
            return False
        fpath = self._cache_file_path(path)
        try:
            os.makedirs(os.path.dirname(fpath), exist_ok=True)
            with open(fpath, 'w', encoding='utf-8') as f:
                json.dump({'ts': time.time(), 'path': path, 'html': html}, f, ensure_ascii=False)
            self._cache[path] = (time.time(), html)
            return True
        except Exception:
            return False

    def _fetch_via_relay(self, path, referer=None, timeout=25):
        """優先從本機中轉服務取回 HTML（相容回傳純 HTML 或 JSON {'html': ...}）"""
        if not self._relay_url:
            return ''
        full_url = self.rawSite + path
        qs = urlencode({'path': path, 'url': full_url, 'referer': referer or (self.rawSite + '/')})
        endpoints = [
            f'{self._relay_url}/fetch?{qs}',
            f'{self._relay_url}/html?{qs}',
            f'{self._relay_url}?{qs}',
        ]
        for ep in endpoints:
            raw_txt = self._http(ep, referer=referer, timeout=timeout)
            if not raw_txt:
                continue
            html = raw_txt.strip()
            if html.startswith('{'):
                try:
                    obj = json.loads(html)
                    html = str(obj.get('html') or obj.get('data') or obj.get('content') or '')
                except Exception:
                    pass
            if html and not self._is_blocked(html):
                return html
        return ''

    # ==================== HTTP 自適應層 ====================
    def _headers(self, referer=None):
        h = {
            'User-Agent': self._ua,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,zh-TW;q=0.8,en;q=0.7',
            'Connection': 'keep-alive',
        }
        if self._cookie:
            h['Cookie'] = self._cookie
        if referer:
            h['Referer'] = referer
        return h

    def _http(self, url, referer=None, timeout=15, raw=False, headers=None, body=None, method='GET'):
        hd = self._headers(referer)
        payload = body.encode('utf-8') if isinstance(body, str) else body
        if headers:
            hd.update(headers)
        if self.session is not None:
            try:
                r = self.session.request(method, url, headers=hd, data=payload,
                                         timeout=timeout, verify=False)
                if not raw:
                    r.encoding = 'utf-8'
                return r.content if raw else r.text
            except Exception:
                return b'' if raw else ''
        try:
            req = urllib.request.Request(url, data=payload, headers=hd, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                if resp.headers.get('Content-Encoding') == 'gzip':
                    data = gzip.GzipFile(fileobj=io.BytesIO(data)).read()
            return data if raw else data.decode('utf-8', 'ignore')
        except Exception:
            return b'' if raw else ''

    def _is_blocked(self, txt):
        if not txt:
            return True
        head = txt[:6000]
        return ('Just a moment' in head) or ('cf_chl_opt' in head) or ('/voddetail/' not in txt)

    def _get_url(self, path, referer=None, timeout=20):
        ref = referer or (self.rawSite + '/')
        now = time.time()

        # 1. 記憶體快取
        hit = self._cache.get(path)
        if hit and now - hit[0] < min(180, self._cache_ttl) and not self._is_blocked(hit[1]):
            return hit[1]

        # 2. 本機磁碟快取（有效期限內）
        disk_hit = self._read_disk_cache(path, allow_expired=False)
        if disk_hit:
            self._cache[path] = (now, disk_hit)
            return disk_hit

        # 3. 本機中轉服務
        txt = self._fetch_via_relay(path, referer=ref, timeout=timeout)

        # 4. 直連 / Worker 反代備援
        if self._is_blocked(txt):
            txt = self._http(self.rawSite + path, referer=ref, timeout=timeout)
        if self._is_blocked(txt) and self._default_proxy:
            txt2 = self._http(self._default_proxy + path, referer=ref, timeout=timeout)
            if txt2 and not self._is_blocked(txt2):
                txt = txt2
            elif txt2 and not txt:
                txt = txt2

        # 5. 成功則寫入本機快取；若仍被擋則退回過期本機快取保底
        if txt and not self._is_blocked(txt):
            self.save_cache(path, txt)
            return txt

        stale_hit = self._read_disk_cache(path, allow_expired=True)
        if stale_hit:
            self._cache[path] = (now, stale_hit)
            return stale_hit

        return txt

    def _start_local_proxy(self):
        global _pic_proxy_port
        with _proxy_lock:
            if _pic_proxy_port:
                return _pic_proxy_port
            _LocalProxyHandler.spider = self
            httpd = ThreadingHTTPServer(('127.0.0.1', 0), _LocalProxyHandler)
            _pic_proxy_port = httpd.server_address[1]
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            return _pic_proxy_port

    def _fetch_pic(self, url):
        if not url:
            return b''
        now = time.time()
        hit = _pic_cache.get(url)
        if hit and now - hit[0] < 600:
            return hit[1]
        data = self._http(url, referer=self.rawSite + '/', timeout=12, raw=True)
        if data:
            _pic_cache[url] = (now, data)
        return data or b''

    def _pic_url(self, url):
        if not url:
            return ''
        if url.startswith('//'):
            url = 'https:' + url
        elif url.startswith('/'):
            url = self.rawSite + url
        try:
            return 'http://127.0.0.1:{}/pic?url={}'.format(self._start_local_proxy(), quote(url, safe=''))
        except Exception:
            return url

    # ==================== 站內 HTML 精準解析 ====================
    _TITLE_TAIL = re.compile(r'\s*[-|_]\s*面包網.*$', re.S | re.I)

    def _clean_title(self, title):
        t = re.sub(r'\s+', ' ', (title or '')).strip()
        t = self._TITLE_TAIL.sub('', t)
        return t.strip(' -|_')

    def _cards(self, html):
        out = []
        if not html:
            return out

        parts = re.split(r'<li\b[^>]*?class="[^"]*?\bcol-xs-4\b[^"]*?"[^>]*>', html, flags=re.I)
        seen = set()

        for seg in parts[1:]:
            block = seg.split('</li>', 1)[0]
            hm = re.search(
                r'<a\b[^>]*?href="(?:https?://[^"]*?)?/voddetail/(\d+)\.html"',
                block,
                re.I,
            )
            if not hm:
                continue
            vid = hm.group(1)
            if vid in seen:
                continue

            pm = re.search(
                r'(?:data-original|data-src|data-background|src)="([^"]+)"',
                block,
                re.I,
            )
            pic = pm.group(1).strip() if pm else ''

            tm = re.search(
                r'<a\b[^>]*?href="(?:https?://[^"]*?)?/voddetail/\d+\.html"[^>]*?title="([^"]+)"',
                block,
                re.I,
            )
            raw_title = tm.group(1) if tm else ''
            if not raw_title:
                nm = re.search(r'<div\b[^>]*?class="[^"]*?\bname\b[^"]*?"[^>]*>(.*?)</div>', block, re.S | re.I)
                if nm:
                    raw_title = re.sub(r'<[^>]+>', ' ', nm.group(1))
            title = self._clean_title(raw_title)
            if not title:
                continue

            rm = re.search(r'<p\b[^>]*?class="[^"]*?\bitem-status\b[^"]*?"[^>]*>(.*?)</p>', block, re.S | re.I)
            remarks = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', rm.group(1))).strip() if rm else ''

            seen.add(vid)
            out.append({
                'vod_id': vid,
                'vod_name': title,
                'vod_pic': self._pic_url(pic) if pic else '',
                'vod_remarks': remarks,
            })

        if not out:
            for m in re.finditer(r'href="(?:https?://[^"]*?)?/voddetail/(\d+)\.html"([^>]*)>', html, re.I):
                vid = m.group(1)
                if vid in seen:
                    continue
                attrs = m.group(2) or ''
                start = max(0, m.start() - 400)
                end = min(len(html), m.end() + 800)
                window = html[start:end]

                pm = re.search(r'(?:data-original|data-src|data-background|src)="([^"]+)"', window, re.I)
                pic = pm.group(1).strip() if pm else ''

                tm = re.search(r'\btitle="([^"]+)"', attrs, re.I)
                raw_title = tm.group(1) if tm else ''
                if not raw_title:
                    after = html[m.end():min(len(html), m.end() + 200)]
                    txt_m = re.match(r'\s*([^<]{1,80})</a>', after, re.S)
                    if txt_m:
                        raw_title = txt_m.group(1)

                title = self._clean_title(raw_title)
                if not title:
                    continue

                seen.add(vid)
                out.append({
                    'vod_id': vid,
                    'vod_name': title,
                    'vod_pic': self._pic_url(pic) if pic else '',
                    'vod_remarks': '',
                })

        return out

    def _pagecount(self, html):
        if not html:
            return 1
        nums = [int(x) for x in re.findall(r'/vodshow/\d+---(\d+)\.html', html)]
        if not nums:
            nums = [int(x) for x in re.findall(r'/vodtype/\d+-(\d+)\.html', html)]
        if not nums:
            nums = [int(x) for x in re.findall(r'/page/(\d+)(?:\.html)?', html)]
        if not nums:
            nums = [int(x) for x in re.findall(r'[?&]page=(\d+)', html)]
        return max(nums) if nums else 1

    # ==================== 13 個標準四壳接口 ====================
    def homeContent(self, filter):
        classes = [{'type_id': cid, 'type_name': name} for cid, name, _p in CLASSES]
        return {'class': _sanitize_classes(classes), 'filters': {}}

    def homeVideoContent(self):
        html = self._get_url('/')
        items = self._cards(html)
        if not items:
            snippet = re.sub(r'\s+', ' ', (html or '')[:120]).strip()
            items = [{
                'vod_id': '0',
                'vod_name': f'[诊断] relay={self._relay_url or "无"} cache={self._cache_dir} len={len(html or "")} | {snippet or "空响应"}',
                'vod_pic': '',
                'vod_remarks': '本機快取/中轉',
            }]
        return {'list': _sanitize_list(items)}

    def categoryContent(self, tid, pg=1, filter=False, extend=''):
        p = int(pg) if pg else 1
        tid_str = str(tid)

        if tid_str == 'new':
            html = self._get_url('/')
            items = self._cards(html)
            pagecount = 1
        elif tid_str == 'label_new':
            path = '/label/new.html' if p <= 1 else f'/label/new/page/{p}.html'
            html = self._get_url(path)
            items = self._cards(html)
            pagecount = self._pagecount(html)
        elif tid_str == 'label_ranking':
            html = self._get_url('/label/ranking.html')
            items = self._cards(html)
            pagecount = 1
        else:
            candidates = (
                [f'/vodtype/{tid_str}.html', f'/vodshow/{tid_str}-----------.html']
                if p <= 1
                else [f'/vodshow/{tid_str}---{p}.html', f'/vodtype/{tid_str}-{p}.html']
            )
            html = ''
            items = []
            for path in candidates:
                cur_html = self._get_url(path)
                cur_items = self._cards(cur_html)
                if cur_html and not html:
                    html = cur_html
                if cur_items:
                    items = cur_items
                    html = cur_html
                    break
            pagecount = self._pagecount(html)

        if not items:
            snippet = re.sub(r'\s+', ' ', (html or '')[:120]).strip()
            items = [{
                'vod_id': '0',
                'vod_name': f'[诊断 tid={tid_str}] relay={self._relay_url or "无"} len={len(html or "")} | {snippet or "空响应"}',
                'vod_pic': '',
                'vod_remarks': '诊断卡',
            }]

        return {
            'page': p,
            'pagecount': pagecount,
            'limit': PAGE_SIZE,
            'total': len(items),
            'list': _sanitize_list(items),
        }

    def detailContent(self, ids):
        id_list = list(ids) if isinstance(ids, (list, tuple)) else [ids]
        result_list = []
        for source_id in id_list:
            vid = str(source_id).strip()
            if not re.match(r'^\d+$', vid) or vid == '0':
                vid = _b64d(vid)
            if not re.match(r'^\d+$', vid or '') or vid == '0':
                continue
            vod = self._detail(vid)
            cleaned = _sanitize_vod(vod) if vod else None
            if cleaned is not None:
                result_list.append(cleaned)
        return {'list': result_list}

    def _detail(self, vid):
        detail_path = f'/voddetail/{vid}.html'
        html = self._get_url(detail_path)
        if not html:
            return None

        title = ''
        for pat in (
            r'<meta[^>]*property="og:title"[^>]*content="([^"]*)"',
            r'<h1[^>]*>(.*?)</h1>',
            r'<title>(.*?)</title>',
        ):
            tm = re.search(pat, html, re.S | re.I)
            if tm:
                title = self._clean_title(re.sub(r'<[^>]+>', '', tm.group(1)))
                if title:
                    break
        if not title:
            title = f'影片 {vid}'

        pic = ''
        pm = re.search(r'<meta[^>]*property="og:image"[^>]*content="([^"]*)"', html, re.I)
        if not pm:
            pm = re.search(r'(?:data-original|data-src)="([^"]*?/upload/vod/[^"]+)"', html, re.I)
        if pm:
            pic = self._pic_url(pm.group(1))

        actor = ''
        am = re.search(r'主演[：:]\s*([^<\n]+)', html)
        if am:
            actor = re.sub(r'\s+', '', am.group(1)).strip()

        vclass = ''
        cm = re.search(r'类型[：:]\s*([^<\n]+)', html)
        if cm:
            vclass = re.sub(r'\s+', '', cm.group(1)).strip()

        desc = ''
        dm = re.search(r'<meta[^>]*name="description"[^>]*content="([^"]*)"', html, re.I)
        if dm:
            desc = dm.group(1).strip()

        play_path = f'/vodplay/{vid}-1-1.html'
        pm_link = re.search(r'href="((?:https?://[^"]*?)?/vodplay/\d+-\d+-\d+\.html)"', html, re.I)
        if pm_link:
            play_path = urlsplit(pm_link.group(1)).path

        play_html = self._get_url(play_path, referer=self.rawSite + detail_path) or html

        play_urls = []
        p_match = re.search(r'var\s+player_aaaa\s*=\s*(\{.*?\})\s*</script>', play_html, re.S)
        if p_match:
            try:
                pdata = json.loads(p_match.group(1))
                if not actor and isinstance(pdata.get('vod_data'), dict):
                    actor = pdata['vod_data'].get('vod_actor') or ''
                    if not vclass:
                        vclass = pdata['vod_data'].get('vod_class') or ''
                stream_url = str(pdata.get('url') or '').replace('\\/', '/').strip()
                if stream_url:
                    from_name = str(pdata.get('from') or '线路1').strip() or '线路1'
                    play_urls.append(f'{from_name}${stream_url}')
            except Exception:
                pass

        if not play_urls:
            found = re.findall(r'["\'](https?://[^"\']+?\.(?:m3u8|mp4)[^"\']*)["\']', play_html, re.I)
            seen_u = set()
            for u in found:
                clean_u = u.replace('\\/', '/')
                if clean_u not in seen_u:
                    seen_u.add(clean_u)
                    play_urls.append(f'线路{len(play_urls) + 1}${clean_u}')

        if not play_urls:
            play_urls.append(f'网页播放${self.rawSite}{play_path}')

        return {
            'vod_id': str(vid),
            'vod_name': title,
            'vod_pic': pic,
            'vod_remarks': vclass,
            'vod_actor': actor,
            'vod_content': desc,
            'vod_play_from': '面包網',
            'vod_play_url': '#'.join(play_urls),
        }

    def searchContent(self, key, quick=False, pg=1):
        p = int(pg) if pg else 1
        kw = str(key or '').strip()
        if not kw:
            return {'list': []}
        enc_kw = quote(kw, safe='')
        path = f'/vodsearch/{enc_kw}----------{p}---.html' if p > 1 else f'/vodsearch/{enc_kw}-------------.html'
        html = self._get_url(path)
        items = self._cards(html)
        return {
            'page': p,
            'pagecount': self._pagecount(html),
            'limit': PAGE_SIZE,
            'total': len(items),
            'list': _sanitize_list(items),
        }

    def playerContent(self, flag, id, vipFlags=None):
        url = str(id or '').strip()
        headers = {
            'User-Agent': self._ua,
            'Referer': self.rawSite + '/',
            'Origin': self.rawSite,
        }
        if '.m3u8' in url or '.mp4' in url:
            return {
                'parse': 0,
                'playUrl': '',
                'url': url,
                'header': json.dumps(headers),
            }
        return {
            'parse': 1,
            'playUrl': '',
            'url': url,
            'header': json.dumps(headers),
        }

    def localProxy(self, param):
        url = param.get('url', '')
        if not url:
            return [404, 'text/plain', b'']
        data = self._fetch_pic(url)
        return [200, _mime(data), data] if data else [404, 'text/plain', b'']

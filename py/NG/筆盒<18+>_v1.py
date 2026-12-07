# coding=utf-8
# =============================================================================
# 筆盒<18+>（bh7668.top）四壳 Python Spider
# -----------------------------------------------------------------------------
# 入口网址：https://bh7668.top/home
# 站点根域：https://bh7668.top
# 说明：已按实际 DOM 分类标签（/search?name=...）更新 CLASSES 结构；
#       若后端返回 AES-128-CBC:hex 密文，需补充对应 API 路由与 Key/IV 解密。
# =============================================================================

import base64
import gzip
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urljoin, urlsplit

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


# ============================== 站点常量 ==============================
ENTRY_URL = 'https://bh7668.top/home'
HOST = 'https://bh7668.top'
HOME = ENTRY_URL

UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36')

PAGE_SIZE = 24

# 一级分类（对应页面横排标签 /search?name=...）
CLASSES = [
    ('黑丝', '黑丝', '/search?name=%E9%BB%91%E4%B8%9D'),
    ('户外', '户外', '/search?name=%E6%88%B7%E5%A4%96'),
]

# 单页、无翻页的分类
NO_PAGING = ()

# 子分类筛选器
SUB_CLASSES = {}

# 未成年内容关键词（命中即整条目剔除，最高优先级）
_MINOR_KEYWORDS = (
    '未成年', '稚子', '幼童', '儿童', '兒童', '幼女', '萝莉', '小學生', '小学生',
    '中學生', '中学生', '國中', '国中',
    'loli', 'lolita', 'teen', 'schoolgirl', 'child', 'underage', 'shota',
)

# 默认反代配置（应对 Cloudflare 盾）
_PROXY_CONFIG_PATHS = (
    os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'proxy_config.json'),
    os.path.expanduser('~/.deepseek/skills/zaka-video-site-build/assets/proxy_config.json'),
    os.path.expanduser('~/.super_doubao/super-doubao-runtime/workspace/.user_skills/tvbox-dev/assets/proxy_config.json'),
)
_DEFAULT_PROXY_FALLBACK = 'https://xsz-shared-proxy.97471201.workers.dev'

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


# ============================== 过滤与编解码 ==============================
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


# ============================== 本地代理（图片防盗链） ==============================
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

        if parsed.path == '/m3u8':
            m3u8_text = self.spider._fetch_and_clean_m3u8(target_url)
            if not m3u8_text:
                self.send_response(404)
                self.end_headers()
                return
            raw_bytes = m3u8_text.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/vnd.apple.mpegurl; charset=utf-8')
            self.send_header('Content-Length', str(len(raw_bytes)))
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(raw_bytes)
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
    """笔盒<18+>（bh7668.top/home）四壳标准接口爬虫"""

    def __init__(self):
        self.session = requests.Session() if requests is not None else None
        if self.session is not None:
            self.session.headers.update({'User-Agent': UA})
        self._cache = {}
        self.rawSite = HOST
        self.siteUrl = HOST
        self.HOST = HOST
        self.homePath = '/home'
        self._use_proxy = True
        self._default_proxy = _load_default_proxy()

    def getName(self):
        return '笔盒<18+>'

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
        parsed = urlsplit(str(raw).strip())
        scheme = parsed.scheme or 'https'
        netloc = parsed.netloc or parsed.path.split('/')[0]
        self.rawSite = f'{scheme}://{netloc}'.rstrip('/')
        self.homePath = parsed.path if parsed.path and parsed.path != '/' else '/home'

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

    # ==================== HTTP 自适应层 ====================
    def _headers(self, referer=None):
        h = {
            'User-Agent': UA,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,zh-TW;q=0.8,en;q=0.7',
            'Connection': 'keep-alive',
        }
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
                    r.encoding = r.apparent_encoding or 'utf-8'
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
        return (not txt) or ('Just a moment' in txt[:3000]) or ('cf_chl_opt' in txt[:6000])

    def _get_url(self, path, referer=None, timeout=20):
        """直连 -> 反代双通道获取响应内容"""
        if not path.startswith('/'):
            path = '/' + path
        ref = referer or (self.rawSite + self.homePath)
        now = time.time()
        hit = self._cache.get(path)
        if hit and now - hit[0] < 180:
            return hit[1]

        txt = self._http(self.rawSite + path, referer=ref, timeout=timeout)
        if self._is_blocked(txt) and self._default_proxy:
            txt2 = self._http(self._default_proxy + path, referer=ref, timeout=timeout)
            if not self._is_blocked(txt2):
                txt = txt2
        if txt:
            self._cache[path] = (now, txt)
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
        data = self._http(url, referer=self.rawSite + self.homePath, timeout=12, raw=True)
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

    def _m3u8_proxy_url(self, url):
        try:
            return 'http://127.0.0.1:{}/m3u8?url={}'.format(self._start_local_proxy(), quote(url, safe=''))
        except Exception:
            return url

    # ==================== 站内解析 ====================
    _TITLE_TAIL = re.compile(r'\s*[-|_]\s*(?:笔盒|BH7668|XXAVS|湿乐园).*$', re.S | re.I)

    def _clean_title(self, title):
        t = re.sub(r'<[^>]+>', '', title or '')
        t = re.sub(r'\s+', ' ', t).strip()
        t = self._TITLE_TAIL.sub('', t)
        return t.strip(' -|_')

    def _cards(self, html):
        """解析影片卡片（SPA 壳页面通常需由对应 API 提供列表数据）"""
        out = []
        if not html:
            return out

        for m in re.finditer(r'href="([^"]*(?:detail|play|video|watch)[^"]*)"', html, re.I):
            href = m.group(1)
            idm = re.search(r'(\d{2,})', href)
            if not idm:
                continue
            vid = idm.group(1)
            out.append({
                'vod_id': vid,
                'vod_name': f'影片 {vid}',
                'vod_pic': '',
                'vod_remarks': '',
            })
        return out

    def _pagecount(self, html):
        if not html:
            return 1
        nums = [int(x) for x in re.findall(r'[?&]page=(\d+)', html)]
        return max(nums) if nums else 1

    # ==================== 13 个标准四壳接口 ====================
    def homeContent(self, filter):
        classes = [{'type_id': cid, 'type_name': name} for cid, name, _p in CLASSES]
        classes = _sanitize_classes(classes)
        filters = {}
        for tid, sub_list in SUB_CLASSES.items():
            clean_subs = [s for s in sub_list if not _is_minor_content(s['n'])]
            filters[tid] = [{'key': 'class', 'name': '分类', 'value': clean_subs}]
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        html = self._get_url(self.homePath)
        return {'list': _sanitize_list(self._cards(html))}

    def categoryContent(self, tid, pg=1, filter=False, extend=''):
        p = int(pg) if pg else 1
        kw = str(tid or '').strip()
        enc_kw = quote(kw, safe='')
        path = f'/search?name={enc_kw}&page={p}' if p > 1 else f'/search?name={enc_kw}'
        html = self._get_url(path, referer=self.rawSite + self.homePath)
        items = self._cards(html)
        return {
            'page': p,
            'pagecount': 1 if kw in NO_PAGING else self._pagecount(html),
            'limit': PAGE_SIZE,
            'total': len(items),
            'list': _sanitize_list(items),
        }

    def detailContent(self, ids):
        id_list = list(ids) if isinstance(ids, (list, tuple)) else [ids]
        result_list = []
        for source_id in id_list:
            vid = str(source_id).strip()
            if not re.match(r'^\d+$', vid):
                vid = _b64d(vid)
            if not re.match(r'^\d+$', vid or ''):
                continue
            vod = self._detail(vid)
            cleaned = _sanitize_vod(vod) if vod else None
            if cleaned is not None:
                result_list.append(cleaned)
        return {'list': result_list}

    def _detail(self, vid):
        detail_path = f'/vod/detail/id/{vid}/'
        html = self._get_url(detail_path)
        title = f'影片 {vid}'
        play_urls = [f'网页播放${self.rawSite}{detail_path}']
        if html:
            found = re.findall(r'["\'](https?://[^"\']+?\.(?:m3u8|mp4)[^"\']*)["\']', html, re.I)
            if found:
                play_urls = [f'线路{i + 1}${u.replace(chr(92) + "/", "/")}' for i, u in enumerate(found)]
        return {
            'vod_id': str(vid),
            'vod_name': title,
            'vod_pic': '',
            'vod_remarks': '',
            'vod_content': '',
            'vod_play_from': '笔盒<18+>',
            'vod_play_url': '#'.join(play_urls),
        }

    def searchContent(self, key, quick=False, pg=1):
        p = int(pg) if pg else 1
        kw = str(key or '').strip()
        if not kw:
            return {'list': []}
        enc_kw = quote(kw, safe='')
        path = f'/search?name={enc_kw}&page={p}' if p > 1 else f'/search?name={enc_kw}'
        html = self._get_url(path, referer=self.rawSite + self.homePath)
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
            'User-Agent': UA,
            'Referer': self.rawSite + self.homePath,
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
        if '.m3u8' in url or param.get('type') == 'm3u8':
            txt = self._fetch_and_clean_m3u8(url)
            return [200, 'application/vnd.apple.mpegurl', txt.encode('utf-8')]
        data = self._fetch_pic(url)
        return [200, _mime(data), data] if data else [404, 'text/plain', b'']

    # ==================== M3U8 相对路径补全与广告切片清洗 ====================
    def _is_ad_segment(self, uri):
        low = uri.lower()
        return any(k in low for k in ('/ad/', 'advert', 'guanggao', 'promo'))

    def _fetch_and_clean_m3u8(self, m3u8_url):
        raw = self._http(m3u8_url, referer=self.rawSite + self.homePath, timeout=15)
        if not raw or '#EXTM3U' not in raw:
            return raw or ''

        lines = raw.splitlines()
        out = []
        for line in lines:
            s = line.strip()
            if not s:
                continue
            if s.startswith('#EXT-X-KEY'):
                s = re.sub(
                    r'URI="([^"]+)"',
                    lambda m: f'URI="{urljoin(m3u8_url, m.group(1))}"',
                    s
                )
                out.append(s)
                continue
            if s.startswith('#'):
                out.append(s)
                continue

            abs_uri = urljoin(m3u8_url, s)
            if self._is_ad_segment(abs_uri):
                if out and out[-1].startswith('#EXTINF'):
                    out.pop()
                continue
            out.append(abs_uri)

        return '\n'.join(out)

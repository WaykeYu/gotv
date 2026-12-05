# coding=utf-8
# =============================================================================
# 湿乐园（xxavs.com）四壳 Python Spider
# -----------------------------------------------------------------------------
# 站点形态：苹果CMS v10 定制站
# 入口域名：https://xxavs.com
# 取流路线（已实测）：
#   · 列表 / 分类  —— /vod/show/id/{1|2}/page/{pg}.html
#                     子分类筛选 /vod/show/class/{子分类}/id/{1|2}/page/{pg}.html
#   · 搜索         —— /vod/search/page/{pg}/wd/{关键字}.html （首页为 /vod/search.html?wd=）
#   · 详情 / 播放  —— 请求 /vod/detail/id/{id}/ 提取基本信息后，自动请求播放页
#                     /vod/play/id/{id}/sid/1/nid/1.html 解析 var uul 或 aembed iframe
#                     直接输出原始 .m3u8 多线路地址（parse=0）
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
HOST = 'https://xxavs.com'
HOME = HOST

UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36')

PAGE_SIZE = 24

# 一级分类：(type_id, 显示名, 路径)
CLASSES = [
    ('new', '最新上架', '/'),
    ('1', '视频一区', '/vod/show/id/1.html'),
    ('2', '视频二区', '/vod/show/id/2.html'),
]

# 单页、无翻页的分类
NO_PAGING = ('new',)

# 子分类筛选器（对应 /vod/show/class/{class}/id/{tid}.html）
SUB_CLASSES = {
    '1': [
        {'n': '全部', 'v': ''},
        {'n': '中文字幕', 'v': '中文字幕'},
        {'n': '日本有码', 'v': '日本有码'},
        {'n': '日本无码', 'v': '日本无码'},
    ],
    '2': [
        {'n': '全部', 'v': ''},
        {'n': '漫剧', 'v': '漫剧'},
        {'n': '传媒', 'v': '传媒'},
        {'n': '中文字幕', 'v': '中文字幕'},
        {'n': '高清有码', 'v': '高清有码'},
    ],
}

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
    """湿乐园（xxavs.com）四壳标准接口爬虫"""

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

    def getName(self):
        return '湿乐园'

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
        return (not txt) or ('Just a moment' in txt[:3000]) or ('cf_chl_opt' in txt[:6000])

    def _get_url(self, path, referer=None, timeout=20):
        """直连 -> 反代双通道获取 HTML"""
        ref = referer or (self.rawSite + '/')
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

    def _m3u8_proxy_url(self, url):
        try:
            return 'http://127.0.0.1:{}/m3u8?url={}'.format(self._start_local_proxy(), quote(url, safe=''))
        except Exception:
            return url

    # ==================== 站内 HTML 精准解析 ====================
    _TITLE_TAIL = re.compile(r'\s*[-|_]\s*(?:XXAVS|湿乐园).*$', re.S | re.I)

    def _clean_title(self, title):
        t = re.sub(r'\s+', ' ', (title or '')).strip()
        t = self._TITLE_TAIL.sub('', t)
        return t.strip(' -|_')

    def _cards(self, html):
        """精准解析 <div class="ListPicM"> 卡片区块"""
        out = []
        if not html:
            return out

        parts = re.split(r'<div\b[^>]*?class="[^"]*?\bListPicM\b[^"]*?"[^>]*>', html, flags=re.I)
        seen = set()
        for seg in parts[1:]:
            block = seg.split('</div>', 1)[0]

            # 1. 提取影片数字 ID：href="/vod/detail/id/164435/"
            hm = re.search(r'<a\b[^>]*?href="(?:https?://[^"]*?)?/vod/detail/id/(\d+)/?"', block, re.I)
            if not hm:
                continue
            vid = hm.group(1)
            if vid in seen:
                continue

            # 2. 提取封面图：<img src="...">
            pm = re.search(r'<img\b[^>]*?(?:data-src|data-original|src)="([^"]+)"', block, re.I)
            pic = pm.group(1) if pm else ''

            # 3. 提取标题：<span class="name">...</span>
            nm = re.search(r'<span\b[^>]*?class="[^"]*?\bname\b[^"]*?"[^>]*>(.*?)</span>', block, re.S | re.I)
            raw_title = re.sub(r'<[^>]+>', ' ', nm.group(1)) if nm else ''
            if not raw_title:
                tm = re.search(r'(?:title|alt)="([^"]+)"', block, re.I)
                raw_title = tm.group(1) if tm else ''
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
        """解析苹果CMS分页最大页码：/page/123.html 或 page=123"""
        if not html:
            return 1
        nums = [int(x) for x in re.findall(r'/page/(\d+)(?:\.html)?', html)]
        if not nums:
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
        html = self._get_url('/')
        return {'list': _sanitize_list(self._cards(html))}

    def categoryContent(self, tid, pg=1, filter=False, extend=''):
        p = int(pg) if pg else 1
        ext = extend if isinstance(extend, dict) else {}
        sub_cls = str(ext.get('class') or '').strip()
        tid_str = str(tid)

        if tid_str == 'new' and not sub_cls:
            path = '/'
        else:
            real_tid = tid_str if tid_str in ('1', '2') else '1'
            if sub_cls:
                enc_cls = quote(sub_cls, safe='')
                if p > 1:
                    path = f'/vod/show/class/{enc_cls}/id/{real_tid}/page/{p}.html'
                else:
                    path = f'/vod/show/class/{enc_cls}/id/{real_tid}.html'
            else:
                if p > 1:
                    path = f'/vod/show/id/{real_tid}/page/{p}.html'
                else:
                    path = f'/vod/show/id/{real_tid}.html'

        html = self._get_url(path)
        items = self._cards(html)
        pagecount = 1 if (tid_str in NO_PAGING and not sub_cls) else self._pagecount(html)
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
        if not html:
            return None

        # 1. 提取标题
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

        # 2. 提取封面
        pic = ''
        pm = re.search(r'<meta[^>]*property="og:image"[^>]*content="([^"]*)"', html, re.I)
        if not pm:
            pm = re.search(r'<img\b[^>]*?src="([^"]*?/upload/vod/[^"]+)"', html, re.I)
        if pm:
            pic = self._pic_url(pm.group(1))

        # 3. 确定播放页路径（优先从详情页提取 /vod/play/... 链接，否则按苹果CMS标准拼接）
        play_path = f'/vod/play/id/{vid}/sid/1/nid/1.html'
        pm_link = re.search(r'href="((?:https?://[^"]*?)?/vod/play/id/\d+/[^"]+)"', html, re.I)
        if pm_link:
            play_path = urlsplit(pm_link.group(1)).path

        # 请求播放页获取真实取流脚本
        play_html = self._get_url(play_path, referer=self.rawSite + detail_path) or html

        play_urls = []

        # 方式 A：匹配 var uul = 'https://...m3u8###https://...m3u8'
        um = re.search(r"var\s+uul\s*=\s*['\"]([^'\"]+)['\"]", play_html)
        if um:
            raw_uul = um.group(1).replace('\\/', '/')
            raw_uul = re.sub(r'm3u8文件$', '', raw_uul)
            parts = [u.strip() for u in raw_uul.split('###') if u.strip().startswith('http')]
            for idx, stream_url in enumerate(parts, 1):
                play_urls.append(f'线路{idx}${stream_url}')

        # 方式 B：匹配 <iframe id="aembed" src="...mp4play.php?url=https://...m3u8">
        if not play_urls:
            im = re.search(r'mp4play\.php\?url=(https?://[^"\'&\s<>]+)', play_html, re.I)
            if im:
                raw_uul = unquote(im.group(1)).replace('\\/', '/')
                parts = [u.strip() for u in raw_uul.split('###') if u.strip().startswith('http')]
                for idx, stream_url in enumerate(parts, 1):
                    play_urls.append(f'线路{idx}${stream_url}')

        # 方式 C：兜底直接提取页面内所有 .m3u8 链接
        if not play_urls:
            found = re.findall(r'["\'](https?://[^"\']+?\.m3u8[^"\']*)["\']', play_html, re.I)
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
            'vod_remarks': '',
            'vod_content': '',
            'vod_play_from': '湿乐园',
            'vod_play_url': '#'.join(play_urls),
        }

    def searchContent(self, key, quick=False, pg=1):
        p = int(pg) if pg else 1
        kw = str(key or '').strip()
        if not kw:
            return {'list': []}
        enc_kw = quote(kw, safe='')
        if p > 1:
            path = f'/vod/search/page/{p}/wd/{enc_kw}.html'
        else:
            path = f'/vod/search.html?wd={enc_kw}'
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
            'User-Agent': UA,
            'Referer': self.rawSite + '/',
            'Origin': self.rawSite,
        }
        # 直接将原始 m3u8/mp4 交给播放器内核播放，不经过本地代理中转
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
        raw = self._http(m3u8_url, referer=self.rawSite + '/', timeout=15)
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

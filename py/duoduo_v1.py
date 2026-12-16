# -*- coding: utf-8 -*-
import sys
import time
import json
import hashlib
import ssl
import urllib.request
from urllib.parse import quote

try:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
except Exception:
    requests = None

sys.path.append('..')
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider:
        pass

HOSTS = [
    'https://323433ssdfd.top',
    'https://duoduosdf12223234334.top',
    'https://xds2435u23422342342u.top',
    'https://dduotv01.top',
]
DEFAULT_HOST = HOSTS[0]
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36'
F = 'WF-2c064bc5b3400788f31b848849bc3a60f835423ba2dfe69d7ea93974c216e4f2'
SK = 'WEB-50a8e9c84a1dc05669a692ded99a2dac46527229e607a7be15db88dbc59059d1'
APP_ID = 'com.web.player'
WEB_SIGN = 'ddtvf65f3a83d6d9ad6f'
X_CLIENT = '8f3d2a1c7b6e5d4c9a0b1f2e3d4c5b6a'
NONCE = '0' * 32

CATEGORIES = [
    {'type_id': '1', 'type_name': '电影'},
    {'type_id': '2', 'type_name': '剧集'},
    {'type_id': '3', 'type_name': '动漫'},
    {'type_id': '4', 'type_name': '综艺'},
]


def _encode_varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _encode_field(field_num: int, wire_type: int, payload: bytes) -> bytes:
    tag = _encode_varint((field_num << 3) | wire_type)
    if wire_type == 2:
        return tag + _encode_varint(len(payload)) + payload
    return tag + payload


def _build_player_pb(url: str, vf: str, ts: int) -> bytes:
    raw_sig = f'finger={F}&id={APP_ID}&nonce={NONCE}&sk={SK}&time={ts}&v=1'
    sig = hashlib.sha256(raw_sig.encode('utf-8')).hexdigest().upper()

    chunks = [
        _encode_field(1, 2, url.encode('utf-8')),
        _encode_field(2, 2, vf.encode('utf-8')),
        _encode_field(3, 0, _encode_varint(ts)),
        _encode_field(4, 2, NONCE.encode('ascii')),
        _encode_field(5, 2, sig.encode('ascii')),
        _encode_field(6, 2, APP_ID.encode('ascii')),
        _encode_field(7, 0, _encode_varint(1)),
    ]
    return b''.join(chunks)


def _read_varint(buf: bytes, idx: int):
    val = 0
    shift = 0
    n = len(buf)
    while idx < n:
        b = buf[idx]
        idx += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, idx
        shift += 7
        if shift > 63:
            raise ValueError('Varint overflow')
    raise ValueError('Truncated varint')


def _parse_player_pb(buf: bytes) -> dict:
    if not buf:
        return {}
    idx = 0
    total_len = len(buf)
    fields = {}
    while idx < total_len:
        tag, idx = _read_varint(buf, idx)
        field_num = tag >> 3
        wire_type = tag & 0x07
        if wire_type == 0:
            val, idx = _read_varint(buf, idx)
            fields[field_num] = val
        elif wire_type == 2:
            ln, idx = _read_varint(buf, idx)
            if idx + ln > total_len:
                break
            fields[field_num] = buf[idx:idx + ln].decode('utf-8', errors='replace')
            idx += ln
        elif wire_type == 5:
            if idx + 4 > total_len:
                break
            idx += 4
        elif wire_type == 1:
            if idx + 8 > total_len:
                break
            idx += 8
        else:
            break
    return fields


class Spider(BaseSpider):
    def __init__(self):
        super().__init__()
        self.base_headers = {
            'web-sign': WEB_SIGN,
            'X-Client': X_CLIENT,
            'User-Agent': UA,
        }
        self._host = DEFAULT_HOST
        self._cat_map = {str(c['type_id']): c['type_name'] for c in CATEGORIES}
        self._session = self._create_session()
        self._ssl_ctx = self._create_ssl_context()

    def _create_session(self):
        if not requests:
            return None
        sess = requests.Session()
        retry = Retry(total=0, connect=0, read=0)
        adapter = HTTPAdapter(pool_connections=8, pool_maxsize=16, max_retries=retry)
        sess.mount('http://', adapter)
        sess.mount('https://', adapter)
        return sess

    def _create_ssl_context(self):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx

    def init(self, extend=""):
        self.destroy()
        self.__init__()

    def _candidate_hosts(self):
        return [self._host] + [h for h in HOSTS if h != self._host]

    def _fetch_once(self, url: str, params=None, headers=None, data=None, method='GET', timeout=6) -> bytes:
        hdrs = headers or self.base_headers
        if self._session is not None:
            try:
                if method.upper() == 'POST':
                    resp = self._session.post(url, params=params, headers=hdrs, data=data, timeout=timeout, verify=False)
                else:
                    resp = self._session.get(url, params=params, headers=hdrs, timeout=timeout, verify=False)
                if resp.status_code == 200 and resp.content:
                    return resp.content
            except Exception:
                pass

        try:
            target_url = url
            if params:
                qs = '&'.join(f'{quote(str(k))}={quote(str(v))}' for k, v in params.items() if v is not None)
                if qs:
                    target_url += ('&' if '?' in target_url else '?') + qs
            req = urllib.request.Request(target_url, data=data, headers=hdrs, method=method.upper())
            with urllib.request.urlopen(req, timeout=timeout, context=self._ssl_ctx) as resp:
                if getattr(resp, 'status', 200) == 200:
                    return resp.read() or b''
        except Exception:
            pass
        return b''

    def _fetch_with_failover(self, path: str, params=None, headers=None, data=None, method='GET') -> bytes:
        for host in self._candidate_hosts():
            content = self._fetch_once(host + path, params=params, headers=headers, data=data, method=method)
            if content:
                self._host = host
                return content
        return b''

    def _get_json(self, path: str, params=None, retries: int = 2) -> dict:
        for attempt in range(retries):
            raw = self._fetch_with_failover(path, params=params, method='GET')
            if raw:
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception:
                    pass
            if attempt < retries - 1:
                time.sleep(0.25)
        return {}

    @staticmethod
    def _norm_video(v: dict) -> dict:
        return {
            'vod_id': v.get('vod_id'),
            'vod_name': v.get('vod_name'),
            'vod_pic': v.get('vod_pic'),
            'vod_remarks': v.get('vod_remarks'),
        }

    def homeContent(self, filter=False):
        data_obj = self._get_json('/api.php/web/index/home').get('data') or {}
        cats = []
        vids = []
        for c in data_obj.get('categories') or []:
            tid = str(c.get('type_id', ''))
            tname = c.get('type_name', '')
            if tid and tname:
                self._cat_map[tid] = tname
                cats.append({'type_id': tid, 'type_name': tname})
            for v in c.get('videos') or []:
                vids.append(self._norm_video(v))
        return {'class': cats or CATEGORIES, 'list': vids}

    def homeVideoContent(self):
        data_obj = self._get_json('/api.php/web/index/home').get('data') or {}
        vids = []
        for c in data_obj.get('categories') or []:
            for v in c.get('videos') or []:
                vids.append(self._norm_video(v))
        return {'list': vids}

    def categoryContent(self, tid, pg=1, filter=False, extend=""):
        type_name = self._cat_map.get(str(tid), '电影')
        payload = self._get_json('/api.php/web/filter/vod', {'type_name': type_name, 'page': pg, 'sort': 'hits'})
        items = payload.get('data') or []
        vids = [self._norm_video(v) for v in items if isinstance(v, dict)]
        return {'list': vids, 'page': pg, 'pagecount': 9999, 'limit': 18, 'total': 9999}

    def detailContent(self, ids):
        if not ids:
            return {'list': []}
        payload = self._get_json('/api.php/web/vod/get_detail', {'vod_id': ids[0]})
        raw_data = payload.get('data')
        if isinstance(raw_data, list) and raw_data:
            d = raw_data[0]
        elif isinstance(raw_data, dict):
            d = raw_data
        else:
            d = {}

        if not d:
            return {'list': []}

        fields = [
            'vod_id', 'vod_name', 'vod_pic', 'type_name', 'vod_year',
            'vod_area', 'vod_remarks', 'vod_actor', 'vod_director',
            'vod_content', 'vod_play_from', 'vod_play_url',
        ]
        video = {k: d.get(k) for k in fields}
        return {'list': [video]}

    def searchContent(self, key, quick=False, pg='1'):
        payload = self._get_json('/api.php/web/search/index', {'wd': key, 'page': pg, 'limit': 15})
        items = payload.get('data') or []
        return {'list': [self._norm_video(v) for v in items if isinstance(v, dict)]}

    def playerContent(self, flag, id, vipFlags=None):
        headers = {
            **self.base_headers,
            'Content-Type': 'application/x-protobuf',
            'Accept': 'application/x-protobuf',
        }
        for attempt in range(2):
            ts = int(time.time() * 1000)
            body = _build_player_pb(str(id), str(flag), ts)
            raw = self._fetch_with_failover('/api.php/web/decode/url', headers=headers, data=body, method='POST')
            if raw:
                try:
                    parsed = _parse_player_pb(raw)
                    if parsed.get(1) == 1 and parsed.get(3):
                        return {'parse': 0, 'url': parsed[3]}
                except Exception:
                    pass
            if attempt < 1:
                time.sleep(0.25)
        return {}

    def destroy(self):
        if self._session is not None:
            try:
                self._session.close()
            except Exception:
                pass
            self._session = None

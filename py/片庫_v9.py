# -*- coding: utf-8 -*-
import base64
import binascii
import json
import re
import sys
import urllib.parse
from bs4 import BeautifulSoup
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):
    host = 'https://4k01.pianku.online'

    headers = {
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            ' (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
        ),
        'Referer': 'https://4k01.pianku.online/',
        'Accept-Language': 'zh-CN,zh;q=0.9,zh-TW;q=0.8,en;q=0.7',
    }

    # 逾時分級：(connect_timeout, read_timeout)
    _TIMEOUT_TIERS = {
        'fast': (4, 7),
        'default': (5, 12),
        'parser': (5, 15),
    }

    # 預編譯正則表達式，降低重複掃描成本
    _RE_CLASS_HREF = re.compile(r'/(?:vodtype|type|vodshow)/(\d+)')
    _RE_VODPLAY_HREF = re.compile(r'/vodplay/\d+-\d+-\d+\.html')
    _RE_VODPLAY_SID = re.compile(r'/vodplay/\d+-(\d+)-\d+\.html')
    _RE_PLAYER_DATA = re.compile(
        r'(?:player_aaaa|player_data)\s*=\s*(\{.*?\})\s*[;<]', re.S
    )
    _RE_PLAYER_BASE = re.compile(
        r'(?:playerBase|jxBase|parseUrl)\s*=\s*["\'](https?://[^"\']+)["\']'
    )
    _RE_JX_URL = re.compile(
        r'(https?://[^\s"\'<>]+?(?:url=|vid=|id=|v=|src=|link=|play=|jx=|api/))',
        re.I,
    )

    # 支援帶查詢參數的 m3u8 / mp4 / flv / mkv / ts 播放網址
    _RE_STREAM_QUOTED = re.compile(
        r'["\'](https?://[^"\'\s<>]+?\.(?:m3u8|mp4|flv|mkv)(?:[?#][^"\'\s<>]*)?)["\']',
        re.I,
    )
    _RE_STREAM_RAW = re.compile(
        r'(https?://[^\s"\'<>]+?\.(?:m3u8|mp4|flv|mkv)(?:[?#][^\s"\'<>]*)?)',
        re.I,
    )
    # 常見加密或簽名 m3u8 介面路徑（無副檔名但帶 m3u8 / key / sign / token 參數）
    _RE_ENCRYPTED_M3U8_API = re.compile(
        r'["\'](https?://[^"\'\s<>]+?(?:m3u8|encrypt|aes|hls)[^"\'\s<>]*[?&][^"\'\s<>]*)["\']',
        re.I,
    )
    # Base64 編碼字串（常見 aHR0c 開頭或較長 base64 片段）
    _RE_B64_CANDIDATE = re.compile(r'["\']([A-Za-z0-9+/_-]{24,}={0,2})["\']')
    # 反轉後的 http(s) 網址（例如 //:sptth 或 moc.）
    _RE_REVERSED_PROTO = re.compile(r'(?::/){1,2}sptth|moc\.|gro\.|ten\.|nc\.')

    _OFFICIAL_DOMAINS = (
        'v.qq.com',
        'iqiyi.com',
        'youku.com',
        'mgtv.com',
        'bilibili.com',
        'sohu.com',
        'le.com',
    )

    _SKIP_HREF_TOKENS = (
        '/vodtype/',
        '/vodshow/',
        '/vodplay/',
        '/topic/',
        '/art/',
    )

    _SKIP_IMG_TOKENS = ('logo', 'icon', 'avatar', 'qr', 'ad')

    _JSON_URL_KEYS = ('url', 'data', 'vurl', 'playurl', 'stream', 'src', 'link', 'm3u8')

    # 預設篩選路由模板 (會在 homeContent 自動修正為網站真實前綴)
    show_prefix = '/vodshow/'

    def __init__(self):
        super().__init__()
        self.session = self._build_session()
        self._filter_cache = {}
        self._js_jx_cache = {}

    def _build_session(self):
        session = requests.Session()
        session.headers.update(self.headers)
        retry_strategy = Retry(
            total=2,
            connect=2,
            read=2,
            backoff_factor=0.5,
            status_forcelist=(408, 429, 500, 502, 503, 504),
            allowed_methods=frozenset(['GET', 'HEAD']),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(
            pool_connections=10,
            pool_maxsize=20,
            max_retries=retry_strategy,
        )
        session.mount('http://', adapter)
        session.mount('https://', adapter)
        return session

    def getName(self):
        return '片庫'

    def init(self, extend=''):
        pass

    def isVideoFormat(self, url):
        if not url:
            return False
        return bool(
            re.search(
                r'\.(?:m3u8|mp4|flv|avi|mkv|ts)(?:[?#]|$)',
                url,
                re.I,
            )
        )

    def manualVideoCheck(self):
        pass

    def _resolve_timeout(self, timeout_or_tier):
        if isinstance(timeout_or_tier, tuple) and len(timeout_or_tier) == 2:
            return timeout_or_tier
        if isinstance(timeout_or_tier, (int, float)):
            return (min(5, timeout_or_tier), timeout_or_tier)
        return self._TIMEOUT_TIERS.get(str(timeout_or_tier), self._TIMEOUT_TIERS['default'])

    def _request(self, url, timeout='default', referer=None):
        req_timeout = self._resolve_timeout(timeout)
        req_headers = {'Referer': referer} if referer else None
        try:
            rsp = self.session.get(url, headers=req_headers, timeout=req_timeout)
            if rsp.status_code != 200:
                return None
            enc = rsp.apparent_encoding or 'utf-8'
            if enc.lower() in ('iso-8859-1', 'windows-1252'):
                enc = 'utf-8'
            rsp.encoding = enc
            return rsp
        except requests.Timeout:
            return None
        except requests.RequestException:
            return None
        except Exception:
            return None

    def _fetch_html(self, url, timeout='default', referer=None):
        rsp = self._request(url, timeout=timeout, referer=referer)
        if rsp is None:
            return ''
        try:
            return rsp.text or ''
        except Exception:
            return ''

    def _abs_url(self, path, base=None):
        if not path:
            return ''
        path = str(path).strip()
        if path.startswith('//'):
            return 'https:' + path
        if path.startswith('http://') or path.startswith('https://'):
            return path
        root = (base or self.host).rstrip('/') + '/'
        return urllib.parse.urljoin(root, path.lstrip('/'))

    @staticmethod
    def _safe_b64decode(b64_str):
        if not b64_str:
            return ''
        cleaned = str(b64_str).strip().replace('-', '+').replace('_', '/')
        missing_padding = len(cleaned) % 4
        if missing_padding:
            cleaned += '=' * (4 - missing_padding)
        try:
            return base64.b64decode(cleaned).decode('utf-8', errors='ignore')
        except (binascii.Error, ValueError, TypeError):
            return ''
        except Exception:
            return ''

    def _is_official_video_url(self, url):
        if not url:
            return False
        lower_u = str(url).strip().lower()
        return any(d in lower_u for d in self._OFFICIAL_DOMAINS)

    def _decode_obfuscated_url(self, raw_val, depth=0):
        """處理常見混淆、編碼與內嵌參數，盡量還原真實播放連結"""
        if not raw_val or not isinstance(raw_val, str) or depth > 4:
            return str(raw_val or '').strip()

        val = raw_val.strip().replace('\\/', '/')

        if '\\x' in val or '\\u' in val:
            try:
                val = val.encode('utf-8').decode('unicode_escape')
            except (UnicodeDecodeError, ValueError):
                pass
            except Exception:
                pass

        if self._RE_REVERSED_PROTO.search(val):
            rev = val[::-1]
            if rev.startswith(('http://', 'https://', '//')):
                val = self._abs_url(rev)

        if '%' in val:
            try:
                unquoted = urllib.parse.unquote(val)
                if unquoted != val:
                    return self._decode_obfuscated_url(unquoted, depth + 1)
            except Exception:
                pass

        if not val.startswith(('http://', 'https://', '//', '/')):
            b64_decoded = self._safe_b64decode(val)
            if b64_decoded and (
                b64_decoded.startswith(('http://', 'https://', '//', '/'))
                or self.isVideoFormat(b64_decoded)
            ):
                return self._decode_obfuscated_url(b64_decoded, depth + 1)

        if val.startswith(('http://', 'https://', '//')):
            abs_v = self._abs_url(val)
            try:
                parsed = urllib.parse.urlparse(abs_v)
                qs = urllib.parse.parse_qs(parsed.query)
                for param_key in ('url', 'v', 'vid', 'src', 'play', 'link', 'm3u8'):
                    vals = qs.get(param_key)
                    if vals and vals[0]:
                        inner = self._decode_obfuscated_url(vals[0], depth + 1)
                        if self.isVideoFormat(inner) or inner.startswith(
                            ('http://', 'https://')
                        ):
                            return inner
            except Exception:
                pass
            return abs_v

        return val

    def _is_playable_stream(self, url):
        if not url or not isinstance(url, str):
            return False
        u = url.strip()
        if not u.startswith(('http://', 'https://')):
            return False
        if self._is_official_video_url(u):
            return False
        if self.isVideoFormat(u):
            return True
        lower_u = u.lower()
        return any(
            token in lower_u
            for token in ('.m3u8', '.mp4', 'm3u8?', 'encrypt=', 'key=', 'sign=')
        ) and any(tag in lower_u for tag in ('m3u8', 'hls', 'video', 'stream', 'play'))

    def homeContent(self, filter):
        html = self._fetch_html(self.host, timeout='default')
        soup = None
        if html:
            try:
                soup = BeautifulSoup(html, 'html.parser')
            except Exception:
                soup = None

        classes = self._parse_classes_from_soup(soup) if soup else []
        if not classes:
            classes = [
                {'type_name': '電影', 'type_id': '1'},
                {'type_name': '連續劇', 'type_id': '2'},
                {'type_name': '綜藝', 'type_id': '3'},
                {'type_name': '動漫', 'type_id': '4'},
                {'type_name': '紀錄片', 'type_id': '5'},
                {'type_name': '4K專區', 'type_id': '6'},
            ]

        filters = {}
        default_filters = self._get_default_filters()
        for idx, cls in enumerate(classes):
            cid = str(cls['type_id'])
            if cid in self._filter_cache:
                filters[cid] = self._filter_cache[cid]
                continue

            site_filters = self._scrape_filters_from_site(cid)
            if site_filters:
                filters[cid] = site_filters
            elif idx > 0 and str(classes[0]['type_id']) in filters:
                filters[cid] = filters[str(classes[0]['type_id'])]
            else:
                filters[cid] = default_filters

            self._filter_cache[cid] = filters[cid]

        return {
            'class': classes,
            'filters': filters,
            'list': self._parse_vod_list_from_soup(soup) if soup else [],
        }

    def _get_default_filters(self):
        years = [
            {'n': '全部', 'v': ''},
            {'n': '2026', 'v': '2026'},
            {'n': '2025', 'v': '2025'},
            {'n': '2024', 'v': '2024'},
            {'n': '2023', 'v': '2023'},
            {'n': '2022', 'v': '2022'},
            {'n': '2021', 'v': '2021'},
            {'n': '2020', 'v': '2020'},
            {'n': '更早', 'v': '2010'},
        ]
        areas = [
            {'n': '全部', 'v': ''},
            {'n': '大陸', 'v': '大陆'},
            {'n': '香港', 'v': '香港'},
            {'n': '台灣', 'v': '台湾'},
            {'n': '美國', 'v': '美国'},
            {'n': '韓國', 'v': '韩国'},
            {'n': '日本', 'v': '日本'},
            {'n': '英國', 'v': '英国'},
            {'n': '泰國', 'v': '泰国'},
        ]
        sorts = [
            {'n': '按時間', 'v': 'time'},
            {'n': '按人氣', 'v': 'hits'},
            {'n': '按評分', 'v': 'score'},
        ]
        cates = [
            {'n': '全部', 'v': ''},
            {'n': '動作', 'v': '动作'},
            {'n': '喜劇', 'v': '喜剧'},
            {'n': '愛情', 'v': '爱情'},
            {'n': '科幻', 'v': '科幻'},
            {'n': '恐怖', 'v': '恐怖'},
            {'n': '劇情', 'v': '剧情'},
            {'n': '戰爭', 'v': '战争'},
            {'n': '犯罪', 'v': '犯罪'},
            {'n': '懸疑', 'v': '悬疑'},
        ]
        return [
            {'key': 'class', 'name': '類型', 'value': cates},
            {'key': 'area', 'name': '地區', 'value': areas},
            {'key': 'year', 'name': '年份', 'value': years},
            {'key': 'by', 'name': '排序', 'value': sorts},
        ]

    def _scrape_filters_from_site(self, tid):
        prefixes = [self.show_prefix] + [
            p for p in ('/vodshow/', '/show/') if p != self.show_prefix
        ]
        for prefix in prefixes:
            u = f'{self.host}{prefix}{tid}-----------.html'
            html = self._fetch_html(u, timeout='fast')
            if not html or f'{prefix}{tid}-' not in html:
                continue

            try:
                self.show_prefix = prefix
                soup = BeautifulSoup(html, 'html.parser')

                groups_data = {'class': [], 'area': [], 'year': [], 'by': []}
                seen_vals = {'class': set(), 'area': set(), 'year': set(), 'by': set()}
                href_pat = re.compile(re.escape(prefix) + str(tid) + r'-')

                for a in soup.find_all('a', href=href_pat):
                    txt = a.get_text(strip=True)
                    if not txt or len(txt) > 10 or txt in ('全部', '不限'):
                        continue
                    href = a.get('href', '')
                    seg = href.split('/')[-1].replace('.html', '').split('-')
                    if len(seg) < 12:
                        continue

                    if seg[1] and seg[1] not in seen_vals['area']:
                        seen_vals['area'].add(seg[1])
                        groups_data['area'].append(
                            {'n': txt, 'v': urllib.parse.unquote(seg[1])}
                        )
                    elif seg[3] and seg[3] not in seen_vals['class']:
                        seen_vals['class'].add(seg[3])
                        groups_data['class'].append(
                            {'n': txt, 'v': urllib.parse.unquote(seg[3])}
                        )
                    elif seg[11] and seg[11] not in seen_vals['year']:
                        seen_vals['year'].add(seg[11])
                        groups_data['year'].append(
                            {'n': txt, 'v': urllib.parse.unquote(seg[11])}
                        )
                    elif seg[2] in ('time', 'hits', 'score') and seg[2] not in seen_vals['by']:
                        seen_vals['by'].add(seg[2])
                        groups_data['by'].append({'n': txt, 'v': seg[2]})

                res = []
                for k, label in (
                    ('class', '類型'),
                    ('area', '地區'),
                    ('year', '年份'),
                    ('by', '排序'),
                ):
                    if groups_data[k]:
                        res.append({
                            'key': k,
                            'name': label,
                            'value': [{'n': '全部', 'v': ''}] + groups_data[k],
                        })
                if res:
                    return res
            except Exception:
                continue
        return []

    def homeVideoContent(self):
        return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        extend = extend or {}
        try:
            page_num = max(1, int(pg))
        except (ValueError, TypeError):
            page_num = 1

        area = urllib.parse.quote(str(extend.get('area', '') or ''))
        by = str(extend.get('by', 'time') or 'time')
        vod_class = urllib.parse.quote(str(extend.get('class', '') or ''))
        year = str(extend.get('year', '') or '')

        has_filter = any([area, vod_class, year]) or by != 'time'
        alt_prefix = '/show/' if self.show_prefix == '/vodshow/' else '/vodshow/'

        candidate_urls = []
        if not has_filter:
            primary_vodtype = (
                f'{self.host}/vodtype/{tid}-{page_num}.html'
                if page_num > 1
                else f'{self.host}/vodtype/{tid}.html'
            )
            candidate_urls.append(primary_vodtype)

        candidate_urls.append(
            f'{self.host}{self.show_prefix}{tid}-{area}-{by}-{vod_class}-----{page_num}---{year}.html'
        )
        candidate_urls.append(
            f'{self.host}{alt_prefix}{tid}-{area}-{by}-{vod_class}-----{page_num}---{year}.html'
        )

        vod_list = []
        for url in candidate_urls:
            html = self._fetch_html(url, timeout='default')
            if not html:
                continue
            vod_list = self._parse_vod_list(html)
            if vod_list:
                break

        return {
            'list': vod_list,
            'page': page_num,
            'pagecount': 999 if vod_list else page_num,
            'limit': 24,
            'total': 99999 if vod_list else len(vod_list),
        }

    def _collect_play_links(self, container):
        ep_links = []
        for a in container.find_all('a', href=True):
            ep_name = a.get_text(strip=True)
            ep_href = a.get('href', '').strip()
            if ep_name and ep_href and not ep_href.startswith('javascript'):
                ep_links.append(f'{ep_name}${ep_href}')
        return ep_links

    def detailContent(self, ids):
        if not ids:
            return {'list': []}

        vid = str(ids[0]).strip()
        if vid.startswith('http') or vid.startswith('/'):
            url = self._abs_url(vid)
        else:
            url = f'{self.host}/voddetail/{vid}.html'

        html = self._fetch_html(url, timeout='default')
        if not html:
            return {'list': []}

        try:
            soup = BeautifulSoup(html, 'html.parser')

            h1 = soup.find('h1')
            title = h1.get_text(strip=True) if h1 else ''

            pic = ''
            for img in soup.find_all('img'):
                src = self._extract_img(img)
                if src and any(k in src for k in ('wsyzy.org', 'ykimg.com', 'upload')):
                    pic = src
                    break

            desc_tag = soup.select_one(
                '.module-info-introduction-content, .vod_content, .detail-sketch, .stui-content__desc'
            )
            desc = desc_tag.get_text(strip=True) if desc_tag else ''

            play_from = []
            play_url = []

            tabs = soup.select(
                '.module-tab-items-box .module-tab-item, .nav-tabs li, .play-tab li, .stui-vodlist__head h3'
            )
            lists = soup.select(
                '.module-play-list-content, .stui-content__playlist, .myui-content__list, .module-play-list'
            )

            if tabs and lists and len(tabs) == len(lists):
                for tab, plist in zip(tabs, lists):
                    ep_links = self._collect_play_links(plist)
                    if ep_links:
                        play_from.append(
                            tab.get_text(strip=True) or f'線路{len(play_from) + 1}'
                        )
                        play_url.append('#'.join(ep_links))
            elif lists:
                for idx, plist in enumerate(lists, 1):
                    ep_links = self._collect_play_links(plist)
                    if ep_links:
                        play_from.append(f'線路{idx}')
                        play_url.append('#'.join(ep_links))

            if not play_url:
                grouped = {}
                for a in soup.find_all('a', href=self._RE_VODPLAY_HREF):
                    ep_href = a.get('href', '').strip()
                    ep_name = a.get_text(strip=True)
                    m_sid = self._RE_VODPLAY_SID.search(ep_href)
                    sid = m_sid.group(1) if m_sid else '1'
                    if ep_name and len(ep_name) <= 25:
                        grouped.setdefault(sid, []).append(f'{ep_name}${ep_href}')
                for sid, links in grouped.items():
                    play_from.append(f'線路{sid}')
                    play_url.append('#'.join(links))

            vod = {
                'vod_id': vid,
                'vod_name': title,
                'vod_pic': pic,
                'vod_content': desc,
                'vod_play_from': '$$$'.join(play_from),
                'vod_play_url': '$$$'.join(play_url),
            }
            return {'list': [vod]}
        except Exception:
            return {'list': []}

    def searchContent(self, key, quick, pg='1'):
        if not key:
            return {'list': []}
        encoded_key = urllib.parse.quote(str(key))
        search_urls = [
            f'{self.host}/vodsearch/{encoded_key}----------{pg}---.html',
            f'{self.host}/vodsearch/-------------.html?wd={encoded_key}',
            f'{self.host}/search.php?searchword={encoded_key}',
        ]
        for url in search_urls:
            html = self._fetch_html(url, timeout='default')
            if not html:
                continue
            vod_list = self._parse_vod_list(html)
            if vod_list:
                return {'list': vod_list}
        return {'list': []}

    def playerContent(self, flag, id, vipFlags):
        decoded_id = self._decode_obfuscated_url(id)
        if self._is_playable_stream(decoded_id):
            return self._build_video_response(decoded_id, referer=self.host + '/')

        play_page_url = self._abs_url(id)
        raw_url = ''
        player_from = ''
        jx_candidates = []

        html = self._fetch_html(
            play_page_url, timeout='default', referer=self.host + '/'
        )
        if html:
            m = self._RE_PLAYER_DATA.search(html)
            if m:
                try:
                    data = json.loads(m.group(1))
                    if isinstance(data, dict):
                        raw_url = str(data.get('url', '') or '').strip()
                        encrypt = data.get('encrypt', 0)
                        player_from = str(data.get('from', '') or '').strip()

                        if encrypt == 1:
                            raw_url = urllib.parse.unquote(raw_url)
                        elif encrypt == 2:
                            raw_url = urllib.parse.unquote(
                                self._safe_b64decode(raw_url)
                            )

                        raw_url = self._decode_obfuscated_url(raw_url)

                        if self._is_playable_stream(raw_url):
                            return self._build_video_response(
                                raw_url, referer=play_page_url
                            )

                        if raw_url and player_from:
                            stream_from_js, jx_candidates = self._resolve_via_player_js(
                                player_from, raw_url, play_page_url, html=html
                            )
                            if stream_from_js:
                                return self._build_video_response(
                                    stream_from_js, referer=play_page_url
                                )

                        if raw_url.startswith('http') and not self._is_official_video_url(
                            raw_url
                        ):
                            sub_url = self._fetch_and_extract(
                                raw_url, referer=play_page_url
                            )
                            if sub_url:
                                return self._build_video_response(
                                    sub_url, referer=raw_url
                                )
                except (json.JSONDecodeError, ValueError, TypeError):
                    pass
                except Exception:
                    pass

            direct_url = self._extract_stream_from_html(
                html, base_referer=play_page_url
            )
            if direct_url:
                return self._build_video_response(direct_url, referer=play_page_url)

        is_official = self._is_official_video_url(raw_url)
        if jx_candidates:
            target_url = jx_candidates[0]
            use_jx = 1
        elif raw_url.startswith(('http://', 'https://')):
            target_url = raw_url
            use_jx = 1
        elif play_page_url.startswith(('http://', 'https://')):
            target_url = play_page_url
            use_jx = 1 if is_official else 0
        else:
            target_url = self.host + '/'
            use_jx = 0

        return {
            'parse': 1,
            'jx': use_jx,
            'playUrl': '',
            'url': target_url,
            'header': json.dumps({
                'User-Agent': self.headers['User-Agent'],
                'Referer': play_page_url or (self.host + '/'),
            }),
        }

    def _build_qq_style_jx_urls(self, js_text, player_from, video_url, html=''):
        """依站點 player JS 邏輯組出 index.php?code=...&url=... 與 data-parsers 候選解析網址"""
        candidates = []
        seen = set()

        def _add_url(u):
            if u and u.startswith(('http://', 'https://')) and u not in seen:
                seen.add(u)
                candidates.append(u)

        # 1. 優先檢查播放頁 HTML 中是否帶有 data-parsers / data-lxart-player
        if html:
            try:
                soup = BeautifulSoup(html, 'html.parser')
                for sc in soup.find_all('script'):
                    raw_parsers = sc.get('data-parsers')
                    if not raw_parsers:
                        continue
                    data_code = sc.get('data-code')
                    if data_code and data_code != player_from:
                        continue
                    parsers = json.loads(raw_parsers)
                    if isinstance(parsers, list):
                        for p in parsers:
                            if not isinstance(p, str) or not p.strip():
                                continue
                            abs_p = self._abs_url(p.strip(), base=self.host)
                            sep = '&' if '?' in abs_p else '?'
                            _add_url(
                                f'{abs_p}{sep}code={urllib.parse.quote(player_from, safe="")}'
                                f'&url={urllib.parse.quote(video_url, safe="")}'
                            )
            except Exception:
                pass

        # 2. 擷取 playerBase（例如 var playerBase = "https://jx.lxyy.club/";）
        m_base = self._RE_PLAYER_BASE.search(js_text)
        if m_base:
            base_url = m_base.group(1).rstrip('/') + '/'
            entry = urllib.parse.urljoin(base_url, 'index.php')
            _add_url(
                f'{entry}?code={urllib.parse.quote(player_from, safe="")}'
                f'&url={urllib.parse.quote(video_url, safe="")}'
            )

        # 3. 保留 ?url= / &url= 類解析接口匹配
        for jx_base in self._RE_JX_URL.findall(js_text):
            if self.host in jx_base and not any(
                k in jx_base.lower() for k in ('url=', 'vid=', 'id=', 'v=', 'jx=')
            ):
                continue
            if jx_base.endswith('='):
                _add_url(jx_base + urllib.parse.quote(video_url, safe=''))
            else:
                sep = '&' if '?' in jx_base else '?'
                _add_url(f'{jx_base}{sep}url={urllib.parse.quote(video_url, safe="")}')

        return candidates

    def _get_jx_urls_from_js(self, player_from, video_url, referer=None, html=''):
        cache_key = f'{player_from}::{video_url}::{referer or ""}'
        if cache_key in self._js_jx_cache:
            return self._js_jx_cache[cache_key]

        js_candidates = [
            f'{self.host}/static/player/{player_from}.js',
            f'{self.host}/static/js/playerconfig.js',
        ]
        collected = []
        seen = set()

        for js_url in js_candidates:
            js_text = self._fetch_html(js_url, timeout='fast', referer=referer)
            if not js_text:
                continue
            cleaned_js = js_text.replace('\\/', '/')
            for u in self._build_qq_style_jx_urls(
                cleaned_js, player_from, video_url, html=html
            ):
                if u not in seen:
                    seen.add(u)
                    collected.append(u)

        self._js_jx_cache[cache_key] = collected
        return collected

    def _resolve_via_player_js(self, player_from, video_url, referer, html=''):
        """讀取 MacCMS /static/player/{from}.js 並呼叫其內建解析接口"""
        jx_urls = self._get_jx_urls_from_js(
            player_from, video_url, referer=referer, html=html
        )
        for full_jx in jx_urls:
            extracted = self._fetch_and_extract(full_jx, referer=referer)
            if extracted:
                return extracted, jx_urls
        return '', jx_urls

    def _extract_from_json_obj(self, obj, base_url=''):
        if isinstance(obj, str):
            decoded = self._decode_obfuscated_url(obj)
            if decoded and not decoded.startswith('http'):
                decoded = self._abs_url(decoded, base=base_url)
            if self._is_playable_stream(decoded):
                return decoded
            return ''

        if isinstance(obj, dict):
            for key in self._JSON_URL_KEYS:
                if key in obj:
                    found = self._extract_from_json_obj(obj[key], base_url=base_url)
                    if found:
                        return found
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    found = self._extract_from_json_obj(v, base_url=base_url)
                    if found:
                        return found

        if isinstance(obj, list):
            for item in obj:
                found = self._extract_from_json_obj(item, base_url=base_url)
                if found:
                    return found

        return ''

    def _fetch_and_extract(self, target_url, referer=''):
        rsp = self._request(target_url, timeout='parser', referer=referer)
        if rsp is None:
            return ''

        try:
            jdata = rsp.json()
            json_found = self._extract_from_json_obj(jdata, base_url=target_url)
            if json_found:
                return json_found
        except (json.JSONDecodeError, ValueError):
            pass
        except Exception:
            pass

        try:
            return self._extract_stream_from_html(rsp.text or '', base_referer=target_url)
        except Exception:
            return ''

    def _extract_stream_from_html(self, html, base_referer=''):
        if not html:
            return ''

        found = self._regex_find_m3u8(html, base_referer=base_referer)
        if found:
            return found

        try:
            soup = BeautifulSoup(html, 'html.parser')
            for iframe in soup.find_all('iframe', src=True):
                raw_src = iframe.get('src', '').strip()
                if not raw_src or raw_src.startswith('javascript'):
                    continue
                src = self._decode_obfuscated_url(raw_src)
                src = self._abs_url(src, base=base_referer)

                if self._is_playable_stream(src):
                    return src

                parsed_qs = urllib.parse.parse_qs(urllib.parse.urlparse(src).query)
                for q_val in parsed_qs.values():
                    if q_val:
                        candidate = self._decode_obfuscated_url(q_val[0])
                        if self._is_playable_stream(candidate):
                            return candidate

                sub_found = self._fetch_and_extract(src, referer=base_referer)
                if sub_found:
                    return sub_found
        except Exception:
            pass

        return ''

    def _regex_find_m3u8(self, text, base_referer=''):
        if not text:
            return ''
        clean_text = text.replace('\\/', '/')

        for pat in (
            self._RE_STREAM_QUOTED,
            self._RE_STREAM_RAW,
            self._RE_ENCRYPTED_M3U8_API,
        ):
            for matched in pat.findall(clean_text):
                candidate = self._decode_obfuscated_url(matched)
                if not candidate.startswith('http'):
                    candidate = self._abs_url(candidate, base=base_referer)
                if self._is_playable_stream(candidate):
                    return candidate

        for b64_str in self._RE_B64_CANDIDATE.findall(clean_text):
            decoded = self._decode_obfuscated_url(b64_str)
            if not decoded.startswith('http') and self.isVideoFormat(decoded):
                decoded = self._abs_url(decoded, base=base_referer)
            if self._is_playable_stream(decoded):
                return decoded

        return ''

    def _build_video_response(self, stream_url, referer=''):
        return {
            'parse': 0,
            'playUrl': '',
            'url': stream_url,
            'header': json.dumps({
                'User-Agent': self.headers['User-Agent'],
                'Referer': referer,
            }),
        }

    def _parse_classes(self, html):
        if not html:
            return []
        try:
            return self._parse_classes_from_soup(BeautifulSoup(html, 'html.parser'))
        except Exception:
            return []

    def _parse_classes_from_soup(self, soup):
        if not soup:
            return []
        classes = []
        seen = set()
        for a in soup.find_all('a', href=self._RE_CLASS_HREF):
            href = a.get('href', '')
            m = self._RE_CLASS_HREF.search(href)
            name = a.get_text(strip=True)
            if m and name and 1 <= len(name) <= 6:
                tid = m.group(1)
                if tid not in seen and name not in ('首頁', '首页', '更多', '全部'):
                    seen.add(tid)
                    classes.append({'type_name': name, 'type_id': tid})
        return classes

    def _parse_vod_list(self, html):
        if not html:
            return []
        try:
            return self._parse_vod_list_from_soup(BeautifulSoup(html, 'html.parser'))
        except Exception:
            return []

    def _parse_vod_list_from_soup(self, soup):
        if not soup:
            return []
        vod_list = []
        seen_hrefs = set()

        for a in soup.find_all('a', href=True):
            href = a.get('href', '').strip()
            if (
                not href
                or href in ('/', '#')
                or href.startswith('javascript')
                or any(token in href for token in self._SKIP_HREF_TOKENS)
                or href in seen_hrefs
            ):
                continue

            img = a.find('img')
            if not img:
                continue

            pic = self._extract_img(img)
            if not pic or any(token in pic.lower() for token in self._SKIP_IMG_TOKENS):
                continue

            title = (
                a.get('title')
                or img.get('alt')
                or img.get('title')
                or ''
            ).strip()

            if not title:
                title_el = a.select_one(
                    '.title, .name, .module-poster-item-title, h3, h4, p, span'
                )
                if title_el:
                    title = title_el.get_text(strip=True)

            if not title and a.parent:
                for sibling_a in a.parent.find_all('a', href=href):
                    txt = sibling_a.get_text(strip=True)
                    if txt:
                        title = txt
                        break
                if not title:
                    p_title = a.parent.select_one(
                        '.title, .name, .module-poster-item-title, h3, h4'
                    )
                    if p_title:
                        title = p_title.get_text(strip=True)

            remarks = ''
            container = a.parent if a.parent else a
            note_el = container.select_one(
                '.module-item-note, .pic-text, .text-right, .note, .tag'
            )
            if note_el:
                note_txt = note_el.get_text(strip=True)
                if note_txt and note_txt != title:
                    remarks = note_txt

            if title:
                seen_hrefs.add(href)
                vod_list.append({
                    'vod_id': href,
                    'vod_name': title,
                    'vod_pic': pic,
                    'vod_remarks': remarks,
                })

        return vod_list

    def _extract_img(self, img_tag):
        for attr in ('data-original', 'data-src', 'data-echo', 'src'):
            val = img_tag.get(attr, '').strip()
            if val and '/load.gif' not in val and not val.startswith('data:image'):
                return self._abs_url(val)
        return ''

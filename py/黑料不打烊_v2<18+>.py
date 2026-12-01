# -*- coding: utf-8 -*-
import base64
import colorsys
import html
import json
import random
import re
import sys
import threading
import time
from urllib.parse import quote, unquote
from xml.sax.saxutils import escape as xml_escape

import requests
import urllib3
from Crypto.Cipher import AES
from pyquery import PyQuery as pq

sys.path.append('..')
from base.spider import Spider

# 停用 verify=False 產生的安全警告訊息
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class Spider(Spider):
    AES_KEY = b'f5d965df75336270'
    AES_IV = b'97b60394abc2fbe1'

    SELECTORS = ['.video-item', '.video-list .item', '.list-item', '.post-item']
    ENCRYPT_IMG_KEYWORDS = ('pic.gylhaa.cn', 'new.slfpld.cn', '/upload_01/', '/upload/')

    # 預編譯常用正則表達式
    RE_ONLOAD_IMG = re.compile(r"load(?:Share)?Img\s*\([^,]+,\s*['\"]([^'\"]+)['\"]")
    RE_DPLAYER_URL = re.compile(r'"url"\s*:\s*"([^"]+)"')
    RE_ARTICLE_ID = re.compile(r'/archives/(\d+)/?')
    RE_MEDIA_EXT = re.compile(r'\.(m3u8|mp4|flv|ts|mkv|mov|avi|webm)', re.IGNORECASE)
    RE_INVALID_XML_CHARS = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')

    M3U8_PATTERNS = [
        re.compile(r'https://hls\.[^"\']+\.m3u8[^"\']*'),
        re.compile(r'https://[^"\']+\.m3u8\?auth_key=[^"\']+'),
        re.compile(r'//hls\.[^"\']+\.m3u8[^"\']*')
    ]
    JS_PATTERNS = [
        re.compile(r'video[\s\S]{0,500}?url[\s"\'`:=]+([^"\'`\s]+)'),
        re.compile(r'videoUrl[\s"\'`:=]+([^"\'`\s]+)'),
        re.compile(r'src[\s"\'`:=]+([^"\'`\s]+\.m3u8[^"\'`\s]*)')
    ]

    def __init__(self):
        super().__init__()
        self.base_url = 'https://heiliao.com'
        self.session = requests.Session()
        self.session.headers.update(self._get_headers())

    def _get_headers(self):
        return {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.7049.96 Safari/537.36',
            'Referer': f'{self.base_url}/'
        }

    def getName(self):
        return "黑料不打烊"

    def init(self, extend=""):
        # 若外部有傳入自訂域名（例如 extend="https://xxx.com"），優先使用
        if extend and extend.startswith('http'):
            self.base_url = extend.rstrip('/')
            self.session.headers.update(self._get_headers())

    def homeContent(self, filter):
        cate_manual = {
            "最新黑料": "hlcg", "今日热瓜": "jrrs", "每日TOP10": "mrrb",
            "反差女友": "fczq", "校园黑料": "xycg", "网红黑料": "whhl",
            "明星丑闻": "mxcw", "原创社区": "ycsq", "推特社区": "ttsq",
            "社会新闻": "shxw", "官场爆料": "gchl", "影视短剧": "ysdj",
            "全球奇闻": "qqqw", "黑料课堂": "hlkt", "每日大赛": "mrds",
            "激情小说": "jqxs", "桃图杂志": "ttzz", "深夜综艺": "syzy",
            "独家爆料": "djbl"
        }
        return {'class': [{'type_name': k, 'type_id': v} for k, v in cate_manual.items()]}

    def homeVideoContent(self):
        return {}

    def categoryContent(self, tid, pg, filter, extend):
        url = f'{self.base_url}/{tid}/' if int(pg) == 1 else f'{self.base_url}/{tid}/page/{pg}/'
        videos = self.get_list(url)
        return {'list': videos, 'page': pg, 'pagecount': 9999, 'limit': 90, 'total': 999999}

    def searchContent(self, key, quick, pg="1"):
        url = f'{self.base_url}/index/search?word={quote(key)}'
        rsp = self.fetch(url)
        if not rsp:
            return {'list': []}
        rsp.encoding = 'utf-8'
        return {'list': self._parse_items(pq(rsp.text))}

    def detailContent(self, array):
        tid = array[0]
        url = self._abs(tid)
        rsp = self.fetch(url)
        if not rsp:
            return {'list': []}

        rsp.encoding = 'utf-8'
        html_text = rsp.text
        try:
            root_text = pq(html_text)
        except Exception:
            root_text = None

        title = (root_text('title').text() if root_text else '').replace(' - 黑料网', '').strip()

        pic = ''
        detail = ''
        if root_text:
            og_img = root_text('meta[property="og:image"]').attr('content') or ''
            if og_img.lower().endswith(('.png', '.jpg', '.jpeg')):
                pic = self._abs(og_img)
            else:
                pic = self._img(root_text('.video-item-img img'))

            detail = root_text('meta[name="description"]').attr('content') or root_text('.content').text()[:200]

        # 統一提取所有可用的影片網址
        raw_urls = self._extract_video_urls(rsp.content, html_text)
        if not raw_urls:
            raw_urls = [
                "https://hls.obmoti.cn/videos5/b9699667fbbffcd464f8874395b91c81/b9699667fbbffcd464f8874395b91c81.m3u8?auth_key=1760372539-68ed273b94e7a-0-3a53bc0df110c5f149b7d374122ef1ed&v=2"
            ]
            is_fallback = True
        else:
            is_fallback = False

        article_id = self._extract_article_id(tid)
        play_from, play_url = [], []

        for i, u in enumerate(raw_urls):
            label = '示例视频' if is_fallback else f'视频{i + 1}'
            play_from.append(label)
            play_url.append(f"{article_id}_dm_{u}" if article_id else u)

        return {
            'list': [{
                'vod_id': tid,
                'vod_name': title,
                'vod_pic': pic,
                'vod_content': detail,
                'vod_play_from': '$$$'.join(play_from),
                'vod_play_url': '$$$'.join(play_url)
            }]
        }

    def playerContent(self, flag, id, vipFlags):
        headers = self._get_headers()
        if '_dm_' in id:
            _, pid = id.split('_dm_', 1)
            is_direct = bool(self.RE_MEDIA_EXT.search(pid))
            parse_flag = 0 if is_direct else 1
            play_url = f"{self.getProxyUrl()}&pdid={quote(id)}&type=m3u8" if is_direct else pid
            return {'parse': parse_flag, 'url': play_url, 'header': headers}

        return {'parse': 0, 'playUrl': '', 'url': id, 'header': headers}

    def localProxy(self, param):
        try:
            xtype = param.get('type', '')
            if xtype == 'hlimg':
                return self._proxy_image(param.get('url', ''))
            elif xtype == 'm3u8':
                return self._proxy_m3u8(param.get('pdid', ''))
            elif xtype == 'hlxdm':
                article_id = param.get('path', '')
                times = int(param.get('times', 0))
                comments = self._fetch_heiliao_comments(article_id)
                return self._generate_danmaku_xml(comments, times)
        except Exception as e:
            print(f'[ERROR] localProxy ({param.get("type")}): {e}')
        return [404, 'text/plain', '']

    # ================= 內部輔助方法 =================

    def fetch(self, url, params=None, cookies=None, headers=None, timeout=10, verify=False, stream=False, allow_redirects=True):
        h = headers or self._get_headers()
        rsp = super().fetch(
            url, params=params, cookies=cookies, headers=h,
            timeout=timeout, verify=verify, stream=stream, allow_redirects=allow_redirects
        )
        # 若網站自動跳轉到最新防封鎖域名，同步更新 base_url 與 Referer
        if rsp and hasattr(rsp, 'url') and rsp.url:
            m = re.match(r'(https?://[^/]+)', rsp.url)
            if m and m.group(1) != self.base_url and 'heiliao' in m.group(1):
                self.base_url = m.group(1)
                self.session.headers.update(self._get_headers())
        return rsp

    def get_list(self, url):
        rsp = self.fetch(url)
        if not rsp:
            print(f'[ERROR] 請求失敗，無回應: {url}')
            return []
        rsp.encoding = 'utf-8'
        print(f'[DEBUG] 狀態碼: {rsp.status_code}, 網頁長度: {len(rsp.text)}, 實際網址: {getattr(rsp, "url", url)}')

        items = self._parse_items(pq(rsp.text))
        if not items:
            print(f'[WARN] 解析片卡為空，網頁預覽: {rsp.text[:300]}')
        return items

    def _abs(self, u: str) -> str:
        if not u:
            return ''
        if u.startswith('//'):
            return f'https:{u}'
        if u.startswith('/'):
            return f'{self.base_url}{u}'
        if not u.startswith('http'):
            return f'https://{u}'
        return u

    def e64(self, s: str) -> str:
        return base64.b64encode((s or '').encode('utf-8')).decode('utf-8')

    def d64(self, s: str) -> str:
        try:
            return base64.b64decode((s or '').encode('utf-8')).decode('utf-8')
        except Exception:
            return ''

    def _should_decrypt(self, url: str) -> bool:
        u = (url or '').lower()
        return any(k in u for k in self.ENCRYPT_IMG_KEYWORDS)

    def _img(self, img_node) -> str:
        if not img_node:
            return ''
        u = img_node.attr('src') or img_node.attr('data-src') or ''
        onload_attr = img_node.attr('onload') or ''
        m = self.RE_ONLOAD_IMG.search(onload_attr)
        enc = m.group(1) if m else ''

        target = enc or u
        if not target:
            return ''
        if enc or self._should_decrypt(target):
            return f"{self.getProxyUrl()}&url={self.e64(target)}&type=hlimg"
        return self._abs(target)

    def _parse_items(self, root) -> list:
        vids = []
        # 1. 優先使用預設 CSS 選擇器
        for sel in self.SELECTORS:
            items = list(root(sel).items())
            if not items:
                continue
            for it in items:
                title = it.find('.title, h3, h4, .video-title').text().strip()
                link = it.find('a').attr('href')
                if not title or not link:
                    continue
                vids.append({
                    'vod_id': self._abs(link),
                    'vod_name': title,
                    'vod_pic': self._img(it.find('img')),
                    'vod_remarks': it.find('.date, .time, .remarks, .duration').text().strip()
                })
            if vids:
                return vids

        # 2. 備用解析：直接尋找所有指向 /archives/ 的文章連結（應對網站改版更換 class 名稱）
        seen_links = set()
        for a in root('a[href*="/archives/"]').items():
            link = a.attr('href')
            if not link or link in seen_links:
                continue
            title = (a.attr('title') or a.find('.title, h3, h4').text() or a.text()).strip()
            if not title or len(title) < 2:
                continue
            seen_links.add(link)
            img_node = a.find('img') or a.parent().find('img')
            vids.append({
                'vod_id': self._abs(link),
                'vod_name': title,
                'vod_pic': self._img(img_node),
                'vod_remarks': ''
            })
        return vids

    def _extract_video_urls(self, content_bytes: bytes, html_text: str) -> list:
        urls = []
        # 1. 從 DPlayer 設定提取
        try:
            root_content = pq(content_bytes)
            for p in root_content('.dplayer').items():
                cfg = p.attr('config')
                if not cfg:
                    continue
                unescaped = html.unescape(cfg)
                try:
                    u = (json.loads(unescaped).get('video') or {}).get('url', '')
                except Exception:
                    m = self.RE_DPLAYER_URL.search(cfg)
                    u = m.group(1) if m else ''
                if u:
                    urls.append(self._abs(u.replace('\\/', '/')))
        except Exception:
            pass

        if urls:
            return urls

        # 2. 從常見 m3u8 正則提取
        for pat in self.M3U8_PATTERNS:
            for u in pat.findall(html_text):
                urls.append(self._abs(u))
                if len(urls) >= 3:
                    return urls
            if urls:
                return urls

        # 3. 從 JS 變數提取
        for pat in self.JS_PATTERNS:
            for js_url in pat.findall(html_text):
                if '.m3u8' in js_url:
                    urls.append(self._abs(js_url))
                    if len(urls) >= 3:
                        return urls
            if urls:
                return urls

        return urls

    def _proxy_image(self, b64_url: str) -> list:
        url = self._abs(self.d64(b64_url))
        if not url:
            return [404, 'text/plain', '']
        r = self.session.get(url, timeout=15, verify=False)
        if r.status_code != 200:
            return [404, 'text/plain', '']

        cipher = AES.new(self.AES_KEY, AES.MODE_CBC, self.AES_IV)
        decrypted = cipher.decrypt(r.content)

        if decrypted.startswith(b'\x89PNG'):
            ct = 'image/png'
        elif decrypted.startswith(b'GIF8'):
            ct = 'image/gif'
        else:
            ct = 'image/jpeg'
        return [200, ct, decrypted]

    def _proxy_m3u8(self, pdid: str) -> list:
        article_id, url = unquote(pdid).split('_dm_', 1)
        data = self.session.get(url, timeout=10, verify=False).text

        duration = sum(
            float(line.split(':', 1)[1].rstrip(','))
            for line in data.splitlines()
            if line.startswith('#EXTINF:')
        )

        threading.Thread(
            target=self._refresh_danmaku_task,
            args=(article_id, int(duration)),
            daemon=True
        ).start()
        return [200, 'text/plain', data]

    def _extract_article_id(self, url: str):
        if '/archives/' not in (url or ''):
            return None
        match = self.RE_ARTICLE_ID.search(url)
        return match.group(1) if match else None

    def _fetch_heiliao_comments(self, article_id: str, max_pages: int = 3) -> list:
        comments = []
        for page in range(1, max_pages + 1):
            url = f"{self.base_url}/comments/1/{article_id}/{page}.json"
            try:
                resp = self.session.get(url, timeout=8, verify=False)
                if resp.status_code != 200:
                    break
                data = resp.json().get('data') or {}
                comment_list = data.get('list') or []
                if not comment_list:
                    break

                for item in comment_list:
                    text = (item.get('content') or '').strip()
                    if 0 < len(text) <= 100:
                        comments.append(text)

                    sub_list = (item.get('comments') or {}).get('list') or []
                    for reply in sub_list:
                        reply_text = (reply.get('content') or '').strip()
                        if 0 < len(reply_text) <= 100:
                            comments.append(reply_text)

                if not data.get('next', False) or len(comments) >= 50:
                    break
            except Exception as e:
                print(f'[ERROR] _fetch_heiliao_comments page {page}: {e}')
                break
        return comments[:50]

    def _generate_danmaku_xml(self, comments: list, video_duration: int) -> list:
        total = len(comments)
        header_msg = f'共有{total}条弹幕来袭！！！'

        xml_lines = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<i>',
            '\t<chatserver>chat.heiliao.com</chatserver>',
            '\t<chatid>88888888</chatid>',
            '\t<mission>0</mission>',
            '\t<maxlimit>99999</maxlimit>',
            '\t<state>0</state>',
            '\t<real_name>0</real_name>',
            '\t<source>heiliao</source>',
            f'\t<d p="0,5,25,16711680,0">{header_msg}</d>'
        ]

        for i, comment in enumerate(comments):
            base_time = (i / total) * video_duration if total > 0 else 0
            dm_time = round(max(0.0, min(base_time + random.uniform(-3, 3), float(video_duration))), 1)
            dm_color = self._get_danmaku_color()

            # 過濾 XML 非法控制字元，並安全轉義 <, >, &
            clean_text = self.RE_INVALID_XML_CHARS.sub('', comment)
            safe_text = xml_escape(clean_text)
            xml_lines.append(f'\t<d p="{dm_time},1,25,{dm_color},0">{safe_text}</d>')

        xml_lines.append('</i>')
        return [200, "text/xml", '\n'.join(xml_lines)]

    def _get_danmaku_color(self) -> str:
        if random.random() < 0.1:
            r, g, b = colorsys.hsv_to_rgb(random.random(), random.uniform(0.7, 1.0), random.uniform(0.8, 1.0))
            return str((int(r * 255) << 16) + (int(g * 255) << 8) + int(b * 255))
        return '16777215'

    def _refresh_danmaku_task(self, article_id: str, video_duration: int):
        try:
            time.sleep(1)
            danmaku_url = f"{self.getProxyUrl()}&path={quote(article_id)}&times={video_duration}&type=hlxdm"
            self.session.get(
                f"http://127.0.0.1:9978/action?do=refresh&type=danmaku&path={quote(danmaku_url)}",
                timeout=5
            )
        except Exception as e:
            print(f'[ERROR] _refresh_danmaku_task: {e}')

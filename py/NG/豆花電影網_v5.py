# coding=utf-8
"""
豆花电影网 (dhvideo.cc) 爬虫
适配影视仓 / OK影视 / TVBox / 修狗TV / Yumilo 等空壳影视APP
"""

import re
import json
import urllib.parse
from datetime import datetime
import requests
import urllib3
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from lxml import etree
from base.spider import Spider

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class Spider(Spider):
    VIDEO_EXTS = ('.m3u8', '.mp4', '.flv', '.ts', '.mkv', '.avi', '.mov')
    DEFAULT_SION_ID = "6b0d01fe723c646cb74cf298"
    # 浏览器抓包验证通过的完整防爬 Cookie（含 sion_id_ok 与 attack_key）
    DEFAULT_COOKIE = (
        "sion_id=6b0d01fe723c646cb74cf298; "
        "sion_id_ok=6b0d01fe723c646cb74cf298; "
        "fp_id=3bfc52178a63fbf1ccb601b4ad40c46d; "
        "ip_id=6b0e5cedd94c5a3822f41d7cPNG8HlY0; "
        "attack_key=17228"
    )

    def __init__(self):
        self.name = "dhdyw"
        self.host = "https://dhvideo.cc"
        self.cdn = "https://dhvideo.cc"
        self.sion_id = self.DEFAULT_SION_ID
        self.cookie_str = self.DEFAULT_COOKIE
        self.header = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Encoding': 'gzip, deflate',
            'Accept-Language': 'zh-TW,zh;q=0.9,zh-CN;q=0.8,en;q=0.7',
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache',
            'Referer': f"{self.host}/",
            'Sec-Ch-Ua': '"Chromium";v="131", "Not.A/Brand";v="24", "Google Chrome";v="131"',
            'Sec-Ch-Ua-Mobile': '?0',
            'Sec-Ch-Ua-Platform': '"Windows"',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'same-origin',
        }
        self._cat_map = {
            "1": "dianying",     # 电影
            "2": "dianshiju",    # 电视剧
            "3": "zongyi",       # 综艺
            "4": "dongman",      # 动漫
            "5": "duanju",       # 短剧
        }
        self._cat_rev = {v: k for k, v in self._cat_map.items()}
        self.session = self._create_session()
        self._apply_cookie_str(self.cookie_str)

    def _create_session(self):
        session = requests.Session()
        session.headers.update(self.header)
        retries = Retry(
            total=2,
            backoff_factor=0.3,
            status_forcelist=(500, 502, 503, 504),
            allowed_methods=("GET", "POST"),
        )
        adapter = HTTPAdapter(max_retries=retries, pool_connections=12, pool_maxsize=12)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        return session

    def _apply_cookie_str(self, cookie_str):
        """将 Cookie 字符串解析并写入 Session CookieJar，同步更新 sion_id"""
        if not cookie_str:
            return
        for part in cookie_str.split(';'):
            part = part.strip()
            if '=' not in part:
                continue
            k, v = part.split('=', 1)
            k, v = k.strip(), v.strip()
            if k:
                self.session.cookies.set(k, v, domain="dhvideo.cc", path="/")
                if k in ("sion_id", "sion_id_ok") and v:
                    self.sion_id = v

    def getName(self):
        return self.name

    def init(self, extend=''):
        """支持通过 ext 传入自定义域名或最新 Cookie（如 'attack_key=xxx; sion_id=...'）"""
        if not extend or not isinstance(extend, str):
            return
        ext = extend.strip()
        if ext.startswith('{'):
            try:
                cfg = json.loads(ext)
                if cfg.get('host'):
                    self.host = cfg['host'].rstrip('/')
                    self.cdn = self.host
                if cfg.get('cookie'):
                    self._apply_cookie_str(cfg['cookie'])
                return
            except Exception:
                pass
        if ext.startswith('http'):
            self.host = ext.rstrip('/')
            self.cdn = self.host
        elif '=' in ext:
            self._apply_cookie_str(ext)

    def _sync_session_state(self, response):
        """从响应 Cookie 与页面源码同步最新的 sion_id 与 sion_id_ok"""
        if response is None:
            return
        ck_sid = response.cookies.get("sion_id") or response.cookies.get("sion_id_ok")
        if ck_sid:
            self.sion_id = ck_sid
            self.session.cookies.set("sion_id", ck_sid, domain="dhvideo.cc", path="/")
            self.session.cookies.set("sion_id_ok", ck_sid, domain="dhvideo.cc", path="/")
            return

        m = re.search(r'sion_id=([0-9a-fA-F]{24})', response.text or '')
        if m:
            new_sid = m.group(1)
            if new_sid != self.sion_id:
                self.sion_id = new_sid
                self.session.cookies.set("sion_id", new_sid, domain="dhvideo.cc", path="/")
                self.session.cookies.set("sion_id_ok", new_sid, domain="dhvideo.cc", path="/")

    def _solve_challenge_if_needed(self, html, current_url):
        """检测页面是否返回 JS 防爬验证（attack_key 计算），若存在则自动执行并写入 Cookie"""
        if not html:
            return False
        m_key = re.search(r'attack_key\s*=\s*["\']?(\d+)["\']?', html)
        if m_key:
            self.session.cookies.set("attack_key", m_key.group(1), domain="dhvideo.cc", path="/")
            return True
        m_sid = re.search(r'sion_id_ok\s*=\s*["\']?([0-9a-fA-F]{24})["\']?', html)
        if m_sid:
            sid = m_sid.group(1)
            self.sion_id = sid
            self.session.cookies.set("sion_id", sid, domain="dhvideo.cc", path="/")
            self.session.cookies.set("sion_id_ok", sid, domain="dhvideo.cc", path="/")
            return True
        return False

    def _get(self, url, params=None, allow_redirects=True, timeout=15):
        r = self.session.get(
            url,
            params=params,
            timeout=timeout,
            allow_redirects=allow_redirects,
            verify=False,
        )
        r.encoding = 'utf-8'
        self._sync_session_state(r)
        if self._solve_challenge_if_needed(r.text, r.url):
            r = self.session.get(
                url,
                params=params,
                timeout=timeout,
                allow_redirects=allow_redirects,
                verify=False,
            )
            r.encoding = 'utf-8'
            self._sync_session_state(r.text)
        return r.text

    def _fix_url(self, url, base=None):
        if not url:
            return ''
        url = url.strip()
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('/'):
            return (base or self.host) + url
        return url

    def _fix_pic(self, url):
        """补全封面图片地址（默认走 https://dhvideo.cc/img/id/... 并附带 Referer）"""
        if not url:
            return ''
        url = url.strip()
        if url.startswith('data:'):
            return ''
        full_url = self._fix_url(url, base=self.cdn)
        if full_url.startswith('http') and '@Referer=' not in full_url:
            return f"{full_url}@Referer={self.host}/"
        return full_url

    def _build_url(self, cat_en, **params):
        qs = {"sion_id": self.sion_id}
        for k, v in params.items():
            if v is not None and v != "":
                qs[k] = v
        return f"{self.host}/{cat_en}.html?{urllib.parse.urlencode(qs)}"

    # ==================== 列表解析 ====================

    def _parse_video_card(self, card):
        try:
            a_list = card.xpath('.//a[contains(@class, "aspect-")]')
            if not a_list:
                a_list = [card] if card.tag == 'a' else card.xpath('.//a[@href]')
            if not a_list:
                return None

            target_a = a_list[0]
            href = (target_a.get('href') or '').strip()
            for lk in a_list:
                h = (lk.get('href') or '').strip()
                if re.search(r'/(?:movie|tv|detail|vod)/[^/?#]+?\.html', h):
                    target_a = lk
                    href = h
                    break

            m = re.search(r'/(?:movie|tv|detail|vod)/([^/?#]+?)\.html', href)
            if not m:
                return None
            vod_id = m.group(1)

            vod_pic = ''
            for img in (target_a.xpath('.//img') or card.xpath('.//img')):
                pic = (img.get('src') or img.get('data-src') or '').strip()
                if pic and not pic.startswith('data:'):
                    vod_pic = self._fix_pic(pic)
                    break

            vod_name = ''
            for xpath_expr in ('.//h3/a/text()', './/h3//text()', './/h2//text()'):
                nodes = card.xpath(xpath_expr)
                if nodes:
                    vod_name = ''.join(nodes).strip()
                    if vod_name:
                        break
            if not vod_name:
                img_alt = card.xpath('.//img/@alt')
                if img_alt:
                    vod_name = img_alt[0].strip()
            if not vod_name:
                return None

            badge = card.xpath('.//span[contains(@class, "bg-black")]/text()')
            vod_remarks = badge[0].strip() if badge else ''

            type_text = card.xpath('.//div[contains(@class, "truncate")]/text()')
            vod_type = type_text[0].strip() if type_text else ''

            year = ''
            for yt in card.xpath('.//div[contains(@class, "justify-between")]//span/text()') or card.xpath('.//span/text()'):
                yt = yt.strip()
                if len(yt) == 4 and yt.isdigit() and yt.startswith(('19', '20')):
                    year = yt
                    break

            return {
                "vod_id": vod_id,
                "vod_name": vod_name,
                "vod_pic": vod_pic,
                "vod_remarks": vod_remarks,
                "type_name": vod_type,
                "vod_year": year,
            }
        except Exception:
            return None

    def _parse_video_list(self, html):
        if not html:
            return []
        videos = []
        seen_ids = set()
        try:
            root = etree.HTML(html)
            if root is None:
                return []

            cards = root.xpath(
                '//div[contains(@class, "grid-cols")]'
                '/div[contains(@class, "flex flex-col") and contains(@class, "group")]'
            )

            if not cards:
                seen_elems = set()
                for link in root.xpath('//a[contains(@class, "aspect-")]'):
                    parent = link.getparent()
                    if parent is not None and id(parent) not in seen_elems:
                        seen_elems.add(id(parent))
                        cards.append(parent)

            if not cards:
                seen_elems = set()
                for link in root.xpath('//a[contains(@href, "/movie/") or contains(@href, "/tv/")]'):
                    parent = link.getparent()
                    if parent is not None and id(parent) not in seen_elems:
                        seen_elems.add(id(parent))
                        cards.append(parent)

            for card in cards:
                video = self._parse_video_card(card)
                if video and video["vod_id"] not in seen_ids:
                    seen_ids.add(video["vod_id"])
                    videos.append(video)
        except Exception:
            pass
        return videos

    def _parse_pagecount(self, html):
        total = 1
        if not html:
            return total
        try:
            root = etree.HTML(html)
            if root is None:
                return total
            for href in root.xpath('//a[contains(@href, "page=")]/@href'):
                m = re.search(r'page=(\d+)', href)
                if m:
                    total = max(total, int(m.group(1)) + 1)
        except Exception:
            pass
        return total

    # ==================== 首页与频道筛选 ====================

    def homeContent(self, filter):
        classes = [
            {"type_name": "电影", "type_id": "1"},
            {"type_name": "电视剧", "type_id": "2"},
            {"type_name": "综艺", "type_id": "3"},
            {"type_name": "动漫", "type_id": "4"},
            {"type_name": "短剧", "type_id": "5"},
        ]

        area_vals = [
            {"n": "全部", "v": ""},
            {"n": "中国大陆", "v": "中国大陆"},
            {"n": "中国香港", "v": "中国香港"},
            {"n": "中国台湾", "v": "中国台湾"},
            {"n": "美国", "v": "美国"},
            {"n": "日本", "v": "日本"},
            {"n": "韩国", "v": "韩国"},
            {"n": "英国", "v": "英国"},
            {"n": "法国", "v": "法国"},
            {"n": "德国", "v": "德国"},
            {"n": "意大利", "v": "意大利"},
            {"n": "印度", "v": "印度"},
            {"n": "泰国", "v": "泰国"},
            {"n": "加拿大", "v": "加拿大"},
            {"n": "西班牙", "v": "西班牙"},
            {"n": "俄罗斯", "v": "俄罗斯"},
            {"n": "澳大利亚", "v": "澳大利亚"},
            {"n": "菲律宾", "v": "菲律宾"},
            {"n": "其他", "v": "其他"},
        ]

        class_vals = [
            {"n": "全部", "v": ""},
            {"n": "剧情", "v": "剧情"},
            {"n": "喜剧", "v": "喜剧"},
            {"n": "动作", "v": "动作"},
            {"n": "爱情", "v": "爱情"},
            {"n": "惊悚", "v": "惊悚"},
            {"n": "犯罪", "v": "犯罪"},
            {"n": "恐怖", "v": "恐怖"},
            {"n": "悬疑", "v": "悬疑"},
            {"n": "冒险", "v": "冒险"},
            {"n": "奇幻", "v": "奇幻"},
            {"n": "科幻", "v": "科幻"},
            {"n": "院线", "v": "院线"},
            {"n": "家庭", "v": "家庭"},
            {"n": "历史", "v": "历史"},
            {"n": "战争", "v": "战争"},
            {"n": "纪录片", "v": "纪录片"},
            {"n": "古装", "v": "古装"},
            {"n": "音乐", "v": "音乐"},
            {"n": "动画", "v": "动画"},
            {"n": "传记", "v": "传记"},
            {"n": "武侠", "v": "武侠"},
            {"n": "运动", "v": "运动"},
            {"n": "短片", "v": "短片"},
        ]

        current_year = datetime.now().year
        year_vals = [{"n": "全部", "v": ""}] + [
            {"n": str(y), "v": str(y)} for y in range(current_year, 2002, -1)
        ]

        order_vals = [
            {"n": "默认", "v": ""},
            {"n": "最新", "v": "time"},
            {"n": "最热", "v": "play_hot"},
        ]

        filter_items = [
            {"key": "area", "name": "地区", "value": area_vals},
            {"key": "class", "name": "分类", "value": class_vals},
            {"key": "year", "name": "年份", "value": year_vals},
            {"key": "order", "name": "排序", "value": order_vals},
        ]

        return {
            "class": classes,
            "filters": {c["type_id"]: filter_items for c in classes},
        }

    def homeVideoContent(self):
        try:
            html = self._get(f"{self.host}/?sion_id={self.sion_id}")
            videos = self._parse_video_list(html)
            if not videos:
                html = self._get(self._build_url("dianying", sort_field="play_hot"))
                videos = self._parse_video_list(html)
            return {"list": videos}
        except Exception:
            return {"list": []}

    # ==================== 分类接口 ====================

    def categoryContent(self, tid, pg, filter, extend):
        try:
            if isinstance(extend, str) and extend:
                try:
                    extend = json.loads(extend)
                except Exception:
                    extend = {}
            elif not isinstance(extend, dict):
                extend = {}

            cat_en = self._cat_map.get(str(tid), "dianying")
            page_num = max(int(pg), 1)
            page_zero = page_num - 1

            url = self._build_url(
                cat_en,
                page=str(page_zero) if page_zero > 0 else None,
                area=extend.get('area', ''),
                **{"class": extend.get('class', '')},
                year=extend.get('year', ''),
                sort_field=extend.get('order', ''),
            )
            html = self._get(url)
            videos = self._parse_video_list(html)

            total_pages = self._parse_pagecount(html)
            return {
                'list': videos,
                'page': page_num,
                'pagecount': total_pages,
                'limit': len(videos),
                'total': total_pages * len(videos) if videos else 0,
            }
        except Exception:
            return {'list': [], 'page': 1, 'pagecount': 0, 'limit': 0, 'total': 0}

    # ==================== 详情接口 ====================

    def detailContent(self, ids):
        try:
            if not ids:
                return {'list': []}
            vod_id = str(ids[0]).strip('/').split('/')[-1]
            if vod_id.endswith('.html'):
                vod_id = vod_id[:-5]

            html = ''
            for prefix in ('movie', 'tv'):
                test_url = f"{self.host}/{prefix}/{vod_id}.html?sion_id={self.sion_id}"
                try:
                    r = self.session.get(test_url, timeout=15, allow_redirects=False, verify=False)
                    if r.status_code == 200:
                        r.encoding = 'utf-8'
                        self._sync_session_state(r)
                        if '<h1' in r.text:
                            html = r.text
                            break
                except Exception:
                    continue

            if not html:
                html = self._get(f"{self.host}/movie/{vod_id}.html?sion_id={self.sion_id}")

            root = etree.HTML(html)
            if root is None:
                return {'list': []}

            title_h1 = root.xpath('//h1/text()')
            vod_name = title_h1[0].strip() if title_h1 else ''
            if not vod_name:
                title_tag = root.xpath('//title/text()')
                vod_name = title_tag[0].split('_')[0].strip() if title_tag else ''

            vod_year = ''
            for s in (
                root.xpath('//h1/following-sibling::span/text()')
                + root.xpath('//div[contains(@class, "text-lg")]//span/text()')
            ):
                m = re.search(r'(\d{4})', s)
                if m:
                    vod_year = m.group(1)
                    break

            pic_img = root.xpath('//div[contains(@class, "vk-card")]//img') or root.xpath('//img[contains(@src, "/img/id/")]')
            vod_pic = self._fix_pic(
                (pic_img[0].get('src') or pic_img[0].get('data-src', '')) if pic_img else ''
            )

            type_link = root.xpath('//div[contains(@class, "flex flex-wrap")]//a[contains(@class, "vk-link")]/text()')
            vod_type = type_link[0].strip() if type_link else ''

            area_link = root.xpath('//a[contains(@href, "area=")]/text()')
            vod_area = area_link[0].strip() if area_link else ''

            class_links = root.xpath('//span[contains(@class, "text-[#666]")]//a[contains(@href, "class=")]/text()')
            vod_class = ', '.join(c.strip() for c in class_links if c.strip())

            director_links = root.xpath('//div[contains(., "导演")]//a[contains(@href, "director=")]/text()')
            vod_director = ', '.join(d.strip() for d in director_links if d.strip())

            actor_links = root.xpath('//div[contains(., "主演")]//a[contains(@href, "actor=")]/text()')
            vod_actor = ', '.join(a.strip() for a in actor_links if a.strip())

            desc_nodes = (
                root.xpath('//div[contains(@class, "reset-style")]//p/text()')
                or root.xpath('//div[contains(@class, "reset-style")]/text()')
            )
            vod_content = '\n'.join(d.strip() for d in desc_nodes if d.strip())

            vod_play_from = []
            vod_play_url = []
            for idx, ep_list in enumerate(root.xpath('//div[contains(@class, "episode-list")]')):
                ep_links = ep_list.xpath('.//a[contains(@class, "episode-button")]')
                if not ep_links:
                    continue

                origin = (ep_links[0].get('data-origin') or '').strip()
                if origin.endswith('m3u8'):
                    origin = origin[:-4]
                source_name = origin or f'线路{idx + 1}'

                play_list = []
                for a in ep_links:
                    ep_name = (a.get('data-title') or '').strip()
                    if not ep_name:
                        btn = a.xpath('.//button/text()')
                        ep_name = btn[0].strip() if btn else ''
                    if not ep_name:
                        ep_name = (a.get('title') or '').strip()
                    if not ep_name:
                        alt = a.xpath('.//img/@alt')
                        ep_name = alt[0].strip() if alt else ''

                    href = a.get('href', '').strip()
                    if ep_name and href:
                        play_list.append(f"{ep_name}${self._fix_url(href)}")

                if play_list:
                    vod_play_from.append(source_name)
                    vod_play_url.append("#".join(play_list))

            return {
                'list': [{
                    "vod_id": vod_id,
                    "vod_name": vod_name,
                    "vod_pic": vod_pic,
                    "vod_type": vod_type,
                    "vod_area": vod_area,
                    "vod_year": vod_year,
                    "vod_class": vod_class,
                    "vod_actor": vod_actor,
                    "vod_director": vod_director,
                    "vod_content": vod_content,
                    "vod_play_from": "$$$".join(vod_play_from) if vod_play_from else "默认",
                    "vod_play_url": "$$$".join(vod_play_url),
                }]
            }
        except Exception:
            return {'list': []}

    # ==================== 播放接口与本地代理 ====================

    def _get_proxy_base(self):
        if hasattr(self, 'getProxyUrl'):
            try:
                base = self.getProxyUrl()
                if base:
                    return base
            except Exception:
                pass
        return f"http://127.0.0.1:9978/proxy?do=py&siteKey={urllib.parse.quote(self.name)}"

    def _build_play_result(self, url, parse=0, full_header=False, referer=None):
        ref = referer or f"{self.host}/"
        if full_header:
            header = dict(self.header)
            header["Referer"] = ref
        else:
            header = {
                "User-Agent": self.header["User-Agent"],
                "Referer": ref,
            }

        if parse == 0 and url.startswith("https://"):
            proxy_base = self._get_proxy_base()
            sep = "&" if "?" in proxy_base else "?"
            enc_url = urllib.parse.quote(url, safe="")
            enc_ref = urllib.parse.quote(ref, safe="")
            proxy_url = f"{proxy_base}{sep}type=m3u8&url={enc_url}&ref={enc_ref}"
            return {
                "parse": 0,
                "playUrl": "",
                "url": proxy_url,
                "header": json.dumps(header, ensure_ascii=False),
            }

        return {
            "parse": parse,
            "playUrl": "",
            "url": url,
            "header": json.dumps(header, ensure_ascii=False),
        }

    def _decode_js_escapes(self, raw_str):
        s = re.sub(
            r'\\\\u([0-9a-fA-F]{4})',
            lambda mm: chr(int(mm.group(1), 16)),
            raw_str,
        )
        s = re.sub(
            r'\\u([0-9a-fA-F]{4})',
            lambda mm: chr(int(mm.group(1), 16)),
            s,
        )
        return s.replace('\\/', '/')

    def _extract_aa_url(self, html):
        if not html:
            return None

        for pat in (
            r"aa\s*:\s*JSON\.parse\s*\(\s*'(\{.*?\})'\s*\)",
            r'aa\s*:\s*JSON\.parse\s*\(\s*"(\{.*?\})"\s*\)',
        ):
            m = re.search(pat, html, re.DOTALL)
            if m:
                decoded = self._decode_js_escapes(m.group(1))
                try:
                    aa_data = json.loads(decoded)
                    url = (aa_data.get('url') or '').strip()
                    if url:
                        return url
                except Exception:
                    pass

        decoded_html = self._decode_js_escapes(html)
        for pat in (
            r'["\'`]((?:https?:)?//[^"\'`\s<>]*xgplay[^"\'`\s<>]+\.m3u8[^"\'`\s<>]*)["\'`]',
            r'["\'`]((?:https?:)?//[^"\'`\s<>]+/index\.m3u8[^"\'`\s<>]*)["\'`]',
            r'["\'`]url["\'`]?\s*:\s*["\'`]((?:https?:)?//[^"\'`\s<>]+|/api/[^"\'`\s<>]+)["\'`]',
            r'\burl\s*:\s*["\'`]((?:https?:)?//[^"\'`\s<>]+|/api/[^"\'`\s<>]+)["\'`]',
            r'["\'`](/api/m3u8[^"\'`\s<>]*)["\'`]',
        ):
            m = re.search(pat, decoded_html)
            if m:
                url = m.group(1).strip()
                if url and not url.endswith(('.js', '.css', '.html', '.png', '.jpg')):
                    return url

        return None

    def _resolve_play_url(self, url):
        visited = set()
        current = self._fix_url(url)

        for _ in range(10):
            if not current or current in visited:
                break
            visited.add(current)

            try:
                r = self.session.get(current, timeout=15, allow_redirects=True, verify=False)
            except Exception:
                return current

            final_url = r.url or current
            text = r.text or ''

            if '#EXT-X-STREAM-INF' in text:
                sub_urls = [
                    urllib.parse.urljoin(final_url, line.strip())
                    for line in text.splitlines()
                    if line.strip() and not line.strip().startswith('#')
                ]
                if not sub_urls:
                    return final_url

                fallback = None
                for sub_url in sub_urls:
                    if sub_url in visited:
                        continue
                    try:
                        sr = self.session.get(sub_url, timeout=12, allow_redirects=True, verify=False)
                        sub_final = sr.url or sub_url
                        sub_text = sr.text or ''
                        if '#EXTINF' in sub_text:
                            if '.m3u8' in urllib.parse.urlparse(sub_final).path.lower():
                                return sub_final
                            if fallback is None:
                                fallback = sub_final
                    except Exception:
                        continue

                if fallback:
                    return fallback
                current = sub_urls[0]
                continue

            if '#EXTINF' in text or self.isVideoFormat(final_url):
                return final_url
            return final_url

        return current

    def playerContent(self, flag, id, vipFlags):
        play_url = ''
        try:
            if not id:
                return {"parse": 0, "playUrl": "", "url": ""}

            play_url = id if id.startswith('http') else self._fix_url(id)
            html = self._get(play_url)

            real_url = self._extract_aa_url(html)
            if real_url:
                resolved = self._resolve_play_url(real_url)
                if resolved:
                    return self._build_play_result(resolved, parse=0, referer=f"{self.host}/")

            decoded_html = self._decode_js_escapes(html)
            m3u8_match = re.search(r'["\'`]((?:https?:)?//[^"\'`\s<>]+\.m3u8[^"\'`\s<>]*)["\'`]', decoded_html)
            if m3u8_match:
                return self._build_play_result(self._fix_url(m3u8_match.group(1)), parse=0, referer=f"{self.host}/")

            video_match = re.search(
                r'["\'`]((?:https?:)?//[^"\'`\s<>]+\.(?:mp4|flv|ts|mkv)[^"\'`\s<>]*)["\'`]',
                decoded_html,
            )
            if video_match:
                return self._build_play_result(self._fix_url(video_match.group(1)), parse=0, referer=f"{self.host}/")

            return self._build_play_result(play_url, parse=1, full_header=True, referer=play_url)
        except Exception:
            if play_url:
                return self._build_play_result(play_url, parse=1, full_header=True, referer=play_url)
            return {"parse": 0, "playUrl": "", "url": ""}

    def localProxy(self, params):
        target_url = urllib.parse.unquote(params.get("url", ""))
        ref = urllib.parse.unquote(params.get("ref", f"{self.host}/"))
        if not target_url:
            return [404, "text/plain", b"Missing url"]

        req_headers = {
            "User-Agent": self.header["User-Agent"],
            "Referer": ref,
        }
        try:
            r = self.session.get(
                target_url,
                headers=req_headers,
                timeout=15,
                allow_redirects=True,
                verify=False,
            )
            final_url = r.url or target_url
            content_type = r.headers.get("Content-Type", "application/vnd.apple.mpegurl")
            proxy_base = self._get_proxy_base()
            sep = "&" if "?" in proxy_base else "?"
            enc_ref = urllib.parse.quote(ref, safe="")

            if ".m3u8" in final_url.lower() or r.text.lstrip().startswith("#EXTM3U"):
                lines = []
                for line in r.text.splitlines():
                    stripped = line.strip()
                    if not stripped:
                        lines.append(line)
                        continue
                    if stripped.startswith("#EXT-X-KEY") and 'URI="' in stripped:
                        def _rewrite_key_uri(match):
                            abs_key = urllib.parse.urljoin(final_url, match.group(1))
                            if abs_key.startswith("https://"):
                                enc_key = urllib.parse.quote(abs_key, safe="")
                                return f'URI="{proxy_base}{sep}type=key&url={enc_key}&ref={enc_ref}"'
                            return f'URI="{abs_key}"'

                        lines.append(re.sub(r'URI="([^"]+)"', _rewrite_key_uri, stripped))
                    elif not stripped.startswith("#"):
                        abs_seg = urllib.parse.urljoin(final_url, stripped)
                        if abs_seg.startswith("https://"):
                            enc_seg = urllib.parse.quote(abs_seg, safe="")
                            seg_type = "m3u8" if ".m3u8" in abs_seg.lower() else "ts"
                            lines.append(f"{proxy_base}{sep}type={seg_type}&url={enc_seg}&ref={enc_ref}")
                        else:
                            lines.append(abs_seg)
                    else:
                        lines.append(line)
                return [200, "application/vnd.apple.mpegurl", "\n".join(lines).encode("utf-8")]

            return [r.status_code, content_type, r.content]
        except Exception as e:
            return [502, "text/plain", str(e).encode("utf-8")]

    # ==================== 搜索接口 ====================

    def searchContent(self, key, quick, pg='1'):
        try:
            page_num = max(int(pg), 1)
            params = {
                "name": key,
                "page": str(page_num - 1),
                "sort_field": "_id",
                "sion_id": self.sion_id,
            }
            html = self._get(f"{self.host}/s.html", params=params)
            videos = self._parse_video_list(html)
            total_pages = self._parse_pagecount(html)
            return {
                'list': videos,
                'page': page_num,
                'pagecount': total_pages,
                'limit': len(videos),
                'total': total_pages * len(videos) if videos else 0,
            }
        except Exception:
            return {'list': [], 'page': 1, 'pagecount': 0, 'limit': 0, 'total': 0}

    # ==================== 辅助方法 ====================

    def isVideoFormat(self, url):
        if not url:
            return False
        path = urllib.parse.urlparse(url).path.lower()
        return path.endswith(self.VIDEO_EXTS)

    def manualVideoCheck(self):
        pass

    def destroy(self):
        if hasattr(self, 'session') and self.session:
            self.session.close()

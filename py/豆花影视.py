# coding=utf-8
"""
豆花影视 (dhvideo.cc) 爬虫
适配影视仓 / OK影视 / TVBox 等空壳影视APP

接口规范：
- homeContent(filter)                   → {"class":[...], "filters":{...}}
- homeVideoContent()                    → {"list":[...]}
- categoryContent(tid,pg,filter,extend) → {"list":[...], "page":..., "pagecount":..., ...}
- detailContent(ids)                    → {"list":[{...}]}
- playerContent(flag,id,vipFlags)       → {"parse":..., "url":..., "header":...}
- searchContent(key,quick,pg)           → {"list":[...], ...}
"""

import re
import json
import urllib.parse
from datetime import datetime
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from lxml import etree
from base.spider import Spider


class Spider(Spider):
    VIDEO_EXTS = ('.m3u8', '.mp4', '.flv', '.ts', '.mkv', '.avi', '.mov')

    def __init__(self):
        self.name = "dhys"
        self.host = "https://dhvideo.cc"
        self.cdn = "https://pic2.tupian.click"
        self.sion_id = "6a7021e3d742658065a970b4"
        self.header = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': self.host,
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

    def _create_session(self):
        """建立复用连接池并支持自动重试的 Session"""
        session = requests.Session()
        session.headers.update(self.header)
        retries = Retry(
            total=2,
            backoff_factor=0.3,
            status_forcelist=(500, 502, 503, 504),
            allowed_methods=("GET", "POST"),
        )
        adapter = HTTPAdapter(max_retries=retries, pool_connections=10, pool_maxsize=10)
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        return session

    def getName(self):
        return self.name

    def init(self, extend=''):
        pass

    def _get(self, url, params=None, allow_redirects=True, timeout=15):
        """发送 GET 请求并返回响应文本"""
        r = self.session.get(url, params=params, timeout=timeout, allow_redirects=allow_redirects)
        r.encoding = 'utf-8'
        return r.text

    def _post(self, url, data=None, timeout=15):
        """发送 POST 请求并返回响应文本"""
        r = self.session.post(url, data=data, timeout=timeout)
        r.encoding = 'utf-8'
        return r.text

    def _fix_url(self, url, base=None):
        """修复相对 URL 为绝对 URL"""
        if not url:
            return ''
        url = url.strip()
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('/'):
            return (base or self.host) + url
        return url

    def _fix_pic(self, url):
        """修复图片 URL，优先补全 CDN 域名"""
        return self._fix_url(url, base=self.cdn)

    def _build_url(self, path, **params):
        """构建带默认 sion_id 的完整 URL"""
        qs = {"sion_id": self.sion_id}
        for k, v in params.items():
            if v is not None and v != "":
                qs[k] = v
        return f"{self.host}/{path.lstrip('/')}?{urllib.parse.urlencode(qs)}"

    def _build_play_result(self, url, parse=0, full_header=False):
        """统一构造 playerContent 返回结构"""
        header = self.header if full_header else {
            "User-Agent": self.header["User-Agent"],
            "Referer": self.host,
        }
        return {
            "parse": parse,
            "playUrl": "",
            "url": url,
            "header": json.dumps(header, ensure_ascii=False),
        }

    # ==================== 列表解析 ====================

    def _parse_video_card(self, card):
        """解析单个视频卡片"""
        try:
            a_list = card.xpath('.//a[contains(@class, "aspect-")]')
            if not a_list:
                a_list = [card] if card.tag == 'a' else card.xpath('.//a')
            if not a_list:
                return None

            a = a_list[0]
            href = a.get('href', '').strip()
            if not href:
                return None

            # 保留完整 id（含 -数字 后缀），避免详情页触发 302
            m = re.search(r'/(?:movie|tv)/([^/]+?)\.html', href)
            vod_id = m.group(1) if m else href

            # 图片
            img = a.xpath('.//img') or card.xpath('.//img')
            vod_pic = ''
            if img:
                vod_pic = img[0].get('data-src') or img[0].get('src', '')
            vod_pic = self._fix_pic(vod_pic)

            # 标题
            vod_name = ''
            title_nodes = card.xpath('.//h3/a/text()') or card.xpath('.//h3//text()')
            if title_nodes:
                vod_name = ''.join(title_nodes).strip()
            if not vod_name:
                img_alt = a.xpath('.//img/@alt')
                if img_alt:
                    vod_name = img_alt[0].strip()
            if not vod_name:
                return None

            # 备注（badge）
            badge = card.xpath('.//span[contains(@class, "bg-black/60")]/text()')
            vod_remarks = badge[0].strip() if badge else ''

            # 类型与年份
            type_text = card.xpath('.//div[contains(@class, "truncate")]/text()')
            vod_type = type_text[0].strip() if type_text else ''

            year = ''
            for yt in card.xpath('.//div[contains(@class, "justify-between")]//span/text()'):
                yt = yt.strip()
                if len(yt) == 4 and yt.isdigit():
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
        """解析视频列表页"""
        if not html:
            return []
        videos = []
        try:
            root = etree.HTML(html)
            if root is None:
                return []

            cards = root.xpath(
                '//div[contains(@class, "grid-cols")]'
                '/div[contains(@class, "flex flex-col") and contains(@class, "group")]'
            )
            if not cards:
                img_links = root.xpath('//a[contains(@class, "aspect-")]/..')
                seen = set()
                cards = []
                for link in img_links:
                    c = link.getparent() if link.tag == 'a' else link
                    if c is not None and id(c) not in seen:
                        seen.add(id(c))
                        cards.append(c)

            for card in cards:
                video = self._parse_video_card(card)
                if video:
                    videos.append(video)
        except Exception:
            pass
        return videos

    def _parse_pagecount(self, html):
        """解析总页数"""
        total = 1
        if not html:
            return total
        try:
            root = etree.HTML(html)
            if root is None:
                return total
            for href in root.xpath('//section[contains(@class, "mt-12")]//a[contains(@href, "page=")]/@href'):
                m = re.search(r'page=(\d+)', href)
                if m:
                    total = max(total, int(m.group(1)) + 1)  # 0-based → 1-based
        except Exception:
            pass
        return total

    # ==================== 首页接口 ====================

    def homeContent(self, filter):
        classes = [
            {"type_name": "电影", "type_id": "1"},
            {"type_name": "电视剧", "type_id": "2"},
            {"type_name": "综艺", "type_id": "3"},
            {"type_name": "动漫", "type_id": "4"},
            {"type_name": "短剧", "type_id": "5"},
        ]

        areas = [
            "中国大陆", "中国香港", "中国台湾", "美国", "日本", "韩国",
            "英国", "法国", "德国", "意大利", "印度", "泰国",
            "加拿大", "西班牙", "俄罗斯", "澳大利亚", "菲律宾", "其他",
        ]
        area_vals = [{"n": "全部", "v": ""}] + [{"n": a, "v": a} for a in areas]

        genres = [
            "剧情", "喜剧", "动作", "爱情", "惊悚", "犯罪", "恐怖", "悬疑",
            "冒险", "奇幻", "科幻", "院线", "家庭", "历史", "战争", "纪录片",
            "古装", "音乐", "动画", "传记", "武侠", "运动", "短片",
        ]
        class_vals = [{"n": "全部", "v": ""}] + [{"n": g, "v": g} for g in genres]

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
        """首页推荐列表"""
        try:
            url = f"{self.host}/?sion_id={self.sion_id}"
            html = self._get(url)
            return {"list": self._parse_video_list(html)}
        except Exception:
            return {"list": []}

    # ==================== 分类接口 ====================

    def categoryContent(self, tid, pg, filter, extend):
        """分类内容列表"""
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
                f"{cat_en}.html",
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

    def _fetch_detail_html(self, vod_id):
        """单次请求获取详情页 HTML（避免先 probe 再重抓同一页面）"""
        for prefix in ('movie', 'tv'):
            url = f"{self.host}/{prefix}/{vod_id}.html?sion_id={self.sion_id}"
            try:
                r = self.session.get(url, timeout=15, allow_redirects=False)
                if r.status_code == 200:
                    r.encoding = 'utf-8'
                    if '<h1' in r.text:
                        return r.text
            except Exception:
                continue
        # 兜底允许重定向抓取
        return self._get(f"{self.host}/movie/{vod_id}.html?sion_id={self.sion_id}")

    def detailContent(self, ids):
        """获取视频详情"""
        try:
            if not ids:
                return {'list': []}
            vod_id = ids[0]
            html = self._fetch_detail_html(vod_id)
            root = etree.HTML(html)
            if root is None:
                return {'list': []}

            # 标题
            title_h1 = root.xpath('//h1/text()')
            if title_h1:
                vod_name = title_h1[0].strip()
            else:
                title_tag = root.xpath('//title/text()')
                vod_name = title_tag[0].split('_')[0].strip() if title_tag else ''

            # 年份
            vod_year = ''
            year_candidates = (
                root.xpath('//h1/following-sibling::span/text()')
                + root.xpath('//div[contains(@class, "text-lg")]//span/text()')
            )
            for s in year_candidates:
                m = re.search(r'(\d{4})', s)
                if m:
                    vod_year = m.group(1)
                    break

            # 封面
            pic_img = root.xpath('//div[contains(@class, "vk-card")]//img')
            vod_pic = self._fix_pic(
                (pic_img[0].get('src') or pic_img[0].get('data-src', '')) if pic_img else ''
            )

            # 类型、地区、标签、导演、主演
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

            # 简介
            desc_nodes = (
                root.xpath('//div[contains(@class, "reset-style")]//p/text()')
                or root.xpath('//div[contains(@class, "reset-style")]/text()')
            )
            vod_content = '\n'.join(d.strip() for d in desc_nodes if d.strip())

            # 播放列表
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

    # ==================== 播放接口 ====================

    def _extract_aa_url(self, html):
        """从播放页 xg_video_player_doc.aa 提取真实视频 URL"""
        for pat in (
            r"aa\s*:\s*JSON\.parse\s*\(\s*'(\{.*?\})'\s*\)",
            r'aa\s*:\s*JSON\.parse\s*\(\s*"(\{.*?\})"\s*\)',
        ):
            m = re.search(pat, html, re.DOTALL)
            if not m:
                continue
            aa_json = re.sub(
                r'\\\\u([0-9a-fA-F]{4})',
                lambda mm: chr(int(mm.group(1), 16)),
                m.group(1),
            )
            aa_json = aa_json.replace('\\u0022', '"').replace('\\/', '/')
            try:
                aa_data = json.loads(aa_json)
                url = (aa_data.get('url') or '').strip()
                if url:
                    return url
            except Exception:
                continue
        return None

    def _resolve_play_url(self, url):
        """递归解析多级 m3u8，返回最终可播放的媒体播放列表 URL"""
        visited = set()
        current = self._fix_url(url)

        for _ in range(10):
            if not current or current in visited:
                break
            visited.add(current)

            try:
                r = self.session.get(current, timeout=15, allow_redirects=True)
            except Exception:
                return current

            final_url = r.url or current
            text = r.text or ''

            # 主播放列表：含 EXT-X-STREAM-INF，提取子流继续跟进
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
                        sr = self.session.get(sub_url, timeout=12, allow_redirects=True)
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

            # 媒体播放列表或视频直链
            if '#EXTINF' in text or self.isVideoFormat(final_url):
                return final_url
            return final_url

        return current

    def playerContent(self, flag, id, vipFlags):
        """解析播放地址"""
        try:
            play_url = id if id.startswith('http') else self._fix_url(id)
            html = self._get(play_url)

            # 主路径：解析 aa 字段中的真实地址
            real_url = self._extract_aa_url(html)
            if real_url:
                resolved = self._resolve_play_url(real_url)
                if resolved:
                    return self._build_play_result(resolved, parse=0)

            # 兜底1：直接匹配 m3u8 链接
            m3u8_match = re.search(r'["\'](https?://[^"\'\s<>]+\.m3u8[^"\'\s<>]*)["\']', html)
            if m3u8_match:
                return self._build_play_result(m3u8_match.group(1), parse=0)

            # 兜底2：直接匹配常见视频直链
            video_match = re.search(
                r'["\'](https?://[^"\'\s<>]+\.(?:mp4|flv|ts|mkv)[^"\'\s<>]*)["\']',
                html,
            )
            if video_match:
                return self._build_play_result(video_match.group(1), parse=0)

            # 最终兜底：交给壳内置嗅探器解析
            return self._build_play_result(play_url, parse=1, full_header=True)
        except Exception:
            return {"parse": 0, "playUrl": "", "url": ""}

    # ==================== 搜索接口 ====================

    def searchContent(self, key, quick, pg='1'):
        """关键词搜索"""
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
        """判断 URL 路径是否为直链视频格式（忽略 query 参数）"""
        if not url:
            return False
        path = urllib.parse.urlparse(url).path.lower()
        return path.endswith(self.VIDEO_EXTS)

    def manualVideoCheck(self):
        pass

    def localProxy(self, params):
        return None

    def destroy(self):
        if hasattr(self, 'session') and self.session:
            self.session.close()

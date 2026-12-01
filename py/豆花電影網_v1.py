# coding=utf-8
"""
豆花电影网 (dhvideo.cc) 爬虫
适配影视仓 / OK影视 / TVBox / 修狗TV / Yumilo 等空壳影视APP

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
import urllib3
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from lxml import etree
from base.spider import Spider

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class Spider(Spider):
    VIDEO_EXTS = ('.m3u8', '.mp4', '.flv', '.ts', '.mkv', '.avi', '.mov')
    DEFAULT_SION_ID = "6b0d01fe723c646cb74cf298"
    EXCLUDED_SLUGS = frozenset({
        'index', 's', 'dianying', 'dianshiju', 'zongyi', 'dongman', 'duanju',
        'login', 'register', 'user', 'about', 'help', 'map', 'rss', 'gbook',
    })

    def __init__(self):
        self.name = "dhdyw"
        self.host = "https://dhvideo.cc"
        self.cdn = "https://pic2.tupian.click"
        self.sion_id = self.DEFAULT_SION_ID
        self.header = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': f"{self.host}/",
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
        """建立支持连接池复用与自动重试的 Session"""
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

    def getName(self):
        return self.name

    def init(self, extend=''):
        if extend and isinstance(extend, str) and extend.startswith('http'):
            self.host = extend.rstrip('/')

    # ==================== 会话与 URL 构造 ====================

    def _sync_sion_id(self, text):
        """持续从页面源码或跳转链接同步最新 sion_id"""
        if not text:
            return
        m = re.search(r'sion_id=([0-9a-fA-F]{24})', text)
        if m:
            self.sion_id = m.group(1)

    def _refresh_session(self):
        """刷新 Cookie 与最新 sion_id"""
        try:
            r = self.session.get(f"{self.host}/", timeout=15, allow_redirects=True, verify=False)
            r.encoding = 'utf-8'
            self._sync_sion_id(r.url)
            self._sync_sion_id(r.text)
            return r.text
        except Exception:
            return ''

    def _get(self, url, params=None, allow_redirects=True, timeout=15):
        """发送 GET 请求并同步 sion_id"""
        r = self.session.get(
            url,
            params=params,
            timeout=timeout,
            allow_redirects=allow_redirects,
            verify=False,
        )
        r.encoding = 'utf-8'
        self._sync_sion_id(r.url)
        self._sync_sion_id(r.text)
        return r.text

    def _fix_url(self, url, base=None):
        """补全相对链接为绝对链接"""
        if not url:
            return ''
        url = url.strip()
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('/'):
            return (base or self.host) + url
        return url

    def _fix_pic(self, url):
        """补全封面图片地址"""
        if not url:
            return ''
        url = url.strip()
        if url.startswith('data:'):
            return ''
        return self._fix_url(url, base=self.cdn)

    def _build_url(self, path, **params):
        """构造带最新 sion_id 的查询链接"""
        qs = {"sion_id": self.sion_id}
        for k, v in params.items():
            if v is not None and v != "":
                qs[k] = v
        return f"{self.host}/{path.lstrip('/')}?{urllib.parse.urlencode(qs)}"

    # ==================== 片卡解析（针对 group-hover / tupian.click 特征优化） ====================

    def _normalize_detail_id(self, href):
        """提取合法详情页路径作为 vod_id（如 movie/xxx 或 tv/xxx）"""
        if not href:
            return ''
        parsed = urllib.parse.urlparse(href.strip())
        path = parsed.path.strip('/')
        if not path.endswith('.html'):
            return ''
        slug_path = path[:-5]
        if '/' not in slug_path and slug_path in self.EXCLUDED_SLUGS:
            return ''
        if slug_path.startswith('play/'):
            return ''
        return slug_path

    def _extract_card_pic(self, card):
        """优先提取 <img src="https://pic2.tupian.click/img/id/..."> 封面图"""
        for img in card.xpath('.//img'):
            for attr in ('src', 'data-src', 'data-original', 'data-lazy-src'):
                val = (img.get(attr) or '').strip()
                if val and not val.startswith('data:'):
                    return self._fix_pic(val)
        return ''

    def _locate_card_from_img(self, img):
        """从封面 <img> 向上回溯至独立片卡容器（命中 class 含 group 或单一影片边界）"""
        curr = img
        best = None
        for _ in range(5):
            parent = curr.getparent()
            if parent is None or parent.tag in ('body', 'html', 'main', 'section', 'ul'):
                break

            vids = set()
            for a in parent.xpath('.//a[@href]'):
                vid = self._normalize_detail_id(a.get('href', ''))
                if vid:
                    vids.add(vid)

            # 一旦出现超过 1 个不同影片链接，说明进入列表外层容器，停止并退回上一层
            if len(vids) > 1:
                return best or curr

            if len(vids) == 1:
                best = parent
                cls_tokens = (parent.get('class') or '').split()
                if 'group' in cls_tokens:
                    return parent

            curr = parent
        return best

    def _parse_single_card(self, card):
        """解析单张视频卡片字段"""
        try:
            vod_id = ''
            detail_links = []
            for a in card.xpath('.//a[@href]'):
                vid = self._normalize_detail_id(a.get('href', ''))
                if vid:
                    vod_id = vid
                    detail_links.append(a)
            if not vod_id:
                return None

            # 1. 封面图
            vod_pic = self._extract_card_pic(card)

            # 2. 片名（优先 h3/h2 标题，其次无图链接文本，最后兜底 img alt 属性）
            vod_name = ''
            for tag_xpath in ('.//h3//text()', './/h2//text()', './/h4//text()'):
                nodes = card.xpath(tag_xpath)
                if nodes:
                    vod_name = ''.join(nodes).strip()
                    if vod_name:
                        break

            if not vod_name:
                for lk in detail_links:
                    if not lk.xpath('.//img'):
                        txt = ''.join(lk.itertext()).strip()
                        if txt:
                            vod_name = txt
                            break

            if not vod_name:
                for img in card.xpath('.//img[@alt]'):
                    alt = (img.get('alt') or '').strip()
                    if alt:
                        vod_name = alt
                        break

            if not vod_name:
                return None

            # 3. 角标备注（更新至XX集 / HD / 评分）
            vod_remarks = ''
            for badge_xpath in (
                './/span[contains(@class, "bg-black")]//text()',
                './/span[contains(@class, "absolute")]//text()',
            ):
                badge = card.xpath(badge_xpath)
                if badge:
                    vod_remarks = ''.join(badge).strip()
                    if vod_remarks:
                        break

            # 4. 类型与年份
            type_nodes = card.xpath('.//div[contains(@class, "truncate")]//text()')
            vod_type = ''.join(type_nodes).strip() if type_nodes else ''

            year = ''
            for yt in card.xpath('.//span/text()'):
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
        """解析列表页片卡（结合图片锚点与链接聚合，确保不漏任何一张片卡）"""
        if not html:
            return []
        videos = []
        seen_ids = set()
        try:
            root = etree.HTML(html)
            if root is None:
                return []

            # 1. 优先匹配参考结构中的封面图特征（group-hover:scale / tupian.click / /img/id/）
            poster_imgs = root.xpath(
                '//img[(contains(@class, "group-hover:scale") or contains(@src, "tupian") '
                'or contains(@src, "/img/id/") or contains(@data-src, "tupian")) '
                'and not(ancestor::header) and not(ancestor::nav) and not(ancestor::footer)]'
            )

            seen_cards = set()
            cards = []
            for img in poster_imgs:
                card = self._locate_card_from_img(img)
                if card is not None and id(card) not in seen_cards:
                    seen_cards.add(id(card))
                    cards.append(card)

            for card in cards:
                item = self._parse_single_card(card)
                if item and item["vod_id"] not in seen_ids:
                    seen_ids.add(item["vod_id"])
                    videos.append(item)

            # 2. 补充扫描正文区内其余未命中的有效详情链接，防止个别卡片结构变异被漏抓
            for a in root.xpath('//a[@href and not(ancestor::header) and not(ancestor::nav) and not(ancestor::footer)]'):
                vid = self._normalize_detail_id(a.get('href', ''))
                if not vid or vid in seen_ids:
                    continue
                card = self._locate_card_from_img(a) or a
                item = self._parse_single_card(card)
                if item and item["vod_id"] not in seen_ids:
                    seen_ids.add(item["vod_id"])
                    videos.append(item)

            return videos
        except Exception:
            return []

    def _parse_pagecount(self, html):
        """解析总页数"""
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

    # ==================== 频道与分类筛选解析 ====================

    def _default_filters(self):
        """默认筛选配置"""
        areas = [
            "中国大陆", "中国香港", "中国台湾", "美国", "日本", "韩国",
            "英国", "法国", "德国", "意大利", "印度", "泰国",
            "加拿大", "西班牙", "俄罗斯", "澳大利亚", "菲律宾", "其他",
        ]
        genres = [
            "剧情", "喜剧", "动作", "爱情", "惊悚", "犯罪", "恐怖", "悬疑",
            "冒险", "奇幻", "科幻", "院线", "家庭", "历史", "战争", "纪录片",
            "古装", "音乐", "动画", "传记", "武侠", "运动", "短片",
        ]
        current_year = datetime.now().year
        years = [str(y) for y in range(current_year, 2002, -1)]

        return [
            {"key": "area", "name": "地区", "value": [{"n": "全部", "v": ""}] + [{"n": a, "v": a} for a in areas]},
            {"key": "class", "name": "分类", "value": [{"n": "全部", "v": ""}] + [{"n": g, "v": g} for g in genres]},
            {"key": "year", "name": "年份", "value": [{"n": "全部", "v": ""}] + [{"n": y, "v": y} for y in years]},
            {
                "key": "order",
                "name": "排序",
                "value": [
                    {"n": "默认", "v": ""},
                    {"n": "最新", "v": "time"},
                    {"n": "最热", "v": "play_hot"},
                ],
            },
        ]

    def _parse_channels_and_filters(self, html):
        """从参考分类页提取频道列表与筛选条件"""
        root = etree.HTML(html)
        if root is None:
            return None, None

        # 1. 提取频道导航
        classes = []
        seen_slugs = set()
        for a in root.xpath('//header//a[contains(@href, ".html")] | //nav//a[contains(@href, ".html")]'):
            href = (a.get('href') or '').strip()
            name = ''.join(a.itertext()).strip()
            path = urllib.parse.urlparse(href).path.lstrip('/')
            m = re.match(r'^([a-zA-Z0-9_-]+)\.html$', path)
            if not m or not name:
                continue
            slug = m.group(1)
            if slug in ('index', 's') or slug in seen_slugs:
                continue
            seen_slugs.add(slug)
            tid = self._cat_rev.get(slug) or str(len(classes) + 1)
            classes.append({"type_name": name, "type_id": tid, "_slug": slug})

        if classes:
            self._cat_map = {c["type_id"]: c["_slug"] for c in classes}
            self._cat_rev = {v: k for k, v in self._cat_map.items()}
            for c in classes:
                c.pop("_slug", None)

        # 2. 提取筛选标签（地区 / 分类 / 年份 / 排序）
        param_meta = {
            "area": ("area", "地区"),
            "class": ("class", "分类"),
            "year": ("year", "年份"),
            "sort_field": ("order", "排序"),
        }
        collected = {k: [] for k in param_meta}
        seen_vals = {k: set() for k in param_meta}

        for a in root.xpath('//a[contains(@href, ".html?")]'):
            href = a.get('href') or ''
            label = ''.join(a.itertext()).strip()
            if not label:
                continue
            parsed = urllib.parse.urlparse(href)
            qs = urllib.parse.parse_qs(parsed.query)
            for raw_key in param_meta:
                if raw_key in qs:
                    val = qs[raw_key][0].strip()
                    if val and val not in seen_vals[raw_key]:
                        seen_vals[raw_key].add(val)
                        collected[raw_key].append({"n": label, "v": val})

        default_map = {item["key"]: item for item in self._default_filters()}
        filter_items = []
        for raw_key, (out_key, out_name) in param_meta.items():
            if collected[raw_key]:
                vals = [{"n": "全部", "v": ""}] + collected[raw_key]
                filter_items.append({"key": out_key, "name": out_name, "value": vals})
            else:
                filter_items.append(default_map[out_key])

        return classes or None, filter_items

    def homeContent(self, filter):
        """首页频道与筛选器"""
        classes = [
            {"type_name": "电影", "type_id": "1"},
            {"type_name": "电视剧", "type_id": "2"},
            {"type_name": "综艺", "type_id": "3"},
            {"type_name": "动漫", "type_id": "4"},
            {"type_name": "短剧", "type_id": "5"},
        ]
        filter_items = self._default_filters()

        try:
            ref_url = self._build_url("dianying.html", sort_field="play_hot")
            html = self._get(ref_url)
            parsed_classes, parsed_filters = self._parse_channels_and_filters(html)
            if parsed_classes:
                classes = parsed_classes
            if parsed_filters:
                filter_items = parsed_filters
        except Exception:
            pass

        return {
            "class": classes,
            "filters": {c["type_id"]: filter_items for c in classes},
        }

    def homeVideoContent(self):
        """首页推荐列表"""
        try:
            html = self._get(f"{self.host}/?sion_id={self.sion_id}")
            videos = self._parse_video_list(html)
            if not videos:
                fresh_html = self._refresh_session()
                videos = self._parse_video_list(fresh_html)
            if not videos:
                hot_url = self._build_url("dianying.html", sort_field="play_hot")
                videos = self._parse_video_list(self._get(hot_url))
            return {"list": videos}
        except Exception:
            return {"list": []}

    # ==================== 分类列表接口 ====================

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

            def _fetch():
                req_url = self._build_url(
                    f"{cat_en}.html",
                    page=str(page_zero) if page_zero > 0 else None,
                    area=extend.get('area', ''),
                    **{"class": extend.get('class', '')},
                    year=extend.get('year', ''),
                    sort_field=extend.get('order', ''),
                )
                page_html = self._get(req_url)
                return page_html, self._parse_video_list(page_html)

            html, videos = _fetch()
            if not videos:
                self._refresh_session()
                html, videos = _fetch()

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
        """获取详情页 HTML"""
        clean_id = str(vod_id).strip('/')
        if clean_id.endswith('.html'):
            clean_id = clean_id[:-5]

        if '/' in clean_id:
            url = f"{self.host}/{clean_id}.html?sion_id={self.sion_id}"
            html = self._get(url)
            if html and '<h1' in html:
                return html

        pure_id = clean_id.split('/')[-1]
        for prefix in ('movie', 'tv'):
            url = f"{self.host}/{prefix}/{pure_id}.html?sion_id={self.sion_id}"
            try:
                r = self.session.get(url, timeout=15, allow_redirects=True, verify=False)
                if r.status_code == 200:
                    r.encoding = 'utf-8'
                    self._sync_sion_id(r.url)
                    self._sync_sion_id(r.text)
                    if '<h1' in r.text:
                        return r.text
            except Exception:
                continue
        return self._get(f"{self.host}/movie/{pure_id}.html?sion_id={self.sion_id}")

    def detailContent(self, ids):
        """获取影片详情与播放选集"""
        try:
            if not ids:
                return {'list': []}
            vod_id = ids[0]
            html = self._fetch_detail_html(vod_id)
            root = etree.HTML(html)
            if root is None:
                return {'list': []}

            title_h1 = root.xpath('//h1/text()')
            if title_h1:
                vod_name = title_h1[0].strip()
            else:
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

            pic_img = (
                root.xpath('//div[contains(@class, "vk-card")]//img')
                or root.xpath('//img[contains(@src, "tupian")]')
            )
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
        """获取当前空壳播放器的本地代理入口地址"""
        if hasattr(self, 'getProxyUrl'):
            try:
                base = self.getProxyUrl()
                if base:
                    return base
            except Exception:
                pass
        return f"http://127.0.0.1:9978/proxy?do=py&siteKey={urllib.parse.quote(self.name)}"

    def _build_play_result(self, url, parse=0, full_header=False, referer=None):
        """统一构造 playerContent 返回格式"""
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
        """解码 JS 双重与单层转义"""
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
        """提取播放器配置中的真实视频流地址"""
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
        """递归解析多级 m3u8 播放列表"""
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
        """解析播放地址"""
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
        """本地代理转发 m3u8 列表、AES 密钥及视频切片，绕过媒体服务器 SSL 证书错误"""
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
            if not videos:
                self._refresh_session()
                params["sion_id"] = self.sion_id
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
        """判断 URL 路径是否为直链视频格式"""
        if not url:
            return False
        path = urllib.parse.urlparse(url).path.lower()
        return path.endswith(self.VIDEO_EXTS)

    def manualVideoCheck(self):
        pass

    def destroy(self):
        if hasattr(self, 'session') and self.session:
            self.session.close()

# coding=utf-8
"""
目标站: 麦田影院 (www.mtyy5.cc)
模板: MacCMS v10 影视聚合适配版
站点类型: 影视聚合搜索 / 爬虫播放
核心逻辑: 适配 /vodtype/、/voddetail/、/vodplay/ 路由，解析 player_aaaa 与 jmurl 直链
"""
import re
import sys
import time
import json
import base64
import urllib.parse
import urllib.request

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):

    def init(self, extend=""):
        self.site_url = "https://www.mtyy5.cc"
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Referer': self.site_url + "/",
        }
        self.default_pic = "https://pic.rmb.bdstatic.com/bjh/user/default.png"

    # ========== 工具方法 ==========

    def _fix_url(self, url):
        if not url:
            return ""
        url = url.strip()
        if url.startswith("//"):
            return "https:" + url
        if not url.startswith("http"):
            return urllib.parse.urljoin(self.site_url, url)
        return url

    def _extract_videos(self, html):
        """从 HTML 中提取视频列表（兼容 img 标签、background-image 及兄弟节点结构）"""
        videos = []
        seen = set()

        block_pattern = re.compile(
            r'<a[^>]+href="/voddetail/(\d+)\.html"([^>]*)>(.*?)</a>',
            re.DOTALL
        )

        # 覆盖 data-original, data-src, data-echo, data-url, data-lazy, src 以及 background-image
        img_attr_re = re.compile(
            r'(?:data-original|data-src|data-echo|data-url|data-lazy|src)\s*=\s*["\']([^"\']+\.(?:jpg|jpeg|png|webp|gif)[^"\']*)["\']',
            re.IGNORECASE
        )
        bg_url_re = re.compile(
            r'background(?:-image)?\s*:\s*url\(["\']?([^"\')]+)["\']?\)',
            re.IGNORECASE
        )

        # 策略1：匹配带封面的 <a href="/voddetail/{id}.html">
        for vid, a_attrs, inner in block_pattern.findall(html):
            if vid in seen:
                continue

            title_m = re.search(r'title\s*=\s*["\']([^"\']+)["\']', a_attrs)
            if not title_m:
                title_m = re.search(r'(?:alt|title)\s*=\s*["\']([^"\']+)["\']', inner)
            title = title_m.group(1).strip() if title_m else ""

            combined = a_attrs + " " + inner
            pic = ""
            m_img = img_attr_re.search(combined)
            if m_img:
                pic = m_img.group(1)
            else:
                m_bg = bg_url_re.search(combined)
                if m_bg:
                    pic = m_bg.group(1)

            remark_m = re.search(r'class="[^"]*(?:pic-text|remarks|note|tag|item-note)[^"]*"[^>]*>([^<]+)<', inner)
            remark = remark_m.group(1).strip() if remark_m else ""

            if not pic:
                continue

            seen.add(vid)
            videos.append({
                "vod_id": vid,
                "vod_name": title or vid,
                "vod_pic": self._fix_url(pic),
                "vod_remarks": remark
            })

        # 策略2：若图片与 <a> 属于平级兄弟节点（包裹在同一个卡片容器内）
        if not videos:
            card_pattern = re.compile(
                r'<(?:li|div)[^>]+class="[^"]*(?:vodlist__item|module-item|myui-vodlist__box|fed-list-item|item)[^"]*"[^>]*>(.*?)</(?:li|div)>',
                re.DOTALL
            )
            for card in card_pattern.findall(html):
                id_m = re.search(r'href="/voddetail/(\d+)\.html"', card)
                if not id_m:
                    continue
                vid = id_m.group(1)
                if vid in seen:
                    continue

                title_m = re.search(r'(?:title|alt)\s*=\s*["\']([^"\']+)["\']', card)
                title = title_m.group(1).strip() if title_m else vid

                pic = self.default_pic
                m_img = img_attr_re.search(card)
                if m_img:
                    pic = self._fix_url(m_img.group(1))
                else:
                    m_bg = bg_url_re.search(card)
                    if m_bg:
                        pic = self._fix_url(m_bg.group(1))

                remark_m = re.search(r'class="[^"]*(?:pic-text|remarks|note|tag)[^"]*"[^>]*>([^<]+)<', card)
                remark = remark_m.group(1).strip() if remark_m else ""

                seen.add(vid)
                videos.append({
                    "vod_id": vid,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": remark
                })

        return videos

    def _get_play_data(self, html, vid):
        """
        通用苹果CMS剧集提取（不依赖固定 class 名，直接匹配 /vodplay/{vid}-{sid}-{nid}.html）
        """
        ep_matches = re.findall(
            rf'<a[^>]+href="(/vodplay/{re.escape(str(vid))}-(\d+)-(\d+)\.html)"[^>]*>(.*?)</a>',
            html,
            re.DOTALL
        )
        if not ep_matches:
            ep_matches = re.findall(
                r'<a[^>]+href="(/vodplay/[^"-]+-(\d+)-(\d+)\.html)"[^>]*>(.*?)</a>',
                html,
                re.DOTALL
            )

        if not ep_matches:
            return [], []

        tabs = re.findall(
            r'class="[^"]*(?:tab-item|module-tab-item|nav-link|playlist-tab)[^"]*"[^>]*>(?:<[^>]+>)*([^<]+)',
            html
        )
        tabs = [t.strip() for t in tabs if t.strip() and len(t.strip()) < 20]

        grouped = {}
        sid_order = []
        for play_href, sid, nid, ep_raw in ep_matches:
            ep_name = re.sub(r'<[^>]+>', '', ep_raw).strip()
            if not ep_name:
                ep_name = f"第{nid}集"
            if sid not in grouped:
                grouped[sid] = []
                sid_order.append(sid)
            item = f"{ep_name}${play_href}"
            if item not in grouped[sid]:
                grouped[sid].append(item)

        play_from = []
        play_url = []
        for idx, sid in enumerate(sid_order):
            source_name = tabs[idx] if idx < len(tabs) else f"线路{sid}"
            play_from.append(source_name)
            play_url.append("#".join(grouped[sid]))

        return play_from, play_url

    def _resolve_jmurl(self, raw_url, player_data, html, play_page_url):
        """
        根据 player_aaaa 与播放页 HTML 提取并请求真实 m3u8/jmurl 接口
        """
        if not raw_url:
            return ""

        if raw_url.startswith("http") and (".m3u8" in raw_url or ".mp4" in raw_url) and "getM3u8" not in raw_url:
            return raw_url

        req_headers = {
            'User-Agent': self.headers['User-Agent'],
            'Accept': 'application/json, text/javascript, */*; q=0.01',
            'X-Requested-With': 'XMLHttpRequest',
            'Referer': play_page_url,
        }

        candidate_apis = []
        if raw_url.startswith("http"):
            candidate_apis.append(raw_url)
        else:
            encoded_u = urllib.parse.quote(raw_url)
            ts = int(time.time() * 1000)

            js_urls = re.findall(r'<script[^>]+src="([^"]*player[^"]*\.js[^"]*)"', html)
            for js_u in js_urls:
                full_js_url = self._fix_url(js_u)
                try:
                    js_resp = self.fetch(full_js_url, headers=req_headers)
                    if js_resp and js_resp.text:
                        api_m = re.search(r'(https?://[^"\'\s]+(?:getM3u8|api|jx|parse)[^"\'\s]*)', js_resp.text)
                        if api_m:
                            base_api = api_m.group(1)
                            sep = "&" if "?" in base_api else "?"
                            candidate_apis.append(f"{base_api}{sep}url={encoded_u}&time={ts}")
                except Exception:
                    pass

            candidate_apis.extend([
                f"https://play3.nbyjson.top:889/nby/m3u8/getM3u8?name=jx.91by.top&time={ts}&url={encoded_u}",
                f"https://jx.91by.top/api.php?url={encoded_u}",
            ])

        for api_url in candidate_apis:
            try:
                req = urllib.request.Request(api_url, headers=req_headers)
                with urllib.request.urlopen(req, timeout=10) as resp:
                    text = resp.read().decode('utf-8', errors='ignore').strip()
                    if '"jmurl"' in text:
                        data = json.loads(text)
                        jmurl = data.get("jmurl", "").replace("\\/", "/")
                        if jmurl.startswith("http"):
                            return jmurl
                    m = re.search(r'"(?:jmurl|url)"\s*:\s*"(http[^"]+)"', text)
                    if m:
                        return m.group(1).replace("\\/", "/")
            except Exception:
                continue

        return ""

    # ========== 筛选配置 ==========

    def _get_filters(self):
        areas = [
            {"n": "全部", "v": ""}, {"n": "大陆", "v": "大陆"}, {"n": "香港", "v": "香港"},
            {"n": "台湾", "v": "台湾"}, {"n": "美国", "v": "美国"}, {"n": "韩国", "v": "韩国"},
            {"n": "日本", "v": "日本"}, {"n": "泰国", "v": "泰国"}, {"n": "英国", "v": "英国"},
            {"n": "法国", "v": "法国"}, {"n": "其他", "v": "其他"},
        ]
        years = [
            {"n": "全部", "v": ""}, {"n": "2026", "v": "2026"}, {"n": "2025", "v": "2025"},
            {"n": "2024", "v": "2024"}, {"n": "2023", "v": "2023"}, {"n": "2022", "v": "2022"},
            {"n": "2021", "v": "2021"}, {"n": "2020", "v": "2020"}, {"n": "2019", "v": "2019"},
            {"n": "2018", "v": "2018"}, {"n": "2017", "v": "2017"}, {"n": "2016", "v": "2016"},
        ]
        sorts = [
            {"n": "按时间", "v": "time"},
            {"n": "按人气", "v": "hits"},
            {"n": "按评分", "v": "score"},
        ]

        def make():
            return [
                {"key": "area", "name": "地区", "value": areas},
                {"key": "year", "name": "年份", "value": years},
                {"key": "by", "name": "排序", "value": sorts},
            ]

        return {
            "1": make(),
            "2": make(),
            "3": make(),
            "4": make(),
        }

    # ========== 首页 ==========

    def homeContent(self, filter):
        categories = [
            {"type_id": "1", "type_name": "电影"},
            {"type_id": "2", "type_name": "电视剧"},
            {"type_id": "3", "type_name": "综艺"},
            {"type_id": "4", "type_name": "动漫"},
        ]
        resp = self.fetch(self.site_url + "/", headers=self.headers)
        videos = self._extract_videos(resp.text) if resp else []
        return {
            "class": categories,
            "list": videos[:30],
            "filters": self._get_filters()
        }

    def homeVideoContent(self):
        return self.homeContent(False)

    # ========== 分类 ==========

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if pg else 1
        extend = extend or {}
        area = urllib.parse.quote(extend.get("area", ""))
        year = extend.get("year", "")
        by = extend.get("by", "")

        if not area and not year and not by:
            if page == 1:
                url = f"{self.site_url}/vodtype/{tid}.html"
            else:
                url = f"{self.site_url}/vodtype/{tid}-{page}.html"
        else:
            url = f"{self.site_url}/vodshow/{tid}-{area}-{by}-----{page}---{year}.html"

        resp = self.fetch(url, headers=self.headers)
        videos = []
        pagecount = page + 1
        if resp:
            html = resp.text
            videos = self._extract_videos(html)
            pages = re.findall(r'/vod(?:type|show)/\d+[^"]*-(\d+)[^"]*\.html', html)
            if pages:
                pagecount = max(int(p) for p in pages)

        return {
            "list": videos,
            "page": page,
            "pagecount": pagecount if pagecount >= page else page,
            "limit": 24,
            "total": pagecount * 24
        }

    # ========== 搜索 ==========

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if pg else 1
        encoded = urllib.parse.quote(key)
        if page == 1:
            url = f"{self.site_url}/vodsearch/-------------.html?wd={encoded}"
        else:
            url = f"{self.site_url}/vodsearch/{encoded}----------{page}---.html"

        resp = self.fetch(url, headers=self.headers)
        videos = []
        pagecount = 1
        if resp:
            html = resp.text
            videos = self._extract_videos(html)
            pages = re.findall(r'/vodsearch/[^"]*-(\d+)---\.html', html)
            if pages:
                pagecount = max(int(p) for p in pages)

        return {
            "list": videos,
            "page": page,
            "pagecount": pagecount if pagecount >= page else page,
            "limit": 24,
            "total": pagecount * 24
        }

    # ========== 详情 ==========

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        vid = str(ids[0])
        if vid.startswith("http"):
            url = vid
        elif "/voddetail/" in vid:
            url = self._fix_url(vid)
        else:
            url = f"{self.site_url}/voddetail/{vid}.html"

        resp = self.fetch(url, headers=self.headers)
        if not resp:
            return {"list": []}

        html = resp.text

        # ---- 标题 ----
        name = vid
        title_m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.DOTALL)
        if title_m:
            name = re.sub(r'<[^>]+>', '', title_m.group(1)).strip()

        # ---- 封面图 ----
        pic = self.default_pic
        pic_m = re.search(r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"', html)
        if pic_m:
            pic = self._fix_url(pic_m.group(1))
        else:
            img_m = re.search(r'class="[^"]*(?:module-item-pic|stui-vodlist__thumb|lazyload)[^"]*"[^>]*?(?:data-original|src)="([^"]+)"', html)
            if img_m:
                pic = self._fix_url(img_m.group(1))

        # ---- 影视信息 ----
        def extract_meta(label_pattern):
            m = re.search(
                rf'(?:{label_pattern})[：:]\s*(?:</span>|</div>|<p>)?\s*(.*?)(?:</p>|</div>|</li>)',
                html,
                re.DOTALL
            )
            if m:
                txt = re.sub(r'<[^>]+>', ' ', m.group(1))
                return re.sub(r'\s+', ' ', txt).strip()
            return ""

        director = extract_meta(r'导演')
        actor = extract_meta(r'主演')
        type_name = extract_meta(r'类型|分类')
        area = extract_meta(r'地区|制片国家')
        year = extract_meta(r'年份|上映')
        content = extract_meta(r'简介|剧情')

        # ---- 播放数据 ----
        play_from, play_url = self._get_play_data(html, vid)
        if not play_url:
            play_from = ["默认线路"]
            play_url = [f"正片$/vodplay/{vid}-1-1.html"]

        result = [{
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_content": content,
            "vod_actor": actor,
            "vod_director": director,
            "vod_year": year,
            "vod_area": area,
            "vod_type": type_name,
            "vod_play_from": '$$$'.join(play_from),
            "vod_play_url": '$$$'.join(play_url)
        }]
        return {"list": result}

    # ========== 播放 ==========

    def playerContent(self, flag, id, vipFlags):
        play_path = id.split("$")[-1] if "$" in id else id
        play_page_url = self._fix_url(play_path)

        play_headers = {
            'User-Agent': self.headers['User-Agent'],
            'Referer': self.site_url + "/",
        }

        resp = self.fetch(play_page_url, headers=play_headers)
        if resp:
            html = resp.text
            m = re.search(r'var\s+player_aaaa\s*=\s*(\{.*?\})\s*(?:;|</script>|\n)', html, re.DOTALL)
            if m:
                try:
                    player_data = json.loads(m.group(1))
                    raw_url = player_data.get("url", "")
                    encrypt = int(player_data.get("encrypt", 0))

                    if encrypt == 1:
                        raw_url = urllib.parse.unquote(raw_url)
                    elif encrypt == 2:
                        raw_url = urllib.parse.unquote(base64.b64decode(raw_url).decode('utf-8'))

                    real_m3u8 = self._resolve_jmurl(raw_url, player_data, html, play_page_url)
                    if real_m3u8:
                        return {
                            "parse": 0,
                            "url": real_m3u8,
                            "header": {
                                'User-Agent': self.headers['User-Agent'],
                                'Referer': "https://jx.91by.top/"
                            }
                        }

                    if raw_url.startswith("http"):
                        return {
                            "parse": 1,
                            "url": raw_url,
                            "header": play_headers
                        }
                except Exception:
                    pass

            jm_m = re.search(r'"jmurl"\s*:\s*"(http[^"]+)"', html)
            if jm_m:
                jmurl = jm_m.group(1).replace("\\/", "/")
                return {
                    "parse": 0,
                    "url": jmurl,
                    "header": {
                        'User-Agent': self.headers['User-Agent'],
                        'Referer': "https://jx.91by.top/"
                    }
                }

        return {
            "parse": 1,
            "url": play_page_url,
            "header": play_headers
        }

    # ========== 辅助 ==========

    def isVideoFormat(self, url):
        return '.m3u8' in url or '.mp4' in url or 'getM3u8' in url

    def manualVideoCheck(self):
        return False

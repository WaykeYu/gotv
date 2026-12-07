# coding=utf-8
"""
目标站: 麦田影院 (www.mtyy5.cc)
模板: MacCMS v10 影视聚合适配版
站点类型: 影视聚合搜索 / 爬虫播放
核心逻辑: 适配 /vodtype/、/voddetail/、/vodplay/ 路由，通过 art.php 两步签名接口解析 jmurl 直链
"""
import re
import sys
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
        """从 HTML 中提取视频列表（先建立 vid->片名 映射，再匹配封面图）"""
        videos = []
        seen = set()

        block_pattern = re.compile(
            r'<a[^>]+href="/voddetail/(\d+)\.html"([^>]*)>(.*?)</a>',
            re.DOTALL
        )

        # 第一步：扫描全页建立 {vid: 真实片名} 映射表
        title_map = {}
        for vid, a_attrs, inner in block_pattern.findall(html):
            t_m = re.search(r'title\s*=\s*["\']([^"\']+)["\']', a_attrs)
            if t_m and t_m.group(1).strip():
                title_map[vid] = t_m.group(1).strip()
                continue
            t_m = re.search(r'(?:alt|title)\s*=\s*["\']([^"\']+)["\']', inner)
            if t_m and t_m.group(1).strip():
                title_map[vid] = t_m.group(1).strip()
                continue
            clean_inner = re.sub(r'<span[^>]*>.*?</span>', '', inner, flags=re.DOTALL)
            txt = re.sub(r'<[^>]+>', '', clean_inner).strip()
            if txt and not txt.isdigit() and len(txt) < 50:
                if vid not in title_map:
                    title_map[vid] = txt

        # 第二步：匹配带封面的 <a href="/voddetail/{id}.html"> 并填入对应片名
        img_attr_re = re.compile(
            r'(?:data-original|data-src|data-echo|data-url|data-lazy|src)\s*=\s*["\']([^"\']+\.(?:jpg|jpeg|png|webp|gif)[^"\']*)["\']',
            re.IGNORECASE
        )
        bg_url_re = re.compile(
            r'background(?:-image)?\s*:\s*url\(["\']?([^"\')]+)["\']?\)',
            re.IGNORECASE
        )

        for vid, a_attrs, inner in block_pattern.findall(html):
            if vid in seen:
                continue

            combined = a_attrs + " " + inner
            pic = ""
            m_img = img_attr_re.search(combined)
            if m_img:
                pic = m_img.group(1)
            else:
                m_bg = bg_url_re.search(combined)
                if m_bg:
                    pic = m_bg.group(1)

            if not pic:
                continue

            remark_m = re.search(r'class="[^"]*(?:pic-text|remarks|note|tag|item-note)[^"]*"[^>]*>([^<]+)<', inner)
            remark = remark_m.group(1).strip() if remark_m else ""

            seen.add(vid)
            videos.append({
                "vod_id": vid,
                "vod_name": title_map.get(vid, vid),
                "vod_pic": self._fix_url(pic),
                "vod_remarks": remark
            })

        return videos

    def _get_play_data(self, html, vid):
        """
        通用苹果CMS剧集提取（直接匹配 /vodplay/{vid}-{sid}-{nid}.html）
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

    def _http_get_json(self, url, referer):
        """发送 AJAX GET 请求并解析 JSON"""
        req_headers = {
            'User-Agent': self.headers['User-Agent'],
            'Accept': 'application/json, text/javascript, */*; q=0.01',
            'X-Requested-With': 'XMLHttpRequest',
            'Referer': referer,
        }
        try:
            resp = self.fetch(url, headers=req_headers)
            if resp and resp.text:
                return json.loads(resp.text.strip())
        except Exception:
            pass

        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=12) as resp:
                text = resp.read().decode('utf-8', errors='ignore').strip()
                return json.loads(text)
        except Exception:
            return {}

    def _resolve_jmurl(self, raw_url, play_page_url):
        """
        完美还原 art.php 的两步签名请求流程:
        Step 1: GET /static/player/art.php?get_signed_url=1&url=<encoded_url> -> 获取 signed_url
        Step 2: GET <signed_url> -> 获取 jmurl 真实播放地址
        """
        if not raw_url:
            return ""

        # 若本身已是直链则直接返回
        if raw_url.startswith("http") and (".m3u8" in raw_url or ".mp4" in raw_url) and "getM3u8" not in raw_url:
            return raw_url

        encoded_url = urllib.parse.quote(raw_url, safe='')
        art_base = f"{self.site_url}/static/player/art.php"
        art_referer = f"{art_base}?url={encoded_url}"

        # Step 1: 请求 get_signed_url=1 获取带 signature 与 timestamp 的完整请求地址
        sign_api = f"{art_base}?get_signed_url=1&url={encoded_url}"
        sign_data = self._http_get_json(sign_api, art_referer)
        signed_url = sign_data.get("signed_url", "")
        if not signed_url:
            return ""

        signed_url = self._fix_url(signed_url.replace("\\/", "/"))

        # Step 2: 请求 signed_url 获取最终的 jmurl
        final_data = self._http_get_json(signed_url, art_referer)
        jmurl = final_data.get("jmurl", "")
        if jmurl:
            return jmurl.replace("\\/", "/")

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

                    real_m3u8 = self._resolve_jmurl(raw_url, play_page_url)
                    if real_m3u8:
                        return {
                            "parse": 0,
                            "url": real_m3u8,
                            "header": {
                                'User-Agent': self.headers['User-Agent']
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

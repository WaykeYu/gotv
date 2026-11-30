# coding=utf-8
"""
目标站: 麦田影院 (www.mtyy5.cc)
模板: MacCMS v10 影视聚合适配版
站点类型: 影视聚合搜索 / 爬虫播放
核心逻辑: 适配 /vodtype/、/voddetail/、/vodplay/ 路由，解析 player_aaaa 与 jmurl 直链
"""
import re
import sys
import json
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
        """从 HTML 中提取视频列表（适配苹果CMS常见卡片结构）"""
        videos = []
        seen = set()

        # 策略1：匹配包含 /voddetail/{id}.html 的卡片区块（兼容 data-original 懒加载与 src）
        block_pattern = re.compile(
            r'<a[^>]+href="/voddetail/(\d+)\.html"[^>]*title="([^"]*)"[^>]*>(.*?)</a>',
            re.DOTALL
        )
        for vid, title, inner in block_pattern.findall(html):
            if vid in seen:
                continue
            pic_m = re.search(r'(?:data-original|data-src|src)="([^"]+)"', inner)
            pic = pic_m.group(1) if pic_m else self.default_pic

            remark_m = re.search(r'class="[^"]*(?:pic-text|remarks|note|tag)[^"]*"[^>]*>([^<]+)<', inner)
            remark = remark_m.group(1).strip() if remark_m else ""

            seen.add(vid)
            videos.append({
                "vod_id": vid,
                "vod_name": title.strip() or vid,
                "vod_pic": self._fix_url(pic),
                "vod_remarks": remark
            })

        # 策略2：兜底匹配（部分模板 title 在内部标签而非 a 标签属性上）
        if not videos:
            fallback_pattern = re.compile(
                r'<a[^>]+href="/voddetail/(\d+)\.html"[^>]*>.*?'
                r'<img[^>]+(?:data-original|src)="([^"]+)"[^>]+alt="([^"]*)"',
                re.DOTALL
            )
            for vid, pic, name in fallback_pattern.findall(html):
                if vid in seen:
                    continue
                seen.add(vid)
                videos.append({
                    "vod_id": vid,
                    "vod_name": name.strip() or vid,
                    "vod_pic": self._fix_url(pic),
                    "vod_remarks": ""
                })

        return videos

    def _get_play_data(self, html, vid):
        """
        从苹果CMS详情页提取播放线路与剧集列表
        返回: (play_from_list, play_url_list)
        """
        play_from = []
        play_url = []

        # 提取线路名称（常见结构：nav-tabs 或 module-tab-item）
        tabs = re.findall(
            r'class="[^"]*(?:module-tab-item|tab-item|nav-link)[^"]*"[^>]*>(?:<[^>]+>)*([^<]+)',
            html
        )
        # 过滤掉非线路的干扰词
        tabs = [t.strip() for t in tabs if t.strip() and len(t.strip()) < 20]

        # 提取对应剧集列表区块
        list_blocks = re.findall(
            r'class="[^"]*(?:module-play-list-content|stui-content__playlist|myui-content__list)[^"]*"[^>]*>(.*?)</div>',
            html,
            re.DOTALL
        )
        if not list_blocks:
            list_blocks = re.findall(
                r'<ul[^>]*class="[^"]*(?:playlist|sort-list)[^"]*"[^>]*>(.*?)</ul>',
                html,
                re.DOTALL
            )

        for idx, block in enumerate(list_blocks):
            ep_matches = re.findall(
                r'<a[^>]+href="(/vodplay/[^"]+\.html)"[^>]*>(.*?)</a>',
                block,
                re.DOTALL
            )
            ep_list = []
            for play_href, ep_raw in ep_matches:
                ep_name = re.sub(r'<[^>]+>', '', ep_raw).strip()
                if not ep_name:
                    ep_name = f"第{len(ep_list) + 1}集"
                # 传递 /vodplay/xxx.html 路径给 playerContent
                ep_list.append(f"{ep_name}${play_href}")

            if ep_list:
                source_name = tabs[idx] if idx < len(tabs) else f"线路{idx + 1}"
                play_from.append(source_name)
                play_url.append("#".join(ep_list))

        return play_from, play_url

    def _resolve_jmurl(self, raw_url, referer):
        """
        解析 player_aaaa 中的 url，若为加密串或解析接口则请求获取 jmurl 直链
        """
        if not raw_url:
            return ""

        # 若本身已是直链
        if raw_url.startswith("http") and (".m3u8" in raw_url or ".mp4" in raw_url) and "getM3u8" not in raw_url:
            return raw_url

        # 常见 nby / 聚合解析接口探测列表（若 player_aaaa 内的 url 是 NBY-xxx 等加密参数）
        candidate_apis = []
        if raw_url.startswith("http"):
            candidate_apis.append(raw_url)
        else:
            encoded_u = urllib.parse.quote(raw_url)
            candidate_apis.extend([
                f"{self.site_url}/static/player/dplayer.php?url={encoded_u}",
                f"https://jx.91by.top/api.php?url={encoded_u}",
                f"https://play3.nbyjson.top:889/nby/m3u8/getM3u8?url={encoded_u}",
            ])

        req_headers = {
            'User-Agent': self.headers['User-Agent'],
            'Accept': 'application/json, text/javascript, */*; q=0.01',
            'X-Requested-With': 'XMLHttpRequest',
            'Referer': referer,
        }

        for api_url in candidate_apis:
            try:
                req = urllib.request.Request(api_url, headers=req_headers)
                with urllib.request.urlopen(req, timeout=10) as resp:
                    text = resp.read().decode('utf-8', errors='ignore').strip()
                    # 匹配你提供的 JSON 结构: {"jmurl": "...", "urltype": "hls"}
                    if '"jmurl"' in text:
                        data = json.loads(text)
                        jmurl = data.get("jmurl", "").replace("\\/", "/")
                        if jmurl.startswith("http"):
                            return jmurl
                    # 兜底正则提取 jmurl 或 url 字段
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

        # 无筛选条件时直接走 /vodtype/{tid}-{page}.html 或 /vodtype/{tid}.html
        if not area and not year and not by:
            if page == 1:
                url = f"{self.site_url}/vodtype/{tid}.html"
            else:
                url = f"{self.site_url}/vodtype/{tid}-{page}.html"
        else:
            # 苹果CMS标准筛选路由 /vodshow/{id}-{area}-{by}-{class}-{lang}-{letter}---{page}---{year}.html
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
        # 苹果CMS常见搜索路由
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

        # ---- 影视信息（通用字段正则提取）----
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
            # 1. 提取苹果CMS播放器核心配置 var player_aaaa = {...}
            m = re.search(r'var\s+player_aaaa\s*=\s*(\{.*?\})\s*</script>', html, re.DOTALL)
            if m:
                try:
                    player_data = json.loads(m.group(1))
                    raw_url = player_data.get("url", "")
                    encrypt = int(player_data.get("encrypt", 0))

                    # 处理苹果CMS内置 URL 编码加密
                    if encrypt == 1:
                        raw_url = urllib.parse.unquote(raw_url)
                    elif encrypt == 2:
                        import base64
                        raw_url = urllib.parse.unquote(base64.b64decode(raw_url).decode('utf-8'))

                    # 尝试解析出最终的 jmurl / m3u8 直链
                    real_m3u8 = self._resolve_jmurl(raw_url, play_page_url)
                    if real_m3u8:
                        return {
                            "parse": 0,
                            "url": real_m3u8,
                            "header": {
                                'User-Agent': self.headers['User-Agent'],
                                'Referer': play_page_url
                            }
                        }

                    # 若未直接拿到 m3u8 但拿到有效链接，交由嗅探解析
                    if raw_url.startswith("http"):
                        return {
                            "parse": 1,
                            "url": raw_url,
                            "header": play_headers
                        }
                except Exception:
                    pass

            # 2. 若页面源码中直接暴露了 jmurl
            jm_m = re.search(r'"jmurl"\s*:\s*"(http[^"]+)"', html)
            if jm_m:
                jmurl = jm_m.group(1).replace("\\/", "/")
                return {
                    "parse": 0,
                    "url": jmurl,
                    "header": {
                        'User-Agent': self.headers['User-Agent'],
                        'Referer': play_page_url
                    }
                }

        # 兜底返回播放页地址進行 WebView 嗅探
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

# coding=utf-8
# !/usr/bin/python
import sys
import urllib.parse
import base64

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):

    def getName(self):
        return "两个BT"

    def init(self, extend=""):
        # 支持通过 extend 传入最新主站域名，避免网站换域名时需改代码
        self.host = extend.rstrip('/') if extend and extend.startswith('http') else "https://www.bttwoo.com"
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Connection': 'keep-alive',
            'Referer': self.host + '/'
        }
        self.classes = [
            {'type_id': 'movie_bt_tags/xiju', 'type_name': '喜剧'},
            {'type_id': 'movie_bt_tags/aiqing', 'type_name': '爱情'},
            {'type_id': 'movie_bt_tags/adt', 'type_name': '冒险'},
            {'type_id': 'movie_bt_tags/at', 'type_name': '动作'},
            {'type_id': 'movie_bt_tags/donghua', 'type_name': '动画'},
            {'type_id': 'movie_bt_tags/qihuan', 'type_name': '奇幻'},
            {'type_id': 'movie_bt_tags/xuanni', 'type_name': '悬疑'},
            {'type_id': 'movie_bt_tags/kehuan', 'type_name': '科幻'},
            {'type_id': 'movie_bt_tags/juqing', 'type_name': '剧情'},
            {'type_id': 'movie_bt_tags/kongbu', 'type_name': '恐怖'},
            {'type_id': 'meiju', 'type_name': '美剧'},
            {'type_id': 'gf', 'type_name': '高分电影'}
        ]
        self.log(f"两个BT爬虫初始化完成，主站: {self.host}")

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def homeContent(self, filter):
        """首页内容 - TVBox标准实现"""
        result = {
            'class': self.classes,
            'filters': self._get_filters(),
            'list': []
        }
        try:
            rsp = self.fetch(self.host, headers=self.headers)
            if not rsp or not rsp.text:
                self.log("首页请求返回空内容")
                return result

            doc = self.html(rsp.text)
            if doc is None:
                self.log("首页HTML解析失败")
                return result

            result['list'] = self._get_videos(doc, limit=50)
        except Exception as e:
            self.log(f"首页获取出错: {e}")

        return result

    def homeVideoContent(self):
        """兼容性方法"""
        return {
            'class': self.classes,
            'filters': self._get_filters()
        }

    def categoryContent(self, tid, pg, filter, extend):
        """分类内容 - 支持筛选功能"""
        try:
            params = {}
            if isinstance(filter, dict):
                params.update(filter)
            if isinstance(extend, dict):
                params.update(extend)

            url = self._build_url(tid, pg, params)
            self.log(f"分类请求: tid={tid}, pg={pg}, url={url}")

            rsp = self.fetch(url, headers=self.headers)
            if not rsp or not rsp.text:
                return {'list': []}

            doc = self.html(rsp.text)
            videos = self._get_videos(doc, limit=20)

            return {
                'list': videos,
                'page': int(pg),
                'pagecount': 999,
                'limit': 20,
                'total': 19980
            }
        except Exception as e:
            self.log(f"分类内容获取出错: {e}")
            return {'list': []}

    def searchContent(self, key, quick, pg="1"):
        """搜索功能 - 适配新版卡片结构"""
        try:
            search_url = f"{self.host}/xssssearch?q={urllib.parse.quote(key)}"
            if pg and str(pg) != "1":
                search_url += f"&p={pg}"

            self.log(f"搜索URL: {search_url}")
            rsp = self.fetch(search_url, headers=self.headers)
            if not rsp or not rsp.text:
                return {'list': []}

            doc = self.html(rsp.text)
            raw_videos = self._get_videos(doc)

            videos = []
            for video in raw_videos:
                if self._is_relevant_search_result(video['vod_name'], key):
                    videos.append(video)

            self.log(f"最终搜索结果: {len(videos)} 个视频")
            return {'list': videos}
        except Exception as e:
            self.log(f"搜索出错: {e}")
            return {'list': []}

    def detailContent(self, ids):
        """详情页面 - 路径同步更新为 /play/{vid}"""
        if not ids:
            return {'list': []}
        try:
            vid = ids[0]
            detail_url = f"{self.host}/play/{vid}"
            rsp = self.fetch(detail_url, headers=self.headers)
            if not rsp or not rsp.text:
                return {'list': []}

            doc = self.html(rsp.text)
            video_info = self._get_detail(doc, vid)
            return {'list': [video_info]} if video_info else {'list': []}
        except Exception as e:
            self.log(f"详情获取出错: {e}")
            return {'list': []}

    def playerContent(self, flag, id, vipFlags):
        """播放链接"""
        if id.startswith('http'):
            play_url = id
        elif id.startswith('/'):
            play_url = self.host + id
        else:
            play_url = f"{self.host}/v_play/{id}.html"

        try:
            decoded_id = base64.b64decode(id).decode('utf-8')
            self.log(f"解码播放ID: {decoded_id} -> {play_url}")
        except Exception:
            self.log(f"播放链接: {play_url}")

        return {'parse': 1, 'playUrl': '', 'url': play_url}

    # ========== 辅助方法 ==========

    def _get_filters(self):
        """获取筛选配置"""
        years = [{'n': '全部', 'v': ''}] + [
            {'n': str(y), 'v': str(y)} for y in range(2026, 2014, -1)
        ]
        base_filters = [
            {
                'key': 'area',
                'name': '地区',
                'value': [
                    {'n': '全部', 'v': ''},
                    {'n': '中国大陆', 'v': '中国大陆'},
                    {'n': '美国', 'v': '美国'},
                    {'n': '韩国', 'v': '韩国'},
                    {'n': '日本', 'v': '日本'},
                    {'n': '英国', 'v': '英国'},
                    {'n': '法国', 'v': '法国'},
                    {'n': '德国', 'v': '德国'},
                    {'n': '其他', 'v': '其他'}
                ]
            },
            {
                'key': 'year',
                'name': '年份',
                'value': years
            }
        ]
        return {c['type_id']: base_filters for c in self.classes}

    def _build_url(self, tid, pg, params):
        """构建分类与筛选URL"""
        url = f"{self.host}/{tid.lstrip('/')}"
        query = {}

        if params.get('area'):
            query['area'] = params['area']
        if params.get('year'):
            query['year'] = params['year']
        if pg and str(pg) != '1':
            query['paged'] = str(pg)

        if query:
            separator = '&' if '?' in url else '?'
            url += separator + urllib.parse.urlencode(query)

        return url

    def _get_videos(self, doc, limit=None):
        """精准定位新版 Tailwind CSS 片卡（以 object-cover 封面图 + /play/ 链接为锚点）"""
        if doc is None:
            return []
        videos = []
        seen_ids = set()

        # 优先匹配最贴近封面链接的独立卡片父节点，避免误抓整个外层 grid 容器
        selectors = [
            '//a[contains(@href,"/play/") and .//img[contains(@class,"object-cover")]]/..',
            '//a[contains(@href,"/play/") and .//img]/..',
            '//div[.//a[contains(@href,"/play/")] and .//h3]',
            '//li[.//a[contains(@href,"/movie/")]]'
        ]

        for selector in selectors:
            elements = doc.xpath(selector)
            if elements:
                self.log(f"命中片卡选择器: {selector}，候选节点数: {len(elements)}")
                for elem in elements:
                    video = self._extract_video_info(elem)
                    if video and video['vod_id'] not in seen_ids:
                        videos.append(video)
                        seen_ids.add(video['vod_id'])
                        if limit and len(videos) >= limit:
                            return videos
                if videos:
                    break

        return videos

    def _extract_video_info(self, element):
        """提取单条片卡信息（兼容 alt 标题、h3 标题与百度图床代理）"""
        try:
            links = element.xpath('.//a[contains(@href,"/play/") or contains(@href,"/movie/")]/@href')
            if not links:
                return None

            link = links[0]
            vod_id = self.regStr(r'/play/([a-zA-Z0-9_-]+)', link)
            if not vod_id:
                vod_id = self.regStr(r'/movie/(\d+)\.html', link)
            if not vod_id:
                return None

            # 优先提取 h3 标题，若结构分离则直接从封面 img 的 alt 属性获取片名
            title = self._extract_first_text(element, [
                './/h3/text()',
                './/h3/a/text()',
                './/img[contains(@class,"object-cover")]/@alt',
                './/img/@alt',
                './/a[contains(@href,"/play/")]/@title',
                './/a/@title'
            ], min_len=1)
            if not title:
                return None

            # 提取封面图（兼容百度图床代理链接与懒加载）
            pic = self._extract_valid_image(element, [
                './/img[contains(@class,"object-cover")]/@data-original',
                './/img[contains(@class,"object-cover")]/@data-src',
                './/img[contains(@class,"object-cover")]/@src',
                './/img/@data-original',
                './/img/@data-src',
                './/img/@src'
            ])

            # 提取新版绿色评分或旧版备注
            rating = self._extract_first_text(element, [
                './/span[contains(@class,"text-green-500")]/text()'
            ])
            if rating:
                remarks = f"评分 {rating}"
            else:
                remarks = self._extract_first_text(element, [
                    './/span[contains(@class,"rating")]/text()',
                    './/span[contains(@class,"status")]/text()',
                    './/span[contains(text(),"集")]/text()',
                    './/span[contains(text(),"1080p")]/text()',
                    './/span[contains(text(),"HD")]/text()'
                ])

            # 提取年份
            year = self._extract_first_text(element, [
                './/div[contains(@class,"items-center")]/span[contains(@class,"text-gray-400")]/text()'
            ])

            return {
                'vod_id': vod_id,
                'vod_name': title,
                'vod_pic': pic,
                'vod_remarks': remarks,
                'vod_year': year
            }
        except Exception as e:
            self.log(f"提取视频信息出错: {e}")
            return None

    def _extract_valid_image(self, node, selectors):
        """统一提取并格式化图片URL（过滤懒加载占位符）"""
        for selector in selectors:
            for p in node.xpath(selector):
                p = p.strip()
                if (p and not p.endswith('blank.gif') and
                        not p.startswith('data:image/') and 'base64' not in p):
                    if p.startswith('//'):
                        return 'https:' + p
                    if p.startswith('/'):
                        return self.host + p
                    if p.startswith('http'):
                        return p
        return ''

    def _extract_first_text(self, node, selectors, min_len=1):
        """按优先级提取第一个有效文本"""
        for selector in selectors:
            for t in node.xpath(selector):
                cleaned = t.strip()
                if len(cleaned) >= min_len:
                    return cleaned
        return ''

    def _is_relevant_search_result(self, title, search_key):
        """检查搜索结果相关性"""
        if not title or not search_key:
            return False

        title_lower = title.lower()
        key_lower = search_key.strip().lower()

        if key_lower in title_lower:
            return True

        if len(key_lower) <= 2:
            return False

        search_chars = set(key_lower.replace(' ', ''))
        title_chars = set(title_lower.replace(' ', ''))
        if search_chars:
            return (len(search_chars & title_chars) / len(search_chars)) >= 0.6

        return False

    def _get_detail(self, doc, vod_id):
        """获取详情页信息"""
        if doc is None:
            return None
        try:
            title = self._extract_first_text(doc, ['//h1/text()', '//h2/text()', '//title/text()'])

            pic = self._extract_valid_image(doc, [
                '//img[contains(@class,"object-cover")]/@data-original',
                '//img[contains(@class,"object-cover")]/@src',
                '//div[contains(@class,"dyimg")]//img/@src',
                '//img[contains(@class,"poster")]/@src',
                '//div[contains(@class,"poster")]//img/@src'
            ])

            desc = ''
            for selector in [
                '//div[contains(@class,"yp_context")]//text()',
                '//div[contains(@class,"intro")]//text()',
                '//div[contains(@class,"description")]//text()',
                '//p[contains(@class,"text-gray-400")]//text()'
            ]:
                parts = [d.strip() for d in doc.xpath(selector) if d and d.strip()]
                if parts:
                    desc = ' '.join(parts)
                    break

            actor = self._extract_meta_field(doc, '主演')
            director = self._extract_meta_field(doc, '导演')
            play_sources = self._parse_play_sources(doc)

            return {
                'vod_id': vod_id,
                'vod_name': title,
                'vod_pic': pic,
                'type_name': '',
                'vod_year': '',
                'vod_area': '',
                'vod_remarks': '',
                'vod_actor': actor,
                'vod_director': director,
                'vod_content': desc,
                'vod_play_from': '$$$'.join(s['name'] for s in play_sources),
                'vod_play_url': '$$$'.join(s['episodes'] for s in play_sources)
            }
        except Exception as e:
            self.log(f"获取详情出错: {e}")
            return None

    def _extract_meta_field(self, doc, field_name):
        """提取详情页元数据（导演、主演等）"""
        selectors = [
            f'//li[contains(.,"{field_name}")]/a/text()',
            f'//li[contains(text(),"{field_name}")]/text()',
            f'//span[contains(text(),"{field_name}")]/following-sibling::text()',
            f'//div[contains(text(),"{field_name}")]/following-sibling::div//text()'
        ]
        for selector in selectors:
            items = [x.strip() for x in doc.xpath(selector) if x and x.strip()]
            if items:
                joined = ' / '.join(items)
                return joined.replace(f'{field_name}：', '').replace(f'{field_name}:', '').replace(field_name, '').strip()
        return ''

    def _parse_play_sources(self, doc):
        """解析播放源"""
        try:
            episodes = []
            seen_urls = set()
            selectors = [
                '//div[contains(@class,"paly_list_btn")]//a[contains(@href,"/v_play/")]',
                '//a[contains(@href,"/v_play/")]'
            ]

            for selector in selectors:
                elements = doc.xpath(selector)
                if elements:
                    for ep in elements:
                        ep_title = ''.join(ep.xpath('.//text()')).strip()
                        ep_url = ep.xpath('./@href')[0] if ep.xpath('./@href') else ''

                        if ep_title and ep_url and ep_url not in seen_urls:
                            play_id = self.regStr(r'/v_play/([^.]+)\.html', ep_url)
                            if play_id:
                                episodes.append(f"{ep_title}${play_id}")
                                seen_urls.add(ep_url)
                    if episodes:
                        break

            if episodes:
                return [{'name': '默认播放', 'episodes': '#'.join(episodes)}]
            return []
        except Exception as e:
            self.log(f"解析播放源出错: {e}")
            return []

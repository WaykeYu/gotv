# -*- coding: utf-8 -*-
import sys
import re
import html as html_parser
from urllib.parse import quote

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):
    # 預先編譯正則表達式，提升重複解析效能
    RE_CARD_SPLIT = re.compile(r'(?=<div[^>]+class="[^"]*video-item-container[^"]*")')
    RE_VID = re.compile(r'href="[^"]*watch\?v=(\d+)"')
    RE_PIC = re.compile(r'<img[^>]+src="([^"]+)"')
    RE_DUR = re.compile(r'class="duration"[^>]*>(.*?)<', re.S)
    RE_TITLE = re.compile(r'class="title"[^>]*>(.*?)<', re.S)

    RE_HOME_ROW = re.compile(
        r'href="[^"]*watch\?v=(\d+)".*?src="([^"]+)".*?class="home-rows-videos-title"[^>]*>(.*?)</div>',
        re.S
    )
    RE_SOURCE_TAG = re.compile(r'<source[^>]+>', re.I)
    RE_ATTR_SRC = re.compile(r'src="([^"]+)"', re.I)
    RE_ATTR_SIZE = re.compile(r'size="(\d+)"', re.I)
    RE_TAG = re.compile(r'href="[^"]*/search\?tags%5B%5D=[^"]*"[^>]*>(.*?)</a>', re.S)

    def init(self, extend=""):
        self.host = "https://hanime1.me"
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Referer': f'{self.host}/',
            'Accept-Language': 'zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7',
        }

    def getName(self):
        return "Hanime"

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def _clean_text(self, text):
        if not text:
            return ""
        # 去除內部 HTML 標籤並反轉義實體字元
        text = re.sub(r'<[^>]+>', '', text)
        return html_parser.unescape(text).strip()

    def _get_meta(self, html, prop):
        match = re.search(rf'<meta[^>]+property="{re.escape(prop)}"[^>]+content="([^"]*)"', html, re.I)
        if not match:
            match = re.search(rf'<meta[^>]+content="([^"]*)"[^>]+property="{re.escape(prop)}"', html, re.I)
        return self._clean_text(match.group(1)) if match else ""

    def homeContent(self, filter):
        classes = [
            {'type_name': '最新上市', 'type_id': 'latest_rank'},
            {'type_name': '裏番', 'type_id': '裏番'},
            {'type_name': '泡麵番', 'type_id': '泡麵番'},
            {'type_name': 'Motion Anime', 'type_id': 'Motion Anime'},
            {'type_name': '3DCG', 'type_id': '3DCG'},
            {'type_name': '2D動畫', 'type_id': '2D動畫'},
            {'type_name': 'AI生成', 'type_id': 'AI生成'},
            {'type_name': 'MMD', 'type_id': 'MMD'},
            {'type_name': 'Cosplay', 'type_id': 'Cosplay'},
            {'type_name': '本日排行', 'type_id': 'daily_rank'},
            {'type_name': '本週排行', 'type_id': 'weekly_rank'},
            {'type_name': '本月排行', 'type_id': 'monthly_rank'},
        ]
        sort_options = [
            {"n": "最新上市", "v": "最新上市"},
            {"n": "最新上傳", "v": "最新上傳"},
            {"n": "本日排行", "v": "本日排行"},
            {"n": "本週排行", "v": "本週排行"},
            {"n": "本月排行", "v": "本月排行"},
            {"n": "觀看次數", "v": "觀看次數"},
        ]
        filters = {
            item['type_id']: [{"key": "sort", "name": "排序", "value": sort_options}]
            for item in classes
        }
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        return self.categoryContent('latest_rank', '1', False, {})

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg)
        extend = extend or {}
        sort = extend.get('sort', '最新上市')

        rank_map = {
            'latest_rank': '最新上市',
            'daily_rank': '本日排行',
            'weekly_rank': '本週排行',
            'monthly_rank': '本月排行',
        }

        if tid in rank_map:
            url = f"{self.host}/search?sort={quote(rank_map[tid])}&page={page}"
        else:
            url = f"{self.host}/search?genre={quote(tid)}&sort={quote(sort)}&page={page}"

        try:
            resp = self.fetch(url, headers=self.headers, timeout=10)
            content = resp.text
            vods = self.parse_vod_list(content)

            pc_match = re.search(r'/\s*(\d+)\s*<', content) or re.search(r'page=(\d+)[^"]*"[^>]*>\s*最後', content)
            pagecount = int(pc_match.group(1)) if pc_match else (page + 1 if vods else page)

            return {'list': vods, 'page': page, 'pagecount': pagecount}
        except Exception:
            return {'list': [], 'page': page, 'pagecount': page}

    def parse_vod_list(self, html):
        vods = []
        seen = set()

        # 1. 優先切分卡片區塊獨立提取，杜絕跨卡片錯位
        blocks = self.RE_CARD_SPLIT.split(html)
        for block in blocks[1:]:
            vid_m = self.RE_VID.search(block)
            title_m = self.RE_TITLE.search(block)
            if not (vid_m and title_m):
                continue

            vid = vid_m.group(1)
            if vid in seen:
                continue
            seen.add(vid)

            pic_m = self.RE_PIC.search(block)
            dur_m = self.RE_DUR.search(block)

            vods.append({
                "vod_id": vid,
                "vod_name": self._clean_text(title_m.group(1)),
                "vod_pic": pic_m.group(1) if pic_m else "",
                "vod_remarks": self._clean_text(dur_m.group(1)) if dur_m else "",
            })

        # 2. 若無卡片佈局，退回首頁橫向列表佈局
        if not vods:
            for vid, pic, title in self.RE_HOME_ROW.findall(html):
                if vid in seen:
                    continue
                seen.add(vid)
                vods.append({
                    "vod_id": vid,
                    "vod_name": self._clean_text(title),
                    "vod_pic": pic,
                    "vod_remarks": "",
                })

        return vods

    def detailContent(self, ids):
        vid = ids[0]
        url = f"{self.host}/watch?v={vid}"
        try:
            html = self.fetch(url, headers=self.headers, timeout=10).text

            title = self._get_meta(html, "og:title") or f"Hanime-{vid}"
            pic = self._get_meta(html, "og:image")
            desc = self._get_meta(html, "og:description")

            # 提取標籤作為類型欄位
            tags = [self._clean_text(t) for t in self.RE_TAG.findall(html)]
            vod_type = " / ".join(dict.fromkeys(filter(None, tags)))

            # 解析 <source> 標籤並優先依據 size 屬性排序畫質
            quality_items = []
            seen_urls = set()

            for tag_html in self.RE_SOURCE_TAG.findall(html):
                src_m = self.RE_ATTR_SRC.search(tag_html)
                if not src_m:
                    continue
                s_url = html_parser.unescape(src_m.group(1)).strip()
                if not s_url or s_url in seen_urls:
                    continue
                seen_urls.add(s_url)

                size_m = self.RE_ATTR_SIZE.search(tag_html)
                if size_m:
                    res = int(size_m.group(1))
                    label = f"{res}P"
                elif '1080' in s_url:
                    res, label = 1080, "1080P"
                elif '720' in s_url:
                    res, label = 720, "720P"
                elif '480' in s_url:
                    res, label = 480, "480P"
                else:
                    res, label = 0, "預設"

                quality_items.append((res, f"{label}${s_url}"))

            # 備援：若無 <source> 標籤則搜尋頁面直連 mp4
            if not quality_items:
                for raw_url in re.findall(r'https?://[^\s"\'<>]+?\.mp4[^\s"\'<>]*', html):
                    s_url = html_parser.unescape(raw_url).strip()
                    if s_url in seen_urls:
                        continue
                    seen_urls.add(s_url)
                    res = 1080 if '1080' in s_url else (720 if '720' in s_url else 0)
                    label = f"{res}P" if res else "預設"
                    quality_items.append((res, f"{label}${s_url}"))

            # 依解析度數值由高到低排序
            quality_items.sort(key=lambda x: x[0], reverse=True)
            play_url = "#".join(item[1] for item in quality_items)

            return {'list': [{
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": pic,
                "type_name": vod_type,
                "vod_content": desc,
                "vod_play_from": "Hanime",
                "vod_play_url": play_url,
            }]}
        except Exception:
            return {'list': []}

    def searchContent(self, key, quick, pg="1", extend=None):
        page = int(pg)
        url = f"{self.host}/search?query={quote(key)}&page={page}"
        try:
            html = self.fetch(url, headers=self.headers, timeout=10).text
            vods = self.parse_vod_list(html)
            return {'list': vods, 'page': page}
        except Exception:
            return {'list': [], 'page': page}

    def playerContent(self, flag, id, vipFlags):
        return {
            'parse': 0,
            'url': id,
            'header': {
                'User-Agent': self.headers['User-Agent'],
                'Referer': f'{self.host}/',
            }
        }

# -*- coding: utf-8 -*-
import json
import re
import sys
import urllib.parse
from bs4 import BeautifulSoup
import requests

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):
    def getName(self):
        return "網飛TV"

    def init(self, extend=""):
        self.host = "https://www.wangfei.tv"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": self.host + "/"
        }

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def homeContent(self, filter):
        result = {}
        # 預設分類 (可依網站實際導航欄 ID 調整)
        classes = [
            {"type_name": "電影", "type_id": "1"},
            {"type_name": "連續劇", "type_id": "2"},
            {"type_name": "綜藝", "type_id": "3"},
            {"type_name": "動漫", "type_id": "4"},
            {"type_name": "短劇", "type_id": "5"}
        ]
        result['class'] = classes

        # 動態獲取首頁分類與推薦影片
        try:
            rsp = self.fetch(self.host, headers=self.headers)
            soup = BeautifulSoup(rsp.text, 'html.parser')
            
            # 嘗試從導航列自動抓取真實分類 ID (/vodtype/ID.html)
            nav_links = soup.select('a[href*="/vodtype/"]')
            if nav_links:
                seen_ids = set()
                dynamic_classes = []
                for a in nav_links:
                    href = a.get('href', '')
                    match = re.search(r'/vodtype/(\d+)', href)
                    name = a.get_text(strip=True)
                    if match and name and len(name) <= 6:
                        tid = match.group(1)
                        if tid not in seen_ids:
                            seen_ids.add(tid)
                            dynamic_classes.append({"type_name": name, "type_id": tid})
                if dynamic_classes:
                    result['class'] = dynamic_classes

            # 解析首頁推薦影片列表
            result['list'] = self._parse_vod_list(soup)
        except Exception as e:
            result['list'] = []

        # 篩選條件設定 (對應 /vodshow/{id}-{area}-{by}-{class}-{lang}-{letter}---{pg}---{year}.html)
        filters = {}
        filter_config = [
            {
                "key": "class",
                "name": "劇情",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "喜劇", "v": "喜劇"},
                    {"n": "愛情", "v": "愛情"},
                    {"n": "動作", "v": "動作"},
                    {"n": "科幻", "v": "科幻"},
                    {"n": "懸疑", "v": "懸疑"},
                    {"n": "犯罪", "v": "犯罪"},
                    {"n": "驚悚", "v": "驚悚"},
                    {"n": "奇幻", "v": "奇幻"}
                ]
            },
            {
                "key": "area",
                "name": "地區",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "大陸", "v": "大陸"},
                    {"n": "香港", "v": "香港"},
                    {"n": "台灣", "v": "台灣"},
                    {"n": "美國", "v": "美國"},
                    {"n": "韓國", "v": "韓國"},
                    {"n": "日本", "v": "日本"},
                    {"n": "泰國", "v": "泰國"}
                ]
            },
            {
                "key": "year",
                "name": "年份",
                "value": [
                    {"n": "全部", "v": ""},
                    {"n": "2026", "v": "2026"},
                    {"n": "2025", "v": "2025"},
                    {"n": "2024", "v": "2024"},
                    {"n": "2023", "v": "2023"},
                    {"n": "2022", "v": "2022"},
                    {"n": "2021", "v": "2021"},
                    {"n": "2020", "v": "2020"}
                ]
            },
            {
                "key": "by",
                "name": "排序",
                "value": [
                    {"n": "時間", "v": "time"},
                    {"n": "人氣", "v": "hits"},
                    {"n": "評分", "v": "score"}
                ]
            }
        ]
        for c in result['class']:
            filters[c['type_id']] = filter_config
        result['filters'] = filters

        return result

    def homeVideoContent(self):
        return {}

    def categoryContent(self, tid, pg, filter, extend):
        result = {}
        # 判斷是否有篩選條件
        area = urllib.parse.quote(extend.get('area', ''))
        by = extend.get('by', '')
        vod_class = urllib.parse.quote(extend.get('class', ''))
        year = extend.get('year', '')

        if not any([area, by, vod_class, year]):
            # 無篩選條件時，使用條件 1 的分類網址結構: https://www.wangfei.tv/vodtype/
            if str(pg) == '1':
                url = f"{self.host}/vodtype/{tid}.html"
            else:
                url = f"{self.host}/vodtype/{tid}-{pg}.html"
        else:
            # 有篩選條件時，使用條件 2 的篩選網址結構: https://www.wangfei.tv/vodshow/id/
            # 標準 MacCMS vodshow 路由格式: /vodshow/{id}-{area}-{by}-{class}-{lang}-{letter}---{pg}---{year}.html
            url = f"{self.host}/vodshow/{tid}-{area}-{by}-{vod_class}-----{pg}---{year}.html"

        rsp = self.fetch(url, headers=self.headers)
        soup = BeautifulSoup(rsp.text, 'html.parser')
        videos = self._parse_vod_list(soup)

        result['list'] = videos
        result['page'] = int(pg)
        result['pagecount'] = 999
        result['limit'] = len(videos)
        result['total'] = 9999
        return result

    def detailContent(self, ids):
        vid = ids[0]
        url = f"{self.host}/voddetail/{vid}.html" if not vid.startswith('http') else vid
        rsp = self.fetch(url, headers=self.headers)
        soup = BeautifulSoup(rsp.text, 'html.parser')

        vod = {
            "vod_id": vid,
            "vod_name": "",
            "vod_pic": "",
            "type_name": "",
            "vod_year": "",
            "vod_area": "",
            "vod_remarks": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": ""
        }

        # 解析標題與海報
        title_el = soup.select_one('h1, .module-info-heading h1, .stui-content__detail .title')
        if title_el:
            vod['vod_name'] = title_el.get_text(strip=True)

        pic_el = soup.select_one('.module-item-pic img, .stui-content__thumb img, .lazyload')
        if pic_el:
            vod['vod_pic'] = self._fix_url(pic_el.get('data-original') or pic_el.get('data-src') or pic_el.get('src', ''))

        # 解析簡介
        desc_el = soup.select_one('.module-info-introduction-content, .stui-content__desc, .detail-content')
        if desc_el:
            vod['vod_content'] = desc_el.get_text(strip=True)

        # 解析播放線路與劇集列表 (相容常見 MacCMS 模板結構)
        play_from = []
        play_url = []

        # 尋找線路名稱標籤
        tabs = soup.select('.module-tab-item, .nav-tabs li a, .play-tab a')
        for tab in tabs:
            name = tab.get('data-dropdown-value') or tab.get_text(strip=True)
            # 過濾掉數字角標
            name = re.sub(r'\d+$', '', name).strip()
            if name:
                play_from.append(name)

        # 尋找對應的劇集容器
        playlists = soup.select('.module-play-list-content, .stui-content__playlist, .play-list')
        for idx, plist in enumerate(playlists):
            episodes = []
            for a in plist.select('a[href*="/vodplay/"]'):
                ep_name = a.get_text(strip=True)
                ep_href = a.get('href', '')
                # 提取播放參數，例如 /vodplay/12345-1-1.html -> 12345-1-1
                match = re.search(r'/vodplay/([^.]+)', ep_href)
                ep_id = match.group(1) if match else ep_href
                episodes.append(f"{ep_name}${ep_id}")
            if episodes:
                play_url.append("#".join(episodes))
                if len(play_from) < len(play_url):
                    play_from.append(f"線路{idx + 1}")

        vod['vod_play_from'] = "$$$".join(play_from)
        vod['vod_play_url'] = "$$$".join(play_url)

        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        encoded_key = urllib.parse.quote(key)
        # 標準 MacCMS 搜尋路徑
        url = f"{self.host}/vodsearch/{encoded_key}----------{pg}---.html"
        rsp = self.fetch(url, headers=self.headers)
        soup = BeautifulSoup(rsp.text, 'html.parser')
        videos = self._parse_vod_list(soup)
        return {"list": videos, "page": int(pg)}

    def playerContent(self, flag, id, vipFlags):
        url = f"{self.host}/vodplay/{id}.html" if not id.startswith('http') else id
        rsp = self.fetch(url, headers=self.headers)
        html = rsp.text

        # 提取 MacCMS 播放器配置變數 player_aaaa
        match = re.search(r'var\s+player_aaaa\s*=\s*(\{.*?\});', html, re.S)
        play_url = ""
        parse = 1  # 預設需要嗅探

        if match:
            try:
                player_data = json.loads(match.group(1))
                raw_url = player_data.get('url', '')
                # 若經過 URL 編碼或 Base64 編碼則進行解碼
                if player_data.get('encrypt') == 1:
                    raw_url = urllib.parse.unquote(raw_url)
                elif player_data.get('encrypt') == 2:
                    import base64
                    raw_url = urllib.parse.unquote(base64.b64decode(raw_url).decode('utf-8'))

                play_url = raw_url
                # 若直接拿到 m3u8 或 mp4 連結，則關閉嗅探直接播放
                if any(ext in play_url.lower() for ext in ['.m3u8', '.mp4']):
                    parse = 0
            except Exception:
                pass

        # 若未提取到直接播放地址，回傳播放頁交由 TVBox 內建瀏覽器嗅探
        if not play_url:
            play_url = url
            parse = 1

        return {
            "parse": parse,
            "playUrl": "",
            "url": play_url,
            "header": json.dumps(self.headers)
        }

    def localProxy(self, param):
        pass

    # ================= 輔助方法 =================

    def _parse_vod_list(self, soup):
        videos = []
        seen_ids = set()
        # 尋找所有指向詳情頁的連結 (/voddetail/ID.html)
        for a in soup.select('a[href*="/voddetail/"]'):
            href = a.get('href', '')
            match = re.search(r'/voddetail/(\d+)', href)
            if not match:
                continue
            vid = match.group(1)
            if vid in seen_ids:
                continue

            # 嘗試尋找圖片與標題
            img = a.select_one('img')
            title = a.get('title') or (img.get('alt') if img else '') or a.get_text(strip=True)
            if not title:
                continue

            pic = ""
            if img:
                pic = img.get('data-original') or img.get('data-src') or img.get('src', '')

            # 若當前 <a> 沒有包住 <img>，嘗試從父容器尋找海報與備註
            parent = a.find_parent(['div', 'li'])
            remarks = ""
            if parent:
                if not pic:
                    p_img = parent.select_one('img')
                    if p_img:
                        pic = p_img.get('data-original') or p_img.get('data-src') or p_img.get('src', '')
                note_el = parent.select_one('.module-item-note, .pic-text, .remarks, .tag')
                if note_el:
                    remarks = note_el.get_text(strip=True)

            seen_ids.add(vid)
            videos.append({
                "vod_id": vid,
                "vod_name": title.strip(),
                "vod_pic": self._fix_url(pic),
                "vod_remarks": remarks
            })
        return videos

    def _fix_url(self, url):
        if not url:
            return ""
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('/'):
            return self.host + url
        return url

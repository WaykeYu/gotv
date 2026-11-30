# -*- coding: utf-8 -*-
import base64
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
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            "Referer": self.host + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7"
        }

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def homeContent(self, filter):
        result = {}
        # 預設分類
        classes = [
            {"type_name": "電影", "type_id": "1"},
            {"type_name": "連續劇", "type_id": "2"},
            {"type_name": "綜藝", "type_id": "3"},
            {"type_name": "動漫", "type_id": "4"},
            {"type_name": "短劇", "type_id": "5"}
        ]
        result['class'] = classes

        try:
            rsp = self.fetch(self.host, headers=self.headers)
            soup = BeautifulSoup(rsp.text, 'html.parser')

            # 1. 自動抓取導航列真實分類 ID (/vodtype/ID.html)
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

            # 2. 解析首頁影片片卡
            videos = self._parse_vod_list(soup)

            # 3. 若抓不到任何片卡，回傳除錯資訊片卡，直接顯示伺服器回應狀態與原因
            if not videos:
                page_title = soup.title.string.strip() if (soup.title and soup.title.string) else "無標題"
                snippet = re.sub(r'\s+', ' ', rsp.text[:120]).strip()
                videos = [{
                    "vod_id": "debug_info",
                    "vod_name": f"[除錯] 狀態:{rsp.status_code} | 標題:{page_title}",
                    "vod_pic": "",
                    "vod_remarks": snippet
                }]

            result['list'] = videos
        except Exception as e:
            result['list'] = [{
                "vod_id": "debug_error",
                "vod_name": f"[請求異常] {str(e)}",
                "vod_pic": "",
                "vod_remarks": "請檢查網路或網址是否可正常連線"
            }]

        # 篩選條件設定 (依條件 2: https://www.wangfei.tv/vodshow/id/)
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
        area = urllib.parse.quote(extend.get('area', ''))
        by = extend.get('by', '')
        vod_class = urllib.parse.quote(extend.get('class', ''))
        year = extend.get('year', '')

        if not any([area, by, vod_class, year]):
            # 條件 1: 分類網址 https://www.wangfei.tv/vodtype/
            if str(pg) == '1':
                url = f"{self.host}/vodtype/{tid}.html"
            else:
                url = f"{self.host}/vodtype/{tid}-{pg}.html"
        else:
            # 條件 2: 篩選網址 https://www.wangfei.tv/vodshow/id/
            url = f"{self.host}/vodshow/{tid}-{area}-{by}-{vod_class}-----{pg}---{year}.html"

        try:
            rsp = self.fetch(url, headers=self.headers)
            soup = BeautifulSoup(rsp.text, 'html.parser')
            videos = self._parse_vod_list(soup)

            if not videos:
                page_title = soup.title.string.strip() if (soup.title and soup.title.string) else "無標題"
                videos = [{
                    "vod_id": "debug_cat",
                    "vod_name": f"[分類除錯] 狀態:{rsp.status_code} | 標題:{page_title}",
                    "vod_pic": "",
                    "vod_remarks": url
                }]
        except Exception as e:
            videos = [{
                "vod_id": "debug_cat_err",
                "vod_name": f"[分類異常] {str(e)}",
                "vod_pic": "",
                "vod_remarks": url
            }]

        result['list'] = videos
        result['page'] = int(pg)
        result['pagecount'] = 999
        result['limit'] = len(videos)
        result['total'] = 9999
        return result

    def detailContent(self, ids):
        vid = ids[0]
        if vid.startswith("debug"):
            return {"list": [{
                "vod_id": vid,
                "vod_name": "除錯資訊說明",
                "vod_content": "若狀態碼為 403/503 或標題顯示 Just a moment / 安全驗證，表示網站開啟了防爬蟲盾；若狀態碼為 200 且標題正常，請檢查網頁原始碼的影片連結結構。",
                "vod_play_from": "除錯提示",
                "vod_play_url": "無播放源$debug"
            }]}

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

        title_el = soup.select_one('h1, .module-info-heading h1, .stui-content__detail .title, .vod-title')
        if title_el:
            vod['vod_name'] = title_el.get_text(strip=True)

        pic_el = soup.select_one('.module-item-pic img, .stui-content__thumb img, img[src*="/upload/vod/"], img[data-original*="/upload/vod/"], img[data-src*="/upload/vod/"]')
        if pic_el:
            vod['vod_pic'] = self._extract_img_url(pic_el)

        desc_el = soup.select_one('.module-info-introduction-content, .stui-content__desc, .detail-content, .vod-content')
        if desc_el:
            vod['vod_content'] = desc_el.get_text(strip=True)

        play_from = []
        play_url = []

        tabs = soup.select('.module-tab-item, .nav-tabs li a, .play-tab a, .tab-item')
        for tab in tabs:
            name = tab.get('data-dropdown-value') or tab.get_text(strip=True)
            name = re.sub(r'\d+$', '', name).strip()
            if name:
                play_from.append(name)

        playlists = soup.select('.module-play-list-content, .stui-content__playlist, .play-list, .playlist')
        for idx, plist in enumerate(playlists):
            episodes = []
            for a in plist.select('a[href*="/vodplay/"], a[href*="/play/"]'):
                ep_name = a.get_text(strip=True)
                ep_href = a.get('href', '')
                match = re.search(r'/(?:vodplay|play)/([^.]+)', ep_href)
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
        url = f"{self.host}/vodsearch/{encoded_key}----------{pg}---.html"
        rsp = self.fetch(url, headers=self.headers)
        soup = BeautifulSoup(rsp.text, 'html.parser')
        videos = self._parse_vod_list(soup)
        return {"list": videos, "page": int(pg)}

    def playerContent(self, flag, id, vipFlags):
        url = f"{self.host}/vodplay/{id}.html" if not id.startswith('http') else id
        rsp = self.fetch(url, headers=self.headers)
        html = rsp.text

        match = re.search(r'var\s+player_aaaa\s*=\s*(\{.*?\});', html, re.S)
        play_url = ""
        parse = 1

        if match:
            try:
                player_data = json.loads(match.group(1))
                raw_url = player_data.get('url', '')
                if player_data.get('encrypt') == 1:
                    raw_url = urllib.parse.unquote(raw_url)
                elif player_data.get('encrypt') == 2:
                    raw_url = urllib.parse.unquote(base64.b64decode(raw_url).decode('utf-8'))

                play_url = raw_url
                if any(ext in play_url.lower() for ext in ['.m3u8', '.mp4']):
                    parse = 0
            except Exception:
                pass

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

    # ================= 核心解析與圖片提取 =================

    def _parse_vod_list(self, soup):
        videos = []
        seen_ids = set()

        # 策略 A: 從常見卡片容器提取 (支援 /voddetail/, /detail/, /vodplay/)
        cards = soup.select('.module-item, .stui-vodlist__box, .vodlist_item, .myui-vodlist__box, li, .item, .card')
        for card in cards:
            a = card.select_one('a[href*="/voddetail/"], a[href*="/detail/"], a[href*="/vodplay/"]')
            if not a:
                continue
            href = a.get('href', '')
            match = re.search(r'/(?:voddetail|detail|vodplay)/(\d+)', href)
            if not match:
                continue
            vid = match.group(1)
            if vid in seen_ids:
                continue

            pic = self._find_card_pic(card, a)
            if not pic:
                continue

            title = (
                a.get('title')
                or (card.select_one('img').get('alt') if card.select_one('img') else '')
                or (card.select_one('.title, .name, h3, h4, .module-poster-item-title').get_text(strip=True)
                    if card.select_one('.title, .name, h3, h4, .module-poster-item-title') else '')
                or a.get_text(strip=True)
            )
            if not title:
                continue

            remarks = ""
            note_el = card.select_one('.module-item-note, .pic-text, .remarks, .tag, .state, span')
            if note_el and note_el.get_text(strip=True) != title:
                remarks = note_el.get_text(strip=True)

            seen_ids.add(vid)
            videos.append({
                "vod_id": vid,
                "vod_name": title.strip(),
                "vod_pic": pic,
                "vod_remarks": remarks
            })

        # 策略 B: 全局掃描包含 /upload/vod/ 或 /img/ 的海報元素
        if not videos:
            for img in soup.select('img[src*="/upload/vod/"], img[data-original*="/upload/vod/"], img[data-src*="/upload/vod/"], img[src*="/img/"], [style*="/upload/vod/"]'):
                parent_a = img.find_parent('a') or (img.parent.select_one('a') if img.parent else None)
                if not parent_a:
                    continue
                href = parent_a.get('href', '')
                match = re.search(r'/(\d+)(?:\.html)?', href)
                if not match:
                    continue
                vid = match.group(1)
                if vid in seen_ids:
                    continue

                pic = self._extract_img_url(img)
                title = parent_a.get('title') or img.get('alt') or parent_a.get_text(strip=True) or f"影片_{vid}"

                seen_ids.add(vid)
                videos.append({
                    "vod_id": vid,
                    "vod_name": title.strip(),
                    "vod_pic": pic,
                    "vod_remarks": ""
                })

        return videos

    def _find_card_pic(self, card, a_tag):
        img = card.select_one('img')
        if img:
            url = self._extract_img_url(img)
            if url:
                return url

        for el in [a_tag] + card.select('[data-original], [data-src], [data-bg], [style*="url("]'):
            url = self._extract_img_url(el)
            if url:
                return url
        return ""

    def _extract_img_url(self, el):
        if not el:
            return ""
        for attr in ['data-original', 'data-src', 'data-echo', 'data-lazy-src', 'data-bg', 'src']:
            val = el.get(attr, '')
            if val and not val.startswith('data:image') and ('/upload/' in val or '/img/' in val or val.startswith('http')):
                return self._fix_url(val)

        style = el.get('style', '')
        if 'url(' in style:
            m = re.search(r'url\([\'"]?(.*?)[\'"]?\)', style)
            if m and m.group(1):
                return self._fix_url(m.group(1))
        return ""

    def _fix_url(self, url):
        if not url:
            return ""
        url = url.strip()
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('/'):
            return self.host + url
        return url

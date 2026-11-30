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

# 嘗試載入進階抗封鎖請求庫 (多數新版 TVBox Python 環境已內建其中之一)
try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    cffi_requests = None

try:
    import cloudscraper
except ImportError:
    cloudscraper = None


class Spider(Spider):
    def getName(self):
        return "網飛TV"

    def init(self, extend=""):
        self.host = "https://www.wangfei.tv"
        self.custom_cookie = ""
        self.custom_ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

        # 支援從 config.json 的 "ext" 欄位傳入 cookie 與 ua
        # 格式範例: {"cookie": "cf_clearance=xxxx...", "ua": "Mozilla/5.0..."}
        if extend:
            try:
                ext_data = json.loads(extend) if isinstance(extend, str) else extend
                if isinstance(ext_data, dict):
                    self.custom_cookie = ext_data.get("cookie", "")
                    if ext_data.get("ua"):
                        self.custom_ua = ext_data.get("ua")
            except Exception:
                # 若 ext 直接傳入純字串，視為 Cookie
                if "cf_clearance" in str(extend) or "=" in str(extend):
                    self.custom_cookie = str(extend).strip()

        self.headers = {
            "User-Agent": self.custom_ua,
            "Referer": self.host + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7"
        }
        if self.custom_cookie:
            self.headers["Cookie"] = self.custom_cookie

        self.scraper = cloudscraper.create_scraper() if cloudscraper else None

    def _get_page(self, url):
        """統一請求方法：自動嘗試 curl_cffi -> cloudscraper -> 標準 fetch"""
        # 1. 若有手動設定 Cookie，優先帶著 Cookie 請求
        if self.custom_cookie:
            if cffi_requests:
                try:
                    return cffi_requests.get(url, headers=self.headers, impersonate="chrome124", timeout=15)
                except Exception:
                    pass
            return requests.get(url, headers=self.headers, timeout=15)

        # 2. 優先使用 curl_cffi 模擬 Chrome 指紋繞過 Cloudflare
        if cffi_requests:
            try:
                rsp = cffi_requests.get(url, headers=self.headers, impersonate="chrome124", timeout=15)
                if rsp.status_code == 200 and "Just a moment" not in rsp.text:
                    return rsp
            except Exception:
                pass

        # 3. 其次嘗試 cloudscraper 解盾
        if self.scraper:
            try:
                rsp = self.scraper.get(url, headers=self.headers, timeout=15)
                if rsp.status_code == 200 and "Just a moment" not in rsp.text:
                    return rsp
            except Exception:
                pass

        # 4. 最後退回 TVBox 原生 fetch
        return self.fetch(url, headers=self.headers)

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def homeContent(self, filter):
        result = {}
        classes = [
            {"type_name": "電影", "type_id": "1"},
            {"type_name": "連續劇", "type_id": "2"},
            {"type_name": "綜藝", "type_id": "3"},
            {"type_name": "動漫", "type_id": "4"},
            {"type_name": "短劇", "type_id": "5"}
        ]
        result['class'] = classes

        try:
            rsp = self._get_page(self.host)
            soup = BeautifulSoup(rsp.text, 'html.parser')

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

            videos = self._parse_vod_list(soup)

            if not videos:
                page_title = soup.title.string.strip() if (soup.title and soup.title.string) else "無標題"
                videos = [{
                    "vod_id": "debug_cf",
                    "vod_name": f"[CF盾攔截] 狀態:{rsp.status_code} | 標題:{page_title}",
                    "vod_pic": "",
                    "vod_remarks": "需在配置 ext 中填入 cf_clearance Cookie"
                }]

            result['list'] = videos
        except Exception as e:
            result['list'] = [{
                "vod_id": "debug_error",
                "vod_name": f"[請求異常] {str(e)}",
                "vod_pic": "",
                "vod_remarks": ""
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
            rsp = self._get_page(url)
            soup = BeautifulSoup(rsp.text, 'html.parser')
            videos = self._parse_vod_list(soup)

            if not videos:
                page_title = soup.title.string.strip() if (soup.title and soup.title.string) else "無標題"
                videos = [{
                    "vod_id": "debug_cf",
                    "vod_name": f"[CF盾攔截] 狀態:{rsp.status_code} | 標題:{page_title}",
                    "vod_pic": "",
                    "vod_remarks": "請在配置檔 ext 中填入 cf_clearance Cookie"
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
                "vod_name": "Cloudflare 403 繞過說明",
                "vod_content": "該網站開啟了 Cloudflare 盾驗證。請在電腦瀏覽器打開 https://www.wangfei.tv/ 通過驗證後，按 F12 -> Application(應用程式) -> Cookies 複製 cf_clearance 的值，以及 Network 標頭中的 User-Agent，填入 TVBox 配置檔的 ext 欄位中。",
                "vod_play_from": "操作指引",
                "vod_play_url": "請配置Cookie$debug"
            }]}

        url = f"{self.host}/voddetail/{vid}.html" if not vid.startswith('http') else vid
        rsp = self._get_page(url)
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
        rsp = self._get_page(url)
        soup = BeautifulSoup(rsp.text, 'html.parser')
        videos = self._parse_vod_list(soup)
        return {"list": videos, "page": int(pg)}

    def playerContent(self, flag, id, vipFlags):
        url = f"{self.host}/vodplay/{id}.html" if not id.startswith('http') else id
        rsp = self._get_page(url)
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

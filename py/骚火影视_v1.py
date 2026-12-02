# -*- coding: utf-8 -*-
# by @嗷呜 (optimized)
import base64
import re
from urllib.parse import urljoin, urlparse
from pyquery import PyQuery as pq
from base.spider import Spider


class Spider(Spider):
    HEADERS = {
        'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'sec-ch-ua': '"Not/A)Brand";v="8", "Chromium";v="130", "Google Chrome";v="130"',
        'sec-ch-ua-mobile': '?1',
        'sec-ch-ua-platform': '"Android"',
        'user-agent': 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
    }

    HHH_MAP = {
        "0Oo0o0O0": "a", "1O0bO001": "b", "2OoCcO2": "c", "3O0dO0O3": "d",
        "4OoEeO4": "e", "5O0fO0O5": "f", "6OoGgO6": "g", "7O0hO0O7": "h",
        "8OoIiO8": "i", "9O0jO0O9": "j", "0OoKkO0": "k", "1O0lO0O1": "l",
        "2OoMmO2": "m", "3O0nO0O3": "n", "4OoOoO4": "o", "5O0pO0O5": "p",
        "6OoQqO6": "q", "7O0rO0O7": "r", "8OoSsO8": "s", "9O0tO0O9": "t",
        "0OoUuO0": "u", "1O0vO0O1": "v", "2OoWwO2": "w", "3O0xO0O3": "x",
        "4OoYyO4": "y", "5O0zO0O5": "z", "0OoAAO0": "A", "1O0BBO1": "B",
        "2OoCCO2": "C", "3O0DDO3": "D", "4OoEEO4": "E", "5O0FFO5": "F",
        "6OoGGO6": "G", "7O0HHO7": "H", "8OoIIO8": "I", "9O0JJO9": "J",
        "0OoKKO0": "K", "1O0LLO1": "L", "2OoMMO2": "M", "3O0NNO3": "N",
        "4OoOOO4": "O", "5O0PPO5": "P", "6OoQQO6": "Q", "7O0RRO7": "R",
        "8OoSSO8": "S", "9O0TTO9": "T", "0OoUO0": "U", "1O0VVO1": "V",
        "2OoWWO2": "W", "3O0XXO3": "X", "4OoYYO4": "Y", "5O0ZZO5": "Z",
    }

    def init(self, extend=""):
        self.headers = dict(self.HEADERS)
        self.host = (self.gethost() or "https://shdy2.com").rstrip("/")
        self.headers["referer"] = f"{self.host}/"

    def getName(self):
        return "SHDY"

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def homeContent(self, filter):
        doc = self.getpq()
        classes = []
        for a in doc('.top_bar.clearfix a').items():
            href = a.attr('href') or ''
            if 'list' in href:
                match = re.search(r'\d+', href)
                if match:
                    classes.append({
                        'type_name': a.text().strip(),
                        'type_id': match.group(0),
                    })

        filters = {
            "1": {
                "name": "类型",
                "key": "tid",
                "value": [
                    {"n": "喜剧", "v": 6}, {"n": "爱情", "v": 7}, {"n": "恐怖", "v": 8},
                    {"n": "动作", "v": 9}, {"n": "科幻", "v": 10}, {"n": "战争", "v": 11},
                    {"n": "犯罪", "v": 12}, {"n": "动画", "v": 13}, {"n": "奇幻", "v": 14},
                    {"n": "剧情", "v": 15}, {"n": "冒险", "v": 16}, {"n": "悬疑", "v": 17},
                    {"n": "惊悚", "v": 18}, {"n": "其它", "v": 19},
                ],
            },
            "2": {
                "name": "类型",
                "key": "tid",
                "value": [
                    {"n": "大陆剧", "v": 20}, {"n": "港剧", "v": 21}, {"n": "韩剧", "v": 22},
                    {"n": "美剧", "v": 23}, {"n": "日剧", "v": 24}, {"n": "英剧", "v": 25},
                    {"n": "台剧", "v": 26}, {"n": "其它", "v": 27},
                ],
            },
        }

        return {
            'class': classes,
            'filters': filters,
            'list': self.getlist(doc('.grid_box ul li')),
        }

    def homeVideoContent(self):
        return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        real_tid = (extend or {}).get('tid', tid)
        doc = self.getpq(f"/list/{real_tid}-{pg}.html")
        return {
            'list': self.getlist(doc('.grid_box ul li')),
            'page': pg,
            'pagecount': 9999,
            'limit': 90,
            'total': 999999,
        }

    def detailContent(self, ids):
        doc = self.getpq(ids[0])
        raw_content = doc('.p_txt.show_part').text()
        vod = {
            'vod_id': ids[0],
            'vod_remarks': doc('.grid_box.v_info_box p').text().strip(),
            'vod_content': raw_content.split('\n')[0].strip() if raw_content else '',
        }

        sources = list(doc('.play_from ul li').items())
        play_lists = list(doc('ul.play_list li').items())
        play_from, play_url = [], []

        for idx, source in enumerate(sources):
            play_from.append(source.text().strip())
            if idx < len(play_lists):
                episodes = [
                    f"{a.text().strip()}${a.attr('href')}"
                    for a in reversed(list(play_lists[idx]('a').items()))
                ]
                play_url.append('#'.join(episodes))
            else:
                play_url.append('')

        vod['vod_play_from'] = '$$$'.join(play_from)
        vod['vod_play_url'] = '$$$'.join(play_url)
        return {'list': [vod]}

    def searchContent(self, key, quick, pg="1"):
        return {'list': []}

    def playerContent(self, flag, id, vipFlags):
        page_url = urljoin(f"{self.host}/", id)
        doc = self.getpq(id)
        play_url, parse_flag = page_url, 1

        try:
            surl = doc('section[style*="padding-top"] iframe').eq(0).attr('src')
            if surl:
                surl = urljoin(page_url, surl)
                script_html = pq(self.fetch(surl, headers=self.headers).text)('body script').html() or ''
                payload = self.extract_values(script_html)
                if payload.get('key'):
                    payload['key'] = self.hhh(payload['key'])

                parsed = urlparse(surl)
                origin = f"{parsed.scheme}://{parsed.netloc}"
                api_headers = {
                    **self.headers,
                    'accept': 'application/json, text/javascript, */*; q=0.01',
                    'cache-control': 'no-cache',
                    'content-type': 'application/x-www-form-urlencoded; charset=UTF-8',
                    'origin': origin,
                    'pragma': 'no-cache',
                    'referer': surl,
                    'x-requested-with': 'XMLHttpRequest',
                }
                resp_json = self.post(f"{origin}/api.php", headers=api_headers, data=payload).json()
                if isinstance(resp_json, dict) and resp_json.get('url'):
                    play_url, parse_flag = resp_json['url'], 0
        except Exception as e:
            self.log(f"playerContent 解析失败，改用嗅探: {e}")

        player_headers = {
            'User-Agent': self.HEADERS['user-agent'],
            'sec-ch-ua-platform': self.HEADERS['sec-ch-ua-platform'],
            'sec-ch-ua': self.HEADERS['sec-ch-ua'],
            'sec-fetch-dest': 'video',
            'referer': f"{self.host}/",
            'accept-language': self.HEADERS['accept-language'],
        }
        return {'parse': parse_flag, 'url': play_url, 'header': player_headers}

    def localProxy(self, param):
        return None

    def liveContent(self, url):
        return ""

    def gethost(self):
        try:
            html = self.fetch("https://shdy2.com", headers=self.headers).text
            doc = pq(html)
            for item in doc('.content-top ul li').items():
                candidate = (item('a').attr('href') or '').strip()
                if candidate.startswith('http'):
                    resp = self.fetch(candidate, headers=self.headers, timeout=5)
                    if getattr(resp, 'status_code', None) == 200:
                        return candidate.rstrip('/')
        except Exception as e:
            self.log(f"gethost 失敗: {e}")
        return "https://shdy2.com"

    def extract_values(self, text):
        patterns = {
            'url': r'var\s+url\s*=\s*"([^"]+)"',
            't': r'var\s+t\s*=\s*"([^"]+)"',
            'key': r'var\s+key\s*=\s*hhh\("([^"]+)"\)',
            'act': r'var\s+act\s*=\s*"([^"]+)"',
            'play': r'var\s+play\s*=\s*"([^"]+)"',
        }
        result = {}
        for field, pattern in patterns.items():
            match = re.search(pattern, text)
            result[field] = match.group(1) if match else None
        return result

    def getlist(self, items):
        videos = []
        for item in items.items():
            a = item('a')
            img = item('a img')
            videos.append({
                'vod_id': a.attr('href'),
                'vod_name': a.attr('title'),
                'vod_pic': img.attr('data-original') or img.attr('src') or '',
                'vod_remarks': item('.v_note').text().strip(),
            })
        return videos

    def getpq(self, path=''):
        target_url = urljoin(f"{self.host}/", path.lstrip('/')) if path else self.host
        html = self.fetch(target_url, headers=self.headers).text
        try:
            return pq(html)
        except Exception as e:
            self.log(f"PyQuery 解析失敗，嘗試 UTF-8 bytes: {e}")
            return pq(html.encode('utf-8'))

    def hhh(self, encoded_str):
        if not encoded_str:
            return ""
        decoded = base64.b64decode(encoded_str).decode('utf-8', errors='replace')
        # 依密文長度由長到短排序，避免短前綴提前匹配
        sorted_keys = sorted(self.HHH_MAP.keys(), key=len, reverse=True)
        pattern = re.compile('|'.join(re.escape(k) for k in sorted_keys))
        return pattern.sub(lambda m: self.HHH_MAP[m.group(0)], decoded)

# -*- coding: utf-8 -*-
import re
import sys
import urllib.parse
from base.spider import Spider

sys.path.append('..')


class Spider(Spider):
    host = 'https://www.mvffm.net'
    headers = {
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/124.0.0.0 Safari/537.36'
        ),
        'Referer': 'https://www.mvffm.net/home/',
    }

    GENRES_VALUE = [
        ('全部', ''), ('驚悚片', 'thriller'), ('音樂片', 'music'), ('運動片', 'sports'),
        ('西部片', 'western'), ('紀錄片', 'documentary'), ('科幻片', 'science-fiction'),
        ('犯罪片', 'crime'), ('災難片', 'disaster'), ('歷史片', 'history'),
        ('戰爭片', 'war'), ('懸疑片', 'mystery'), ('愛情片', 'romance'),
        ('情色片', 'erotic'), ('恐怖片', 'horror'), ('寫真片', 'photo'),
        ('家庭片', 'family'), ('奇幻片', 'fantasy'), ('喜劇片', 'comedy'),
        ('動畫片', 'animation'), ('動作片', 'action'), ('劇情片', 'drama'),
        ('冒險片', 'adventure'), ('傳記片', 'biography'),
    ]

    REGION_VALUE = [
        ('全部', ''), ('香港', '香港'), ('韓國', '韓國'), ('海外', '海外'),
        ('泰國', '泰國'), ('歐美', '歐美'), ('日本', '日本'), ('大陸', '大陸'),
        ('台灣', '台灣'), ('印度', '印度'),
    ]

    YEAR_VALUE = [('全部', '')] + [
        (y, y) for y in [
            '2026', '2025', '2024', '2023', '2022', '2021', '2020', '2019', '2018',
            '2017', '2016', '2015', '2014', '2013', '2012', '2011', '2010', '2009',
            '2008', '2007-1970', '2007', '2006', '2005', '2004', '2003', '2002',
            '2001', '2000', '1999', '1998', '1997', '1996', '1995', '1994', '1993',
            '1992', '1991', '1990', '1989-1900',
        ]
    ]

    ORDER_VALUE = [
        ('預設', ''), ('按時間', 'date'), ('按更新', 'modified'), ('總人氣', 'view'),
        ('月人氣', 'month'), ('周人氣', 'week'), ('日人氣', 'day'), ('按評分', 'rating'),
    ]

    def getName(self):
        return 'MVFFM'

    def init(self, extend=''):
        pass

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv|mkv|avi)(\?|$)', url, re.I))

    def manualVideoCheck(self):
        return False

    def _clean_text(self, html_fragment):
        txt = re.sub(r'<[^>]+>', ' ', html_fragment or '')
        return re.sub(r'\s+', ' ', txt).strip()

    def _build_filter_list(self):
        def to_vals(pairs):
            return [{'n': n, 'v': v} for n, v in pairs]

        return [
            {'key': 'genres', 'name': '類型', 'value': to_vals(self.GENRES_VALUE)},
            {'key': 'region', 'name': '地區', 'value': to_vals(self.REGION_VALUE)},
            {'key': 'dtyear', 'name': '年份', 'value': to_vals(self.YEAR_VALUE)},
            {'key': 'orderby', 'name': '排序', 'value': to_vals(self.ORDER_VALUE)},
        ]

    def homeContent(self, filter):
        classes = [
            {'type_id': '/movies/', 'type_name': '電影'},
            {'type_id': '/tvshows/', 'type_name': '電視劇'},
            {'type_id': '/drama/', 'type_name': '連續劇'},
            {'type_id': '/drama/?genres&region&dtyear&cats&orderby&tvtype=13', 'type_name': '倫理'},
            {'type_id': '/jav/', 'type_name': '成人'},
        ]
        filters = {}
        movie_filter = self._build_filter_list()
        for c in classes:
            filters[c['type_id']] = movie_filter
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        html = self.fetch(f'{self.host}/home/', headers=self.headers).text
        return {'list': self._parse_cards(html)}

    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        parsed = urllib.parse.urlsplit(urllib.parse.urljoin(self.host, tid))
        query = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))

        for k in ('genres', 'region', 'dtyear', 'orderby'):
            if k in ext and ext[k] != '':
                query[k] = ext[k]
            elif k not in query:
                query[k] = ''

        query.setdefault('cats', '')
        query.setdefault('tvtype', '')

        base_path = parsed.path.rstrip('/') + '/'
        if int(pg) > 1:
            base_path = f'{base_path}page/{pg}/'

        encoded_qs = urllib.parse.urlencode(query, quote_via=urllib.parse.quote)
        url = f'{self.host}{base_path}?{encoded_qs}'
        html = self.fetch(url, headers=self.headers).text
        videos = self._parse_cards(html)
        return {
            'list': videos,
            'page': int(pg),
            'pagecount': 999 if videos else int(pg),
            'limit': 24,
            'total': 999999,
        }

    def _parse_cards(self, html):
        videos = []
        seen = set()
        blocks = re.findall(
            r'<article\b[^>]*class="[^"]*\bitem\b[^"]*"[^>]*>.*?</article>',
            html,
            re.S | re.I,
        )
        for b in blocks:
            m_h3 = re.search(
                r'<h3[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>\s*</h3>',
                b,
                re.S | re.I,
            )
            if m_h3:
                href = m_h3.group(1).strip()
                title = self._clean_text(m_h3.group(2))
            else:
                m_href = re.search(
                    r'<div[^>]*class="poster"[^>]*>.*?<a[^>]*href="([^"]+)"',
                    b,
                    re.S | re.I,
                )
                if not m_href:
                    continue
                href = m_href.group(1).strip()
                m_alt = re.search(r'<img[^>]*alt="([^"]+)"', b, re.I)
                title = m_alt.group(1).strip() if m_alt else '未命名'

            vod_id = urllib.parse.urljoin(self.host, href)
            if vod_id in seen:
                continue
            seen.add(vod_id)

            pic = ''
            m_lazy = re.search(r'data-lazy-src="([^"]+)"', b, re.I)
            if m_lazy and not m_lazy.group(1).startswith('data:'):
                pic = m_lazy.group(1).strip()
            else:
                m_src = re.search(r'<img[^>]*src="(https?://[^"]+)"', b, re.I)
                if m_src:
                    pic = m_src.group(1).strip()
            if pic:
                pic = urllib.parse.urljoin(self.host, pic)

            remarks_parts = []
            m_rating = re.search(
                r'class="rating"[^>]*>.*?(?:</span>\s*)?([0-9.]+)',
                b,
                re.S | re.I,
            )
            if m_rating:
                remarks_parts.append(f'★{m_rating.group(1).strip()}')
            m_year = re.search(
                r'<div[^>]*class="data[^"]*"[^>]*>.*?<span>([^<]+)</span>',
                b,
                re.S | re.I,
            )
            if m_year and m_year.group(1).strip():
                remarks_parts.append(m_year.group(1).strip())

            videos.append({
                'vod_id': vod_id,
                'vod_name': title,
                'vod_pic': pic,
                'vod_remarks': ' '.join(remarks_parts),
            })
        return videos

    def _parse_series_tabs(self, html):
        m_tabs = re.search(
            r'<div[^>]*class="[^"]*\bsingle_tabs\b[^"]*"[^>]*>.*?<ul[^>]*class="[^"]*\bidTabs\b[^"]*"[^>]*>(.*?)</ul>',
            html,
            re.S | re.I,
        )
        if not m_tabs:
            return []

        tabs = []
        for a_html in re.findall(
            r'<a[^>]*class="[^"]*\bctuijian\b[^"]*"[^>]*>(.*?)</a>',
            m_tabs.group(1),
            re.S | re.I,
        ):
            name = self._clean_text(a_html)
            if name:
                tabs.append(name)
        return tabs

    def _parse_jujilist_sources(self, html, page_url):
        jujilist_m = re.search(
            r'<div[^>]*class="[^"]*\bjujilist\b[^"]*"[^>]*>(.*?)</div>\s*</div>\s*</div>',
            html,
            re.S | re.I,
        )
        scope = jujilist_m.group(1) if jujilist_m else html

        tabs_m = re.search(
            r'<div[^>]*class="[^"]*\bsingle_tabs\b[^"]*"[^>]*>.*?<ul[^>]*class="[^"]*\bidTabs\b[^"]*"[^>]*>(.*?)</ul>',
            scope,
            re.S | re.I,
        )
        tab_names = []
        if tabs_m:
            for a_html in re.findall(
                r'<li[^>]*>\s*<a[^>]*>(.*?)</a>\s*</li>',
                tabs_m.group(1),
                re.S | re.I,
            ):
                txt = self._clean_text(a_html)
                if txt:
                    tab_names.append(txt)

        source_blocks = re.findall(
            r'<div[^>]*class="[^"]*\bsourcelist\b[^"]*"[^>]*>(.*?)(?=<div[^>]*class="[^"]*\bsourcelist\b|</div>\s*</div>|$)',
            scope,
            re.S | re.I,
        )
        if not source_blocks and not tab_names:
            return [], []

        count = max(len(tab_names), len(source_blocks))
        play_from = []
        play_url_groups = []

        for t_idx in range(count):
            src_name = tab_names[t_idx] if t_idx < len(tab_names) else f'片源 {t_idx + 1}'
            s_html = source_blocks[t_idx] if t_idx < len(source_blocks) else ''

            ep_links = re.findall(r'<a\b([^>]*)>(.*?)</a>', s_html, re.S | re.I)
            episodes = []
            for ep_idx, (attrs, raw_label) in enumerate(ep_links):
                ep_name = self._clean_text(raw_label)
                if 'dooplay_player_option' not in attrs and not ep_name:
                    continue
                ep_name = ep_name or f'第{ep_idx + 1}集'

                m_href = re.search(r'href="([^"]+)"', attrs, re.I)
                m_idx = re.search(r'data-idx="([^"]+)"', attrs, re.I)
                m_nume = re.search(r'data-nume="([^"]+)"', attrs, re.I)
                ep_tag = (
                    m_href.group(1).strip()
                    if m_href and m_href.group(1).strip() not in ('', '#')
                    else (
                        m_idx.group(1).strip()
                        if m_idx
                        else (m_nume.group(1).strip() if m_nume else str(ep_idx))
                    )
                )
                play_id = f'{page_url}|||{t_idx}|||{ep_idx}|||{ep_tag}'
                episodes.append(f'{ep_name}${play_id}')

            if not episodes:
                episodes.append(f'全${page_url}|||{t_idx}|||0|||0')

            play_from.append(src_name)
            play_url_groups.append('#'.join(episodes))

        return play_from, play_url_groups

    def _parse_seasons_episodes(self, html, page_url):
        episodes = []
        seen_urls = set()

        season_blocks = re.findall(
            r'<div[^>]*class="[^"]*\bse-c\b[^"]*"[^>]*>.*?</div>\s*</div>',
            html,
            re.S | re.I,
        )
        if not season_blocks:
            season_blocks = re.findall(
                r'<div[^>]*id="seasons"[^>]*>.*?</div>\s*(?=<div[^>]*class="sbox"|$)',
                html,
                re.S | re.I,
            )

        for idx, s_block in enumerate(season_blocks, 1):
            s_title_m = re.search(
                r'<span[^>]*class="[^"]*\bse-t\b[^"]*"[^>]*>(.*?)</span>|<h[2-4][^>]*>(.*?)</h[2-4]>',
                s_block,
                re.S | re.I,
            )
            raw_s = (s_title_m.group(1) or s_title_m.group(2) or '') if s_title_m else ''
            season_label = self._clean_text(raw_s) or f'第{idx}季'

            ep_matches = re.findall(
                r'<li[^>]*>.*?<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?</li>',
                s_block,
                re.S | re.I,
            )
            for href, raw_name in ep_matches:
                ep_url = urllib.parse.urljoin(self.host, href.strip())
                if '/episodes/' not in ep_url and '/drama/' not in ep_url and '/tvshows/' not in ep_url:
                    continue
                if ep_url == page_url or ep_url in seen_urls:
                    continue
                seen_urls.add(ep_url)

                ep_name = self._clean_text(raw_name)
                if not ep_name or ep_name.isdigit():
                    ep_num_m = re.search(r'episode[^0-9]*([0-9]+)|-(\d+)x(\d+)', ep_url, re.I)
                    if ep_num_m:
                        num = ep_num_m.group(1) or ep_num_m.group(3)
                        ep_name = f'第{num}集'
                    else:
                        ep_name = f'第{len(episodes) + 1}集'

                display_name = f'{season_label} {ep_name}'.strip()
                episodes.append((display_name, f'{ep_url}|||0|||0|||0'))

        if not episodes:
            for href, raw_name in re.findall(
                r'<a[^>]*href="([^"]*/episodes/[^"]+)"[^>]*>(.*?)</a>',
                html,
                re.S | re.I,
            ):
                ep_url = urllib.parse.urljoin(self.host, href.strip())
                if ep_url in seen_urls:
                    continue
                seen_urls.add(ep_url)
                ep_name = self._clean_text(raw_name) or f'第{len(episodes) + 1}集'
                episodes.append((ep_name, f'{ep_url}|||0|||0|||0'))

        return episodes

    def _parse_player_options(self, html, page_url):
        ul_m = re.search(r'<ul[^>]*id="playeroptionsul"[^>]*>(.*?)</ul>', html, re.S | re.I)
        if not ul_m:
            return []

        play_items = []
        for li in re.findall(
            r'<li\b[^>]*class="[^"]*dooplay_player_option[^"]*"[^>]*>.*?</li>',
            ul_m.group(1),
            re.S | re.I,
        ):
            idx_m = re.search(r'data-idx="([^"]+)"', li, re.I)
            nume_m = re.search(r'data-nume="([^"]+)"', li, re.I)
            line_tag = (
                idx_m.group(1).strip()
                if idx_m
                else (nume_m.group(1).strip() if nume_m else '')
            )
            if not line_tag:
                continue

            t_m = re.search(r'<span class="title"[^>]*>(.*?)</span>', li, re.S | re.I)
            r_m = re.search(r'<span class="tuijian"[^>]*>(.*?)</span>', li, re.S | re.I)
            t_txt = self._clean_text(t_m.group(1)) if t_m else '線路'
            r_txt = self._clean_text(r_m.group(1)) if r_m else ''
            ep_name = f'{t_txt} {r_txt}'.strip() if r_txt else t_txt

            play_items.append(f'{ep_name}${page_url}|||0|||0|||{line_tag}')

        return play_items

    def detailContent(self, ids):
        url = ids[0]
        html = self.fetch(url, headers=self.headers).text

        title_m = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S | re.I)
        title = self._clean_text(title_m.group(1)) if title_m else '影片詳情'

        desc_m = re.search(
            r'itemprop="description"[^>]*>\s*<p[^>]*>(.*?)</p>',
            html,
            re.S | re.I,
        )
        content = self._clean_text(desc_m.group(1)) if desc_m else ''

        alias_m = re.search(
            r'<b class="variante">別名</b>\s*<span class="valor">(.*?)</span>',
            html,
            re.S | re.I,
        )
        alias = self._clean_text(alias_m.group(1)) if alias_m else ''

        rating_m = re.search(
            r'<b class="variante">TMDB 評分</b>\s*<span class="valor">.*?<strong>([^<]+)</strong>',
            html,
            re.S | re.I,
        )
        remarks = f'TMDB {rating_m.group(1).strip()}' if rating_m else ''

        pic_m = (
            re.search(r'data-lazy-src="(https?://[^"]+)"', html, re.I)
            or re.search(
                r'<meta[^>]*property="og:image"[^>]*content="([^"]+)"',
                html,
                re.I,
            )
        )
        pic = pic_m.group(1).strip() if pic_m else ''

        play_from = []
        play_url_groups = []
        is_series = bool(re.search(r'/(?:tvshows|drama)/', url, re.I))

        # 1. 短劇 / 含 .jujilist 結構優先
        if 'jujilist' in html:
            play_from, play_url_groups = self._parse_jujilist_sources(html, url)

        # 2. 電視劇 / 連續劇多季多集結構
        if not play_from and is_series:
            episodes = self._parse_seasons_episodes(html, url)
            if episodes:
                grouped = {}
                for display_name, play_id in episodes:
                    parts = display_name.split(' ', 1)
                    season_key = (
                        parts[0]
                        if len(parts) > 1 and ('季' in parts[0] or parts[0].lower().startswith('s'))
                        else '選集'
                    )
                    ep_label = parts[1] if len(parts) > 1 else display_name
                    grouped.setdefault(season_key, []).append(f'{ep_label}${play_id}')
                for s_name, ep_list in grouped.items():
                    play_from.append(s_name)
                    play_url_groups.append('#'.join(ep_list))
            else:
                tabs = self._parse_series_tabs(html)
                if tabs:
                    play_from = tabs
                    play_url_groups = [
                        f'第1集${url}|||{i}|||0|||{i}' for i in range(len(tabs))
                    ]

        # 3. 電影或退路：#playeroptionsul 線路
        option_items = self._parse_player_options(html, url)
        if option_items and not play_from:
            play_from.append('MVFFM')
            play_url_groups.append('#'.join(option_items))
        elif option_items and is_series:
            play_from.append('本頁線路')
            play_url_groups.append('#'.join(option_items))

        if not play_from:
            play_from = ['MVFFM']
            play_url_groups = [f'正片${url}|||0|||0|||0']

        return {
            'list': [{
                'vod_id': url,
                'vod_name': title,
                'vod_pic': pic,
                'type_name': alias,
                'vod_remarks': remarks,
                'vod_content': content,
                'vod_play_from': '$$$'.join(play_from),
                'vod_play_url': '$$$'.join(play_url_groups),
            }]
        }

    def searchContent(self, key, quick, pg='1'):
        q = urllib.parse.quote(key)
        url = f'{self.host}/?s={q}' if str(pg) == '1' else f'{self.host}/page/{pg}/?s={q}'
        html = self.fetch(url, headers=self.headers).text
        return {'list': self._parse_cards(html), 'page': int(pg)}

    def playerContent(self, flag, id, vipFlags):
        parts = id.split('|||')
        page_url = parts[0]
        ep_tag = parts[3] if len(parts) > 3 else (parts[1] if len(parts) > 1 else '0')

        if ep_tag.startswith(('http://', 'https://')) and ep_tag != page_url:
            if self.isVideoFormat(ep_tag):
                return {'parse': 0, 'url': ep_tag, 'header': self.headers}
            return {'parse': 1, 'url': ep_tag, 'header': self.headers}

        html = self.fetch(page_url, headers=self.headers).text

        if ep_tag.isdigit():
            block_m = re.search(
                rf'<div[^>]*\bty="hls{ep_tag}"[^>]*>(.*?)</div>\s*(?=<div[^>]*\bty="|$)',
                html,
                re.S | re.I,
            )
            if block_m:
                m_stream = re.search(
                    r'(https?://[^\s"\'<>]+\.(?:m3u8|mp4)[^\s"\'<>]*)',
                    block_m.group(1),
                    re.I,
                )
                if m_stream:
                    return {'parse': 0, 'url': m_stream.group(1), 'header': self.headers}

        return {'parse': 1, 'url': page_url, 'header': self.headers}

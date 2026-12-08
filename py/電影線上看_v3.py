# coding=utf-8
import re
from urllib.parse import urljoin, quote, urlparse, parse_qs, urlencode
from bs4 import BeautifulSoup
from base.spider import Spider


class Spider(Spider):
    def getName(self):
        return "Movieffm"

    def init(self, extend=""):
        self.site_url = "https://www.mvffm.net"
        self.home_url = "https://www.mvffm.net/home/"
        self.user_agent = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/158.0.0.0 Safari/537.36"
        )
        self.base_headers = {
            "User-Agent": self.user_agent,
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        if extend:
            ext = extend.strip()
            if ext.startswith("http"):
                self.home_url = ext if ext.endswith("/") else f"{ext}/"
                parsed_base = re.match(r"^(https?://[^/]+)", self.home_url)
                if parsed_base:
                    self.site_url = parsed_base.group(1)

    def _build_headers(self, referer=None):
        hdrs = dict(self.base_headers)
        ref = referer or f"{self.site_url}/"
        hdrs["Referer"] = ref
        parsed_ref = urlparse(ref)
        if parsed_ref.scheme and parsed_ref.netloc:
            hdrs["Origin"] = f"{parsed_ref.scheme}://{parsed_ref.netloc}"
        return hdrs

    def _fetch_html(self, url, referer=None):
        try:
            res = self.fetch(url, headers=self._build_headers(referer))
            if not res or not getattr(res, "text", None):
                return ""
            return res.text
        except Exception:
            return ""

    def _check_m3u8_alive(self, m3u8_url, referer):
        try:
            res = self.fetch(m3u8_url, headers=self._build_headers(referer))
            txt = (getattr(res, "text", "") or "").lstrip()
            if res and getattr(res, "status_code", 200) == 200 and (
                txt.startswith("#EXTM3U") or "#EXT-X-STREAM-INF" in txt or "#EXTINF" in txt
            ):
                return True
        except Exception:
            pass
        return False

    def _extract_stream_url(self, text, referer):
        if not text:
            return ""
        cleaned = text.replace("\\/", "/")

        m3u8_match = re.search(
            r"""https?://[^\s"'<>\\]+\.m3u8[^\s"'<>\\]*""",
            cleaned,
            re.I,
        )
        if m3u8_match:
            return m3u8_match.group(0)

        mp4_match = re.search(
            r"""https?://[^\s"'<>\\]+\.mp4[^\s"'<>\\]*""",
            cleaned,
            re.I,
        )
        if mp4_match:
            return mp4_match.group(0)

        ts_match = re.search(
            r"""https?://[^\s"'<>\\]+/hls/[^\s"'<>\\]+/[^/"'<>\\]+\.ts(?:\?[^\s"'<>\\]*)?""",
            cleaned,
            re.I,
        )
        if ts_match:
            ts_url = ts_match.group(0)
            base_dir = ts_url.rsplit("/", 1)[0]
            for name in ("index.m3u8", "playlist.m3u8", "master.m3u8", "out.m3u8"):
                candidate = f"{base_dir}/{name}"
                if self._check_m3u8_alive(candidate, referer):
                    return candidate
            return ts_url

        return ""

    @staticmethod
    def _pick_img_src(img, base_url):
        if not img:
            return ""
        for attr in ("data-src", "data-lazy-src", "data-original", "src"):
            val = (img.get(attr) or "").strip()
            if val and not val.startswith("data:image"):
                return urljoin(base_url, val)
        return ""

    def _parse_cards(self, html, base_url=None):
        videos = []
        if not html:
            return videos
        ref_base = base_url or self.site_url
        soup = BeautifulSoup(html, "html.parser")

        items = soup.select(
            "#archive-content .item, .module .content .items .item, .result-item article, .items .item"
        ) or soup.select(".poster")

        seen = set()
        for item in items:
            is_poster_node = item.name == "div" and "poster" in item.get("class", [])
            poster = item if is_poster_node else item.select_one(".poster")

            link = (poster.select_one("a[href]") if poster else None) or item.select_one("a[href]")
            if not link:
                continue

            vod_url = urljoin(ref_base, link.get("href", "").strip())
            if not vod_url or vod_url in seen:
                continue

            img = (poster.select_one("img") if poster else None) or item.select_one("img")
            title = ((img.get("alt") or "").strip() if img else "")
            pic = self._pick_img_src(img, ref_base)

            if not title:
                title_el = item.select_one(".data h3 a, .data h3, .title a, h3 a, h2 a")
                if title_el:
                    title = title_el.get_text(" ", strip=True)

            upinfo_txt = ((poster.select_one(".upinfo") if poster else None) or item.select_one(".upinfo") or soup).get_text(" ", strip=True) if ((poster and poster.select_one(".upinfo")) or item.select_one(".upinfo")) else ""
            update_txt = ((poster.select_one(".update") if poster else None) or item.select_one(".update")).get_text(" ", strip=True) if ((poster and poster.select_one(".update")) or item.select_one(".update")) else ""
            quality_txt = ((poster.select_one(".mepo .quality, .quality") if poster else None) or item.select_one(".quality")).get_text(" ", strip=True) if ((poster and poster.select_one(".mepo .quality, .quality")) or item.select_one(".quality")) else ""
            rating_txt = ((poster.select_one(".rating") if poster else None) or item.select_one(".rating")).get_text(" ", strip=True) if ((poster and poster.select_one(".rating")) or item.select_one(".rating")) else ""

            remarks_parts = []
            main_tag = upinfo_txt or quality_txt
            if main_tag:
                remarks_parts.append(main_tag)
            if update_txt and update_txt != main_tag:
                remarks_parts.append(update_txt)
            if rating_txt:
                remarks_parts.append(rating_txt if rating_txt.startswith("★") else f"★{rating_txt}")

            if title and vod_url:
                seen.add(vod_url)
                videos.append({
                    "vod_id": vod_url,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": " / ".join(remarks_parts),
                })

        return videos

    def _build_drama_filters(self):
        tvtype_vals = [
            {"n": "全部", "v": ""},
            {"n": "動漫", "v": "anime"},
            {"n": "韓劇", "v": "krdrama"},
            {"n": "陸劇", "v": "cndrama"},
            {"n": "美劇", "v": "usdrama"},
            {"n": "綜藝", "v": "10"},
            {"n": "紀錄片", "v": "documentary-film"},
            {"n": "港劇", "v": "hkdrama"},
            {"n": "海外劇", "v": "11"},
            {"n": "泰劇", "v": "thdrama"},
            {"n": "日劇", "v": "jpdrama"},
            {"n": "台劇", "v": "twdrama"},
        ]
        region_names = [
            "全部", "香港", "韓國", "西班牙", "英國", "美國", "海外",
            "泰國", "歐美", "日本", "大陸", "台灣", "印度", "加拿大", "其它"
        ]
        region_vals = [{"n": r, "v": "" if r == "全部" else r} for r in region_names]

        year_list = (
            [str(y) for y in range(2026, 2007, -1)]
            + ["2007-1970"]
            + [str(y) for y in range(2007, 1989, -1)]
            + ["1989-1900"]
        )
        seen_y = set()
        year_vals = [{"n": "全部", "v": ""}]
        for y in year_list:
            if y not in seen_y:
                seen_y.add(y)
                year_vals.append({"n": y, "v": y})

        order_vals = [
            {"n": "預設", "v": ""},
            {"n": "按時間", "v": "date"},
            {"n": "按更新", "v": "modified"},
            {"n": "總人氣", "v": "view"},
            {"n": "月人氣", "v": "month"},
            {"n": "周人氣", "v": "week"},
            {"n": "日人氣", "v": "day"},
            {"n": "按評分", "v": "rating"},
        ]

        return [
            {"key": "tvtype", "name": "類型", "value": tvtype_vals},
            {"key": "region", "name": "地區", "value": region_vals},
            {"key": "dtyear", "name": "年份", "value": year_vals},
            {"key": "orderby", "name": "排序", "value": order_vals},
        ]

    def _extract_nav_and_filters(self, soup):
        classes = [
            {"type_name": "連續劇", "type_id": f"{self.site_url}/drama/"},
            {"type_name": "電影", "type_id": f"{self.site_url}/movies/"},
            {"type_name": "電視劇", "type_id": f"{self.site_url}/tvshows/"},
            {"type_name": "動漫", "type_id": f"{self.site_url}/drama/?genres&region&dtyear&cats&orderby&tvtype=anime"},
            {"type_name": "韓劇TV", "type_id": "https://korffm.net/"},
            {"type_name": "短劇", "type_id": "https://infshorts.net/"},
            {"type_name": "成人", "type_id": f"{self.site_url}/jav/"},
            {"type_name": "JAVFFM", "type_id": "https://www.javffm.com/"},
        ]
        seen_ids = {c["type_id"] for c in classes}
        seen_names = {c["type_name"] for c in classes}

        skip_names = {
            "首頁", "首页", "Home", "登入", "登录", "註冊", "注册",
            "留言", "DMCA", "網站介紹", "网站介绍", "About Us", "About",
            "許願表", "许愿表", "官方入口", "地區", "年份", "類型", "系列", "排行"
        }

        def add_class(name, href):
            clean_name = " ".join((name or "").split()).strip()
            clean_href = (href or "").strip()
            if not clean_name or not clean_href or len(clean_name) > 14:
                return
            if clean_href in ("#", "/") or clean_href.startswith(("javascript:", "mailto:", "#")):
                return
            if clean_name in skip_names:
                return
            full_url = urljoin(self.site_url, clean_href)
            if full_url not in seen_ids and clean_name not in seen_names:
                seen_ids.add(full_url)
                seen_names.add(clean_name)
                classes.append({"type_name": clean_name, "type_id": full_url})

        if soup:
            nav_selectors = [
                ".archive-filter ul.filter:not(.tvtype):not(.region):not(.dtyear) a",
                "header nav a",
                ".head-main-nav a",
                ".nav_items_module a",
                ".module header a",
                ".genres a",
                ".sgeneros a",
                ".cat-item a",
                ".menu-item a",
            ]
            for sel in nav_selectors:
                for a in soup.select(sel):
                    add_class(a.get_text(" ", strip=True), (a.get("href") or "").strip())

        drama_filters = self._build_drama_filters()
        default_filters = [
            {
                "key": "orderby",
                "name": "排序",
                "value": [
                    {"n": "預設", "v": ""},
                    {"n": "最新更新", "v": "modified"},
                    {"n": "總人氣", "v": "view"},
                    {"n": "按評分", "v": "rating"},
                ],
            }
        ]
        filters_dict = {
            c["type_id"]: (drama_filters if ("/drama" in c["type_id"] or "korffm.net" in c["type_id"]) else default_filters)
            for c in classes
        }
        return classes, filters_dict

    def homeContent(self, filter):
        html = self._fetch_html(self.home_url)
        soup = BeautifulSoup(html, "html.parser") if html else None
        classes, filters_dict = self._extract_nav_and_filters(soup)
        return {"class": classes, "filters": filters_dict}

    def homeVideoContent(self):
        html = self._fetch_html(self.home_url)
        return {"list": self._parse_cards(html, self.home_url)[:24]}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() and int(pg) > 0 else 1
        ext_map = extend if isinstance(extend, dict) else {}

        parsed = urlparse(tid)
        qs_dict = {
            k: (v_list[0] if v_list else "")
            for k, v_list in parse_qs(parsed.query, keep_blank_values=True).items()
        }

        has_filter_change = False
        for key in ("tvtype", "region", "dtyear", "orderby"):
            if key in ext_map:
                val = (ext_map.get(key) or "").strip()
                if val:
                    qs_dict[key] = val
                    has_filter_change = True
                elif key in qs_dict:
                    qs_dict[key] = ""
                    has_filter_change = True

        if ("/drama" in parsed.path or "korffm.net" in parsed.netloc) and has_filter_change:
            for base_key in ("genres", "region", "dtyear", "cats", "orderby", "tvtype"):
                qs_dict.setdefault(base_key, "")

        target_path = parsed.path or "/"
        if page > 1:
            target_path = f"{target_path.rstrip('/')}/page/{page}/"

        target_url = parsed._replace(path=target_path, query=urlencode(qs_dict)).geturl()
        html = self._fetch_html(target_url, referer=tid)
        videos = self._parse_cards(html, target_url)

        return {
            "list": videos,
            "page": page,
            "pagecount": page + 1 if videos else page,
            "limit": len(videos),
            "total": 9999 if videos else 0,
        }

    def detailContent(self, array):
        vod_url = (array[0] if array else "").strip()
        if not vod_url:
            return {"list": []}

        html = self._fetch_html(vod_url)
        soup = BeautifulSoup(html, "html.parser") if html else None

        title = ""
        pic = ""
        desc = ""
        year = ""
        area = ""
        play_from_list = []
        play_url_list = []

        if soup:
            h1 = soup.select_one(".sheader .data h1, h1")
            title = h1.get_text(" ", strip=True) if h1 else (soup.title.get_text(" ", strip=True) if soup.title else "")

            poster_img = soup.select_one(".sheader .poster img, .poster img")
            pic = self._pick_img_src(poster_img, vod_url)

            desc_el = soup.select_one("#info .wp-content p, .wp-content p, meta[name='description']")
            if desc_el:
                desc = (desc_el.get("content") if desc_el.name == "meta" else desc_el.get_text(" ", strip=True) or "").strip()

            date_el = soup.select_one(".extra .date")
            if date_el:
                m_year = re.search(r"(19|20)\d{2}", date_el.get_text(" ", strip=True))
                if m_year:
                    year = m_year.group(0)

            country_el = soup.select_one(".extra .country")
            if country_el:
                area = country_el.get_text(" ", strip=True)

            seasons = soup.select("#seasons .se-c")
            if seasons:
                for s_idx, sec in enumerate(seasons, 1):
                    episodes = sec.select(".se-a ul.episodios li")
                    ep_items = []
                    for idx, li in enumerate(episodes, 1):
                        ep_a = li.select_one(".episodiotitle a[href]") or li.select_one("a[href]")
                        if not ep_a:
                            continue
                        ep_href = urljoin(vod_url, ep_a.get("href", "").strip())
                        ep_name = ep_a.get_text(" ", strip=True) or f"第{idx}集"
                        ep_items.append(f"{ep_name}${ep_href}")
                    if ep_items:
                        s_title_el = sec.select_one(".se-q .se-t, .se-t")
                        s_label = s_title_el.get_text(" ", strip=True) if s_title_el else f"季/線路{s_idx}"
                        play_from_list.append(s_label)
                        play_url_list.append("#".join(ep_items))

            if not play_url_list:
                player_options = soup.select(".dooplay_player .options ul li[data-post], .dooplay_player .options ul li")
                iframe = soup.select_one(".responsiveWrapper iframe[src], .dooplay_player iframe[src], iframe[src]")
                if iframe and iframe.get("src"):
                    src_url = urljoin(vod_url, iframe.get("src").strip())
                    play_from_list.append("預設線路")
                    play_url_list.append(f"正片${src_url}")
                elif player_options:
                    opt_items = []
                    for i, li in enumerate(player_options, 1):
                        label = (li.select_one(".title") or li).get_text(" ", strip=True) or f"線路{i}"
                        opt_items.append(f"{label}${vod_url}")
                    play_from_list.append("預設線路")
                    play_url_list.append("#".join(opt_items))
                else:
                    play_from_list.append("預設線路")
                    play_url_list.append(f"正片${vod_url}")
        else:
            play_from_list.append("預設線路")
            play_url_list.append(f"正片${vod_url}")

        vod = {
            "vod_id": vod_url,
            "vod_name": title or "未知片名",
            "vod_pic": pic,
            "type_name": "",
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": desc,
            "vod_play_from": "$$$".join(play_from_list),
            "vod_play_url": "$$$".join(play_url_list),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if str(pg).isdigit() and int(pg) > 0 else 1
        search_url = (
            f"{self.site_url}/?s={quote(key)}"
            if page == 1
            else f"{self.site_url}/page/{page}/?s={quote(key)}"
        )
        html = self._fetch_html(search_url)
        return {
            "list": self._parse_cards(html, search_url),
            "page": page,
        }

    def playerContent(self, flag, id, vipFlags):
        target_url = (id or "").strip()
        if not target_url:
            return {"parse": 0, "url": ""}

        ref_url = f"{self.site_url}/"
        headers = self._build_headers(ref_url)

        if re.search(r"\.(m3u8|mp4)(\?|$)", target_url, re.I):
            return {
                "parse": 0,
                "url": target_url,
                "header": headers,
            }

        try:
            html = self._fetch_html(target_url, referer=ref_url)
            stream_url = self._extract_stream_url(html, target_url)
            if stream_url:
                is_direct = bool(re.search(r"\.(m3u8|mp4)(\?|$)", stream_url, re.I))
                return {
                    "parse": 0 if is_direct else 1,
                    "jx": "0" if is_direct else "1",
                    "url": stream_url,
                    "header": headers,
                }
        except Exception:
            pass

        return {
            "parse": 1,
            "jx": "1",
            "url": target_url,
            "header": headers,
        }

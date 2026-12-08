# coding=utf-8
import re
from urllib.parse import urljoin, quote
from bs4 import BeautifulSoup
from base.spider import Spider


class Spider(Spider):
    def getName(self):
        return "Movieffm"

    def init(self, extend=""):
        self.site_url = "https://www.mvffm.net"
        self.home_url = "https://www.mvffm.net/home/"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            "Referer": self.home_url,
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        if extend:
            ext = extend.strip()
            if ext.startswith("http"):
                self.home_url = ext if ext.endswith("/") else f"{ext}/"
                parsed_base = re.match(r"^(https?://[^/]+)", self.home_url)
                if parsed_base:
                    self.site_url = parsed_base.group(1)

    def _fetch_html(self, url):
        res = self.fetch(url, headers=self.headers)
        if not res or not getattr(res, "text", None):
            return ""
        return res.text

    def _parse_cards(self, html):
        videos = []
        if not html:
            return videos
        soup = BeautifulSoup(html, "html.parser")

        items = soup.select(".module .content .items .item, .result-item article, .items .item")
        if not items:
            items = soup.select(".poster")

        seen = set()
        for item in items:
            is_poster_node = item.name == "div" and "poster" in item.get("class", [])
            poster = item if is_poster_node else item.select_one(".poster")

            link = (poster.select_one("a[href]") if poster else None) or item.select_one("a[href]")
            if not link:
                continue

            vod_url = urljoin(self.site_url, link.get("href", "").strip())
            if not vod_url or vod_url in seen:
                continue

            img = (poster.select_one("img") if poster else None) or item.select_one("img")
            title = ""
            pic = ""
            if img:
                title = (img.get("alt") or "").strip()
                pic = (
                    img.get("data-lazy-src")
                    or img.get("data-src")
                    or img.get("data-original")
                    or img.get("src")
                    or ""
                ).strip()
                if pic:
                    pic = urljoin(self.site_url, pic)

            if not title:
                title_el = item.select_one(".data h3 a, .data h3, .title a, h3 a, h2 a")
                if title_el:
                    title = title_el.get_text(" ", strip=True)

            quality_el = (poster.select_one(".mepo .quality, .quality") if poster else None) or item.select_one(".quality")
            rating_el = (poster.select_one(".rating") if poster else None) or item.select_one(".rating")
            year_el = item.select_one(".data span, .year, .date")

            quality = quality_el.get_text(" ", strip=True) if quality_el else ""
            rating = rating_el.get_text(" ", strip=True) if rating_el else ""
            year_txt = year_el.get_text(" ", strip=True) if year_el else ""
            m_year = re.search(r"(19|20)\d{2}", year_txt)
            year_str = m_year.group(0) if m_year else ""

            remarks_parts = []
            if year_str:
                remarks_parts.append(year_str)
            if quality:
                remarks_parts.append(quality)
            if rating:
                remarks_parts.append(rating if rating.startswith("★") else f"★{rating}")
            remarks = " / ".join(remarks_parts)

            if title and vod_url:
                seen.add(vod_url)
                videos.append({
                    "vod_id": vod_url,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": remarks,
                })

        return videos

    def _build_filters(self):
        year_values = [{"n": "全部", "v": ""}] + [
            {"n": str(y), "v": str(y)} for y in range(2026, 2009, -1)
        ]
        area_values = [
            {"n": "全部", "v": ""},
            {"n": "美國", "v": "美國"},
            {"n": "台灣", "v": "台灣"},
            {"n": "香港", "v": "香港"},
            {"n": "中國大陸", "v": "中國大陸"},
            {"n": "日本", "v": "日本"},
            {"n": "韓國", "v": "韓國"},
            {"n": "英國", "v": "英國"},
            {"n": "法國", "v": "法國"},
            {"n": "泰國", "v": "泰國"},
            {"n": "印度", "v": "印度"},
            {"n": "其他", "v": "其他"},
        ]
        genre_values = [
            {"n": "全部", "v": ""},
            {"n": "動作片", "v": "動作片"},
            {"n": "冒險片", "v": "冒險片"},
            {"n": "喜劇片", "v": "喜劇片"},
            {"n": "愛情片", "v": "愛情片"},
            {"n": "恐怖片", "v": "恐怖片"},
            {"n": "驚悚片", "v": "驚悚片"},
            {"n": "科幻片", "v": "科幻片"},
            {"n": "動畫片", "v": "動畫片"},
            {"n": "劇情片", "v": "劇情片"},
            {"n": "犯罪片", "v": "犯罪片"},
            {"n": "奇幻片", "v": "奇幻片"},
            {"n": "懸疑片", "v": "懸疑片"},
            {"n": "戰爭片", "v": "戰爭片"},
            {"n": "紀錄片", "v": "紀錄片"},
        ]
        sort_values = [
            {"n": "預設", "v": ""},
            {"n": "最新更新", "v": "date"},
            {"n": "最多觀看", "v": "views"},
            {"n": "最高評分", "v": "rating"},
        ]
        return [
            {"key": "area", "name": "地區", "value": area_values},
            {"key": "year", "name": "年份", "value": year_values},
            {"key": "genre", "name": "類型", "value": genre_values},
            {"key": "sort", "name": "排序", "value": sort_values},
        ]

    def homeContent(self, filter):
        html = self._fetch_html(self.home_url)
        soup = BeautifulSoup(html, "html.parser") if html else None

        classes = []
        seen_ids = set()
        seen_names = set()

        skip_names = {
            "首頁", "首页", "Home", "登入", "登录", "註冊", "注册",
            "留言", "DMCA", "網站介紹", "网站介绍", "About Us", "About",
            "許願表", "许愿表", "官方入口", "熱門電影", "本月熱門", "排行",
            "地區", "年份", "類型", "系列", "最新更新"
        }

        def add_class(name, href):
            clean_name = " ".join((name or "").split()).strip()
            clean_href = (href or "").strip()
            if not clean_name or not clean_href or len(clean_name) > 16:
                return
            if clean_href in ("#", "/") or clean_href.startswith(("javascript:", "mailto:", "#")):
                return
            if clean_name in skip_names:
                return
            full_href = urljoin(self.site_url, clean_href)
            if not full_href.startswith(self.site_url):
                return
            if full_href.rstrip("/") == self.home_url.rstrip("/"):
                return
            if full_href not in seen_ids and clean_name not in seen_names:
                seen_ids.add(full_href)
                seen_names.add(clean_name)
                classes.append({"type_name": clean_name, "type_id": full_href})

        if soup:
            # 抓取主導覽、次導覽、頻道/分類連結
            selectors = [
                "header nav a",
                ".head-main-nav a",
                ".nav_items_module a",
                ".sub-menu a",
                "nav a",
                ".genres a",
                ".sgeneros a",
                ".cat-item a",
                ".menu-item a",
            ]
            for sel in selectors:
                for a in soup.select(sel):
                    add_class(a.get_text(" ", strip=True), a.get("href"))

        # 若自動抓取項目較少，補齊常見頻道
        fallback_classes = [
            ("電影", f"{self.site_url}/movies/"),
            ("連續劇", f"{self.site_url}/tvshows/"),
            ("電視劇", f"{self.site_url}/tvshows/"),
            ("動漫", f"{self.site_url}/anime/"),
            ("韓劇TV", f"{self.site_url}/genre/korean-drama/"),
            ("Netflix電影", f"{self.site_url}/genre/netflix/"),
            ("Netflix影集", f"{self.site_url}/genre/netflix-series/"),
            ("系列電影", f"{self.site_url}/collections/"),
            ("成人", f"{self.site_url}/genre/adult/"),
        ]
        if len(classes) < 6:
            for name, url in fallback_classes:
                add_class(name, url)

        filters_dict = {}
        common_filter_list = self._build_filters()
        for c in classes:
            filters_dict[c["type_id"]] = common_filter_list

        return {"class": classes, "filters": filters_dict}

    def homeVideoContent(self):
        html = self._fetch_html(self.home_url)
        return {"list": self._parse_cards(html)[:24]}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() else 1
        base_tid = tid.rstrip("/")

        if page == 1:
            target_url = f"{base_tid}/"
        else:
            target_url = f"{base_tid}/page/{page}/"

        # 處理篩選參數（若網站支援查詢參數或路徑篩選，先嘗試附加參數）
        ext_map = extend if isinstance(extend, dict) else {}
        query_parts = []
        for k in ("area", "year", "genre", "sort"):
            val = (ext_map.get(k) or "").strip()
            if val:
                query_parts.append(f"{k}={quote(val)}")

        if query_parts:
            sep = "&" if "?" in target_url else "?"
            filtered_url = f"{target_url}{sep}{'&'.join(query_parts)}"
            html = self._fetch_html(filtered_url)
            if not html:
                html = self._fetch_html(target_url)
        else:
            html = self._fetch_html(target_url)

        if not html and page > 1:
            sep = "&" if "?" in tid else "?"
            html = self._fetch_html(f"{tid}{sep}paged={page}")

        videos = self._parse_cards(html)
        return {
            "list": videos,
            "page": page,
            "pagecount": page + 1 if videos else page,
            "limit": len(videos),
            "total": 9999 if videos else 0,
        }

    def detailContent(self, array):
        vod_url = array[0]
        html = self._fetch_html(vod_url)
        soup = BeautifulSoup(html, "html.parser") if html else None

        title = ""
        pic = ""
        desc = ""
        year = ""
        area = ""
        remarks = ""
        actor = ""
        director = ""
        type_name = ""
        play_from_list = []
        play_url_list = []

        if soup:
            h1 = soup.select_one(".sheader .data h1, h1")
            title = h1.get_text(" ", strip=True) if h1 else (soup.title.get_text(" ", strip=True) if soup.title else "")

            poster_img = soup.select_one(".sheader .poster img, .poster img")
            if poster_img:
                pic = (
                    poster_img.get("data-lazy-src")
                    or poster_img.get("data-src")
                    or poster_img.get("src")
                    or ""
                ).strip()
                if pic:
                    pic = urljoin(vod_url, pic)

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

            episodes = soup.select("#seasons .se-c .se-a ul.episodios li")
            if episodes:
                ep_items = []
                for idx, li in enumerate(episodes, 1):
                    ep_a = li.select_one(".episodiotitle a[href]") or li.select_one("a[href]")
                    if not ep_a:
                        continue
                    ep_href = urljoin(vod_url, ep_a.get("href", "").strip())
                    ep_name = ep_a.get_text(" ", strip=True) or f"第{idx}集"
                    ep_items.append(f"{ep_name}${ep_href}")
                if ep_items:
                    play_from_list.append("預設線路")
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

        vod = {
            "vod_id": vod_url,
            "vod_name": title,
            "vod_pic": pic,
            "type_name": type_name,
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": remarks,
            "vod_actor": actor,
            "vod_director": director,
            "vod_content": desc,
            "vod_play_from": "$$$".join(play_from_list),
            "vod_play_url": "$$$".join(play_url_list),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if str(pg).isdigit() else 1
        if page == 1:
            search_url = f"{self.site_url}/?s={quote(key)}"
        else:
            search_url = f"{self.site_url}/page/{page}/?s={quote(key)}"
        html = self._fetch_html(search_url)
        return {
            "list": self._parse_cards(html),
            "page": page,
        }

    def playerContent(self, flag, id, vipFlags):
        headers = dict(self.headers)
        headers["Referer"] = self.home_url

        if re.search(r"\.(m3u8|mp4)(\?|$)", id, re.I):
            return {
                "parse": 0,
                "playUrl": "",
                "url": id,
                "header": headers,
            }

        html = self._fetch_html(id)
        if html:
            stream_match = re.search(
                r"""https?://[^\s"'<>\\]+\.(?:m3u8|mp4)[^\s"'<>\\]*""",
                html,
                re.I,
            )
            if stream_match:
                return {
                    "parse": 0,
                    "playUrl": "",
                    "url": stream_match.group(0).replace("\\/", "/"),
                    "header": headers,
                }

        return {
            "parse": 1,
            "playUrl": "",
            "url": id,
            "header": headers,
        }

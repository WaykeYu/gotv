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

            # 支援劇集 <div class="update">共七季</div> 與電影 <span class="quality">HD</span>
            update_el = (poster.select_one(".update") if poster else None) or item.select_one(".update")
            quality_el = (poster.select_one(".mepo .quality, .quality") if poster else None) or item.select_one(".quality")
            rating_el = (poster.select_one(".rating") if poster else None) or item.select_one(".rating")

            update_txt = update_el.get_text(" ", strip=True) if update_el else ""
            quality_txt = quality_el.get_text(" ", strip=True) if quality_el else ""
            rating_txt = rating_el.get_text(" ", strip=True) if rating_el else ""

            remarks_parts = []
            if update_txt:
                remarks_parts.append(update_txt)
            elif quality_txt:
                remarks_parts.append(quality_txt)
            if rating_txt:
                remarks_parts.append(rating_txt if rating_txt.startswith("★") else f"★{rating_txt}")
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

    def _extract_nav_and_filters(self, soup):
        """
        從頂部主選單與子選單擷取完整分類與真實篩選連結（地區、年份、類型、系列、排行）
        """
        classes = []
        seen_ids = set()
        seen_names = set()

        skip_names = {
            "首頁", "首页", "Home", "登入", "登录", "註冊", "注册",
            "留言", "DMCA", "網站介紹", "网站介绍", "About Us", "About",
            "許願表", "许愿表", "官方入口", "地區", "年份", "類型", "系列", "排行"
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

        # 1. 無條件先加入固定主頻道，確保頂部頻道完整不遺漏
        primary_channels = [
            ("電影", f"{self.site_url}/movies/"),
            ("連續劇", f"{self.site_url}/tvshows/"),
            ("動漫", f"{self.site_url}/genre/anime/"),
            ("韓劇TV", f"{self.site_url}/genre/korean-drama/"),
            ("熱門電影", f"{self.site_url}/trending/"),
            ("Netflix電影", f"{self.site_url}/genre/netflix/"),
            ("Netflix影集", f"{self.site_url}/genre/netflix-series/"),
            ("系列電影", f"{self.site_url}/collections/"),
            ("成人", f"{self.site_url}/genre/adult/"),
        ]
        for name, url in primary_channels:
            add_class(name, url)

        # 2. 從網頁導覽與模組標題補抓其餘有效分類，並同時按父選單歸類為篩選項
        filter_groups = {
            "類型": [{"n": "全部", "v": ""}],
            "地區": [{"n": "全部", "v": ""}],
            "年份": [{"n": "全部", "v": ""}],
            "系列": [{"n": "全部", "v": ""}],
            "排行": [{"n": "全部", "v": ""}],
        }
        seen_filter_vals = {k: set() for k in filter_groups}

        if soup:
            # 掃描頂部主選單中的下拉子選單（地區、年份、類型、系列、排行）
            for li in soup.select("header nav li, .head-main-nav li, nav li"):
                top_a = li.find("a", recursive=False)
                top_txt = top_a.get_text(" ", strip=True) if top_a else ""
                sub_links = li.select("ul.sub-menu a, ul li a")
                if sub_links and any(k in top_txt for k in filter_groups):
                    target_key = next(k for k in filter_groups if k in top_txt)
                    for sa in sub_links:
                        s_name = sa.get_text(" ", strip=True)
                        s_href = (sa.get("href") or "").strip()
                        if not s_name or not s_href or s_href == "#":
                            continue
                        full_s_url = urljoin(self.site_url, s_href)
                        if full_s_url not in seen_filter_vals[target_key]:
                            seen_filter_vals[target_key].add(full_s_url)
                            filter_groups[target_key].append({"n": s_name, "v": full_s_url})

            # 掃描頁面中所有分類與模組連結，補入頂部分類列
            nav_selectors = [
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
                    txt = a.get_text(" ", strip=True)
                    href = (a.get("href") or "").strip()
                    if not txt or not href:
                        continue
                    full_u = urljoin(self.site_url, href)
                    # 若網址屬於年份、地區、類型，也同步收進篩選器
                    if "/release/" in full_u and full_u not in seen_filter_vals["年份"]:
                        seen_filter_vals["年份"].add(full_u)
                        filter_groups["年份"].append({"n": txt, "v": full_u})
                    elif "/country/" in full_u and full_u not in seen_filter_vals["地區"]:
                        seen_filter_vals["地區"].add(full_u)
                        filter_groups["地區"].append({"n": txt, "v": full_u})
                    elif "/genre/" in full_u and full_u not in seen_filter_vals["類型"]:
                        seen_filter_vals["類型"].add(full_u)
                        filter_groups["類型"].append({"n": txt, "v": full_u})

                    add_class(txt, href)

        # 若某些篩選群組在首頁沒抓到，補上標準 DooPlay 路徑保底
        if len(filter_groups["年份"]) == 1:
            for y in range(2026, 2014, -1):
                filter_groups["年份"].append({"n": str(y), "v": f"{self.site_url}/release/{y}/"})

        if len(filter_groups["類型"]) == 1:
            default_genres = [
                ("動作片", "action"), ("冒險片", "adventure"), ("喜劇片", "comedy"),
                ("愛情片", "romance"), ("恐怖片", "horror"), ("驚悚片", "thriller"),
                ("科幻片", "science-fiction"), ("動畫片", "animation"), ("劇情片", "drama"),
                ("犯罪片", "crime"), ("奇幻片", "fantasy"), ("懸疑片", "mystery"),
            ]
            for g_name, g_slug in default_genres:
                filter_groups["類型"].append({"n": g_name, "v": f"{self.site_url}/genre/{g_slug}/"})

        active_filters = []
        key_map = {"類型": "genre", "地區": "area", "年份": "year", "系列": "series", "排行": "rank"}
        for label, vals in filter_groups.items():
            if len(vals) > 1:
                active_filters.append({
                    "key": key_map[label],
                    "name": label,
                    "value": vals,
                })

        return classes, active_filters

    def homeContent(self, filter):
        html = self._fetch_html(self.home_url)
        soup = BeautifulSoup(html, "html.parser") if html else None

        classes, active_filters = self._extract_nav_and_filters(soup)
        filters_dict = {c["type_id"]: active_filters for c in classes} if active_filters else {}

        return {"class": classes, "filters": filters_dict}

    def homeVideoContent(self):
        html = self._fetch_html(self.home_url)
        return {"list": self._parse_cards(html)[:24]}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() else 1
        ext_map = extend if isinstance(extend, dict) else {}

        # 若使用者有選取任一篩選項目，其 v 直接就是該篩選對應的真實頁面網址
        target_base = tid
        for k in ("genre", "area", "year", "series", "rank"):
            selected_url = (ext_map.get(k) or "").strip()
            if selected_url.startswith("http"):
                target_base = selected_url
                break

        base_clean = target_base.rstrip("/")
        if page == 1:
            target_url = f"{base_clean}/"
        else:
            target_url = f"{base_clean}/page/{page}/"

        html = self._fetch_html(target_url)
        if not html and page > 1:
            sep = "&" if "?" in target_base else "?"
            html = self._fetch_html(f"{target_base}{sep}paged={page}")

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

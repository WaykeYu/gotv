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
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/158.0.0.0 Safari/537.36"
            ),
            "Referer": "https://www.mvffm.net/",
            "Origin": "https://www.mvffm.net",
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        if extend:
            ext = extend.strip()
            if ext.startswith("http"):
                self.home_url = ext if ext.endswith("/") else f"{ext}/"
                parsed_base = re.match(r"^(https?://[^/]+)", self.home_url)
                if parsed_base:
                    self.site_url = parsed_base.group(1)
                    self.headers["Referer"] = f"{self.site_url}/"
                    self.headers["Origin"] = self.site_url

    def _normalize_site_url(self, href, ref_base):
        raw = (href or "").strip()
        if not raw:
            return ""
        full_url = urljoin(ref_base, raw)
        parsed = urlparse(full_url)
        base_parsed = urlparse(self.site_url)
        # 若為同系 mvffm 網域（含 www / 非 www），統一歸到 self.site_url
        if parsed.netloc in ("mvffm.net", "www.mvffm.net") and base_parsed.netloc in (
            "mvffm.net",
            "www.mvffm.net",
        ):
            return parsed._replace(
                scheme=base_parsed.scheme or "https",
                netloc=base_parsed.netloc,
            ).geturl()
        return full_url

    def _fetch_html(self, url, referer=None):
        try:
            hdrs = dict(self.headers)
            if referer:
                hdrs["Referer"] = referer
                parsed_ref = urlparse(referer)
                if parsed_ref.scheme and parsed_ref.netloc:
                    hdrs["Origin"] = f"{parsed_ref.scheme}://{parsed_ref.netloc}"
            res = self.fetch(url, headers=hdrs)
            if not res or not getattr(res, "text", None):
                return ""
            return res.text
        except Exception:
            return ""

    def _check_m3u8_alive(self, m3u8_url, referer):
        try:
            hdrs = dict(self.headers)
            hdrs["Referer"] = referer
            res = self.fetch(m3u8_url, headers=hdrs)
            txt = getattr(res, "text", "") or ""
            if res and getattr(res, "status_code", 200) == 200 and (
                "#EXTM3U" in txt or ".ts" in txt or ".m3u8" in txt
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

    def _extract_pic(self, container, ref_base):
        if not container:
            return ""
        candidates = []
        for img in container.select("img"):
            for attr in ("data-lazy-src", "data-src", "data-original", "src"):
                val = (img.get(attr) or "").strip()
                if val and not val.startswith("data:image/"):
                    candidates.append(val)
        for ns in container.select("noscript"):
            ns_soup = BeautifulSoup(ns.decode_contents(), "html.parser")
            ns_img = ns_soup.find("img")
            if ns_img:
                for attr in ("data-src", "data-lazy-src", "src"):
                    val = (ns_img.get(attr) or "").strip()
                    if val and not val.startswith("data:image/"):
                        candidates.append(val)
        return urljoin(ref_base, candidates[0]) if candidates else ""

    def _parse_cards(self, html, base_url=None):
        videos = []
        if not html:
            return videos
        ref_base = base_url or self.site_url
        soup = BeautifulSoup(html, "html.parser")

        # 排除熱門推薦與輪播干擾，優先抓一般列表卡片
        items = soup.select(
            "#archive-content .item, .module .content:not(.full_width_layout) .items .item, "
            ".result-item article, .items:not(.featured):not(.slider) .item"
        )
        if not items:
            items = [
                el
                for el in soup.select("article.item, .items .item")
                if not el.find_parent(id="featured-titles")
                and not el.find_parent(id="slider-tvshows")
            ]

        seen = set()
        for item in items:
            poster = item.select_one(".poster, .image") or item
            link = (
                item.select_one(".data h3 a[href], .data a[href]")
                or (poster.select_one("a[href]") if poster else None)
                or item.select_one("a[href]")
            )
            if not link:
                continue

            vod_url = self._normalize_site_url(link.get("href"), ref_base)
            if not vod_url or vod_url in seen:
                continue

            img = item.select_one("img")
            title = ((img.get("alt") or "").strip() if img else "")
            if not title:
                title_el = item.select_one(".data h3 a, .data h3, .title a, h3 a, h2 a")
                if title_el:
                    title = title_el.get_text(" ", strip=True)

            pic = self._extract_pic(item, ref_base)

            upinfo_el = item.select_one(".upinfo")
            update_el = item.select_one(".update")
            quality_el = item.select_one(".mepo .quality, .quality, .item_type")
            rating_el = item.select_one(".rating")
            year_el = item.select_one(".data span, .metadata span")

            upinfo_txt = upinfo_el.get_text(" ", strip=True) if upinfo_el else ""
            update_txt = update_el.get_text(" ", strip=True) if update_el else ""
            quality_txt = quality_el.get_text(" ", strip=True) if quality_el else ""
            rating_txt = rating_el.get_text(" ", strip=True) if rating_el else ""
            year_txt = year_el.get_text(" ", strip=True) if year_el else ""

            remarks_parts = []
            if upinfo_txt:
                remarks_parts.append(upinfo_txt)
            elif quality_txt:
                remarks_parts.append(quality_txt)
            if update_txt and update_txt != upinfo_txt:
                remarks_parts.append(update_txt)
            if year_txt and re.fullmatch(r"(19|20)\d{2}", year_txt):
                remarks_parts.append(year_txt)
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
            if not clean_name or not clean_href or len(clean_name) > 14:
                return
            if clean_href in ("#", "/") or clean_href.startswith(("javascript:", "mailto:", "#")):
                return
            if clean_name in skip_names:
                return
            full_url = self._normalize_site_url(clean_href, self.site_url)
            if full_url not in seen_ids and clean_name not in seen_names:
                seen_ids.add(full_url)
                seen_names.add(clean_name)
                classes.append({"type_name": clean_name, "type_id": full_url})

        if soup:
            # 1. 優先讀取類別頁二級選單 #main_zi_nav.mi_nav
            for a in soup.select("#main_zi_nav.mi_nav li a[href], ul.mi_nav li a[href]"):
                add_class(a.get_text(" ", strip=True), a.get("href"))

            # 2. 補充主導覽或分類選單
            nav_selectors = [
                ".archive-filter ul.filter:not(.tvtype):not(.region):not(.dtyear) a[href]",
                "header nav a[href]",
                ".head-main-nav a[href]",
                ".genres a[href]",
                ".sgeneros a[href]",
                ".cat-item a[href]",
                ".menu-item:not([id^='menu-item-420']) a[href]",
            ]
            for sel in nav_selectors:
                for a in soup.select(sel):
                    add_class(a.get_text(" ", strip=True), a.get("href"))

        # 保底分類（避免頁面未抓到二級選單時空白）
        fallback_classes = [
            ("電影", f"{self.site_url}/movies/"),
            ("海量連續劇", f"{self.site_url}/drama/"),
            ("電視劇", f"{self.site_url}/tvshows/"),
            ("動漫", f"{self.site_url}/drama/?genres&region&dtyear&cats&orderby&tvtype=anime"),
            ("韓劇TV", "https://korffm.net/"),
            ("最新更新", f"{self.site_url}/movies/?genres&region&dtyear&cats&orderby=modified&tvtype"),
            ("系列電影", f"{self.site_url}/movieseries/"),
            ("Netflix電影", f"{self.site_url}/cats/netflix/"),
            ("Netflix影集", f"{self.site_url}/network/netflix/"),
            ("短劇", "https://infshorts.net/"),
            ("成人", f"{self.site_url}/jav/"),
            ("JAVFFM", "https://www.javffm.com/"),
        ]
        for fname, furl in fallback_classes:
            add_class(fname, furl)

        drama_filters = self._build_drama_filters()
        filters_dict = {}
        for c in classes:
            if "/drama" in c["type_id"] or "korffm.net" in c["type_id"]:
                filters_dict[c["type_id"]] = drama_filters
            else:
                filters_dict[c["type_id"]] = [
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
        page = int(pg) if str(pg).isdigit() else 1
        ext_map = extend if isinstance(extend, dict) else {}

        parsed = urlparse(tid)
        qs_dict = {}
        for k, v_list in parse_qs(parsed.query, keep_blank_values=True).items():
            qs_dict[k] = v_list[0] if v_list else ""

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

        target_url = parsed._replace(
            path=target_path,
            query=urlencode(qs_dict),
        ).geturl()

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
        remarks = ""
        actor = ""
        director = ""
        type_name = ""
        play_from_list = []
        play_url_list = []

        if soup:
            h1 = soup.select_one(".sheader .data h1, h1")
            title = (
                h1.get_text(" ", strip=True)
                if h1
                else (soup.title.get_text(" ", strip=True) if soup.title else "")
            )

            pic = self._extract_pic(soup.select_one(".sheader .poster, .poster"), vod_url)

            desc_el = soup.select_one("#info .wp-content p, .wp-content p, meta[name='description']")
            if desc_el:
                desc = (
                    desc_el.get("content")
                    if desc_el.name == "meta"
                    else desc_el.get_text(" ", strip=True) or ""
                ).strip()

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
                player_options = soup.select(
                    ".dooplay_player .options ul li[data-post], .dooplay_player .options ul li"
                )
                iframe = soup.select_one(
                    ".responsiveWrapper iframe[src], .dooplay_player iframe[src], iframe[src]"
                )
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
            "list": self._parse_cards(html, search_url),
            "page": page,
        }

    def playerContent(self, flag, id, vipFlags):
        target_url = (id or "").strip()
        if not target_url:
            return {
                "parse": 0,
                "url": "",
            }

        parsed_target = urlparse(target_url)
        ref_origin = (
            f"{parsed_target.scheme}://{parsed_target.netloc}"
            if parsed_target.scheme and parsed_target.netloc
            else self.site_url
        )
        headers = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": f"{ref_origin}/",
            "Origin": ref_origin,
        }

        if re.search(r"\.(m3u8|mp4)(\?|$)", target_url, re.I):
            return {
                "parse": 0,
                "url": target_url,
                "header": headers,
            }

        try:
            html = self._fetch_html(target_url, referer=f"{self.site_url}/")
            stream_url = self._extract_stream_url(html, f"{self.site_url}/")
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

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

        # 優先抓取 DooPlay 常見卡片與搜尋結果，無則退回 .poster
        items = soup.select(".module .content .items .item, .result-item article")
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

            quality = quality_el.get_text(" ", strip=True) if quality_el else ""
            rating = rating_el.get_text(" ", strip=True) if rating_el else ""

            remarks_parts = []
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

    def homeContent(self, filter):
        html = self._fetch_html(self.home_url)
        soup = BeautifulSoup(html, "html.parser") if html else None

        classes = []
        seen_ids = set()
        if soup:
            for a in soup.select("header nav a, .head-main-nav a, nav a"):
                name = a.get_text(" ", strip=True)
                href = (a.get("href") or "").strip()
                if not name or not href or len(name) > 12:
                    continue
                if href in ("#", "/") or href.startswith("javascript"):
                    continue
                full_href = urljoin(self.site_url, href)
                if full_href.rstrip("/") == self.home_url.rstrip("/"):
                    continue
                if full_href.startswith(self.site_url) and full_href not in seen_ids:
                    seen_ids.add(full_href)
                    classes.append({"type_name": name, "type_id": full_href})

        if not classes:
            classes = [
                {"type_name": "電影", "type_id": f"{self.site_url}/movies/"},
                {"type_name": "影集", "type_id": f"{self.site_url}/tvshows/"},
            ]

        return {"class": classes, "filters": {}}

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

            # 1. 優先擷取影集集數清單（#seasons）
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

            # 2. 若非多集清單，檢查播放器選項或內嵌播放器頁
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

        # 若傳入已是直連影片網址
        if re.search(r"\.(m3u8|mp4)(\?|$)", id, re.I):
            return {
                "parse": 0,
                "playUrl": "",
                "url": id,
                "header": headers,
            }

        html = self._fetch_html(id)
        if html:
            # 嘗試從頁面原始碼或腳本中直接匹配 m3u8 / mp4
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

        # 交由 TVBox 內建播放器/嗅探處理動態載入或 ArtPlayer / iframe
        return {
            "parse": 1,
            "playUrl": "",
            "url": id,
            "header": headers,
        }

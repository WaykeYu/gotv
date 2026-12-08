# coding=utf-8
import json
import re
from urllib.parse import urljoin, quote, urlparse, parse_qs, urlencode
from bs4 import BeautifulSoup
from base.spider import Spider

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import unpad
except Exception:
    AES = None
    unpad = None


class Spider(Spider):
    def getName(self):
        return "BH7668"

    def init(self, extend=""):
        self.site_url = "https://bh7668.top"
        self.home_url = "https://bh7668.top/home/"
        self.auth_token = ""
        self.user_agent = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/158.0.0.0 Safari/537.36"
        )
        self.base_headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        if extend:
            ext = extend.strip()
            if ext.startswith("http"):
                self.home_url = ext if ext.endswith("/") else f"{ext}/"
                parsed_base = re.match(r"^(https?://[^/]+)", self.home_url)
                if parsed_base:
                    self.site_url = parsed_base.group(1)

    # =========================================================================
    # 類別、篩選條件、加解密、API 列表與播放解析掛載點
    # =========================================================================
    def _extra_classes(self):
        tags = ["黑丝", "户外", "白虎", "女同", "巨乳", "性虐调教"]
        return [
            {
                "type_name": tag,
                "type_id": f"{self.site_url}/search?name={quote(tag)}",
            }
            for tag in tags
        ]

    def _extra_filters(self, type_id):
        return [
            {
                "key": "sort",
                "name": "排序",
                "value": [
                    {"n": "最新", "v": ""},
                    {"n": "热门", "v": "hot"},
                ],
            }
        ]

    def _decrypt_api_response(self, res_or_text):
        """
        處理 x-encrypted: AES-128-CBC:hex 回應。
        取得前端 JS 對應的 16-byte key 與 iv 後填入下方即可還原明文 JSON 字串。
        """
        if isinstance(res_or_text, str):
            text = res_or_text
            is_encrypted = False
        else:
            headers = getattr(res_or_text, "headers", {}) or {}
            enc_hdr = str(headers.get("x-encrypted") or headers.get("X-Encrypted") or "").upper()
            text = getattr(res_or_text, "text", "") or ""
            is_encrypted = "AES-128-CBC" in enc_hdr

        if not text:
            return ""
        if not is_encrypted:
            return text

        # 替換為前端 JS 實際使用的 16 bytes 金鑰與 IV（例如 b"0123456789abcdef"）
        key_bytes = b""
        iv_bytes = b""
        if not key_bytes or not iv_bytes or not AES or not unpad:
            return ""

        raw_hex = text.strip()
        if raw_hex.startswith('"') and raw_hex.endswith('"'):
            raw_hex = json.loads(raw_hex)
        cipher = AES.new(key_bytes, AES.MODE_CBC, iv_bytes)
        plain = unpad(cipher.decrypt(bytes.fromhex(raw_hex)), AES.block_size)
        return plain.decode("utf-8", errors="ignore")

    def _fetch_api_videos(self, source_url, page=1, extra_params=None):
        """
        取得列表/搜尋 API 資料並轉為片卡清單。
        若尚未填入列表 API 端點或金鑰，回傳 None 讓上層走 HTML 流程。
        """
        return None

    def _custom_player_resolve(self, target_url, html, headers):
        """
        解析 /vods/{vod_id} 對應的串流網址。
        """
        candidates = []
        if target_url and re.search(r"\.(m3u8|mp4)(\?|$)", target_url, re.I):
            candidates.append(target_url)

        if html:
            cleaned = html.replace("\\/", "/")
            transcode_m3u8 = re.findall(
                r"""https?://[^\s"'<>\\]+/transcode_[^\s"'<>\\]+/hls/[^\s"'<>\\]*\.m3u8[^\s"'<>\\]*""",
                cleaned,
                re.I,
            )
            candidates.extend(transcode_m3u8)

            stream_url = self._extract_stream_url(cleaned, target_url)
            if stream_url:
                candidates.append(stream_url)

        for u in candidates:
            if re.search(r"\.(m3u8|mp4)(\?|$)", u, re.I):
                return {
                    "parse": 0,
                    "jx": "0",
                    "url": u,
                    "header": headers,
                }
        return None

    # =========================================================================
    # 網路與串流擷取
    # =========================================================================
    def _build_headers(self, referer=None):
        hdrs = dict(self.base_headers)
        ref = referer or f"{self.site_url}/"
        hdrs["Referer"] = ref
        parsed_ref = urlparse(ref)
        if parsed_ref.scheme and parsed_ref.netloc:
            hdrs["Origin"] = f"{parsed_ref.scheme}://{parsed_ref.netloc}"
        if self.auth_token:
            hdrs["Authorization"] = self.auth_token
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
    def _clean_text(raw):
        if not raw:
            return ""
        no_em = re.sub(r"</?em\b[^>]*>", "", raw, flags=re.I)
        return " ".join(no_em.split()).strip()

    def _pick_img_src(self, img, base_url):
        if not img:
            return ""
        for attr in ("data-src", "data-lazy-src", "data-original", "src"):
            val = (img.get(attr) or "").strip()
            if not val or val.startswith(("data:image", "blob:")):
                continue
            return urljoin(base_url, val)
        return ""

    def _parse_cards(self, html, base_url=None):
        videos = []
        if not html:
            return videos
        ref_base = base_url or self.site_url
        soup = BeautifulSoup(html, "html.parser")

        items = soup.select(
            'a[href*="/vods/"], #archive-content .item, .module .content .items .item, .result-item article, .items .item'
        ) or soup.select(".poster")

        seen = set()
        for item in items:
            if item.name == "a" and "/vods/" in (item.get("href") or ""):
                link = item
                container = item
            else:
                is_poster_node = item.name == "div" and "poster" in item.get("class", [])
                poster = item if is_poster_node else item.select_one(".poster")
                link = (poster.select_one("a[href]") if poster else None) or item.select_one("a[href]")
                container = poster or item

            if not link:
                continue

            vod_url = urljoin(ref_base, (link.get("href") or "").strip())
            if not vod_url or vod_url in seen:
                continue

            img = container.select_one("img")
            title_el = container.select_one("h3, h2, .data h3 a, .data h3, .title a")
            title = ""
            if title_el:
                title = self._clean_text(str(title_el))
            if not title and img:
                title = self._clean_text(img.get("alt") or "")

            pic = self._pick_img_src(img, ref_base)

            tag_spans = container.select("h3 + div span, .flex.items-center.gap-1 span")
            tags = [
                self._clean_text(sp.get_text(" ", strip=True))
                for sp in tag_spans
                if self._clean_text(sp.get_text(" ", strip=True)) and self._clean_text(sp.get_text(" ", strip=True)) != "|"
            ]

            upinfo_el = container.select_one(".upinfo")
            update_el = container.select_one(".update")
            quality_el = container.select_one(".mepo .quality, .quality")
            rating_el = container.select_one(".rating")

            upinfo_txt = self._clean_text(upinfo_el.get_text(" ", strip=True)) if upinfo_el else ""
            update_txt = self._clean_text(update_el.get_text(" ", strip=True)) if update_el else ""
            quality_txt = self._clean_text(quality_el.get_text(" ", strip=True)) if quality_el else ""
            rating_txt = self._clean_text(rating_el.get_text(" ", strip=True)) if rating_el else ""

            remarks_parts = []
            main_tag = upinfo_txt or quality_txt or (" / ".join(tags) if tags else "")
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

    # =========================================================================
    # 分類、篩選、列表、詳情、搜尋與播放
    # =========================================================================
    def _extract_nav_and_filters(self, soup):
        classes = []
        seen_ids = set()
        seen_names = set()

        skip_names = {
            "首頁", "首页", "Home", "登入", "登录", "註冊", "注册",
            "留言", "DMCA", "網站介紹", "网站介绍", "About Us", "About",
            "許願表", "许愿表", "官方入口", "地區", "年份", "類型", "系列", "排行",
            "展开", "永久网址", "地址发布页", "添加桌面", "邮箱获取", "视频", "小说"
        }

        def add_class(name, href):
            clean_name = self._clean_text(name).lstrip("#").strip()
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

        for extra in self._extra_classes():
            if isinstance(extra, dict):
                add_class(extra.get("type_name", ""), extra.get("type_id", ""))

        if soup:
            nav_selectors = [
                'a[href*="/search?name="]',
                ".no-scrollbar a",
                "header nav a",
                ".head-main-nav a",
                ".nav_items_module a",
                ".cat-item a",
                ".menu-item a",
            ]
            for sel in nav_selectors:
                for a in soup.select(sel):
                    add_class(a.get_text(" ", strip=True), (a.get("href") or "").strip())

        filters_dict = {}
        for c in classes:
            tid = c["type_id"]
            extra_f = self._extra_filters(tid)
            if extra_f:
                filters_dict[tid] = extra_f

        return classes, filters_dict

    def homeContent(self, filter):
        html = self._fetch_html(self.home_url)
        soup = BeautifulSoup(html, "html.parser") if html else None
        classes, filters_dict = self._extract_nav_and_filters(soup)
        return {"class": classes, "filters": filters_dict}

    def homeVideoContent(self):
        api_videos = self._fetch_api_videos(self.home_url, page=1)
        if api_videos:
            return {"list": api_videos[:24]}
        html = self._fetch_html(self.home_url)
        return {"list": self._parse_cards(html, self.home_url)[:24]}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() and int(pg) > 0 else 1
        ext_map = extend if isinstance(extend, dict) else {}

        api_videos = self._fetch_api_videos(tid, page=page, extra_params=ext_map)
        if api_videos is not None:
            return {
                "list": api_videos,
                "page": page,
                "pagecount": page + 1 if api_videos else page,
                "limit": len(api_videos),
                "total": 9999 if api_videos else 0,
            }

        parsed = urlparse(tid)
        qs_dict = {
            k: (v_list[0] if v_list else "")
            for k, v_list in parse_qs(parsed.query, keep_blank_values=True).items()
        }

        for key, val_raw in ext_map.items():
            val = str(val_raw or "").strip()
            if val:
                qs_dict[key] = val
            elif key in qs_dict:
                qs_dict.pop(key, None)

        target_path = parsed.path or "/"
        if page > 1:
            if target_path.rstrip("/") == "/search" or "name" in qs_dict:
                qs_dict["page"] = str(page)
            else:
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
            title = self._clean_text(str(h1)) if h1 else (self._clean_text(soup.title.string or "") if soup.title else "")

            poster_img = soup.select_one(".sheader .poster img, .poster img, img")
            pic = self._pick_img_src(poster_img, vod_url)

            desc_el = soup.select_one("#info .wp-content p, .wp-content p, meta[name='description']")
            if desc_el:
                raw_desc = desc_el.get("content") if desc_el.name == "meta" else desc_el.get_text(" ", strip=True)
                desc = self._clean_text(raw_desc)

            date_el = soup.select_one(".extra .date")
            if date_el:
                m_year = re.search(r"(19|20)\d{2}", date_el.get_text(" ", strip=True))
                if m_year:
                    year = m_year.group(0)

            country_el = soup.select_one(".extra .country")
            if country_el:
                area = self._clean_text(country_el.get_text(" ", strip=True))

            seasons = soup.select("#seasons .se-c")
            if seasons:
                for s_idx, sec in enumerate(seasons, 1):
                    episodes = sec.select(".se-a ul.episodios li")
                    ep_items = []
                    for idx, li in enumerate(episodes, 1):
                        ep_a = li.select_one(".episodiotitle a[href]") or li.select_one("a[href]")
                        if not ep_a:
                            continue
                        ep_href = urljoin(vod_url, (ep_a.get("href") or "").strip())
                        ep_name = self._clean_text(ep_a.get_text(" ", strip=True)) or f"第{idx}集"
                        ep_items.append(f"{ep_name}${ep_href}")
                    if ep_items:
                        s_title_el = sec.select_one(".se-q .se-t, .se-t")
                        s_label = self._clean_text(s_title_el.get_text(" ", strip=True)) if s_title_el else f"季/線路{s_idx}"
                        play_from_list.append(s_label)
                        play_url_list.append("#".join(ep_items))

            if not play_url_list:
                player_options = soup.select(".dooplay_player .options ul li[data-post], .dooplay_player .options ul li")
                iframe = soup.select_one(".responsiveWrapper iframe[src], .dooplay_player iframe[src], iframe[src]")
                if iframe and iframe.get("src"):
                    src_url = urljoin(vod_url, (iframe.get("src") or "").strip())
                    play_from_list.append("預設線路")
                    play_url_list.append(f"正片${src_url}")
                elif player_options:
                    opt_items = []
                    for i, li in enumerate(player_options, 1):
                        label = self._clean_text((li.select_one(".title") or li).get_text(" ", strip=True)) or f"線路{i}"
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
        params = {"name": key}
        if page > 1:
            params["page"] = str(page)
        search_url = f"{self.site_url}/search?{urlencode(params)}"

        api_videos = self._fetch_api_videos(search_url, page=page, extra_params={"keyword": key})
        if api_videos is not None:
            return {
                "list": api_videos,
                "page": page,
            }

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
                "jx": "0",
                "url": target_url,
                "header": headers,
            }

        try:
            html = self._fetch_html(target_url, referer=ref_url)
            custom_res = self._custom_player_resolve(target_url, html, headers)
            if isinstance(custom_res, dict) and custom_res.get("url"):
                return custom_res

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

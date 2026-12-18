# coding=utf-8
#!/usr/bin/python
import sys
import re
import json
import base64
from urllib.parse import urljoin, quote, unquote, urlparse, parse_qsl
import requests
from bs4 import BeautifulSoup

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):
    def __init__(self):
        super(Spider, self).__init__()
        self.host = "https://www.mvffm.net"
        self.home_url = "https://www.mvffm.net/home/"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Referer": self.home_url,
        }

    def init(self, extend=""):
        pass

    def _get_html_and_soup(self, url, referer=None):
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        resp = requests.get(url, headers=headers, timeout=15)
        resp.encoding = resp.apparent_encoding or "utf-8"
        html_text = resp.text
        return html_text, BeautifulSoup(html_text, "html.parser")

    def _is_valid_cat_url(self, href):
        if not href:
            return False
        full = urljoin(self.host, href)
        if "infshorts.net" in full or "mvffm.com" in full or "/suggestion" in full:
            return False
        return "mvffm.net" in full

    def _extract_filter_value(self, href, param_key):
        if not href:
            return ""
        parsed = urlparse(href)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True):
            if k == param_key:
                return v
        return ""

    def _parse_filters_from_soup(self, soup):
        """動態解析類型、地區、年份與排序（orderby）篩選列"""
        field_map = [
            ("genres", "類型"),
            ("region", "地區"),
            ("dtyear", "年份"),
        ]
        filter_list = []

        # 1. genres / region / dtyear
        for key, label in field_map:
            ul = soup.select_one(f"ul.filter.{key}")
            if not ul:
                continue

            values = []
            seen_vals = set()
            for a in ul.select("li > a"):
                name = a.get_text(strip=True)
                if not name:
                    continue
                val = self._extract_filter_value(a.get("href", ""), key)
                if val in seen_vals:
                    continue
                seen_vals.add(val)
                values.append({"n": name, "v": val})

            if values:
                filter_list.append({
                    "key": key,
                    "name": label,
                    "value": values,
                })

        # 2. 排序列（ul.filter 且首個 span 包含「排序」）
        sort_ul = None
        for ul in soup.select("ul.filter"):
            span = ul.find("span")
            if span and "排序" in span.get_text(strip=True):
                sort_ul = ul
                break

        if sort_ul:
            sort_values = [{"n": "預設", "v": ""}]
            seen_sort = {""}
            for a in sort_ul.select("li > a"):
                name = a.get_text(strip=True)
                if not name:
                    continue
                val = self._extract_filter_value(a.get("href", ""), "orderby")
                if val in seen_sort:
                    continue
                seen_sort.add(val)
                sort_values.append({"n": name, "v": val})

            if len(sort_values) > 1:
                filter_list.append({
                    "key": "orderby",
                    "name": "排序",
                    "value": sort_values,
                })

        return filter_list

    def _parse_video_cards(self, soup, limit=None):
        """從 div.poster 卡片結構擷取影片清單"""
        videos = []
        seen_ids = set()
        cards = soup.select("div.poster")
        if limit:
            cards = cards[:limit]

        for card in cards:
            link = card.find("a", href=True)
            if not link:
                continue

            vod_id = urljoin(self.host, link["href"].strip())
            if not vod_id or vod_id in seen_ids:
                continue

            img = card.find("img")
            vod_name = ""
            vod_pic = ""
            if img:
                vod_name = (img.get("alt") or "").strip()
                vod_pic = (img.get("data-lazy-src") or img.get("src") or "").strip()
                if vod_pic.startswith("data:"):
                    noscript = card.find("noscript")
                    if noscript:
                        ns_img = noscript.find("img")
                        if ns_img and ns_img.get("src"):
                            vod_pic = ns_img.get("src").strip()

            if not vod_name:
                vod_name = (link.get("title") or "").strip()
            if not vod_name:
                continue

            remarks_parts = []
            rating_el = card.select_one("div.rating")
            if rating_el:
                rating_text = rating_el.get_text(strip=True)
                if rating_text:
                    remarks_parts.append(rating_text)

            featu_el = card.select_one("div.featu")
            if featu_el:
                featu_text = featu_el.get_text(strip=True)
                if featu_text:
                    remarks_parts.append(featu_text)

            seen_ids.add(vod_id)
            videos.append({
                "vod_id": vod_id,
                "vod_name": vod_name,
                "vod_pic": urljoin(self.host, vod_pic) if vod_pic else "",
                "vod_remarks": " | ".join(remarks_parts),
            })

        return videos

    def _build_category_url(self, tid, page, ext_dict):
        """組合分類網址、篩選與排序 query 參數及頁碼"""
        parsed = urlparse(tid)
        query_items = dict(parse_qsl(parsed.query, keep_blank_values=True))

        for k in ("genres", "region", "dtyear", "cats", "orderby", "tvtype"):
            query_items.setdefault(k, "")

        if isinstance(ext_dict, dict):
            for k in ("genres", "region", "dtyear", "orderby"):
                if k in ext_dict:
                    query_items[k] = str(ext_dict[k] or "")

        base_path = parsed.path or "/"
        if page > 1:
            base_path = base_path.rstrip("/") + f"/page/{page}/"

        parts = []
        for k, v in query_items.items():
            if v == "":
                parts.append(k)
            else:
                parts.append(f"{quote(str(k))}={quote(str(v))}")

        query_str = "&".join(parts)
        scheme = parsed.scheme or "https"
        netloc = parsed.netloc or "www.mvffm.net"
        return f"{scheme}://{netloc}{base_path}" + (f"?{query_str}" if query_str else "")

    def _decode_mvffm_url(self, raw_str):
        """還原 videourls 中的 url（Base64 + URL decode）"""
        if not raw_str:
            return ""
        try:
            decoded_b64 = base64.b64decode(raw_str.strip()).decode("utf-8", errors="ignore")
            return unquote(decoded_b64).strip()
        except Exception:
            return unquote(str(raw_str)).strip()

    def _extract_videourls_from_html(self, html_text):
        """從詳情頁內嵌 script 擷取舊版一維 videourls 陣列"""
        m = re.search(r"videourls\s*:\s*(\[\s*\{.*?\}\s*\])", html_text, re.DOTALL)
        if not m:
            return []
        raw_arr = m.group(1)
        try:
            return json.loads(raw_arr)
        except Exception:
            cleaned = re.sub(r",\s*([\]}])", r"\1", raw_arr)
            try:
                return json.loads(cleaned)
            except Exception:
                return []

    def _extract_vue_player_data(self, html_text):
        """從 Vue data() 擷取二維 videourls 與 tables（含舊版一維相容）"""
        tables = []
        m_tables = re.search(r"tables\s*:\s*(\[[\s\S]*?\])\s*,\s*tbcur\b", html_text)
        if m_tables:
            raw_tables = re.sub(r",\s*([\]}])", r"\1", m_tables.group(1))
            try:
                parsed_tables = json.loads(raw_tables)
                for item in parsed_tables:
                    ht = item.get("ht", "") if isinstance(item, dict) else str(item)
                    clean_name = BeautifulSoup(ht, "html.parser").get_text(" ", strip=True)
                    clean_name = re.sub(r"\s+", " ", clean_name).strip()
                    tables.append(clean_name)
            except Exception:
                tables = []

        v_matrix = []
        m_videos = re.search(r"videourls\s*:\s*(\[\s*\[[\s\S]*?\]\s*\])", html_text)
        if m_videos:
            raw_matrix = re.sub(r",\s*([\]}])", r"\1", m_videos.group(1))
            try:
                parsed_matrix = json.loads(raw_matrix)
                if isinstance(parsed_matrix, list):
                    v_matrix = parsed_matrix
            except Exception:
                v_matrix = []

        if v_matrix:
            return v_matrix, tables

        legacy_items = self._extract_videourls_from_html(html_text)
        return ([legacy_items] if legacy_items else []), tables

    def homeContent(self, filter):
        result = {"class": [], "filters": {}, "list": []}
        blocked_keywords = (
            "成人", "18+", "色情", "情色", "倫理", "寫真",
            "sex", "porn", "xxx", "nsfw", "adult",
        )
        try:
            _, soup = self._get_html_and_soup(self.home_url)
            nav_ul = soup.select_one("ul#main_header")

            if nav_ul:
                for li in nav_ul.find_all("li", recursive=False):
                    a = li.find("a", recursive=False)
                    if not a:
                        continue
                    name = a.get_text(strip=True)
                    href = (a.get("href") or "").strip()
                    if not href or name in ("首頁", "Home"):
                        continue
                    full_url = urljoin(self.host, href)
                    lower_check = f"{name} {full_url}".lower()
                    if any(kw in lower_check for kw in blocked_keywords):
                        continue
                    if self._is_valid_cat_url(href):
                        result["class"].append({
                            "type_id": full_url,
                            "type_name": name,
                        })

            default_filters = self._parse_filters_from_soup(soup)
            for cat in result["class"]:
                tid = cat["type_id"]
                if "/movies/" in tid or "/drama/" in tid:
                    try:
                        _, cat_soup = self._get_html_and_soup(tid, referer=self.home_url)
                        cat_filters = self._parse_filters_from_soup(cat_soup)
                        result["filters"][tid] = cat_filters or default_filters
                    except Exception:
                        if default_filters:
                            result["filters"][tid] = default_filters

            result["list"] = self._parse_video_cards(soup, limit=24)
        except Exception as e:
            print(f"[mvffm homeContent error]: {e}")
        return result

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        videos = []
        page = int(pg) if str(pg).isdigit() else 1

        ext_dict = {}
        candidate = extend if extend else filter
        if isinstance(candidate, dict):
            ext_dict = candidate
        elif isinstance(candidate, str) and candidate.strip():
            try:
                ext_dict = json.loads(candidate)
            except Exception:
                ext_dict = {}

        try:
            target_url = self._build_category_url(tid, page, ext_dict)
            _, soup = self._get_html_and_soup(target_url, referer=self.home_url)
            videos = self._parse_video_cards(soup)
        except Exception as e:
            print(f"[mvffm categoryContent error]: {e}")

        return {
            "page": page,
            "pagecount": page + 1 if videos else page,
            "limit": 24,
            "total": 9999,
            "list": videos,
        }

    def detailContent(self, ids):
        vod_url = ids[0]
        try:
            html_text, soup = self._get_html_and_soup(vod_url, referer=self.home_url)

            # 1. 片名
            vod_name = ""
            m_title = re.search(r'title\s*:\s*"([^"]+)"', html_text)
            if m_title:
                vod_name = m_title.group(1).strip()
            if not vod_name:
                title_el = soup.select_one("div.data h1, h1")
                vod_name = title_el.get_text(strip=True) if title_el else "未知片名"

            # 2. 海報
            vod_pic = ""
            m_prv = re.search(r"prvimg\s*:\s*['\"]([^'\"]+)['\"]", html_text)
            if m_prv:
                vod_pic = urljoin(self.host, m_prv.group(1).strip())
            if not vod_pic:
                poster_img = soup.select_one("div.poster img") or soup.select_one("div#dt_galery img")
                if poster_img:
                    pic_c = (poster_img.get("data-lazy-src") or poster_img.get("src") or "").strip()
                    if pic_c and not pic_c.startswith("data:"):
                        vod_pic = urljoin(self.host, pic_c)

            # 3. 簡介、別名與評分
            content_parts = []
            remarks_parts = []
            desc_el = soup.select_one("div#info div[itemprop='description'] p, div#info div.wp-content p")
            if desc_el:
                desc_text = desc_el.get_text(strip=True)
                if desc_text:
                    content_parts.append(desc_text)

            for cf in soup.select("div#info div.custom_fields"):
                label_el = cf.select_one("b.variante")
                val_el = cf.select_one("span.valor")
                if not label_el or not val_el:
                    continue
                label = label_el.get_text(strip=True)
                val = val_el.get_text(" ", strip=True)
                if "評分" in label and val:
                    strong_el = val_el.find("strong")
                    score = strong_el.get_text(strip=True) if strong_el else val
                    remarks_parts.append(f"TMDB {score}")
                elif "別名" in label and val:
                    content_parts.append(f"別名：{val}")

            # 4. 線路名稱對應表（DOM 兜底）
            line_names = {}
            for li in soup.select("ul#playeroptionsul li.dooplay_player_option"):
                idx_attr = li.get("data-idx")
                if idx_attr is not None and str(idx_attr).isdigit():
                    idx_num = int(idx_attr)
                    t_el = li.select_one("span.title")
                    r_el = li.select_one("span.tuijian")
                    base_title = t_el.get_text(strip=True) if t_el else f"線路{idx_num + 1}"
                    tag_text = r_el.get_text(strip=True) if r_el else ""
                    line_names[idx_num] = f"{base_title} ({tag_text})" if tag_text else base_title

            # 5. 解析 Vue 二維 videourls 與 tables（同線路多集以 # 合併，不同線路以 $$$ 分隔）
            v_matrix, vue_tables = self._extract_vue_player_data(html_text)
            play_from_list = []
            play_url_list = []
            seen_labels = {}

            for line_idx, ep_list in enumerate(v_matrix):
                if not isinstance(ep_list, list):
                    continue

                ep_entries = []
                is_single_ep = len(ep_list) == 1

                for ep_idx, item in enumerate(ep_list):
                    if not isinstance(item, dict):
                        continue

                    real_url = self._decode_mvffm_url(item.get("url", ""))
                    if not real_url:
                        continue

                    raw_name = str(item.get("name") or "").strip()
                    qname = str(item.get("qname") or "").strip()

                    if is_single_ep and (not raw_name or raw_name in ("1", "01", "正片")):
                        ep_label = qname or "正片"
                    elif raw_name.isdigit():
                        ep_label = f"第{raw_name}集"
                    elif raw_name:
                        ep_label = raw_name
                    elif str(item.get("ep", "")).isdigit():
                        ep_label = f"第{int(item['ep']) + 1}集"
                    else:
                        ep_label = f"第{ep_idx + 1:02d}集"

                    ep_entries.append(f"{ep_label}${real_url}")

                if not ep_entries:
                    continue

                # 線路名稱優先順序：Vue tables > DOM line_names > 線路 N (qname) > 片源 N
                first_qname = (
                    str(ep_list[0].get("qname") or "").strip()
                    if isinstance(ep_list[0], dict)
                    else ""
                )
                if line_idx < len(vue_tables) and vue_tables[line_idx]:
                    line_label = vue_tables[line_idx]
                elif line_idx in line_names:
                    line_label = line_names[line_idx]
                elif first_qname:
                    line_label = f"線路 {line_idx + 1} ({first_qname})"
                else:
                    line_label = f"片源 {line_idx + 1}"

                count = seen_labels.get(line_label, 0) + 1
                seen_labels[line_label] = count
                if count > 1:
                    line_label = f"{line_label} #{count}"

                play_from_list.append(line_label)
                play_url_list.append("#".join(ep_entries))

            if not play_from_list:
                play_from_list.append("MVFFM")
                play_url_list.append(f"正片${vod_url}")

            vod = {
                "vod_id": vod_url,
                "vod_name": vod_name,
                "vod_pic": vod_pic,
                "type_name": "",
                "vod_year": "",
                "vod_area": "",
                "vod_remarks": " | ".join(remarks_parts),
                "vod_actor": "",
                "vod_director": "",
                "vod_content": "\n".join(content_parts),
                "vod_play_from": "$$$".join(play_from_list),
                "vod_play_url": "$$$".join(play_url_list),
            }
            return {"list": [vod]}
        except Exception as e:
            print(f"[mvffm detailContent error]: {e}")
            return {"list": []}

    def searchContent(self, key, quick, pg="1"):
        videos = []
        page = int(pg) if str(pg).isdigit() else 1
        try:
            search_url = f"{self.host}/?s={quote(key)}" if page == 1 else f"{self.host}/page/{page}/?s={quote(key)}"
            _, soup = self._get_html_and_soup(search_url, referer=self.home_url)
            videos = self._parse_video_cards(soup)
        except Exception as e:
            print(f"[mvffm searchContent error]: {e}")
        return {"list": videos, "page": page}

    def playerContent(self, flag, id, vipFlags):
        play_url = self._decode_mvffm_url(id) if id else ""
        headers = {
            "Referer": self.host,
            "Origin": self.host,
            "User-Agent": self.headers["User-Agent"],
        }

        if re.search(r"\.(m3u8|mp4)(\?|$)", play_url, re.IGNORECASE):
            return {
                "parse": 0,
                "playUrl": "",
                "url": play_url,
                "header": json.dumps(headers),
            }

        return {
            "parse": 1,
            "playUrl": "",
            "url": play_url or id,
            "header": json.dumps(headers),
        }

    def localProxy(self, param):
        return None

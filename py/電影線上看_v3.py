# coding=utf-8
#!/usr/bin/python
import base64
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
import sys
from urllib.parse import parse_qsl, quote, unquote, urljoin, urlparse

from bs4 import BeautifulSoup
import requests

sys.path.append("..")
from base.spider import Spider


class Spider(Spider):
    VALID_FILTER_KEYS = ("genres", "region", "dtyear", "orderby")
    QUERY_KEYS = ("genres", "region", "dtyear", "cats", "orderby", "tvtype")
    MEDIA_EXT_RE = re.compile(r"\.(m3u8|mp4|flv|mkv)(\?|$)", re.IGNORECASE)
    VIDEOURLS_PATTERNS = (
        re.compile(r"videourls\s*[:=]\s*(\[[\s\S]*?\])\s*[;,]", re.DOTALL),
        re.compile(r"videourls\s*[:=]\s*(\[\s*\{[\s\S]*?\}\s*\])", re.DOTALL),
    )
    TITLE_RE = re.compile(r'title\s*:\s*"([^"]+)"')
    PRVIMG_RE = re.compile(r"prvimg\s*:\s*['\"]([^'\"]+)['\"]")

    def __init__(self):
        super(Spider, self).__init__()
        self.host = "https://www.mvffm.net"
        self.home_url = f"{self.host}/home/"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Referer": self.home_url,
        }
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": self.headers["User-Agent"]})
        adapter = requests.adapters.HTTPAdapter(pool_connections=10, pool_maxsize=10)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def init(self, extend=""):
        pass

    def _get_html_and_soup(self, url, referer=None):
        headers = {"Referer": referer or self.home_url}
        resp = self.session.get(url, headers=headers, timeout=12)
        resp.raise_for_status()
        if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
            resp.encoding = resp.apparent_encoding or "utf-8"
        html_text = resp.text
        return html_text, BeautifulSoup(html_text, "html.parser")

    def _is_valid_cat_url(self, href):
        if not href:
            return False
        full = urljoin(self.host, href)
        blocked = ("infshorts.net", "mvffm.com", "/suggestion")
        if any(b in full for b in blocked):
            return False
        parsed = urlparse(full)
        return parsed.netloc.endswith("mvffm.net")

    @staticmethod
    def _extract_filter_value(href, param_key):
        if not href:
            return ""
        parsed = urlparse(href)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True):
            if k == param_key:
                return v
        return ""

    def _parse_filter_ul(self, ul, key, include_default=False):
        values = []
        seen = set()
        if include_default:
            values.append({"n": "預設", "v": ""})
            seen.add("")

        for a in ul.select("li > a"):
            name = a.get_text(strip=True)
            if not name:
                continue
            val = self._extract_filter_value(a.get("href", ""), key)
            if val in seen:
                continue
            seen.add(val)
            values.append({"n": name, "v": val})
        return values

    def _parse_filters_from_soup(self, soup):
        """動態解析類型、地區、年份與排序（orderby）篩選列"""
        field_map = (
            ("genres", "類型"),
            ("region", "地區"),
            ("dtyear", "年份"),
        )
        filter_list = []

        for key, label in field_map:
            ul = soup.select_one(f"ul.filter.{key}")
            if not ul:
                continue
            values = self._parse_filter_ul(ul, key)
            if values:
                filter_list.append({"key": key, "name": label, "value": values})

        sort_ul = next(
            (
                ul
                for ul in soup.select("ul.filter")
                if (span := ul.find("span")) and "排序" in span.get_text(strip=True)
            ),
            None,
        )
        if sort_ul:
            sort_values = self._parse_filter_ul(sort_ul, "orderby", include_default=True)
            if len(sort_values) > 1:
                filter_list.append({"key": "orderby", "name": "排序", "value": sort_values})

        return filter_list

    @staticmethod
    def _extract_poster_pic(card, link, host):
        img = card.find("img")
        vod_name = ""
        vod_pic = ""

        if img:
            vod_name = (img.get("alt") or "").strip()
            vod_pic = (img.get("data-lazy-src") or img.get("src") or "").strip()
            if vod_pic.startswith("data:"):
                ns_img = card.select_one("noscript img[src]")
                if ns_img:
                    vod_pic = ns_img["src"].strip()

        if not vod_name:
            vod_name = (link.get("title") or "").strip()

        pic_url = urljoin(host, vod_pic) if vod_pic and not vod_pic.startswith("data:") else ""
        return vod_name, pic_url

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

            vod_name, vod_pic = self._extract_poster_pic(card, link, self.host)
            if not vod_name:
                continue

            remarks_parts = [
                el.get_text(strip=True)
                for sel in ("div.rating", "div.featu")
                if (el := card.select_one(sel)) and el.get_text(strip=True)
            ]

            seen_ids.add(vod_id)
            videos.append({
                "vod_id": vod_id,
                "vod_name": vod_name,
                "vod_pic": vod_pic,
                "vod_remarks": " | ".join(remarks_parts),
            })

        return videos

    def _build_category_url(self, tid, page, ext_dict):
        """組合分類網址、篩選與排序 query 參數及頁碼"""
        parsed = urlparse(tid)
        query_items = dict(parse_qsl(parsed.query, keep_blank_values=True))

        for k in self.QUERY_KEYS:
            query_items.setdefault(k, "")

        if isinstance(ext_dict, dict):
            for k in self.VALID_FILTER_KEYS:
                if k in ext_dict:
                    query_items[k] = str(ext_dict[k] or "")

        base_path = parsed.path or "/"
        if page > 1:
            base_path = f"{base_path.rstrip('/')}/page/{page}/"

        parts = [
            k if v == "" else f"{quote(str(k))}={quote(str(v))}"
            for k, v in query_items.items()
        ]
        query_str = "&".join(parts)
        scheme = parsed.scheme or "https"
        netloc = parsed.netloc or urlparse(self.host).netloc
        return f"{scheme}://{netloc}{base_path}" + (f"?{query_str}" if query_str else "")

    @staticmethod
    def _decode_mvffm_url(raw_str):
        """還原 videourls 中的 url（Base64 + URL decode，含 padding 與 URL-safe 容錯）"""
        if not raw_str:
            return ""
        s = str(raw_str).strip()
        try:
            padded = s + "=" * (-len(s) % 4)
            decoded_b64 = base64.b64decode(padded, altchars=b"-_").decode("utf-8", errors="ignore")
            if decoded_b64:
                return unquote(decoded_b64).strip()
        except Exception:
            pass
        return unquote(s).strip()

    def _extract_videourls_from_html(self, html_text):
        """從詳情頁內嵌 script 擷取 videourls（支援物件陣列或巢狀陣列）"""
        for pat in self.VIDEOURLS_PATTERNS:
            m = pat.search(html_text)
            if not m:
                continue
            raw = m.group(1).strip()
            for candidate in (raw, re.sub(r",\s*([\]}])", r"\1", raw)):
                try:
                    data = json.loads(candidate)
                    if isinstance(data, list) and data:
                        return data
                except Exception:
                    continue
        return []

    @staticmethod
    def _parse_ext_dict(filter_arg, extend_arg):
        candidate = extend_arg if extend_arg else filter_arg
        if isinstance(candidate, dict):
            return candidate
        if isinstance(candidate, str) and candidate.strip():
            try:
                parsed = json.loads(candidate)
                return parsed if isinstance(parsed, dict) else {}
            except Exception:
                return {}
        return {}

    @staticmethod
    def _safe_int(val, default=1):
        try:
            n = int(str(val).strip())
            return n if n > 0 else default
        except Exception:
            return default

    def _fetch_category_filters(self, tid, fallback):
        try:
            _, cat_soup = self._get_html_and_soup(tid, referer=self.home_url)
            return tid, self._parse_filters_from_soup(cat_soup) or fallback
        except Exception:
            return tid, fallback

    def _parse_series_tabs_and_counts(self, soup):
        """解析 idTabs 線路名稱與 div.sourcelist 集數標籤"""
        line_names = {}
        ep_labels_by_source = {}

        tab_links = soup.select("div.single_tabs ul.smenu.idTabs li a")
        if tab_links:
            for idx, a in enumerate(tab_links):
                font_el = a.find("font")
                tag_text = font_el.get_text(strip=True) if font_el else ""
                if font_el:
                    font_el.decompose()
                base_title = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                if not base_title:
                    base_title = f"片源 {idx + 1}"
                line_names[idx] = f"{base_title} ({tag_text})" if tag_text else base_title
        else:
            for li in soup.select("ul#playeroptionsul li.dooplay_player_option"):
                idx_attr = li.get("data-idx")
                if idx_attr is not None and str(idx_attr).isdigit():
                    idx_num = int(idx_attr)
                    t_el = li.select_one("span.title")
                    r_el = li.select_one("span.tuijian")
                    base_title = t_el.get_text(strip=True) if t_el else f"線路{idx_num + 1}"
                    tag_text = r_el.get_text(strip=True) if r_el else ""
                    line_names[idx_num] = f"{base_title} ({tag_text})" if tag_text else base_title

        for idx, sl in enumerate(soup.select("div.jujilist div.sourcelist")):
            ep_labels_by_source[idx] = [
                a.get_text(strip=True) or f"第{i + 1}集"
                for i, a in enumerate(sl.select("div.jujiepisodios a"))
            ]

        return line_names, ep_labels_by_source

    def _build_grouped_episodes(self, html_text, soup, vod_url):
        """依 videourls（物件陣列或二維陣列）與 DOM 結構組裝線路/集數"""
        line_names, ep_labels_by_source = self._parse_series_tabs_and_counts(soup)
        grouped_episodes = defaultdict(list)
        v_items = self._extract_videourls_from_html(html_text)

        # Case A：二維陣列 videourls[source_idx][ep_idx]
        if v_items and all(isinstance(row, list) for row in v_items):
            for src_idx, ep_list in enumerate(v_items):
                label = line_names.get(src_idx, f"片源 {src_idx + 1}")
                dom_labels = ep_labels_by_source.get(src_idx, [])
                for ep_idx, raw_item in enumerate(ep_list):
                    raw_url = raw_item.get("url", "") if isinstance(raw_item, dict) else raw_item
                    real_url = self._decode_mvffm_url(raw_url)
                    if not real_url:
                        continue
                    ep_label = (
                        dom_labels[ep_idx]
                        if ep_idx < len(dom_labels)
                        else (f"第{ep_idx + 1}集" if len(ep_list) > 1 else "正片")
                    )
                    grouped_episodes[label].append(f"{ep_label}${real_url}")
            if grouped_episodes:
                return grouped_episodes

        # Case B：物件陣列 videourls = [{"source": ..., "ep": ..., "url": ...}, ...]
        for idx, item in enumerate(v_items):
            if not isinstance(item, dict):
                continue
            try:
                src_idx_int = int(item.get("source", idx))
            except Exception:
                src_idx_int = idx

            real_url = self._decode_mvffm_url(item.get("url", ""))
            if not real_url:
                continue

            qname = (item.get("qname") or "").strip()
            label = (
                line_names.get(src_idx_int)
                or (f"{qname}源{src_idx_int + 1}" if qname else f"片源 {src_idx_int + 1}")
            )

            ep_raw = item.get("ep", 0)
            try:
                ep_num = int(ep_raw)
            except Exception:
                ep_num = 0

            dom_labels = ep_labels_by_source.get(src_idx_int, [])
            if 0 <= ep_num < len(dom_labels):
                ep_label = dom_labels[ep_num]
            else:
                ep_label = f"第{ep_num + 1}集" if ep_num > 0 else "正片"
            grouped_episodes[label].append(f"{ep_label}${real_url}")

        if grouped_episodes:
            return grouped_episodes

        # Case C：DOM 集數 fallback（ul.episodios / div.episodes / data-* / iframe）
        for sel in ("ul.episodios li", "div.episodes ul li"):
            items = soup.select(sel)
            if not items:
                continue
            for idx, el in enumerate(items):
                link = el.find("a", href=True)
                href = urljoin(self.host, link["href"].strip()) if link else ""
                data_post = el.get("data-post") or (link.get("data-post") if link else "")
                data_nume = el.get("data-nume") or (link.get("data-nume") if link else "")
                data_type = el.get("data-type") or (link.get("data-type") if link else "")

                title_el = el.select_one(".episodiotitle a, .title, span.title") or link or el
                ep_name = re.sub(r"\s+", " ", title_el.get_text(" ", strip=True)).strip() or f"第{idx + 1}集"

                if data_post and data_nume:
                    play_token = f"ajax::{data_post}::{data_nume}::{data_type or 'tv'}"
                elif href and href != vod_url:
                    play_token = href
                else:
                    continue
                grouped_episodes["MVFFM劇集"].append(f"{ep_name}${play_token}")
            if grouped_episodes:
                return grouped_episodes

        # Case D：有線路與集數標籤但無靜態 URL，改用頁內占位符交由嗅探/解析
        if line_names and ep_labels_by_source:
            for src_idx, ep_labels in ep_labels_by_source.items():
                label = line_names.get(src_idx, f"片源 {src_idx + 1}")
                for ep_idx, ep_name in enumerate(ep_labels):
                    grouped_episodes[label].append(f"{ep_name}${vod_url}#src={src_idx}&ep={ep_idx}")
            if grouped_episodes:
                return grouped_episodes

        # Case E：iframe fallback
        iframes = []
        for idx, iframe in enumerate(soup.select("div#playcontainer iframe[src], div.pframe iframe[src], iframe[src]")):
            src = (iframe.get("src") or "").strip()
            if not src or src.startswith("about:blank"):
                continue
            full_src = urljoin(self.host, src)
            if full_src not in iframes:
                iframes.append(full_src)
                grouped_episodes["MVFFM內嵌"].append(f"第{idx + 1}集${full_src}")

        return grouped_episodes

    def homeContent(self, filter):
        result = {"class": [], "filters": {}, "list": []}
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
                    if not href or name in ("首頁", "Home") or not self._is_valid_cat_url(href):
                        continue
                    result["class"].append({
                        "type_id": urljoin(self.host, href),
                        "type_name": name,
                    })

            default_filters = self._parse_filters_from_soup(soup)
            target_tids = [
                cat["type_id"]
                for cat in result["class"]
                if "/movies/" in cat["type_id"] or "/drama/" in cat["type_id"]
            ]

            if target_tids:
                with ThreadPoolExecutor(max_workers=min(6, len(target_tids))) as pool:
                    futures = [
                        pool.submit(self._fetch_category_filters, tid, default_filters)
                        for tid in target_tids
                    ]
                    for fut in as_completed(futures):
                        tid, flt = fut.result()
                        if flt:
                            result["filters"][tid] = flt

            result["list"] = self._parse_video_cards(soup, limit=24)
        except Exception as e:
            print(f"[mvffm homeContent error]: {e}")
        return result

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        videos = []
        page = self._safe_int(pg, default=1)
        ext_dict = self._parse_ext_dict(filter, extend)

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
        if not ids:
            return {"list": []}
        vod_url = ids[0]

        try:
            html_text, soup = self._get_html_and_soup(vod_url, referer=self.home_url)

            # 1. 片名
            m_title = self.TITLE_RE.search(html_text)
            vod_name = m_title.group(1).strip() if m_title else ""
            if not vod_name:
                title_el = soup.select_one("div.data h1, h1")
                vod_name = title_el.get_text(strip=True) if title_el else "未知片名"

            # 2. 海報
            vod_pic = ""
            m_prv = self.PRVIMG_RE.search(html_text)
            if m_prv:
                vod_pic = urljoin(self.host, m_prv.group(1).strip())
            if not vod_pic:
                poster_img = soup.select_one("div.poster img, div#dt_galery img")
                if poster_img:
                    pic_c = (poster_img.get("data-lazy-src") or poster_img.get("src") or "").strip()
                    if pic_c and not pic_c.startswith("data:"):
                        vod_pic = urljoin(self.host, pic_c)

            # 3. 簡介、別名與評分
            content_parts = []
            remarks_parts = []
            desc_el = soup.select_one(
                "div#info div[itemprop='description'] p, div#info div.wp-content p"
            )
            if desc_el and desc_el.get_text(strip=True):
                content_parts.append(desc_el.get_text(strip=True))

            for cf in soup.select("div#info div.custom_fields"):
                label_el = cf.select_one("b.variante")
                val_el = cf.select_one("span.valor")
                if not label_el or not val_el:
                    continue
                label = label_el.get_text(strip=True)
                val = val_el.get_text(" ", strip=True)
                if not val:
                    continue
                if "評分" in label:
                    strong_el = val_el.find("strong")
                    score = strong_el.get_text(strip=True) if strong_el else val
                    remarks_parts.append(f"TMDB {score}")
                elif "別名" in label:
                    content_parts.append(f"別名：{val}")

            # 4 & 5. 線路與集數解析
            grouped_episodes = self._build_grouped_episodes(html_text, soup, vod_url)
            if grouped_episodes:
                play_from_list = list(grouped_episodes.keys())
                play_url_list = ["#".join(eps) for eps in grouped_episodes.values()]
            else:
                play_from_list = ["MVFFM"]
                play_url_list = [f"正片${vod_url}"]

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
        page = self._safe_int(pg, default=1)
        try:
            q = quote(str(key))
            search_url = (
                f"{self.host}/?s={q}" if page == 1 else f"{self.host}/page/{page}/?s={q}"
            )
            _, soup = self._get_html_and_soup(search_url, referer=self.home_url)
            videos = self._parse_video_cards(soup)
        except Exception as e:
            print(f"[mvffm searchContent error]: {e}")
        return {"list": videos, "page": page}

    def playerContent(self, flag, id, vipFlags):
        headers = {
            "Referer": self.host,
            "Origin": self.host,
            "User-Agent": self.headers["User-Agent"],
        }

        if isinstance(id, str) and id.startswith("ajax::"):
            _, post_id, nume, dtype = (id.split("::") + ["", "", "", ""])[:4]
            try:
                resp = self.session.post(
                    f"{self.host}/wp-admin/admin-ajax.php",
                    data={
                        "action": "doo_player_ajax",
                        "post": post_id,
                        "nume": nume,
                        "type": dtype,
                    },
                    headers={**headers, "X-Requested-With": "XMLHttpRequest"},
                    timeout=12,
                )
                data = resp.json()
                embed_url = data.get("embed_url") or ""
                if embed_url:
                    return {
                        "parse": 1,
                        "playUrl": "",
                        "url": embed_url,
                        "header": json.dumps(headers),
                    }
            except Exception as e:
                print(f"[mvffm ajax player error]: {e}")

        play_url = self._decode_mvffm_url(id) if id else ""
        is_direct = bool(play_url and self.MEDIA_EXT_RE.search(play_url))
        return {
            "parse": 0 if is_direct else 1,
            "playUrl": "",
            "url": play_url or id,
            "header": json.dumps(headers),
        }

    def localProxy(self, param):
        return None

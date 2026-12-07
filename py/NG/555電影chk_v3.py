# coding=utf-8
#!/usr/bin/python
import base64
import json
import re
import sys
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse
from lxml import etree
import requests
import urllib3

# 關閉忽略 SSL 憑證時的警告訊息
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):

    def __init__(self):
        self.host = "https://5kp10.vip"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,zh-TW;q=0.8,en;q=0.7",
            "Referer": f"{self.host}/",
        }

    def getName(self):
        return "555电影"

    def init(self, extend=""):
        if extend and extend.startswith("http"):
            self.host = extend.rstrip("/")
            self.headers["Referer"] = f"{self.host}/"

    def homeContent(self, filter):
        fallback_classes = [
            {'type_name': '电影', 'type_id': '1'},
            {'type_name': '电视剧', 'type_id': '2'},
            {'type_name': '动漫', 'type_id': '3'},
            {'type_name': '综艺', 'type_id': '4'},
        ]
        default_sort = [{
            "key": "by",
            "name": "排序",
            "value": [
                {"n": "默认", "v": ""},
                {"n": "按时间", "v": "time"},
                {"n": "按人气", "v": "hit"},
                {"n": "按评分", "v": "score"},
            ],
        }]

        classes = []
        seen_ids = set()
        filters = {}

        try:
            rsp = self.fetch(f"{self.host}/", headers=self.headers)
            root = self.parse_html(rsp.content)
            if root is not None:
                a_nodes = root.xpath(
                    "//a[contains(@class,'links') and (contains(@href,'/vodtype/') or contains(@href,'/vodshow/') or contains(@href,'vod-type-id-'))]"
                    "|//a[contains(@href,'/vodtype/') or contains(@href,'/vodshow/') or contains(@href,'vod-type-id-')]"
                )
                for a in a_nodes:
                    href = self.get_first(a.xpath("./@href")).strip()
                    name = (
                        self.get_first(a.xpath("./@title")).strip()
                        or "".join(a.xpath(".//span//text()")).strip()
                        or "".join(a.xpath(".//text()")).strip()
                    )
                    if not name or name in ("首页", "全部", "更多", "片库") or len(name) > 10:
                        continue
                    m = re.search(r'(?:/vodtype/|/vodshow/|vod-type-id-)(\d+)', href)
                    if m:
                        cid = m.group(1)
                        if cid not in seen_ids:
                            seen_ids.add(cid)
                            classes.append({'type_name': name, 'type_id': cid})

            if not classes:
                classes = fallback_classes

            for c in classes[:20]:
                cid = c['type_id']
                c_filters = self._extract_page_filters(cid)
                filters[cid] = c_filters if c_filters else default_sort

        except Exception:
            classes = fallback_classes
            filters = {c['type_id']: default_sort for c in classes}

        return {'class': classes, 'filters': filters}

    def _extract_page_filters(self, cid):
        """從 /vodshow/{cid}-----------.html 解析類型/地區/年份/語言與排序"""
        candidate_urls = [
            f"{self.host}/vodshow/{cid}-----------.html",
            f"{self.host}/vodtype/{cid}-1.html",
            f"{self.host}/vod-type-id-{cid}-pg-1.html",
        ]
        key_map = {
            "类型": "class",
            "剧情": "class",
            "分类": "class",
            "地区": "area",
            "年份": "year",
            "年代": "year",
            "语言": "lang",
            "排序": "by",
        }

        for url in candidate_urls:
            try:
                rsp = self.fetch(url, headers=self.headers)
                root = self.parse_html(rsp.content)
                if root is None:
                    continue

                rows = root.xpath(
                    "//ul[contains(@class,'stui-screen__list')]"
                    "|//div[contains(@class,'screen')]//ul"
                    "|//div[contains(@class,'filter')]//ul"
                    "|//dl[contains(@class,'filter') or contains(@class,'筛选')]"
                )
                parsed_filters = []
                used_keys = set()

                for row in rows:
                    label = "".join(
                        row.xpath(".//span[contains(@class,'text-muted')]/text()|.//dt/text()|.//li[1]//text()")
                    ).strip().rstrip("：:")
                    f_key = None
                    for k_cn, k_en in key_map.items():
                        if k_cn in label:
                            f_key = k_en
                            break

                    if not f_key:
                        sample_href = self.get_first(row.xpath(".//a[contains(@href,'/vodshow/')]/@href"))
                        parts = sample_href.replace(".html", "").split("/vodshow/")[-1].split("-")
                        if len(parts) >= 4 and parts[3]:
                            f_key = "class"

                    if not f_key or f_key in used_keys:
                        continue

                    values = []
                    seen_v = set()
                    for a in row.xpath(".//a"):
                        txt = (
                            self.get_first(a.xpath("./@title")).strip()
                            or "".join(a.xpath(".//text()")).strip()
                        )
                        if not txt or len(txt) > 12:
                            continue

                        if txt in ("全部", "不限", "默认"):
                            val = ""
                        elif f_key == "by":
                            if "时间" in txt:
                                val = "time"
                            elif "人气" in txt or "热门" in txt:
                                val = "hit"
                            elif "评分" in txt:
                                val = "score"
                            else:
                                val = txt
                        else:
                            href = self.get_first(a.xpath("./@href"))
                            m = re.search(r"/vodshow/([^.]+)\.html", href)
                            if m:
                                segs = m.group(1).split("-")
                                idx_map = {"area": 1, "by": 2, "class": 3, "lang": 4, "year": 10}
                                seg_idx = idx_map.get(f_key)
                                if seg_idx is not None and len(segs) > seg_idx and segs[seg_idx]:
                                    val = unquote(segs[seg_idx])
                                else:
                                    val = txt
                            else:
                                val = txt

                        if val not in seen_v:
                            seen_v.add(val)
                            values.append({"n": txt, "v": val})

                    if values:
                        used_keys.add(f_key)
                        parsed_filters.append({
                            "key": f_key,
                            "name": label or key_map.get(f_key, f_key),
                            "value": values,
                        })

                if parsed_filters:
                    return parsed_filters
            except Exception:
                continue

        return []

    def homeVideoContent(self):
        try:
            rsp = self.fetch(f"{self.host}/", headers=self.headers)
            root = self.parse_html(rsp.content)
            if root is None:
                return {'list': []}
            return {'list': self.extract_cards_with_fallback(root)}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        ext = extend or {}
        v_area = quote(str(ext.get("area", "")))
        v_by = quote(str(ext.get("by", "")))
        v_class = quote(str(ext.get("class", "")))
        v_lang = quote(str(ext.get("lang", "")))
        v_year = quote(str(ext.get("year", "")))

        candidate_urls = [
            f"{self.host}/vodshow/{tid}-{v_area}-{v_by}-{v_class}-{v_lang}---{pg}---{v_year}.html",
            f"{self.host}/vodtype/{tid}-{pg}.html",
            f"{self.host}/vod-type-id-{tid}-pg-{pg}.html",
            f"{self.host}/list/{tid}_{pg}.html",
            f"{self.host}/type/{tid}-{pg}.html",
        ]

        for url in candidate_urls:
            try:
                rsp = self.fetch(url, headers=self.headers)
                if getattr(rsp, "status_code", 0) >= 400:
                    continue
                root = self.parse_html(rsp.content)
                if root is None:
                    continue

                videos = self.extract_cards_with_fallback(root)
                if videos:
                    page_numbers = []
                    for link in root.xpath("//ul[contains(@class,'stui-page')]//a/@href|//div[contains(@class,'page')]//a/@href"):
                        m = re.search(r'(?:pg-|_|-)(\d+)(?:---)?\.html', link)
                        if m:
                            page_numbers.append(int(m.group(1)))
                    total_page = max(page_numbers) if page_numbers else 999

                    return {
                        'list': videos,
                        'page': int(pg),
                        'pagecount': total_page,
                        'limit': len(videos),
                        'total': total_page * len(videos),
                    }
            except Exception:
                continue

        return {'list': [], 'page': int(pg), 'pagecount': 1, 'limit': 90, 'total': 0}

    def detailContent(self, array):
        try:
            tid = array[0]
            url = urljoin(self.host, tid)
            rsp = self.fetch(url, headers=self.headers)
            root = self.parse_html(rsp.content)
            if root is None:
                return {'list': []}

            detail_node = (
                root.xpath("//div[contains(@class,'stui-content__detail')]")
                or root.xpath("//div[@class='stui-player__detail']")
                or root.xpath("//div[contains(@class,'detail')]")
            )
            pic = title = area = director = actor = year = desc = ""

            if detail_node:
                node = detail_node[0]
                pic = self.get_first(
                    root.xpath("//meta[@property='og:image']/@content")
                    or node.xpath(".//img/@data-original")
                    or node.xpath(".//img/@src")
                )
                if pic:
                    pic = urljoin(self.host, pic)

                title = self.get_first(node.xpath(".//h1//text()")).strip()
                if not title:
                    page_title = self.get_first(root.xpath("//title/text()"))
                    m = re.search(r"《(.*?)》", page_title)
                    title = m.group(1) if m else page_title.split("-")[0].strip()

                area = self.get_first(root.xpath("//meta[@property='og:video:area']/@content"))
                director = self.get_first(root.xpath("//meta[@property='og:video:director']/@content"))
                actor = self.get_first(root.xpath("//meta[@property='og:video:actor']/@content"))
                year_info = self.get_first(root.xpath("//p[contains(@class,'data')]//text()[contains(.,'年份')]"))
                ym = re.search(r"(\d{4})", year_info)
                year = ym.group(1) if ym else ""
                desc = self.get_first(root.xpath("//meta[@property='og:description']/@content"))

            playFrom, playUrl = [], []
            for tab in root.xpath("//ul[contains(@class,'nav-tabs')]/li"):
                tab_name = self.get_first(tab.xpath(".//a/text()")).strip()
                tab_id = self.get_first(tab.xpath(".//a/@href")).replace("#", "").strip()

                if tab_name and tab_id:
                    play_list = root.xpath(
                        f"//div[@id='{tab_id}']//ul[contains(@class,'stui-content__playlist')]//a"
                    )
                    if play_list:
                        episodes = []
                        for ep in play_list:
                            ep_name = self.get_first(ep.xpath("./text()")).strip() or "播放"
                            ep_url = self.get_first(ep.xpath("./@href")).strip()
                            if ep_url:
                                episodes.append(f"{ep_name}${ep_url}")
                        if episodes:
                            playFrom.append(tab_name)
                            playUrl.append("#".join(episodes))

            if not playFrom:
                playlists = root.xpath("//ul[contains(@class,'stui-content__playlist')]|//ul[contains(@class,'playlist')]")
                for idx, pl in enumerate(playlists, start=1):
                    episodes = []
                    for ep in pl.xpath(".//a"):
                        ep_name = self.get_first(ep.xpath("./text()")).strip() or "播放"
                        ep_url = self.get_first(ep.xpath("./@href")).strip()
                        if ep_url:
                            episodes.append(f"{ep_name}${ep_url}")
                    if episodes:
                        playFrom.append(f"线路{idx}")
                        playUrl.append("#".join(episodes))

            vod = {
                "vod_id": tid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_year": year,
                "vod_area": area,
                "vod_actor": actor,
                "vod_director": director,
                "vod_content": desc,
            }

            if playFrom and playUrl:
                vod['vod_play_from'] = "$$$".join(playFrom)
                vod['vod_play_url'] = "$$$".join(playUrl)

            return {'list': [vod]}
        except Exception:
            return {'list': []}

    def searchContent(self, key, quick, page='1'):
        try:
            url = f"{self.host}/search.php"
            post_data = {'searchword': key}
            headers = {
                **self.headers,
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Origin": self.host,
            }
            rsp = self.post(url, data=post_data, headers=headers)
            root = self.parse_html(rsp.content)
            videos = self.extract_cards_with_fallback(root) if root is not None else []

            if not videos:
                for get_url in [
                    f"{self.host}/vodsearch/{quote(key)}----------{page}---.html",
                    f"{self.host}/vod-search-pg-{page}-wd-{quote(key)}.html",
                ]:
                    rsp_get = self.fetch(get_url, headers=self.headers)
                    root_get = self.parse_html(rsp_get.content)
                    if root_get is not None:
                        videos = self.extract_cards_with_fallback(root_get)
                        if videos:
                            break

            return {'list': videos}
        except Exception:
            return {'list': []}

    def playerContent(self, flag, id, vipFlags):
        play_page_url = urljoin(self.host, id)
        page_headers = {
            "User-Agent": self.headers["User-Agent"],
            "Referer": play_page_url,
        }
        media_headers = {
            "User-Agent": self.headers["User-Agent"],
        }

        try:
            rsp = self.fetch(play_page_url, headers=page_headers)
            _, raw_html = self.parse_html(rsp.content, return_content=True)

            candidates = []

            # 1. 優先解析 var player_aaaa = {...};
            m_aaaa = re.search(r'var\s+player_aaaa\s*=\s*(\{.*?\})\s*;', raw_html, re.DOTALL)
            if m_aaaa:
                try:
                    pdata = json.loads(m_aaaa.group(1))
                    stream_url = str(pdata.get("url", "")).strip()
                    enc = str(pdata.get("encrypt", "0"))
                    if enc == "1":
                        stream_url = unquote(stream_url)
                    elif enc == "2":
                        stream_url = unquote(base64.b64decode(stream_url).decode("utf-8", errors="ignore"))
                    if stream_url and stream_url not in candidates:
                        candidates.append(stream_url)
                except Exception:
                    pass

            # 2. 擷取 <native-hls-video> / <video> / <source> 上的 src
            for tag_src in re.findall(
                r'<(?:native-hls-video|video|source)[^>]*\ssrc=[\'"]([^\'"]+)[\'"]',
                raw_html,
                re.IGNORECASE,
            ):
                u = unquote(tag_src.replace(r"\/", "/")).strip()
                if u and u not in candidates:
                    candidates.append(u)

            # 3. 補充掃描頁面、JS 與 iframe 中的候選串流
            self._collect_streams_in_text(raw_html, candidates)

            ignore_js = ("jquery", "bootstrap", "stui", "swiper", "layer", "lazyload", "tj", "tongji")
            script_srcs = re.findall(r'<script[^>]*src=[\'"]([^\'"]+\.js[^\'"]*)[\'"]', raw_html, re.IGNORECASE)
            for src in script_srcs:
                if any(k in src.lower() for k in ignore_js):
                    continue
                try:
                    js_rsp = self.fetch(urljoin(play_page_url, src), headers=page_headers)
                    self._collect_streams_in_text(js_rsp.content.decode('utf-8', errors='replace'), candidates)
                except Exception:
                    continue

            for iframe_src in re.findall(r'<iframe[^>]*src=[\'"]([^\'"]+)[\'"]', raw_html, re.IGNORECASE):
                self._collect_streams_in_text(iframe_src, candidates)
                try:
                    iframe_rsp = self.fetch(urljoin(play_page_url, iframe_src), headers=page_headers)
                    self._collect_streams_in_text(iframe_rsp.text, candidates)
                except Exception:
                    continue

            # 4. 優先檢查 m3u8 是否可達，可達則走 localProxy
            for stream_url in candidates:
                if ".m3u8" in stream_url.lower():
                    if self._check_m3u8_reachable(stream_url, play_page_url):
                        proxy_url = (
                            f"{self.getProxyUrl()}&url={quote(stream_url, safe='')}"
                            f"&ref={quote(play_page_url, safe='')}"
                        )
                        return {"parse": 0, "playUrl": "", "url": proxy_url, "header": media_headers}

            # 5. 若有抓到串流網址但本地探測未通過，仍交由播放器直連或代理
            for stream_url in candidates:
                if self.isVideoFormat(stream_url):
                    return {"parse": 0, "playUrl": "", "url": stream_url, "header": media_headers}

            return {"parse": 1, "playUrl": "", "url": play_page_url, "header": page_headers}

        except Exception:
            return {"parse": 1, "playUrl": "", "url": play_page_url, "header": page_headers}

    def localProxy(self, param):
        """本地代理：支援自動繞過系統代理、多 Referer 策略與真實錯誤透傳"""
        target_url = unquote(param.get("url", ""))
        ref_url = unquote(param.get("ref", ""))
        if not target_url:
            return [404, "text/plain", b"Missing url"]

        parsed_target = urlparse(target_url)
        target_origin = f"{parsed_target.scheme}://{parsed_target.netloc}/"

        header_candidates = [
            {"User-Agent": self.headers["User-Agent"]},
            {"User-Agent": self.headers["User-Agent"], "Referer": target_origin, "Origin": target_origin.rstrip("/")},
        ]
        if ref_url:
            header_candidates.append({"User-Agent": self.headers["User-Agent"], "Referer": ref_url})

        proxy_modes = [None, {"http": None, "https": None}]

        rsp = None
        last_status = "無回應"
        last_snippet = ""

        for p_mode in proxy_modes:
            for h in header_candidates:
                try:
                    r = requests.get(
                        target_url,
                        headers=h,
                        proxies=p_mode,
                        verify=False,
                        timeout=10,
                        allow_redirects=True,
                    )
                    last_status = f"HTTP {r.status_code}"
                    last_snippet = r.text[:120].replace("\n", " ")

                    if r.status_code == 200 and len(r.content) > 0:
                        if ".m3u8" in target_url:
                            if "#EXTM3U" in r.text:
                                rsp = r
                                break
                        else:
                            rsp = r
                            break
                except Exception as e:
                    last_status = f"連線異常: {type(e).__name__}"
                    last_snippet = str(e)[:100]
                    continue
            if rsp is not None:
                break

        if rsp is None:
            err_msg = f"[{last_status}] URL: {target_url} | Body: {last_snippet}"
            return [502, "text/plain", err_msg.encode("utf-8")]

        final_base_url = rsp.url
        content_type = rsp.headers.get("Content-Type", "application/vnd.apple.mpegurl")

        if ".m3u8" in target_url or "mpegurl" in content_type.lower() or rsp.text.lstrip().startswith("#EXTM3U"):
            lines = []
            for line in rsp.text.splitlines():
                stripped = line.strip()
                if not stripped:
                    lines.append(line)
                elif stripped.startswith("#"):
                    if 'URI="' in stripped:
                        def _replace_uri(m):
                            full_key_url = urljoin(final_base_url, m.group(1))
                            proxied_key = (
                                f"{self.getProxyUrl()}&url={quote(full_key_url, safe='')}"
                                f"&ref={quote(ref_url, safe='')}"
                            )
                            return f'URI="{proxied_key}"'
                        stripped = re.sub(r'URI="([^"]+)"', _replace_uri, stripped)
                    lines.append(stripped)
                else:
                    abs_url = urljoin(final_base_url, stripped)
                    lines.append(
                        f"{self.getProxyUrl()}&url={quote(abs_url, safe='')}"
                        f"&ref={quote(ref_url, safe='')}"
                    )

            body = "\n".join(lines).encode("utf-8")
            return [200, "application/vnd.apple.mpegurl", body]

        return [rsp.status_code, content_type, rsp.content]

    def _check_m3u8_reachable(self, target_url, ref_url):
        """快速檢查目標 m3u8 是否能正常回傳 #EXTM3U"""
        parsed = urlparse(target_url)
        origin = f"{parsed.scheme}://{parsed.netloc}/"
        headers_list = [
            {"User-Agent": self.headers["User-Agent"]},
            {"User-Agent": self.headers["User-Agent"], "Referer": origin},
            {"User-Agent": self.headers["User-Agent"], "Referer": ref_url},
        ]
        for p_mode in [None, {"http": None, "https": None}]:
            for h in headers_list:
                try:
                    r = requests.get(target_url, headers=h, proxies=p_mode, verify=False, timeout=6)
                    if r.status_code == 200 and "#EXTM3U" in r.text:
                        return True
                except Exception:
                    continue
        return False

    def _collect_streams_in_text(self, text, candidates):
        """將文本中所有解碼後的 m3u8 / mp4 網址依序加入 candidates 列表（去重）"""
        if not text:
            return

        for unesc_match in re.findall(r'unescape\([\'"]([^\'"]+)[\'"]\)', text):
            self._collect_streams_in_text(unquote(unesc_match), candidates)

        for b64_match in re.findall(r'atob\([\'"]([A-Za-z0-9+/=]+)[\'"]\)', text):
            try:
                decoded = base64.b64decode(b64_match).decode('utf-8', errors='ignore')
                self._collect_streams_in_text(decoded, candidates)
            except Exception:
                pass

        cleaned = unquote(text.replace(r"\/", "/"))

        for ali_match in re.finditer(r'/player/aliplayer\.html\?[^"\'\s<>]+', cleaned):
            qs = parse_qs(urlparse(ali_match.group(0)).query)
            if "url" in qs and qs["url"][0]:
                u = unquote(qs["url"][0]).strip()
                if u not in candidates:
                    candidates.append(u)

        for m in re.finditer(r'https?://[^\s"\'<>\\$#]+\.(?:m3u8|mp4)(?:\?[^\s"\'<>\\$#]*)?', cleaned, re.IGNORECASE):
            u = m.group(0).strip()
            if "aliplayer.html" not in u and u not in candidates:
                candidates.append(u)

    # ================= 片卡解析與輔助工具 =================

# ================= 片卡解析與輔助工具 =================

    def extract_cards_with_fallback(self, root):
        xpath_rules = [
            "//a[contains(@class,'stui-vodlist__thumb')]",
            "//a[contains(@class,'vodlist__thumb')]",
            "//a[contains(@class,'module-item-pic') or contains(@class,'vod-item') or contains(@class,'card')]",
            "//a[contains(@href,'/voddetail/') or contains(@href,'vod-detail-id-') or contains(@href,'/vodplay/') or contains(@href,'/vod/')]",
        ]
        for rule in xpath_rules:
            nodes = root.xpath(rule)
            if nodes:
                videos = self.parse_vod_list(nodes)
                if videos:
                    return videos

        # 最後保底：掃描所有帶有影片詳情/播放路徑的連結
        fallback_nodes = root.xpath(
            "//a[contains(@href,'vod') and not(contains(@href,'vodshow')) and not(contains(@href,'vodtype')) and not(contains(@href,'vodsearch'))]"
        )
        if fallback_nodes:
            return self.parse_vod_list(fallback_nodes)

        return []

    def parse_vod_list(self, a_nodes):
        videos = []
        seen = set()

        for a in a_nodes:
            try:
                href = self.get_first(a.xpath("./@href")).strip()
                if not href or href in seen or href.startswith(("javascript", "#")):
                    continue
                if any(k in href for k in ("/vodshow/", "/vodtype/", "/vodsearch/", "vod-type-id-")):
                    continue

                # 往上取一層或兩層父節點，方便抓同張卡片內的標題、海報與備註
                parent = a.getparent()
                grandparent = parent.getparent() if parent is not None else None
                scopes = [s for s in (a, parent, grandparent) if s is not None]

                title = ""
                for sc in scopes:
                    title = (
                        self.get_first(sc.xpath(".//@title")).strip()
                        or self.get_first(sc.xpath(".//img/@alt")).strip()
                        or self.get_first(sc.xpath(".//*[contains(@class,'title') or contains(@class,'name')]//text()")).strip()
                        or self.get_first(sc.xpath(".//span[contains(@class,'pic-text')]/text()")).strip()
                    )
                    if title:
                        break

                if not title:
                    title = "".join(a.xpath(".//text()")).strip()
                if not title or len(title) > 80:
                    continue

                pic = ""
                for sc in scopes:
                    style = self.get_first(sc.xpath(".//@style"))
                    if style:
                        bg_match = re.search(r"background(?:-image)?\s*:\s*url\(['\"]?(.*?)['\"]?\)", style)
                        if bg_match:
                            pic = bg_match.group(1).strip()
                            break

                    pic = (
                        self.get_first(sc.xpath(".//@data-original")).strip()
                        or self.get_first(sc.xpath(".//@data-src")).strip()
                        or self.get_first(sc.xpath(".//img/@data-original")).strip()
                        or self.get_first(sc.xpath(".//img/@data-src")).strip()
                        or self.get_first(sc.xpath(".//img/@src")).strip()
                    )
                    if pic:
                        break

                if pic:
                    pic = urljoin(self.host, pic)

                remark = ""
                for sc in scopes:
                    remark = (
                        self.get_first(sc.xpath(".//span[contains(@class,'pic-text') or contains(@class,'remark') or contains(@class,'note')]//text()")).strip()
                    )
                    if remark and remark != title:
                        break
                    remark = ""

                seen.add(href)
                videos.append({
                    "vod_id": href,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_remarks": remark,
                })
            except Exception:
                continue

        return videos

    def parse_html(self, content, return_content=False):
        if isinstance(content, str):
            html_content = content
        else:
            html_content = None
            for encoding in ['utf-8', 'gbk', 'gb2312', 'iso-8859-1']:
                try:
                    html_content = content.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            if html_content is None:
                html_content = content.decode('utf-8', errors='replace')

        html_content = self.clean_html(html_content)
        root = etree.HTML(html_content)
        return (root, html_content) if return_content else root

    def get_first(self, array, default=""):
        return array[0] if array else default

    def clean_html(self, html_content):
        return re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', html_content)

    def isVideoFormat(self, url):
        return any(fmt in url for fmt in ['.m3u8', '.mp4', '.avi', '.mkv', '.flv', '.webm'])

    def manualVideoCheck(self):
        return True

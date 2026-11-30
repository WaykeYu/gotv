# -*- coding: utf-8 -*-

import re
import sys
import json
import time
import random
from urllib.parse import quote, unquote, urljoin, urlparse
from pyquery import PyQuery as pq

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):
    def init(self, extend=""):
        """初始化配置"""
        self.host = "https://www.mtyy1.com"
        self.source_map = {
            "NBY": "高清NB源",
            "1080zyk": "超清YZ源",
            "ffm3u8": "极速FF源",
            "lzm3u8": "稳定LZ源",
            "yzzy": "YZ源",
        }
        self.ua_list = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Linux; Android 11; MI 11 Build/RKQ1.201022.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/92.0.4515.159 Mobile Safari/537.36 TVBox/1.0",
        ]
        self.headers = {
            "User-Agent": self.ua_list[3],
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Connection": "keep-alive",
            "Referer": self.host,
        }
        # 預設最小延遲，避免批次檢測過慢
        self.delay_range = (0.1, 0.4)

    def getName(self):
        return "麦田影院"

    def isVideoFormat(self, url):
        """判断是否为直接播放格式"""
        if not url:
            return False
        path = urlparse(url.lower()).path
        return path.endswith((".mp4", ".m3u8", ".flv", ".avi", ".mov", ".rmvb"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def fix_encoding(self, text):
        """编码与控制字符清理"""
        if not text:
            return ""
        try:
            if isinstance(text, bytes):
                try:
                    text = text.decode("utf-8")
                except UnicodeDecodeError:
                    text = text.decode("gbk", errors="ignore")

            if "\\u" in text:
                try:
                    text = text.encode("utf-8").decode("unicode_escape")
                except Exception:
                    pass

            garbled_replace = {
                "\u00e4\u00b8\u00ad": "中",
                "\u00e6\u0096\u0087": "文",
                "\u00e5\u00bd\u00b1": "影",
                "\u00e8\u00a7\u0086": "视",
                "\u00e9\u00a2\u0091": "频",
                "\u00c3\u00a4": "ä",
                "\u00c3\u00b6": "ö",
            }
            for garbled, correct in garbled_replace.items():
                text = text.replace(garbled, correct)

            return re.sub(r"[\x00-\x1f\x7f]", "", text).strip()
        except Exception as e:
            self.log(f"编码修复异常: {e}")
            return str(text).strip()

    def fetch_page(self, url, delay=None, **kwargs):
        """统一网络请求封装"""
        wait = delay if delay is not None else self.delay_range
        if wait and wait[1] > 0:
            time.sleep(random.uniform(*wait))

        headers = self.headers.copy()
        headers["User-Agent"] = random.choice(self.ua_list)
        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))

        response = self.fetch(url, headers=headers, timeout=15, allow_redirects=True, **kwargs)
        response.encoding = "utf-8"
        if response.status_code != 200 or len(response.text) < 500:
            raise RuntimeError(f"状态码异常 ({response.status_code}) 或内容过短 ({len(response.text)})")
        return response

    def getpq(self, text):
        """安全的 PyQuery 解析"""
        if not text:
            return pq("")
        try:
            return pq(text)
        except Exception as e:
            self.log(f"PyQuery 解析失败，尝试清理字符: {e}")
            clean_text = re.sub(r"[^\x20-\x7e\u4e00-\u9fff]", "", text)
            return pq(clean_text) if clean_text else pq("")

    def _parse_vod_items(self, doc, container_selectors):
        """通用影片卡片解析方法"""
        videos = []
        seen_ids = set()

        for selector in container_selectors:
            items = doc(selector)
            if items.length == 0:
                continue

            for box in items.items():
                link = box.find("a.public-list-exp").first() or box.find('a[href*="/voddetail/"]').first()
                if not link:
                    continue

                vod_href = link.attr("href") or ""
                id_match = re.search(r"/voddetail/(\d+)\.html", vod_href)
                if not id_match:
                    continue

                vod_id = id_match.group(1)
                if vod_id in seen_ids:
                    continue
                seen_ids.add(vod_id)

                img = box.find("img").first()
                vod_title = self.fix_encoding(
                    link.attr("title")
                    or box.find(".time-title, .vod-name, .title").first().text()
                    or link.text()
                    or img.attr("alt")
                    or ""
                )
                if not vod_title:
                    continue

                raw_pic = img.attr("data-src") or img.attr("src") or ""
                vod_pic = urljoin(self.host, raw_pic) if raw_pic else ""

                remark_text = box.find(".public-prt, .episode, .public-list-prb, .remark").first().text()
                if not remark_text:
                    m = re.search(r"第\d+[集期]|更新至\d+[集期]?|完结|HD|超清", box.text())
                    remark_text = m.group() if m else ""

                videos.append({
                    "vod_id": vod_id,
                    "vod_name": vod_title,
                    "vod_pic": vod_pic,
                    "vod_year": "",
                    "vod_remarks": self.fix_encoding(remark_text),
                })

            if videos:
                break

        return videos

    def homeContent(self, filter):
        """获取首页分类与推荐列表"""
        try:
            response = self.fetch_page(self.host)
            doc = self.getpq(response.text)

            classes = []
            seen_cate = set()
            for item in doc('div.head-nav a[href*="/vodtype/"], .this-wap a[href*="/vodtype/"]').items():
                cate_text = self.fix_encoding(item.text())
                cate_href = item.attr("href") or ""
                id_match = re.search(r"/vodtype/(\d+)\.html", cate_href)
                if not cate_text or not id_match:
                    continue
                cate_id = id_match.group(1)
                if cate_id not in seen_cate:
                    seen_cate.add(cate_id)
                    classes.append({"type_name": cate_text, "type_id": cate_id})

            videos = self._parse_vod_items(
                doc, [".public-list-box.public-pic-b", ".wap-diy-vod-a .public-list-box"]
            )
            return {"class": classes, "list": videos}
        except Exception as e:
            self.log(f"获取首页内容出错: {e}")
            return {"class": [], "list": []}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        """获取分类列表"""
        try:
            url = f"{self.host}/vodtype/{tid}.html" if int(pg) <= 1 else f"{self.host}/vodtype/{tid}-{pg}.html"
            response = self.fetch_page(url)
            doc = self.getpq(response.text)

            videos = self._parse_vod_items(doc, [".public-list-box.public-pic-b", ".public-list-box"])
            return {
                "list": videos,
                "page": int(pg),
                "pagecount": 9999,
                "limit": 80,
                "total": 999999,
            }
        except Exception as e:
            self.log(f"获取分类内容出错: {e}")
            return {"list": [], "page": int(pg), "pagecount": 1, "limit": 80, "total": 0}

    def detailContent(self, ids):
        """获取影片详情及多线路播放列表"""
        if not ids:
            return {"list": []}
        vod_id = ids[0]

        try:
            detail_url = f"{self.host}/voddetail/{vod_id}.html"
            doc = self.getpq(self.fetch_page(detail_url).text)

            details_text = doc(".player-details").text()
            year_match = re.search(r"\b(19|20)\d{2}\b", details_text)
            vod_year = year_match.group() if year_match else ""

            vod_data_el = doc(".vod_data")
            vod_info = {
                "vod_id": vod_id,
                "vod_name": self.fix_encoding(doc("h1.player-title-link").text()),
                "vod_pic": urljoin(
                    self.host,
                    doc(".role-card img").attr("data-src") or doc(".role-card img").attr("src") or "",
                ),
                "vod_year": vod_year,
                "vod_remarks": self.fix_encoding(doc(".co3").text() or ""),
                "vod_actor": self.fix_encoding(vod_data_el.attr("vod_actor") if vod_data_el else ""),
                "vod_director": self.fix_encoding(vod_data_el.attr("vod_director") if vod_data_el else ""),
                "vod_content": self.fix_encoding(doc(".card-text").text()),
                "vod_play_from": "",
                "vod_play_url": "",
            }

            play_link = doc(".anthology-list-play a:first").attr("href")
            play_page_url = urljoin(self.host, play_link) if play_link else f"{self.host}/vodplay/{vod_id}-1-1.html"
            play_doc = self.getpq(self.fetch_page(play_page_url).text)

            all_sources_data = {}
            episode_boxes = play_doc(".anthology-list-box")

            for idx, tab in enumerate(play_doc("a.vod-playerUrl[data-form]").items()):
                data_form = tab.attr("data-form") or ""
                raw_name = self.fix_encoding(tab.text().replace("", ""))
                display_name = self.source_map.get(data_form, raw_name or f"线路{idx + 1}")

                episodes = []
                for ep in episode_boxes.eq(idx).find("a").items():
                    ep_title = self.fix_encoding(ep.text())
                    ep_href = ep.attr("href")
                    if ep_title and ep_href:
                        full_href = urljoin(self.host, ep_href)
                        sep = "&" if "?" in full_href else "?"
                        episodes.append(f"{ep_title}${full_href}{sep}source={data_form}")

                if episodes:
                    all_sources_data[display_name] = "#".join(episodes)

            # 优先置顶 超清YZ源
            final_from, final_url = [], []
            priority_source = "超清YZ源"
            if priority_source in all_sources_data:
                final_from.append(priority_source)
                final_url.append(all_sources_data.pop(priority_source))

            for src_name, src_urls in all_sources_data.items():
                final_from.append(src_name)
                final_url.append(src_urls)

            if not final_from:
                default_ep = play_doc(".anthology-list-play a:first").attr("href")
                if default_ep:
                    final_from.append("默认源")
                    final_url.append(f"正片${urljoin(self.host, default_ep)}")

            vod_info["vod_play_from"] = "$$$".join(final_from)
            vod_info["vod_play_url"] = "$$$".join(final_url)
            return {"list": [vod_info]}
        except Exception as e:
            self.log(f"获取视频详情出错: {e}")
            return {"list": []}

    def searchContent(self, key, quick, pg="1"):
        """搜索内容（含验证码切换UA重试与正则兜底）"""
        result = {"list": [], "page": int(pg)}
        encoded_key = quote(key)
        search_url = f"{self.host}/vodsearch/-------------.html?wd={encoded_key}"
        if int(pg) > 1:
            search_url += f"&page={pg}"

        search_selectors = [
            ".public-list-box",
            ".public-pic-b",
            ".public-list-div",
            ".vod-item",
            ".search-result-item",
        ]

        # 尝试多组 UA 以绕过频率/验证码限制
        for attempt, ua in enumerate(self.ua_list):
            try:
                delay = (0.3, 0.8) if attempt == 0 else (1.5, 3.0)
                response = self.fetch_page(search_url, delay=delay, headers={"User-Agent": ua})
                html_content = response.text

                if (response.url and "captcha" in response.url.lower()) or "验证码" in html_content or "captcha" in html_content.lower():
                    self.log(f"搜索触发验证码 (尝试 {attempt + 1}/{len(self.ua_list)})，切换 UA 重试...")
                    continue

                doc = self.getpq(html_content)
                videos = self._parse_vod_items(doc, search_selectors)
                if not videos:
                    videos = self._regex_fallback_search(html_content)

                result["list"] = videos
                self.log(f"搜索 '{key}' 找到 {len(videos)} 个结果")
                return result
            except Exception as e:
                self.log(f"搜索尝试 {attempt + 1} 失败: {e}")

        return result

    def _regex_fallback_search(self, html_content):
        """DOM 解析无结果时的正则兜底"""
        videos = []
        seen_ids = set()
        for href, content in re.findall(r'<a\s+href="(/voddetail/(\d+)\.html)"[^>]*>(.*?)</a>', html_content, re.DOTALL):
            vod_id = href.split("/")[-1].split(".")[0]
            if vod_id in seen_ids:
                continue
            seen_ids.add(vod_id)

            title_m = (
                re.search(r'<img[^>]*alt="([^"]+)"', content)
                or re.search(r'title="([^"]+)"', content)
                or re.search(r">([^<]+)<", content)
            )
            vod_title = self.fix_encoding(title_m.group(1)) if title_m else ""
            if not vod_title:
                continue

            img_m = re.search(r'<img[^>]*(?:data-src|src)="([^"]+)"', content)
            vod_pic = urljoin(self.host, img_m.group(1)) if img_m else ""

            videos.append({
                "vod_id": vod_id,
                "vod_name": vod_title,
                "vod_pic": vod_pic,
                "vod_year": "",
                "vod_remarks": "",
            })
        return videos

    def playerContent(self, flag, id, vipFlags):
        """解析播放器直链地址"""
        play_page_url = urljoin(self.host, id)
        if not play_page_url.startswith(("http://", "https://")):
            self.log(f"无效播放地址: {id}")
            return {"parse": 1, "url": "", "header": self.headers}

        try:
            html_content = self.fetch_page(play_page_url).text

            # 完整提取 player_aaaa JSON 块（避免内部嵌套大括号截断）
            player_match = re.search(r"var\s+player_aaaa\s*=\s*(\{.*?\})\s*(?:;|</script>)", html_content, re.DOTALL)
            if not player_match:
                self.log("未找到 player_aaaa 配置，回退嗅探模式")
                return {"parse": 1, "url": play_page_url, "header": self.headers}

            raw_json = re.sub(r",\s*([}\]])", r"\1", player_match.group(1))
            player_data = json.loads(raw_json)

            main_url = unquote(player_data.get("url", "").strip())
            backup_url = unquote(player_data.get("url_next", "").strip())
            target_url = main_url if self.isVideoFormat(main_url) else (backup_url if self.isVideoFormat(backup_url) else "")

            if target_url:
                return {
                    "parse": 0,
                    "url": target_url,
                    "header": {
                        "User-Agent": self.ua_list[0],
                        "Referer": play_page_url,
                        "Origin": self.host,
                    },
                }

            self.log("未提取到直链格式，回退嗅探模式")
            return {"parse": 1, "url": play_page_url, "header": self.headers}
        except Exception as e:
            self.log(f"播放地址解析异常: {e}")
            return {"parse": 1, "url": play_page_url, "header": self.headers}

    def localProxy(self, param):
        pass

# -*- coding: utf-8 -*-

import sys
import urllib.parse
import re
from lxml import etree

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):
    def __init__(self):
        super().__init__()
        self.base_url = "https://jptt.tv"

    def getName(self):
        return "禁片天堂"

    def init(self, extend):
        if extend and isinstance(extend, str) and extend.strip().startswith("http"):
            self.base_url = extend.strip().rstrip("/")

    def _normalize_url(self, raw_url, base_url=None):
        if not raw_url:
            return ""
        ref_base = (base_url or self.base_url).rstrip("/")
        url = raw_url.strip().replace("\\/", "/")
        if url.startswith("//"):
            return "https:" + url
        if url.startswith("http://") or url.startswith("https://"):
            return url
        if not url.startswith("/"):
            url = "/" + url
        return ref_base + url

    def _build_play_headers(self, play_url, page_url=None):
        ref_page = page_url or (self.base_url + "/")
        parsed_page = urllib.parse.urlparse(ref_page)
        referer = f"{parsed_page.scheme}://{parsed_page.netloc}/" if parsed_page.netloc else (self.base_url + "/")
        origin = f"{parsed_page.scheme}://{parsed_page.netloc}" if parsed_page.netloc else self.base_url

        parsed_play = urllib.parse.urlparse(play_url or "")
        if parsed_play.netloc:
            referer = f"{parsed_play.scheme}://{parsed_play.netloc}/"
            origin = f"{parsed_play.scheme}://{parsed_play.netloc}"

        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": referer,
            "Origin": origin,
        }

    def _parse_video_list(self, html, page_base_url=None):
        vodList = []
        if not html:
            return vodList
        root = etree.HTML(html)
        if root is None:
            return vodList

        videos = root.xpath('//div[contains(@class,"oneVideo")]')
        for video in videos:
            try:
                name_elements = video.xpath('.//h3/text()')
                if not name_elements or not name_elements[0].strip():
                    continue
                name = name_elements[0].strip()

                img_elements = video.xpath('.//img/@src | .//img/@data-src | .//img/@data-original')
                img = self._normalize_url(img_elements[0], page_base_url) if img_elements else ""

                desc_elements = video.xpath('.//p[contains(@class,"p_duration")]/text()')
                desc = desc_elements[0].strip() if desc_elements else ""

                link_elements = video.xpath('.//a/@href')
                if not link_elements or not link_elements[0].strip():
                    continue
                link = link_elements[0].strip()

                vodList.append({
                    "vod_name": name,
                    "vod_pic": img,
                    "vod_remarks": desc,
                    "vod_id": link,
                })
            except Exception as e:
                print(f"[video item parse error]: {e}")
                continue
        return vodList

    def homeContent(self, filter):
        cateManual = {
            "中文": "278",
            "巨乳": "15",
            "熟女": "95",
            "騎乘位": "74",
            "口交": "34",
            "癡女": "75",
            "潮吹": "32",
            "企劃片": "84",
            "美尻": "156",
            "打手槍": "98",
            "戲劇、連續劇": "58",
            "制服": "19",
            "美腿": "157",
            "舔鮑": "122",
            "美乳": "166",
            "搭訕": "12",
            "妄想族": "184",
            "第一人稱視點": "167",
            "媽媽系": "193",
            "人妻・主婦": "26",
            "羞辱": "163",
            "女教師": "131",
            "淫語": "151",
            "肉感": "136",
            "愛美臀": "111",
            "背後位": "178",
            "調教": "395",
            "處男": "23",
            "護士": "283",
            "修長": "147",
            "露內褲": "169",
            "絲襪": "115",
            "愛巨乳": "200",
            "眼鏡": "290",
            "超乳": "211",
            "顏面騎乘": "263",
            "惡作劇": "145",
            "義母": "144",
            "淫亂・過激系": "63",
            "愛美腿": "11",
            "爆乳": "483",
            "女上司": "137",
            "正太": "415",
            "穿衣幹砲": "179",
            "緊身皮衣": "304",
            "學園": "421",
            "空姐": "132",
            "粉絲感謝祭": "190",
            "背面騎乗位": "646",
            "秘書": "363",
            "女主播": "106",
            "反向搭訕": "305",
            "健身教練": "233",
            "部下・同僚": "150",
            "舞蹈": "130",
            "緊身衣激凸": "321",
            "3D影片": "508",
            "早洩": "403",
        }
        result = {"class": [{"type_name": k, "type_id": v} for k, v in cateManual.items()]}
        return result

    def homeVideoContent(self):
        return {}

    def categoryContent(self, tid, pg, filter, extend):
        page_num = int(pg) if str(pg).isdigit() else 1
        url = f"{self.base_url}/tag_list?tid={tid}&idx={page_num}"
        try:
            rsp = self.fetch(url)
            html = rsp.text if rsp and getattr(rsp, "text", None) else ""
            final_url = getattr(rsp, "url", "") or url
            if final_url:
                parsed = urllib.parse.urlparse(final_url)
                if parsed.scheme and parsed.netloc:
                    self.base_url = f"{parsed.scheme}://{parsed.netloc}"

            vodList = self._parse_video_list(html, final_url)
            return {
                "list": vodList,
                "page": page_num,
                "pagecount": 9999,
                "limit": len(vodList) if vodList else 90,
                "total": 999999,
            }
        except Exception as e:
            print(f"[categoryContent fetch error]: {e}")
            return {
                "list": [],
                "page": page_num,
                "pagecount": 0,
                "limit": 0,
                "total": 0,
            }

    def detailContent(self, array):
        if not array:
            return {"list": []}
        tid = array[0]
        url = self._normalize_url(tid)
        try:
            rsp = self.fetch(url)
            html = rsp.text if rsp and getattr(rsp, "text", None) else ""
            final_url = getattr(rsp, "url", "") or url
            root = etree.HTML(html) if html else None

            title = "未知標題"
            pic = ""
            desc = title

            if root is not None:
                title_elements = root.xpath('//h1[@class="h1_title"]/text()')
                if title_elements and title_elements[0].strip():
                    title = title_elements[0].strip()

                pic_elements = root.xpath('//video/@poster | //video/@data-poster')
                if pic_elements and pic_elements[0].strip():
                    pic = self._normalize_url(pic_elements[0], final_url)

                desc_elements = root.xpath('//div[contains(@class,"info_original")]//p/text()')
                if desc_elements and desc_elements[0].strip():
                    desc = desc_elements[0].strip()
                else:
                    desc = title

            play_url = self.extractVideoUrl(html, base_url=final_url)

            vod = {
                "vod_id": tid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_content": desc,
                "vod_play_from": "注意身体",
                "vod_play_url": f"多看少打卡${play_url}" if play_url else "",
            }
            return {"list": [vod]}
        except Exception as e:
            print(f"[detailContent error]: {e}")
            return {"list": []}

    def extractVideoUrl(self, html, base_url=None):
        if not html:
            return ""
        ref_base = base_url or self.base_url
        try:
            root = etree.HTML(html)
            if root is not None:
                source_urls = root.xpath('//source/@src | //source/@data-src')
                for candidate in source_urls:
                    if candidate and ".m3u8" in candidate:
                        return self._normalize_url(candidate, ref_base)

            attr_patterns = [
                r'<source[^>]+(?:data-src|src)=["\']([^"\']+\.m3u8[^"\']*)["\']',
                r'(?:data-src|src)\s*[:=]\s*["\']([^"\']+\.m3u8[^"\']*)["\']',
                r'(?:url|file)\s*[:=]\s*["\']([^"\']+\.m3u8[^"\']*)["\']',
            ]
            for pattern in attr_patterns:
                match = re.search(pattern, html, re.IGNORECASE)
                if match:
                    return self._normalize_url(match.group(1), ref_base)

            hls_patterns = [
                r'(?:https?:)?//[^"\'\s<>]+?\.m3u8[^"\'\s<>]*',
                r'/hlsredirect/[^"\'\s<>]+?\.m3u8[^"\'\s<>]*',
            ]
            for pattern in hls_patterns:
                matches = re.findall(pattern, html, re.IGNORECASE)
                for match in matches:
                    if ".m3u8" in match:
                        return self._normalize_url(match, ref_base)

        except Exception as e:
            print(f"[extractVideoUrl error]: {e}")

        return ""

    def searchContent(self, key, quick, pg="1"):
        page_num = int(pg) if str(pg).isdigit() else 1
        kw = urllib.parse.quote(str(key))
        url = f"{self.base_url}/search?kw={kw}" if page_num <= 1 else f"{self.base_url}/search?kw={kw}&idx={page_num}"
        try:
            rsp = self.fetch(url)
            html = rsp.text if rsp and getattr(rsp, "text", None) else ""
            final_url = getattr(rsp, "url", "") or url
            vodList = self._parse_video_list(html, final_url)
            return {
                "list": vodList,
                "page": page_num,
                "pagecount": 9999,
                "limit": len(vodList) if vodList else 90,
                "total": 999999,
            }
        except Exception as e:
            print(f"[searchContent fetch error]: {e}")
            return {
                "list": [],
                "page": page_num,
                "pagecount": 0,
                "limit": 0,
                "total": 0,
            }

    def playerContent(self, flag, id, vipFlags):
        result = {}
        try:
            if id and ".m3u8" in id:
                play_url = self._normalize_url(id)
                page_url = play_url
            else:
                page_url = self._normalize_url(id)
                rsp = self.fetch(page_url)
                html = rsp.text if rsp and getattr(rsp, "text", None) else ""
                final_url = getattr(rsp, "url", "") or page_url
                play_url = self.extractVideoUrl(html, base_url=final_url)
                page_url = final_url

            result["parse"] = 0
            result["playUrl"] = ""
            result["url"] = play_url
            result["header"] = self._build_play_headers(play_url, page_url)
        except Exception as e:
            print(f"[playerContent error]: {e}")
            result["parse"] = 0
            result["playUrl"] = ""
            result["url"] = ""
            result["header"] = self._build_play_headers("", self.base_url + "/")
        return result

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def localProxy(self, param):
        pass

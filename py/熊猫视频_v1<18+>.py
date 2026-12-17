# coding=utf-8
# !/usr/bin/python
import sys
import requests
from bs4 import BeautifulSoup
import re
from base.spider import Spider
import json

sys.path.append('..')
xurl = "https://www.88xff.com/home.html"
headerx = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.87 Safari/537.36'
}


class Spider(Spider):
    global xurl
    global headerx

    def getName(self):
        return "首页"

    def init(self, extend):
        pass

    def isVideoFormat(self, url):
        pass

    def manualVideoCheck(self):
        pass

    def homeContent(self, filter):
        data = {"name": "John", "age": 31, "city": "New York"}
        res = requests.post('https://spiderscloudcn2.51111666.com/getDataInit', headers=headerx, json=data)
        res.encoding = "utf-8"
        json_dict = json.loads(res.text)
        menu0ListMap = json_dict["data"]["menu0ListMap"]
        result = {}
        result['class'] = []
        for item in menu0ListMap:
            if item['typeName'] == "传媒" or item['typeName'] == "视频" or item['typeName'] == "电影":
                for item1 in item['menu2List']:
                    result['class'].append({'type_id': item1['typeId2'], 'type_name': item1['typeName2']})

        return result

    def homeVideoContent(self):
        videos = []
        try:
            data = {
                "command": "WEB_GET_INFO",
                "pageNumber": 1,
                "RecordsPage": 20,
                "typeId": "24",
                "typeMid": "1",
                "languageType": "CN",
                "content": ""
            }
            res = requests.post('https://spiderscloudcn2.51111666.com/forward', headers=headerx, json=data)
            res.encoding = "utf-8"
            json_dict = json.loads(res.text)
            menu0ListMap = json_dict["data"]["resultList"]
            for item in menu0ListMap:
                name1 = item['vod_name'].replace("yy8ycom", "")
                pattern = r'(.*?)-(.*?)-\d+\s+'
                name = re.sub(pattern, '', name1)
                id = item['id']
                pic = item['vod_pic']
                id2 = item['vod_server_id']

                video = {
                    "vod_id": str(id) + '#' + str(id2),
                    "vod_name": name,
                    "vod_pic": pic,
                    "vod_remarks": ''
                }
                videos.append(video)
            result = {'list': videos}
            return result
        except:
            pass

    def categoryContent(self, cid, pg, filter, ext):
        result = {}
        videos = []
        if not pg:
            pg = 1

        try:
            data = {
                "command": "WEB_GET_INFO",
                "pageNumber": pg,
                "RecordsPage": 20,
                "typeId": cid,
                "typeMid": "1",
                "languageType": "CN",
                "content": ""
            }
            res = requests.post('https://spiderscloudcn2.51111666.com/forward', headers=headerx, json=data)
            res.encoding = "utf-8"
            json_dict = json.loads(res.text)
            menu0ListMap = json_dict["data"]["resultList"]
            for item in menu0ListMap:
                name1 = item['vod_name'].replace("yy8ycom", "")
                pattern = r'(.*?)-(.*?)-\d+\s+'
                name = re.sub(pattern, '', name1)
                id = item['id']
                pic = item['vod_pic']
                id2 = item['vod_server_id']

                video = {
                    "vod_id": str(id) + '#' + str(id2),
                    "vod_name": name,
                    "vod_pic": pic,
                    "vod_remarks": ''
                }
                videos.append(video)
        except:
            pass

        result['list'] = videos
        result['page'] = pg
        result['pagecount'] = 9999
        result['limit'] = 90
        result['total'] = 999999
        return result

    def _build_play_url(self, ep_name, raw_url):
        """规范单条播放地址格式：集数$播放链接"""
        if not raw_url:
            return ""
        if "$" in raw_url:
            return raw_url
        return f"{ep_name}${raw_url}"

    def detailContent(self, ids):
        data2 = {"name": "John", "age": 31, "city": "New York"}
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.87 Safari/537.36',
            'Content-Type': 'application/json'
        }
        res1 = requests.post('https://spiderscloudcn2.51111666.com/getDataInit', headers=headers, json=data2)
        js1 = json.loads(res1.text)

        did = ids[0]
        cid, svid = did.split("#")
        videos = []
        result = {}
        data = {
            "command": "WEB_GET_INFO_DETAIL",
            "type_Mid": "1",
            "id": cid,
            "languageType": "CN"
        }
        res = requests.post('https://spiderscloudcn2.51111666.com/forward', headers=headerx, json=data)
        res.encoding = "utf-8"

        json_dict = json.loads(res.text)
        detail = json_dict.get('data', {}).get("result", {})
        vod_url = detail.get("vod_url", "")
        link_map = js1.get('data', {}).get('macVodLinkMap', {})

        play_from_list = []
        play_url_list = []

        # 1. 主线路（原 LINK_2）
        if svid and str(svid) in link_map:
            srv_info = link_map[str(svid)]
            if srv_info.get('LINK_2'):
                play_from_list.append("直链播放")
                play_url_list.append(self._build_play_url("正片", srv_info['LINK_2'] + vod_url))

            # 2. 若同一 server 下还有 LINK_1，则增加为备用线路 1
            if srv_info.get('LINK_1'):
                play_from_list.append("备用线路1")
                play_url_list.append(self._build_play_url("正片", srv_info['LINK_1'] + vod_url))

            # 3. 若还有 LINK_3，则增加为备用线路 2
            if srv_info.get('LINK_3'):
                play_from_list.append("备用线路2")
                play_url_list.append(self._build_play_url("正片", srv_info['LINK_3'] + vod_url))

        # 4. 原始 vod_url 兜底线路（若本身是完整链接或需要单独尝试）
        if vod_url:
            play_from_list.append("原始地址")
            play_url_list.append(self._build_play_url("正片", vod_url))

        # 如果没有任何有效源，给一个空占位避免结构缺失
        if not play_from_list:
            play_from_list.append("直链播放")
            play_url_list.append("")

        videos.append({
            "vod_id": did,
            "vod_name": detail.get("vod_name", ""),
            "vod_pic": detail.get("vod_pic", ""),
            "type_name": "ぃぅおか🍬 คิดถึง",
            "vod_year": "",
            "vod_area": "",
            "vod_remarks": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": "",
            "vod_play_from": "$$$".join(play_from_list),
            "vod_play_url": "$$$".join(play_url_list)
        })

        result['list'] = videos
        return result

    def playerContent(self, flag, id, vipFlags):
        result = {}
        result["parse"] = 0
        result["playUrl"] = ''
        result["url"] = id
        result["header"] = headerx
        return result

    def searchContentPage(self, key, quick, page):
        result = {}
        videos = []
        if not page:
            page = 1

        data = {
            "command": "WEB_GET_INFO",
            "pageNumber": page,
            "RecordsPage": 20,
            "typeId": "0",
            "typeMid": "1",
            "languageType": "CN",
            "content": key,
            "type": "1"
        }
        res = requests.post('https://spiderscloudcn2.51111666.com/forward', headers=headerx, json=data)
        res.encoding = "utf-8"
        json_dict = json.loads(res.text)
        menu0ListMap = json_dict["data"]["resultList"]
        for item in menu0ListMap:
            name = item['vod_name'].replace("yy8ycom", "")
            id = item['id']
            pic = item['vod_pic']
            id2 = item['vod_server_id']

            video = {
                "vod_id": str(id) + '#' + str(id2),
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": ''
            }
            videos.append(video)

        result['list'] = videos
        result['page'] = page
        result['pagecount'] = 9999
        result['limit'] = 90
        result['total'] = 999999
        return result

    def searchContent(self, key, quick):
        return self.searchContentPage(key, quick, '1')

    def localProxy(self, params):
        if params['type'] == "m3u8":
            return self.proxyM3u8(params)
        elif params['type'] == "media":
            return self.proxyMedia(params)
        elif params['type'] == "ts":
            return self.proxyTs(params)
        return None

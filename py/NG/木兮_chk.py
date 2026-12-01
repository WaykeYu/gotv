# -*- coding: utf-8 -*-
# by @嗷呜 (Refactored)
import base64
import hashlib
import hmac
import json
import random
import secrets
import string
import sys
import time
import uuid
from pprint import pprint
from typing import Any, Dict, List, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.Hash import MD5
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):
    HOST = 'https://film.symx.club'
    STATIC_BASE = 'https://static.geetest.com/'
    VERIFY_HOST = 'https://gcaptcha4.geetest.com'
    FILTER_URL = 'http://mytv6688.xyz/pyplugin/木兮筛选.json'
    SOLVE_API = 'http://mytv6688.xyz/aowuapp'

    RSA_N = (
        "c1e3934d1614465b33053e7f48ee4ec87b14b95ef88947713d25eecbff7e74c7"
        "977d02dc1d9451f79dd5d1c10c29acb6a9b4d6fb7d0a0279b6719e1772565f09"
        "af627715919221aef91899cae08c0d686d748b20a3603be2318ca6bc2b597065"
        "92a9219d0bf05c9f65023a21d2330807252ae0066d59ceefa5f2748ea80bab81"
    )
    RSA_E = 65537
    DEFAULT_TIMEOUT = 10

    def __init__(self):
        super().__init__()
        self.session: Optional[requests.Session] = None
        self.client_id: str = ''
        self.token: str = ''
        # 預先建構 RSA 加密器，避免每次請求重複運算
        pub_key = RSA.construct((int(self.RSA_N, 16), self.RSA_E))
        self._rsa_cipher = PKCS1_v1_5.new(pub_key)

    def init(self, extend: str = '{}'):
        self.session = requests.Session()
        retries = Retry(total=2, backoff_factor=0.3, status_forcelist=[500, 502, 503, 504])
        adapter = HTTPAdapter(max_retries=retries, pool_connections=10, pool_maxsize=10)
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)
        self.client_id = MD5.new(str(int(time.time())).encode()).hexdigest()
        self.token = ''

    def getName(self) -> str:
        return "木兮影视"

    def isVideoFormat(self, url: str) -> bool:
        return False

    def manualVideoCheck(self) -> bool:
        return False

    def destroy(self):
        if self.session:
            self.session.close()

    # ================= 加密與簽章工具 =================

    def rsa_encrypt(self, random_key: str) -> str:
        return self._rsa_cipher.encrypt(random_key.encode('utf-8')).hex()

    @staticmethod
    def aes_encrypt(plaintext: str, key: str) -> str:
        iv = b"0000000000000000"
        cipher = AES.new(key.encode('utf-8'), AES.MODE_CBC, iv)
        padded_data = pad(plaintext.encode('utf-8'), AES.block_size)
        return cipher.encrypt(padded_data).hex()

    def get_w(self, payload_dict: Dict[str, Any]) -> str:
        alphabet = string.ascii_letters + string.digits
        random_key = ''.join(secrets.choice(alphabet) for _ in range(16))
        json_str = json.dumps(payload_dict, separators=(',', ':'))
        return self.aes_encrypt(json_str, random_key) + self.rsa_encrypt(random_key)

    @staticmethod
    def get_dynamic_payload(
        lot_number: str, set_left: float, passtime: int, captcha_id: str, pow_detail: Dict[str, Any]
    ) -> Dict[str, Any]:
        key_name = lot_number[26:30] + lot_number[12:16]
        sub_key = lot_number[16:24]
        val = lot_number[6:10]
        pow_msg = f"1|0|md5|{pow_detail['datetime']}|{captcha_id}|{lot_number}||{secrets.token_hex(8)}"
        pow_sign = hashlib.md5(pow_msg.encode()).hexdigest()

        return {
            "setLeft": set_left,
            "passtime": passtime,
            "userresponse": set_left / 1.0059466666666665 + 2,
            "device_id": "",
            "lot_number": lot_number,
            "pow_msg": pow_msg,
            "pow_sign": pow_sign,
            "geetest": "captcha",
            "lang": "zh",
            "ep": "123",
            "biht": "1426265548",
            "yDWL": "hZGx",
            key_name: {sub_key: val},
            "em": {"ph": 0, "cp": 0, "ek": "11", "wd": 1, "nt": 0, "si": 0, "sc": 0},
        }

    @staticmethod
    def generate_checksum_timestamp() -> str:
        prefix = str(int(time.time() * 1000))[:-1]
        check_digit = sum(int(d) for d in prefix) % 10
        return f"{prefix}{check_digit}"

    def get_site_headers(self, path: str, is_report: bool = False) -> Dict[str, str]:
        timestamp = self.generate_checksum_timestamp()
        if is_report:
            secret_key = b''
            arranged = b''
        else:
            secret_key = b"lslx_sk"
            raw_data = f"{timestamp}symx_lslx_sk{path}"
            arranged = raw_data.replace("1", "i").replace("0", "o").replace("5", "s").encode('utf-8')

        signature = hmac.new(secret_key, arranged, digestmod=hashlib.sha256).hexdigest()

        headers = {
            'User-Agent': (
                'Mozilla/5.0 (Linux; Android 13; M2012K10C Build/TP1A.220624.014; wv) '
                'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 '
                'Mobile Safari/537.36 uni-app Html5Plus/1.0 (Immersed/30.545454)'
            ),
            'Accept': 'application/json, text/plain, */*',
            'Content-Type': 'application/json;charset=UTF-8',
            'X-Platform': 'android',
            'X-Timestamp': timestamp,
            'X-Client-Id': self.client_id,
            'Referer': f'{self.HOST}/',
        }
        if self.token:
            headers['X-Verify-Token'] = self.token

        if is_report:
            headers['X-Report-Id'] = signature
        else:
            headers['X-Sign-X'] = signature

        return headers

    # ================= 驗證與網路請求 =================

    def run_verify(self, attempt: int = 0) -> bool:
        if attempt >= 3:
            return False
        try:
            config_res = self.session.get(
                f'{self.HOST}/api/auth/verify/config',
                headers=self.get_site_headers('/auth/verify/config'),
                timeout=self.DEFAULT_TIMEOUT,
            ).json()
            captcha_id = config_res['data']['captchaId']

            cb_load = f'geetest_{int(time.time() * 1000)}'
            load_params = {
                'callback': cb_load,
                'captcha_id': captcha_id,
                'challenge': str(uuid.uuid4()),
                'client_type': 'web',
                'lang': 'zho',
            }
            load_raw = self.session.get(
                f'{self.VERIFY_HOST}/load', params=load_params, timeout=self.DEFAULT_TIMEOUT
            ).text
            load_data = json.loads(load_raw[len(cb_load) + 1 : -1])['data']

            bg_bytes = self.session.get(f"{self.STATIC_BASE}{load_data['bg']}", timeout=self.DEFAULT_TIMEOUT).content
            slice_bytes = self.session.get(
                f"{self.STATIC_BASE}{load_data['slice']}", timeout=self.DEFAULT_TIMEOUT
            ).content

            t = str(int(time.time() * 1000))
            solve_headers = {
                'timestamp': t,
                'sign': MD5.new(f'44344434tffrfeeffgdggdg{t}'.encode()).hexdigest(),
            }
            solve_body = {
                'type': 'solve',
                'bg': base64.b64encode(bg_bytes).decode(),
                'hb': base64.b64encode(slice_bytes).decode(),
            }
            solve_resp = self.session.post(
                self.SOLVE_API, json=solve_body, headers=solve_headers, timeout=self.DEFAULT_TIMEOUT
            ).json()

            pass_time = random.randint(1200, 2200)
            inner_payload = self.get_dynamic_payload(
                load_data['lot_number'], solve_resp['result'], pass_time, captcha_id, load_data['pow_detail']
            )

            cb_verify = f"geetest_{int(time.time() * 1000)}"
            verify_params = {
                "callback": cb_verify,
                "captcha_id": captcha_id,
                "client_type": "web",
                "lot_number": load_data['lot_number'],
                "payload": load_data['payload'],
                "process_token": load_data['process_token'],
                "payload_protocol": load_data['payload_protocol'],
                "pt": load_data['pt'],
                "w": self.get_w(inner_payload),
            }
            verify_raw = self.session.get(
                f'{self.VERIFY_HOST}/verify', params=verify_params, timeout=self.DEFAULT_TIMEOUT
            ).text
            verify_data = json.loads(verify_raw[len(cb_verify) + 1 : -1])
            sc = verify_data['data']['seccode']

            json_body = {
                "captchaId": sc['captcha_id'],
                "captchaOutput": sc['captcha_output'],
                "genTime": int(sc['gen_time']),
                "lotNumber": sc['lot_number'],
                "passToken": sc['pass_token'],
            }
            final_res = self.session.post(
                f'{self.HOST}/api/auth/verify',
                headers=self.get_site_headers("/auth/verify"),
                json=json_body,
                timeout=self.DEFAULT_TIMEOUT,
            ).json()
            self.token = final_res.get("data", {}).get("token", "")
            return bool(self.token)
        except Exception as e:
            print(f"[Verify Error attempt {attempt + 1}]: {e}")
            return self.run_verify(attempt + 1)

    def req(self, path: str, params: Optional[Dict[str, Any]] = None, is_report: bool = False) -> Dict[str, Any]:
        api_subpath = path.split("/api")[-1]
        url = f"{self.HOST}{path}"
        headers = self.get_site_headers(api_subpath, is_report)

        try:
            resp = self.session.get(url, params=params, headers=headers, timeout=self.DEFAULT_TIMEOUT)
            if '完成验证' in resp.text:
                if self.run_verify():
                    headers = self.get_site_headers(api_subpath, is_report)
                    resp = self.session.get(url, params=params, headers=headers, timeout=self.DEFAULT_TIMEOUT)
            return resp.json()
        except Exception as e:
            print(f"[Request Error {path}]: {e}")
            return {}

    # ================= Spider 核心介面 =================

    def homeContent(self, filter: bool) -> Dict[str, Any]:
        data = self.req("/api/category/top", is_report=True)
        classes = [
            {'type_name': k['name'], 'type_id': k['id']}
            for k in (data.get('data') or [])
        ]

        filters = {}
        try:
            filters = self.session.get(self.FILTER_URL, timeout=self.DEFAULT_TIMEOUT).json()
        except Exception as e:
            print(f"[Filter Fetch Error]: {e}")

        return {'class': classes, 'filters': filters}

    def homeVideoContent(self) -> Dict[str, List[Dict[str, Any]]]:
        data = self.req("/api/poster/list", is_report=True)
        vlist = [
            {
                'vod_id': k.get('filmId'),
                'vod_name': k.get('filmName'),
                'vod_pic': k.get('poster'),
            }
            for k in (data.get('data') or [])
        ]
        return {'list': vlist}

    @staticmethod
    def _format_vod_list(items: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
        if not items:
            return []
        return [
            {
                'vod_id': k.get('id'),
                'vod_name': k.get('name'),
                'vod_pic': k.get('cover'),
                'vod_remarks': k.get('updateStatus', ''),
            }
            for k in items
        ]

    def categoryContent(self, tid: str, pg: str, filter: bool, extend: Dict[str, str]) -> Dict[str, Any]:
        page_size = 10
        params = {
            "area": extend.get('areaOptions', ''),
            "childCategoryId": "",
            "categoryId": tid,
            "language": extend.get('languageOptions', ''),
            "pageNum": pg,
            "pageSize": str(page_size),
            "sort": extend.get('sortOptions', ''),
            "year": extend.get('yearOptions', ''),
        }
        resp = self.req("/api/film/category/list", params)
        data = resp.get('data') or {}
        vod_list = self._format_vod_list(data.get('list'))
        total = data.get('total', 9999)
        pagecount = (total + page_size - 1) // page_size if isinstance(total, int) else 9999

        return {
            'list': vod_list,
            'page': int(pg),
            'pagecount': pagecount,
            'limit': page_size,
            'total': total,
        }

    def detailContent(self, ids: List[str]) -> Dict[str, List[Dict[str, Any]]]:
        if not ids:
            return {'list': []}
        resp = self.req("/api/film/detail/play/app", {'id': ids[0]})
        v = resp.get('data') or {}

        play_from, play_url = [], []
        for line_group in v.get('playLineList') or []:
            play_from.append(line_group.get('playerName', '默认线路'))
            episodes = [f"{ep['name']}${ep['id']}" for ep in (line_group.get('lines') or [])]
            play_url.append('#'.join(episodes))

        vod = {
            'vod_id': ids[0],
            'type_name': v.get('categoryName', ''),
            'vod_year': v.get('year', ''),
            'vod_area': v.get('area', ''),
            'vod_remarks': v.get('updateStatus', ''),
            'vod_actor': v.get('actor', ''),
            'vod_director': v.get('director') or '云霄仙子（困困版）',
            'vod_content': v.get('blurb', ''),
            'vod_play_from': '$$$'.join(play_from),
            'vod_play_url': '$$$'.join(play_url),
        }
        return {'list': [vod]}

    def searchContent(self, key: str, quick: bool, pg: str = "1") -> Dict[str, Any]:
        params = {
            "pageNum": pg,
            "pageSize": "10",
            "keyword": key,
        }
        resp = self.req('/api/film/search', params=params)
        data = resp.get('data') or {}
        return {
            'list': self._format_vod_list(data.get('list')),
            'page': int(pg),
        }

    def playerContent(self, flag: str, id: str, vipFlags: List[str]) -> Dict[str, Any]:
        resp = self.req("/api/line/play/parse", {"lineId": id})
        return {
            'parse': 0,
            'url': resp.get('data', ''),
            'header': '',
        }

    def localProxy(self, param: Dict[str, Any]):
        pass

    def liveContent(self, url: str):
        pass


if __name__ == "__main__":
    sp = Spider()
    sp.init()
    pprint(sp.homeContent(False))

# coding=utf-8
import ast
import base64
import gzip
import html as html_lib
import io
import json
import os
import re
import threading
import time
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urljoin, urlsplit

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        from base.spider import BaseSpider as _BaseSpider
    except Exception:
        class _BaseSpider:
            pass


# ============================== 站点常量 ==============================
HOST = 'https://porndav.com'
LANG = 'tw'
HOME = f'{HOST}/{LANG}'

UA = (
    'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36'
)

PAGE_SIZE = 24
MAX_CACHE_ITEMS = 512

CLASSES = [
    ('new', '最新上架', '/tw/video/all'),
    ('rank', '排行榜', '/tw/rank'),
    ('shorts', '短影片', '/tw/shorts'),
    ('exclusive', '大平台独家', '/tw/video/exclusive'),
    ('jav', '中文', '/tw/video/type/jav'),
    ('nopix', '无码', '/tw/video/type/not-pixelated'),
    ('euam', '欧美', '/tw/video/type/europe-america'),
    ('china', '国产', '/tw/video/type/china'),
    ('free', '限时免费', '/tw/free'),
    ('live', '免费馆', '/tw/live/free'),
]

NO_PAGING = ('live',)

TAGS = [
    ("monomer-works", "單體作品"), ("cumshot", "中出內射"), ("big-boobs", "巨乳"), ("wife", "人妻"),
    ("ntr", "NTR"), ("milf", "熟女"), ("slim", "苗條"), ("slut", "痴女"),
    ("plot", "劇情版"), ("blowjob", "口交"), ("amateurs", "素人"), ("beautiful-teen", "美少女"),
    ("live-selfie", "直播自拍"), ("insult", "凌辱"), ("over-4-hours", "4小時以上作品"), ("candid", "偷拍"),
    ("beautiful-legs", "美腳"), ("two-girls", "女女蕾絲"), ("debut", "出道作"), ("incest", "亂倫"),
    ("3p4p", "3P・4P"), ("field-exposure", "野外露出"), ("assistance-communication", "援交"), ("very-lewd", "大亂搞"),
    ("beautiful-tits", "美乳"), ("shame", "羞恥"), ("ghostism", "鬼畜"), ("dirty-talk", "淫語"),
    ("big-butt", "大屁股"), ("adultery", "不倫"), ("flat-chested", "貧乳"), ("beautiful-butt", "美臀"),
    ("delusion", "妄想"), ("sweat-sex", "汗流浹背"), ("couple-exchange", "伴侶交換"), ("petite", "嬌小"),
    ("tall", "高挑"), ("cross-dresser", "偽娘"), ("beautiful-thighs", "美腿"), ("baby-face", "童顔"),
    ("huge-cock", "巨屌"), ("first-shot", "初攝"), ("mousozoku", "妄想族"), ("transsexual", "變性"),
    ("legs-fetish", "戀腳癖"), ("massage", "按摩"), ("promiscuous", "粗暴"), ("ass-fetish", "戀臀癖"),
    ("harem", "後宮"), ("date", "約會"), ("extreme-orgasm", "極致高潮"), ("funny", "惡作劇"),
    ("condom-off", "無套"), ("s-female", "S女"), ("torture", "拷問"), ("pure", "清純"),
    ("love", "戀愛"), ("premature-ejaculation", "早洩"), ("f-cup", "F罩杯"), ("soft-body", "柔軟身體"),
    ("yoga", "瑜珈"), ("e-cup", "E罩杯"), ("sexy", "性感"), ("transgender", "跨性別"),
    ("d-cup", "D罩杯"), ("50-years", "五十歲"), ("g-cup", "G罩杯"), ("adapted-from-the-comic-book", "漫畫改編"),
    ("short-video", "短視頻"), ("pronunciation", "特殊發音"), ("complaint", "説教"), ("smooth-and-white-skin", "皮膚白皙"),
    ("group-sex", "多P"), ("sex-education", "性教育"), ("tundele", "傲嬌"), ("muscle", "肌肉"),
    ("black-skin", "皮膚黝黑"), ("H-cup", "H罩杯"), ("obscene-drama", "淫穢劇"), ("comedy", "搞笑/喜劇"),
    ("experience-confession", "告白"), ("defecation", "糞便"), ("SF", "科幻"), ("anime", "日本動畫"),
    ("anime-characters", "動漫人物"), ("gangster", "黑幫"), ("Japanese-clothes", "和服・喪服"), ("shota", "正太控"),
    ("virgin-male", "處男"), ("prostitute", "妓女"), ("sex-slave", "性奴"), ("fat-woman", "豐腴"),
    ("taking-turns", "輪流抽插"), ("foot-job", "腳炮"), ("deep-throat", "深喉嚨"), ("urine", "放尿"),
    ("force", "強插"), ("cum-explosion-in-mouth", "口爆"), ("squirt", "潮吹"), ("slave-training", "調教"),
    ("titty-fuck", "乳交"), ("anal-sex", "肛交"), ("facial-cumshot", "顏射"), ("69-sex", "69式"),
    ("shaved", "剃毛"), ("tied-up-and-fucked", "束縛"), ("riding", "騎乘位"), ("masturbation", "自慰"),
    ("jerk-off", "打手槍"), ("pussy-licking", "舔陰"), ("face-riding", "面騎"), ("breast-milk", "母乳"),
    ("immediate", "當場做愛"), ("orgasm", "高潮"), ("sm", "SM"), ("enema", "浣腸"),
    ("pussy-fingering", "指交"), ("promiscuity", "濫交"), ("mangle-return", "打樁機"), ("man-squirting", "男人潮吹"),
    ("kiss", "接吻"), ("expose", "走光"), ("doggy-style", "後背位"), ("lesbian-kiss", "女同之吻"),
    ("drinking-urine", "喝尿"), ("dancing", "跳舞"), ("absentminded", "翻白眼"), ("spanking", "打屁股"),
    ("vomit", "嘔吐"), ("fist-fuck", "拳交"), ("rape", "強姦"), ("coprophagy", "食糞"),
    ("Women-on-top", "女上位"), ("peeking", "偷窥"), ("gang-rape", "輪姦"), ("sexual-harassment", "性騷擾"),
    ("hunting", "獵豔"), ("anal-creampie", "肛内中出"), ("swallowing-cum", "吞精"), ("cosplay", "角色扮演"),
    ("japanese-chikan", "痴漢"), ("fashion-beauty", "時尚美女"), ("teacher", "女教師"), ("mourish", "喪服"),
    ("hot", "辣妹"), ("idolentertainer", "偶像/藝人"), ("leather", "皮革緊身"), ("widow", "寡婦"),
    ("maternal-family", "母系家族"), ("maid", "女僕"), ("racing-girl", "賽車女郎"), ("cheongsam", "旗袍"),
    ("mixed-girl", "混血兒"), ("virgin-sex", "處女"), ("hotel-public-relations", "酒店公關"), ("office-lady", "OL"),
    ("mom-in-law", "岳母"), ("sailor", "水手服"), ("celebrity", "名媛"), ("model", "模特兒"),
    ("swimsuit", "泳裝"), ("shemale", "人妖"), ("secretary", "秘書"), ("female-anchor", "女主播"),
    ("school-uniform", "學生服"), ("african-american", "黑人男優"), ("bath-girl", "風俗孃"), ("mini-skirt", "迷你裙"),
    ("virginity", "童貞"), ("teen", "蘿莉"), ("nurse", "護士"), ("kimono", "和服"),
    ("foreigner", "洋妞"), ("stewardess", "空姐"), ("taiwanese-amateur", "台灣素人"), ("female-university-student", "女大生"),
    ("uniform", "制服"), ("various-occupations", "各種職業"), ("m-male", "M男"), ("schoolgirl", "女學生"),
    ("female-boss", "女上司"), ("mother", "母親"), ("pregnant-woman", "孕婦"), ("bride", "新娘"),
    ("female-doctor", "女醫生"), ("female-investigator", "女調查員"), ("sexy-lingerie", "性感內衣"), ("sportswear", "運動服"),
    ("leotard", "緊身衣"), ("sister", "姊姊"), ("m-female", "M女"), ("aunt", "阿姨"),
    ("bathrobe", "浴衣"), ("young-wife", "幼妻"), ("30-years", "三十歲"), ("manager", "經理"),
    ("employeecolleague", "下屬/同事"), ("short-hair", "短髮"), ("40-years", "四十歲"), ("bunny", "兔女郎"),
    ("tutor", "家庭教師"), ("couple", "情侶"), ("young-ladydaughter", "小姐/女兒"), ("business-attire", "職業裝"),
    ("hostess", "女主人"), ("childhood-sweetheart", "青梅竹馬"), ("nude-apron", "裸體圍裙"), ("adopted-daughter", "女兒、養女"),
    ("wearing-erotic", "穿著色情"), ("no-panties", "沒穿內褲"), ("receptionist", "接待員"), ("no-bra", "沒穿內衣"),
    ("fighter", "格闘家"), ("female-ninja", "女忍者"), ("waitress", "女服務員"), ("show-girl", "展場接待員"),
    ("bus-guide", "巴士乘務員"), ("porn-star", "AV女優"), ("gay", "同性戀"), ("ancient-costume", "古裝劇情"),
    ("campaign-girl", "競選女郎"), ("housewife", "家政婦"), ("friend-with-benefit", "炮友"), ("athlete", "運動員"),
    ("look-alike", "相似者"), ("grandpa", "爺爺"), ("celebrities", "名人"), ("female-warrior", "女戰士"),
    ("longuehea", "長髮"), ("lecturer", "講師"), ("nerd", "宅男"), ("queen", "女王"),
    ("magical-girl", "魔法少女"), ("cheerleader", "啦啦隊長"), ("princess", "公主"), ("black-hair", "黑髮"),
    ("blonde-hair", "金髪"), ("witch", "巫女"), ("mommy-friends", "媽咪朋友"), ("futanari", "雙性人"),
    ("grandma", "奶奶"), ("waist", "小蠻腰"), ("brown-hair", "茶髪"), ("Taiwanese-model", "台灣模特兒"),
    ("witch-costume", "魔女"), ("bunny-girl", "兔女郎"), ("drug", "春藥"), ("apron", "圍裙"),
    ("stockings", "絲襪"), ("glasses", "眼鏡"), ("vibradores", "電動按摩棒"), ("panty-and-stocking-with-garterbelt", "吊帶襪"),
    ("dildo", "情趣玩具"), ("lotion-oil", "乳液"), ("drugs", "藥物和壯陽藥"), ("soap", "肥皂"),
    ("doll", "人形娃娃"), ("candle", "蠟燭"), ("animals", "貓耳朵/動物"), ("masks", "面具"),
    ("bubble-socks", "泡泡襪"), ("pantyhose", "連褲襪"), ("hook-nose", "鼻勾"), ("tentacle", "觸手"),
    ("speculum", "窺器"), ("cervix", "子宮頸"), ("love-egg", "跳蛋"), ("spa", "溫泉"),
    ("hospital", "醫院"), ("campus", "校園"), ("public-toilet", "公廁"), ("tram", "電車"),
    ("sports", "運動"), ("car", "汽車"), ("office", "辦公室"), ("school-swimsuit", "死庫水"),
    ("train-chikan", "電車痴漢"), ("drinking-party", "酒會/聯歡會"), ("bath", "風呂"), ("open-air-bath", "露天風呂"),
    ("travel", "旅行"), ("beauty-salon", "美容院"), ("sofa", "沙發"), ("thin-mosaic", "數位薄碼"),
    ("nude", "全裸"), ("av-planning", "AV企劃"), ("collaboration", "女優合輯"), ("street-accosted", "搭訕"),
    ("av-topic", "AV話題"), ("for-women", "女性向"), ("asia", "華人國產"), ("fetish", "戀物癖"),
    ("best-collection", "合集"), ("original-cooperation", "原創合作"), ("album", "寫真視頻"), ("poult", "倒追"),
    ("pov", "男優視角"), ("document", "紀錄片"), ("interview", "面試"), ("time-stop", "時間停止"),
    ("insertion", "異物插入"), ("imprison", "監禁"), ("drunk", "泥醉"), ("foot-affair", "戀足癖"),
    ("actionfighting", "格鬥動作"), ("over-16-hours", "16時間以上作品"), ("special-effects", "特殊攝影"), ("detail-shot", "局部特寫"),
    ("emmanuelle", "艾曼紐"), ("post", "投稿"), ("game-live-action", "遊戲實景"), ("pov-sex", "第一視角"),
    ("vip", "VIP會員點播"), ("ai-decoding-version", "AI解碼版"), ("VR", "VR"), ("AI-generated", "AI生成作品"),
    ("romantic-comedy", "浪漫喜劇"), ("hypnosis", "催眠"), ("Sunburn", "曬斑"), ("tickling", "搔癢"),
]

_MINOR_KEYWORDS = (
    '未成年', '稚子', '幼童', '儿童', '兒童', '幼女', '萝莉', '小學生', '小学生',
    '中學生', '中学生', '國中', '国中',
    'loli', 'lolita', 'teen', 'schoolgirl', 'child', 'underage', 'shota',
)

_PROXY_CONFIG_PATHS = (
    os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'proxy_config.json'),
    os.path.expanduser('~/.deepseek/skills/zaka-video-site-build/assets/proxy_config.json'),
    os.path.expanduser('~/.super_doubao/super-doubao-runtime/workspace/.user_skills/tvbox-dev/assets/proxy_config.json'),
)
_DEFAULT_PROXY_FALLBACK = 'https://xsz-shared-proxy.97471201.workers.dev'

# 預編譯正則與共用鎖
_STATE_LOCK = threading.RLock()
_pic_proxy_port = None
_pic_cache = {}
_spider_cache = {}
_actor_cache = None

_TITLE_TAIL_RE = re.compile(r'\s*[-|]\s*AV\s*大平台.*$', re.S)
_WS_RE = re.compile(r'\s+')
_TAG_STRIP_RE = re.compile(r'<[^>]+>')

# 新版 li 片卡解析正則
_LI_SPLIT_RE = re.compile(r'<li\b[^>]*>', re.I)
_DETAIL_HREF_RE = re.compile(
    r'href="(?:https?://[^"/]+)?(?:/[a-z]{2})?/(?:video/detail/(\d+)|shorts/(\d+))"',
    re.I,
)
_A_TITLE_RE = re.compile(r'<a\b[^>]*?title="([^"]*)"', re.S | re.I)
_H3_TEXT_RE = re.compile(r'<h3\b[^>]*>(.*?)</h3>', re.S | re.I)
_IMG_SRC_RE = re.compile(r'<img\b[^>]*?(?:\bsrc|data-src|data-original)="([^"]+)"', re.I)
_BADGE_SPAN_RE = re.compile(
    r'<span\b[^>]*?(?:bg-blue-800|bg-fuchsia-700|bg-red-|bg-amber-|bg-emerald-)[^>]*>(.*?)</span>',
    re.S | re.I,
)

# 詳情頁與分頁正則
_SYNOPSIS_RE = re.compile(
    r'<h2[^>]*>\s*劇情簡介\s*</h2>\s*<p[^>]*>(.*?)</p>',
    re.S | re.I,
)
_DATE_RE = re.compile(r'(\d{4}/\d{2}/\d{2})')
_PAGE_MAX_RE = re.compile(r'id="page"[^>]*?max="?(\d+)')
_ACTOR_LINK_RE = re.compile(
    r'<a\b[^>]*?href="(?:https?://[^"]*?)?/tw/actors/(\d+)"[^>]*?title="([^"]*)"',
    re.S,
)
_EXTINF_DUR_RE = re.compile(r'#EXTINF:\s*([0-9.]+)')
_URI_ATTR_RE = re.compile(r'URI="([^"]+)"')
_MAIN_HLS_PATH_RE = re.compile(r'(/\d{8}/[^/]+/\d+kb/hls/)')
_MAIN_DAY_PATH_RE = re.compile(r'(/\d{8}/[^/]+/)')
_LAST_SEG_RE = re.compile(r'/[^/]*$')
_VIDEO_FMT_RE = re.compile(r'\.(m3u8|mp4|flv|ts)(\?|$)', re.I)

_AD_WORDS = (
    'advertisement', 'advertise', 'advert', 'commercial', 'sponsor', 'sponsorship',
    'preroll', 'pre-roll', 'pre_roll', 'midroll', 'mid-roll', 'postroll', 'post-roll',
    'banner', 'banners', 'popup', 'pop-up', 'interstitial', 'overlay', 'splash',
    'bumper', 'stinger', 'vast', 'vpaid', 'vmap',
    'doubleclick', 'googleads', 'googlesyndication', 'googletag', 'adsense', 'admob',
    'adnetwork', 'adserving', 'ad-serving', 'adserver', 'ad-server',
    'inmobi', 'unityads', 'applovin', 'ironsource', 'vungle', 'chartboost', 'tapjoy',
    'mintegral', 'pangle', 'bytedance', 'tiktokads', 'kuaishou', 'ks-ad',
    'tracking', 'tracker', 'beacon', 'pixel', 'analytics', 'statistic',
    'leaderboard', 'skyscraper', 'rectangle', 'filler',
    '广告', '片头', '片尾', '贴片', '赞助商', '赞助', '推广', '硬广',
    '前贴', '中插', '后贴', '角标', '广告位', '广告片', '广告段', '广告视频',
    '广告素材', '弹窗', '悬浮', '开屏', '插屏', '激励视频', '激励广告',
    'guanggao', 'ggao', 'ggvideo', 'ggmedia',
    '/ad/', '/ads/', '/adv/', '/adver/', '/gg/', '/gga/', '/ggb/', '/ggc/', '/ggd/',
    '_ad.', '.ad/', '_ads.', '_adv.', '_gg.', '/ad_', '/ads_', '/adv_',
    '/sponsor/', '/banner/', '/promo/', '/commercial/', '/preroll/', '/midroll/',
    '/postroll/', '/popup/', '/interstitial/', '/overlay/', '/splash/', '/bumper/',
    '/vast/', '/vpaid/', '/adnetwork/', '/adserving/', '/doubleclick/', '/googleads/',
    '/googlesyndication/', '/adsense/', '/admob/', '/tracking/', '/tracker/',
    '/beacon/', '/pixel/', '/analytics/',
)


def _cache_get(cache_dict, key, ttl):
    now = time.monotonic()
    with _STATE_LOCK:
        item = cache_dict.get(key)
        if not item:
            return None
        ts, val = item
        if now - ts > ttl:
            cache_dict.pop(key, None)
            return None
        return val


def _cache_set(cache_dict, key, val):
    now = time.monotonic()
    with _STATE_LOCK:
        if key not in cache_dict and len(cache_dict) >= MAX_CACHE_ITEMS:
            oldest_key = next(iter(cache_dict))
            cache_dict.pop(oldest_key, None)
        cache_dict[key] = (now, val)


def _append_query_param(url, key, value):
    sep = '&' if '?' in url else '?'
    return f'{url}{sep}{key}={value}'


def _load_default_proxy():
    for path in _PROXY_CONFIG_PATHS:
        try:
            if path and os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                proxy = (data.get('default_proxy') or '').strip()
                if proxy:
                    return proxy.rstrip('/')
        except Exception:
            continue
    return _DEFAULT_PROXY_FALLBACK


def desensitize(text):
    if text is None:
        return ''
    return str(text)


def _is_minor_content(text):
    if not text:
        return False
    low = str(text).lower()
    return any(kw.lower() in low for kw in _MINOR_KEYWORDS)


def _sanitize_classes(classes):
    out = []
    for c in classes or []:
        name = desensitize(c.get('type_name') or '')
        if not name or _is_minor_content(name):
            continue
        out.append({'type_id': str(c.get('type_id')), 'type_name': name})
    return out


def _sanitize_list(items):
    out = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        name = desensitize(it.get('vod_name') or '')
        if not name or _is_minor_content(name):
            continue
        cloned = dict(it)
        cloned['vod_name'] = name
        out.append(cloned)
    return out


def _sanitize_vod(vod):
    if not isinstance(vod, dict):
        return None
    name = desensitize(vod.get('vod_name') or '')
    if not name or _is_minor_content(name):
        return None
    cloned = dict(vod)
    cloned['vod_name'] = name
    for k in ('vod_content', 'vod_actor', 'vod_director', 'vod_area'):
        if k in cloned:
            cloned[k] = desensitize(cloned.get(k) or '')
    return cloned


def _b64e(text):
    try:
        return base64.urlsafe_b64encode(str(text).encode('utf-8')).decode('ascii')
    except Exception:
        return ''


def _b64d(text):
    try:
        pad = '=' * (-len(text) % 4)
        return base64.urlsafe_b64decode(str(text) + pad).decode('utf-8', 'ignore')
    except Exception:
        return ''


def _mime(data):
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if data[:2] == b'\xff\xd8':
        return 'image/jpeg'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return 'image/gif'
    if data[:4] == b'RIFF':
        return 'image/webp'
    return 'application/octet-stream'


class _PicHandler(BaseHTTPRequestHandler):
    spider = None

    def log_message(self, *a):
        pass

    def do_GET(self):
        q = self.path.split('url=', 1)[-1] if 'url=' in self.path else ''
        data = self.spider._fetch_pic(unquote(q)) if self.spider and q else b''
        if not data:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', _mime(data))
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(data)


class Spider(_BaseSpider):
    def __init__(self):
        self.session = requests.Session() if requests is not None else None
        if self.session is not None:
            self.session.headers.update({'User-Agent': UA})
        self._io_lock = threading.Lock()
        self.rawSite = HOST
        self.siteUrl = HOST
        self.HOST = HOST
        self._use_proxy = True
        self._default_proxy = _load_default_proxy()

    def getName(self):
        return 'AV大平台'

    def init(self, extend=''):
        config = {}
        if isinstance(extend, dict):
            config = extend
        elif extend:
            try:
                config = json.loads(extend)
            except Exception:
                try:
                    config = ast.literal_eval(extend)
                except Exception:
                    config = {}

        raw = config.get('host') or config.get('rawSite') or HOST
        if not str(raw).startswith('http'):
            raw = 'https://' + str(raw)
        self.rawSite = str(raw).rstrip('/')

        direct = str(config.get('direct', '')).lower() in ('1', 'true', 'yes', 'on')
        ext_proxy = str(config.get('proxy') or config.get('siteUrl') or '').strip()
        if direct:
            self._use_proxy = False
            self.siteUrl = self.rawSite
        elif ext_proxy:
            self._use_proxy = True
            self.siteUrl = ext_proxy.rstrip('/')
        else:
            self._use_proxy = True
            self.siteUrl = self._default_proxy
        self.HOST = self.siteUrl

    # ==================== HTTP 自适应层（requests → urllib） ====================
    def _headers(self, referer=None):
        h = {
            'User-Agent': UA,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-TW,zh;q=0.9,en;q=0.8',
            'Connection': 'keep-alive',
        }
        if referer:
            h['Referer'] = referer
        return h

    def _http(self, url, referer=None, timeout=15, raw=False, headers=None, method='GET'):
        hd = self._headers(referer)
        if headers:
            hd.update(headers)

        if self.session is not None:
            try:
                with self._io_lock:
                    resp = self.session.request(
                        method, url, headers=hd, timeout=timeout, verify=False
                    )
                if not raw:
                    resp.encoding = resp.apparent_encoding or 'utf-8'
                return resp.content if raw else resp.text
            except Exception:
                pass

        try:
            req = urllib.request.Request(url, headers=hd, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                if resp.headers.get('Content-Encoding') == 'gzip':
                    data = gzip.GzipFile(fileobj=io.BytesIO(data)).read()
            return data if raw else data.decode('utf-8', 'ignore')
        except Exception:
            return b'' if raw else ''

    def _is_blocked(self, txt):
        if not txt:
            return True
        head = txt[:6000]
        return ('Just a moment' in head[:3000]) or ('cf_chl_opt' in head)

    def _candidate_hosts(self):
        hosts = []
        for h in (self.siteUrl, self.rawSite, self._default_proxy):
            if h and h not in hosts:
                hosts.append(h)
        return hosts

    def _get(self, url, referer=None, timeout=15, ttl=180):
        cached = _cache_get(_spider_cache, f'get:{url}', ttl)
        if cached is not None:
            return cached
        txt = self._http(url, referer=referer or (HOME + '/'), timeout=timeout)
        if txt and not self._is_blocked(txt):
            _cache_set(_spider_cache, f'get:{url}', txt)
        return txt

    def _get_page(self, base, page=1, referer=None, timeout=20):
        p = int(page) if page else 1
        ref = referer or (HOME + '/')
        cache_key = f'page:{self.siteUrl}:{base}#p{p}'
        cached = _cache_get(_spider_cache, cache_key, 180)
        if cached is not None:
            return cached

        for host in self._candidate_hosts():
            target_url = _append_query_param(host + base, 'page', p) if p > 1 else (host + base)
            txt = self._http(target_url, referer=ref, timeout=timeout, method='GET')
            if txt and not self._is_blocked(txt):
                _cache_set(_spider_cache, cache_key, txt)
                return txt
        return ''

    def _fetch_pic(self, url):
        if not url:
            return b''
        cached = _cache_get(_pic_cache, url, 600)
        if cached is not None:
            return cached
        data = self._http(url, referer=self.rawSite + '/', timeout=12, raw=True)
        if data:
            _cache_set(_pic_cache, url, data)
        return data or b''

    def _start_pic_proxy(self):
        global _pic_proxy_port
        with _STATE_LOCK:
            if _pic_proxy_port:
                return _pic_proxy_port
            _PicHandler.spider = self
            httpd = ThreadingHTTPServer(('127.0.0.1', 0), _PicHandler)
            _pic_proxy_port = httpd.server_address[1]
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            return _pic_proxy_port

    def _pic_url(self, url):
        if not url:
            return ''
        try:
            port = self._start_pic_proxy()
            return f'http://127.0.0.1:{port}/pic?url={quote(url, safe="")}'
        except Exception:
            return url

    # ==================== 站内页解析 ====================
    def _clean_title(self, title):
        t = html_lib.unescape(title or '')
        t = _TAG_STRIP_RE.sub(' ', t)
        t = _WS_RE.sub(' ', t).strip()
        t = _TITLE_TAIL_RE.sub('', t)
        return t.strip(' -|')

    def _extract_badges(self, seg):
        badges = []
        for m in _BADGE_SPAN_RE.finditer(seg or ''):
            txt = _WS_RE.sub('', _TAG_STRIP_RE.sub('', html_lib.unescape(m.group(1)))).strip()
            if txt and txt not in badges:
                badges.append(txt)
        return badges

    def _extract_card_pic(self, seg):
        for m in _IMG_SRC_RE.finditer(seg or ''):
            u = (m.group(1) or '').strip()
            if not u or u.lower().startswith('data:'):
                continue
            if u.startswith('//'):
                return 'https:' + u
            if u.startswith('/'):
                return urljoin(self.rawSite + '/', u)
            return u
        return ''

    def _extract_synopsis(self, html):
        if not html:
            return ''
        m = _SYNOPSIS_RE.search(html)
        if not m:
            return ''
        txt = html_lib.unescape(m.group(1))
        txt = _TAG_STRIP_RE.sub(' ', txt)
        return _WS_RE.sub(' ', txt).strip()

    def _cards(self, html):
        """新版 li 片卡解析：支援一般影片 /video/detail/{id} 與短影片 /tw/shorts/{id}"""
        out = []
        if not html:
            return out
        blocks = _LI_SPLIT_RE.split(html)[1:]
        seen = set()
        for seg in blocks:
            hm = _DETAIL_HREF_RE.search(seg)
            if not hm:
                continue
            vnum, snum = hm.group(1), hm.group(2)
            vid = ('s' + snum) if snum else vnum
            if not vid or vid in seen:
                continue

            h3m = _H3_TEXT_RE.search(seg)
            tm = _A_TITLE_RE.search(seg)
            raw_title = (h3m.group(1) if h3m else '') or (tm.group(1) if tm else '')
            title = self._clean_title(raw_title)
            if not title:
                continue

            seen.add(vid)
            pic = self._extract_card_pic(seg)

            dm = _DATE_RE.search(seg)
            date_str = dm.group(1) if dm else ''
            badges = self._extract_badges(seg)
            remark_parts = [p for p in (date_str, '·'.join(badges)) if p]

            out.append({
                'vod_id': vid,
                'vod_name': title,
                'vod_pic': self._pic_url(pic) if pic else '',
                'vod_remarks': ' | '.join(remark_parts),
            })
        return out

    def _pagecount(self, html, per_page=PAGE_SIZE, got=0, current_page=1):
        if not html:
            return 0
        m = _PAGE_MAX_RE.search(html)
        if m:
            try:
                return int(m.group(1))
            except Exception:
                return 0
        if got >= per_page:
            return int(current_page or 1) + 1
        return 1 if got > 0 else 0

    def _dt_dd(self, html, label):
        if not html:
            return ''
        pat = re.compile(
            r'<dt[^>]*>\s*' + re.escape(label) + r'\s*</dt>\s*<dd[^>]*>(.*?)</dd>',
            re.S,
        )
        m = pat.search(html)
        return m.group(1) if m else ''

    def _links_of(self, block, pattern):
        out = []
        for m in re.finditer(pattern, block or '', re.S):
            name = self._clean_title(m.group(2))
            if name and name not in out:
                out.append(name)
        return out

    def _hot_actors(self, limit=40):
        global _actor_cache
        with _STATE_LOCK:
            if _actor_cache is not None:
                return _actor_cache

        html = self._get_page('/tw/actors', 1)
        out = []
        seen = set()
        for m in _ACTOR_LINK_RE.finditer(html or ''):
            aid, name = m.group(1), self._clean_title(m.group(2))
            if not aid or aid in seen or not name or _is_minor_content(name):
                continue
            seen.add(aid)
            out.append((aid, name))
            if len(out) >= limit:
                break

        with _STATE_LOCK:
            _actor_cache = out
        return out

    def _filters(self):
        tag_values = [{'n': '全部', 'v': ''}]
        for slug, name in TAGS:
            if not _is_minor_content(name):
                tag_values.append({'n': name, 'v': slug})
        base = [{'key': 'tag', 'name': '标签', 'value': tag_values}]
        actors = self._hot_actors()
        if actors:
            av = [{'n': '全部', 'v': ''}] + [{'n': aname, 'v': aid} for aid, aname in actors]
            base.append({'key': 'actor', 'name': '演员', 'value': av})
        return base

    def _resolve_base(self, tid, ext):
        actor = str(ext.get('actor') or '').strip() if isinstance(ext, dict) else ''
        tag = str(ext.get('tag') or '').strip() if isinstance(ext, dict) else ''
        if actor:
            return '/tw/actors/' + actor
        if tag:
            return '/tw/video/' + tag
        for cid, _name, path in CLASSES:
            if cid == str(tid):
                return path
        return '/tw/video/all'

    # ==================== 13 接口 ====================
    def homeContent(self, filter):
        classes = _sanitize_classes([{'type_id': cid, 'type_name': name} for cid, name, _p in CLASSES])
        filters = {}
        try:
            f = self._filters()
            for c in classes:
                filters[c['type_id']] = f
        except Exception:
            filters = {}
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        html = self._get_page('/tw/video/all', 1)
        return {'list': _sanitize_list(self._cards(html))}

    def categoryContent(self, tid, pg=1, filter=False, extend=''):
        p = int(pg) if pg else 1
        ext = extend if isinstance(extend, dict) else {}
        base = self._resolve_base(tid, ext)
        html = self._get_page(base, p)
        items = self._cards(html)
        pagecount = self._pagecount(html, got=len(items), current_page=p)
        if str(tid) in NO_PAGING and not ext.get('tag') and not ext.get('actor'):
            pagecount = 1
        return {
            'page': p,
            'pagecount': pagecount,
            'limit': PAGE_SIZE,
            'total': len(items),
            'list': _sanitize_list(items),
        }

    def detailContent(self, ids):
        id_list = list(ids) if isinstance(ids, (list, tuple)) else [ids]
        result_list = []
        for source_id in id_list:
            vid = str(source_id)
            if not re.match(r'^s?\d+$', vid):
                vid = _b64d(vid)
            if not re.match(r'^s?\d+$', vid or ''):
                continue
            vod = self._short_detail(vid[1:]) if vid.startswith('s') else self._detail(vid)
            cleaned = _sanitize_vod(vod) if vod else None
            if cleaned is not None:
                result_list.append(cleaned)
        return {'list': result_list}

    def _short_detail(self, vid):
        html = self._get_page('/tw/shorts/' + str(vid), 1)
        if not html:
            return None

        hm = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
        title = ''
        if hm:
            title = self._clean_title(hm.group(1))
            title = re.sub(r'^[^|]*\|\s*短影片\s*\|\s*', '', title)
        title = self._clean_title(title) or f'短影片 {vid}'

        pm = re.search(r'<source[^>]*?src="([^"]+)"', html)
        play_url = pm.group(1) if pm else ''
        if not play_url:
            lm = re.search(r'streaming_url\\?"?\s*:\s*\\?"(https[^"\\]+)', html)
            if lm:
                play_url = lm.group(1).replace('\\/', '/')

        im = re.search(r'<video[^>]*?poster="([^"]+)"', html)
        pic = im.group(1) if im else ''

        dm = _DATE_RE.search(html)
        date = dm.group(1) if dm else ''

        kids = []
        for m in re.finditer(r'<a\b[^>]*?href="[^"]*?/tw/video/[a-zA-Z0-9\-_]+"[^>]*?>([^<]{1,20})</a>', html, re.S):
            n = self._clean_title(m.group(1))
            if n and n not in kids and len(kids) < 12:
                kids.append(n)

        synopsis = self._extract_synopsis(html)
        content_parts = []
        if synopsis:
            content_parts.append('剧情简介：' + synopsis)
        if kids:
            content_parts.append('标签：' + '、'.join(kids))

        return {
            'vod_id': 's' + str(vid),
            'vod_name': title,
            'vod_pic': pic,
            'vod_remarks': date or '短影片',
            'vod_year': (date[:4] if date else ''),
            'vod_content': '\n'.join(content_parts),
            'vod_play_from': 'AV大平台',
            'vod_play_url': '正片$' + play_url,
        }

    def _detail(self, vid):
        html = self._get_page('/tw/video/detail/' + str(vid), 1)
        if not html:
            return None

        tm = re.search(r'<meta[^>]*property="og:title"[^>]*content="([^"]*)"', html)
        title = self._clean_title(tm.group(1)) if tm else ''
        if not title:
            hm = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
            title = self._clean_title(hm.group(1)) if hm else f'影片 {vid}'
        if '|' in title and len(title) > 90:
            title = re.sub(r'^.*?\|', '', title).strip()
        if not title:
            title = f'影片 {vid}'

        pm = re.search(r'<meta[^>]*property="og:image"[^>]*content="([^"]*)"', html)
        pic = pm.group(1) if pm else ''

        dm = re.search(r'<meta[^>]*property="og:video:duration"[^>]*content="([^"]*)"', html)
        duration = dm.group(1) if dm else ''

        ym = re.search(r'<meta[^>]*property="og:video:release_date"[^>]*content="([^"]*)"', html)
        if not ym:
            ym = re.search(r'<dt[^>]*>\s*上架日\s*</dt>\s*<dd[^>]*>\s*([0-9/.\-]+)', html)
        date = ym.group(1) if ym else ''

        actors = self._links_of(
            self._dt_dd(html, '演員'),
            r'<a\b[^>]*?href="([^"]*?/tw/actors/\d+)"[^>]*?>(.*?)</a>',
        )
        tag_names = []
        for m in re.finditer(
            r'<a\b[^>]*?href="(?:https?://[^"]*?)?/tw/video/[a-zA-Z0-9\-_]+"[^>]*?>([^<]{1,40})</a>',
            self._dt_dd(html, '標籤'),
            re.S,
        ):
            n = self._clean_title(m.group(1))
            if n and n not in tag_names:
                tag_names.append(n)

        maker = self._clean_title(self._dt_dd(html, '製作商'))
        synopsis = self._extract_synopsis(html)

        lm = re.search(r"loadFilm\('([^']+)'\)", html)
        if lm:
            play_url = lm.group(1).replace('\\/', '/')
            if play_url.startswith('/'):
                play_url = self.rawSite + play_url
        else:
            play_url = f'{self.rawSite}/trailer/{vid}'

        content_parts = []
        if synopsis:
            content_parts.append('剧情简介：' + synopsis)
        if tag_names:
            content_parts.append('标签：' + '、'.join(tag_names))
        if maker:
            content_parts.append('制作商：' + maker)
        if duration:
            content_parts.append('片长：' + duration)
        if date:
            content_parts.append('上架：' + date)

        return {
            'vod_id': str(vid),
            'vod_name': title,
            'vod_pic': pic,
            'vod_remarks': duration or date,
            'vod_year': (date[:4] if date else ''),
            'vod_actor': '、'.join(actors),
            'vod_director': maker,
            'vod_content': '\n'.join(content_parts),
            'vod_play_from': 'AV大平台',
            'vod_play_url': '正片$' + play_url,
        }

    def searchContent(self, key, quick=False, pg=1):
        p = int(pg) if pg else 1
        base = '/tw/search?query=' + quote(str(key))
        html = self._get_page(base, p)
        items = self._cards(html)
        return {
            'list': _sanitize_list(items),
            'page': p,
            'pagecount': self._pagecount(html, got=len(items), current_page=p),
            'limit': PAGE_SIZE,
            'total': len(items),
        }

    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id)
        if not raw.startswith('http'):
            raw = _b64d(raw)
        raw = unquote(raw)
        if '.m3u8' in raw or '/trailer/' in raw:
            url = self._proxy_m3u8_url(raw, self.rawSite + '/')
        else:
            url = raw
        return {
            'parse': 0,
            'url': url,
            'header': {
                'User-Agent': UA,
                'Referer': self.rawSite + '/',
                'Origin': self.rawSite,
            },
        }

    def liveContent(self, url=''):
        try:
            html = self._get_page('/tw/live/free', 1)
            m = re.search(r"loadLiveFilm\('([^']+)'", html or '')
            if not m:
                return ''
            play = m.group(1).replace('\\/', '/')
            return f'#EXTM3U\n#EXTINF:-1 tvg-name="免费馆" group-title="AV大平台",免费馆\n{play}\n'
        except Exception:
            return ''

    def isVideoFormat(self, url):
        return bool(_VIDEO_FMT_RE.search(url or ''))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return ''

    def action(self, action):
        return ''

    def destroy(self):
        try:
            if self.session is not None:
                with self._io_lock:
                    self.session.close()
        except Exception:
            pass
        return ''

    # ==================== m3u8 广告清洗 + 本地代理 ====================
    def _proxy_m3u8_url(self, url, referer=''):
        try:
            if hasattr(self, 'getProxyUrl'):
                return (
                    f'{self.getProxyUrl()}&type=m3u8'
                    f'&url={quote(url, safe="")}'
                    f'&referer={quote(referer or self.rawSite, safe="")}'
                )
        except Exception:
            pass
        return url

    def _get_m3u8_content(self, url, referer):
        headers = {
            'Accept': '*/*',
            'Accept-Language': 'zh-TW,zh;q=0.9,en;q=0.8',
            'Origin': self.rawSite,
        }
        txt = self._http(url, referer=referer, timeout=10, raw=False, headers=headers, method='GET')
        return txt or None

    def _is_ad_segment(self, uri, dur=0, prev_tags=None):
        u = (uri or '').strip().lower()
        if not u:
            return False
        if any(w in u for w in _AD_WORDS):
            return True
        try:
            d = float(dur)
            if 0 < d <= 0.6 and any(k in u for k in ('ad', 'promo', 'bumper', 'pre', 'post')):
                return True
        except Exception:
            pass
        return False

    def _parse_m3u8_segments(self, text):
        lines = [x.strip() for x in (text or '').replace('\r', '').split('\n') if x.strip()]
        header, segments, tail = [], [], []
        pending_tags = []
        media_sequence = 0
        target_duration = 0.0
        started = False
        i = 0
        while i < len(lines):
            line = lines[i]
            if line.startswith('#EXT-X-MEDIA-SEQUENCE'):
                try:
                    media_sequence = int(line.split(':', 1)[1])
                except Exception:
                    pass
                (pending_tags if started else header).append(line)
            elif line.startswith('#EXT-X-TARGETDURATION'):
                try:
                    target_duration = float(line.split(':', 1)[1])
                except Exception:
                    pass
                (pending_tags if started else header).append(line)
            elif line.startswith('#EXTINF'):
                started = True
                dur = target_duration or 3.0
                m = _EXTINF_DUR_RE.search(line)
                if m:
                    try:
                        dur = float(m.group(1))
                    except Exception:
                        pass
                tags = pending_tags + [line]
                pending_tags = []
                uri = ''
                j = i + 1
                while j < len(lines):
                    if lines[j].startswith('#'):
                        tags.append(lines[j])
                        j += 1
                        continue
                    uri = lines[j]
                    break
                if uri:
                    segments.append({'tags': tags, 'uri': uri, 'dur': dur})
                    i = j
                else:
                    tail.extend(tags)
            elif line.startswith('#EXT-X-ENDLIST'):
                tail.append(line)
            elif line.startswith('#'):
                (pending_tags if started else header).append(line)
            else:
                started = True
                dur = target_duration or 3.0
                segments.append({'tags': pending_tags, 'uri': line, 'dur': dur})
                pending_tags = []
            i += 1
        return header, segments, tail, media_sequence, target_duration

    def _segment_host_key(self, uri, base_url):
        try:
            full = urljoin(base_url, uri)
            p = urlsplit(full)
            path = _LAST_SEG_RE.sub('/', p.path or '/')
            return (p.netloc.lower(), path.lower())
        except Exception:
            return ('', '')

    def _main_path_marker(self, m3u8_url):
        try:
            p = urlsplit(m3u8_url).path
            for pat in (_MAIN_HLS_PATH_RE, _MAIN_DAY_PATH_RE):
                m = pat.search(p)
                if m:
                    return m.group(1).lower()
        except Exception:
            pass
        return ''

    def _clean_m3u8(self, m3u8_text, m3u8_url='', referer='', skip_seconds=25):
        text = (m3u8_text or '').replace('\r', '')
        if '#EXT-X-STREAM-INF' in text:
            out = []
            last_stream = False
            for raw in text.splitlines():
                line = raw.strip()
                if not line:
                    continue
                if line.startswith('#'):
                    out.append(line)
                    last_stream = line.startswith('#EXT-X-STREAM-INF')
                else:
                    abs_url = urljoin(m3u8_url, line)
                    if last_stream or '.m3u8' in line.lower():
                        out.append(self._proxy_m3u8_url(abs_url, referer or self.rawSite))
                    else:
                        out.append(abs_url)
                    last_stream = False
            return '\n'.join(out) + '\n'

        header, segments, tail, media_sequence, target_duration = self._parse_m3u8_segments(text)
        if not segments:
            return text

        marker = self._main_path_marker(m3u8_url)
        host_cache = {}
        stat = {}
        for seg in segments:
            uri = seg.get('uri', '')
            if uri not in host_cache:
                abs_u = urljoin(m3u8_url, uri)
                p = urlsplit(abs_u)
                host_key = (p.netloc.lower(), _LAST_SEG_RE.sub('/', p.path or '/').lower())
                host_cache[uri] = (abs_u, p.path.lower(), host_key)
            _, _, key = host_cache[uri]
            stat[key] = stat.get(key, 0.0) + float(seg.get('dur') or 0.0)

        main_key = max(stat.items(), key=lambda x: x[1])[0] if stat else ('', '')
        total_dur = sum(stat.values()) or 0.0
        main_dur = stat.get(main_key, 0.0)

        cleaned = []
        removed = 0
        for idx, seg in enumerate(segments):
            _, path_low, key = host_cache[seg.get('uri', '')]
            is_front = idx < 12
            is_ad = self._is_ad_segment(seg.get('uri', ''), seg.get('dur'), seg.get('tags'))
            if marker and marker not in path_low:
                is_ad = True
            tags_text = '\n'.join(seg.get('tags') or []).upper()
            if is_front and 'METHOD=NONE' in tags_text and marker and marker not in path_low:
                is_ad = True
            if (not is_ad) and is_front and total_dur > 0 and main_dur >= total_dur * 0.6:
                if key != main_key and stat.get(key, 0.0) <= 90.0:
                    is_ad = True
            if is_ad:
                removed += 1
                continue
            seg['_idx'] = idx
            cleaned.append(seg)

        if removed == 0 and len(segments) > 4:
            acc = 0.0
            cut = 0
            for idx, seg in enumerate(segments[:12]):
                _, _, key = host_cache[seg.get('uri', '')]
                if key == main_key and acc >= 3.0:
                    break
                acc += float(seg.get('dur') or target_duration or 3.0)
                cut = idx + 1
                if acc >= skip_seconds:
                    break
            if 0 < cut < len(segments):
                first_key = host_cache[segments[0].get('uri', '')][2]
                if first_key != main_key:
                    cleaned = segments[cut:]
                    removed = cut

        if not cleaned:
            cleaned = segments
            removed = 0

        new_lines = []
        has_m3u = False
        for line in header:
            if line.startswith('#EXTM3U'):
                has_m3u = True
            if line.startswith('#EXT-X-MEDIA-SEQUENCE') or line.startswith('#EXT-X-START'):
                continue
            if line.startswith('#EXT-X-KEY') and 'METHOD=NONE' in line.upper() and removed > 0:
                continue
            new_lines.append(line)
        if not has_m3u:
            new_lines.insert(0, '#EXTM3U')

        first_idx = cleaned[0].get('_idx', removed) if cleaned else removed
        new_lines.append(f'#EXT-X-MEDIA-SEQUENCE:{media_sequence + first_idx}')

        for seg in cleaned:
            for tag in seg.get('tags') or []:
                if tag.startswith('#EXT-X-KEY') or tag.startswith('#EXT-X-MAP'):
                    tag = _URI_ATTR_RE.sub(
                        lambda m: f'URI="{urljoin(m3u8_url, m.group(1))}"',
                        tag,
                    )
                new_lines.append(tag)
            new_lines.append(host_cache.get(seg.get('uri', ''), (urljoin(m3u8_url, seg.get('uri', '')),))[0])

        if tail:
            for line in tail:
                if line.startswith('#EXT-X-ENDLIST'):
                    new_lines.append(line)
        elif '#EXT-X-ENDLIST' in text:
            new_lines.append('#EXT-X-ENDLIST')

        return '\n'.join(new_lines) + '\n'

    def localProxy(self, param):
        if not isinstance(param, dict):
            param = {}
        do = param.get('type') or param.get('action') or param.get('do')
        url = param.get('url', '') or param.get('path', '')
        if do == 'm3u8' or (isinstance(url, str) and url.endswith('.m3u8')):
            try:
                referer = param.get('referer', '') or self.rawSite
                if isinstance(url, list):
                    url = url[0]
                if isinstance(referer, list):
                    referer = referer[0]
                url = unquote(url)
                referer = unquote(referer)
                text = self._get_m3u8_content(url, referer)
                if not text:
                    return [502, 'text/plain', 'm3u8 download failed']
                try:
                    from m3u8_cleaner import M3U8Cleaner
                    cleaner = M3U8Cleaner(raw_site=referer or self.rawSite)
                    cleaned = cleaner.clean(text, url, referer)
                except Exception:
                    cleaned = self._clean_m3u8(text, url, referer)
                return [200, 'application/vnd.apple.mpegurl', cleaned]
            except Exception as e:
                return [500, 'text/plain', f'proxy error: {e}\n{traceback.format_exc()}']

        data = self._fetch_pic(url)
        if data:
            return [200, _mime(data), data]
        return [404, 'text/plain', b'']

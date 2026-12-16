# -*- coding: utf-8 -*-
"""
杭州天气 - 好搭AI派
功能：在好搭AI派 1920x1080 窗口中展示杭州实时天气、详细环境数据与未来 5 日预报
      数据源：Open-Meteo（主，免注册免 Key）/ wttr.in（备用源）；天气图标取 icons/，背景图取 images/1.jpg
硬件：仅需网络，无外设依赖
依赖：pygame-ce 2.5.2 + Python 3.8 标准库（urllib / json / threading）
"""

import os
os.environ['LIBGL_ALWAYS_SOFTWARE'] = '1'   # 必须在 ALL import 之前设置，避免 Rockchip GPU 报错

import sys
import json
import math
import ssl
import random
import threading
import datetime
import urllib.request

import pygame
pygame.display.init()
pygame.font.init()

# ===== 日志标准模式（追加写 + 块缓冲 + stdout 分路）=====
_LOG_DIR = 'logs'
if not os.path.exists(_LOG_DIR):
    os.makedirs(_LOG_DIR, exist_ok=True)
_LOG_FILE = os.path.join(
    _LOG_DIR,
    'hangzhou_weather_%s.log' % datetime.datetime.now().strftime('%Y%m%d')
)


class _Logger:
    """同时写终端和日志文件"""

    def __init__(self, file_path):
        self.terminal = sys.stdout
        # 行缓冲：日志实时落盘，运行中可随时 tail 查看
        self.log = open(file_path, 'a', buffering=1, encoding='utf-8')

    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)
        # 遇到换行立即刷盘，避免块缓冲导致运行期间日志文件为空
        if '\n' in message:
            try:
                self.log.flush()
            except Exception:
                pass

    def flush(self):
        try:
            self.terminal.flush()
        except Exception:
            pass
        self.log.flush()


sys.stdout = _Logger(_LOG_FILE)
sys.stderr = sys.stdout

print('=' * 60)
print('杭州天气 启动于 %s' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
print('日志文件: %s' % _LOG_FILE)
print('=' * 60)

# ============================================================
# 配置区
# ============================================================
WIDTH, HEIGHT = 1920, 1080          # 窗口分辨率（默认横屏窗口模式）
FPS = 30

CITY_NAME = '杭州'
CITY_LAT = 30.2741                  # 杭州纬度
CITY_LON = 120.1551                 # 杭州经度

REFRESH_SECONDS = 600               # 自动刷新间隔（秒）
RETRY_SECONDS = 60                  # 获取失败后的重试间隔（秒）

FONT_DIR = '/home/cxdz/jupyter/assets'      # 好搭AI派字体目录（绝对路径）
FONT_CANDIDATES = ['PingFang_Bold.ttf', 'simhei.ttf', 'WenQuanWeiMiHei.ttf', 'msyhbd.ttc']
BG_IMAGE = os.path.join('images', '1.jpg')
ICON_DIR = 'icons'
CACHE_FILE = os.path.join(_LOG_DIR, 'hangzhou_weather_cache.json')   # 上次成功数据缓存

# 颜色
WHITE = (255, 255, 255)
LIGHT = (226, 232, 240)
ACCENT = (86, 196, 255)
GOLD = (255, 210, 90)
MUTED = (170, 182, 200)
WARN = (255, 138, 128)

# 天气类型常量
WEATHER_SUNNY = '晴'
WEATHER_CLOUDY = '多云'
WEATHER_OVERCAST = '阴'
WEATHER_LIGHT_RAIN = '小雨'
WEATHER_HEAVY_RAIN = '大雨'
WEATHER_THUNDER = '雷阵雨'
WEATHER_LIGHT_SNOW = '小雪'
WEATHER_HEAVY_SNOW = '大雪'
WEATHER_FOG = '雾'

# 天气图标文件映射（icons/ 文件夹，相对路径）
WEATHER_ICONS = {
    WEATHER_SUNNY: 'weather_sunny.png',
    WEATHER_CLOUDY: 'weather_cloudy.png',
    WEATHER_OVERCAST: 'weather_overcast.png',
    WEATHER_LIGHT_RAIN: 'weather_light_rain.png',
    WEATHER_HEAVY_RAIN: 'weather_heavy_rain.png',
    WEATHER_THUNDER: 'weather_thunder.png',
    WEATHER_LIGHT_SNOW: 'weather_light_snow.png',
    WEATHER_HEAVY_SNOW: 'weather_heavy_snow.png',
    WEATHER_FOG: 'weather_fog.png',
}

# 各天气对应的背景渐变底色（顶部色, 底部色）
WEATHER_COLORS = {
    WEATHER_SUNNY: ((255, 160, 70), (255, 215, 130)),
    WEATHER_CLOUDY: ((110, 145, 195), (175, 200, 230)),
    WEATHER_OVERCAST: ((85, 95, 115), (135, 145, 165)),
    WEATHER_LIGHT_RAIN: ((65, 95, 145), (105, 135, 175)),
    WEATHER_HEAVY_RAIN: ((45, 65, 105), (85, 105, 145)),
    WEATHER_THUNDER: ((55, 55, 85), (95, 95, 135)),
    WEATHER_LIGHT_SNOW: ((175, 195, 225), (215, 225, 240)),
    WEATHER_HEAVY_SNOW: ((145, 165, 205), (195, 210, 235)),
    WEATHER_FOG: ((155, 155, 165), (195, 195, 205)),
}

# 全局运行状态
STATE = {
    'data': None,        # 天气数据 dict
    'error': '',         # 最近一次失败原因
    'version': 0,        # 数据版本号（用于刷新缓存画面）
    'fetching': False,   # 是否正在抓取
    'last_fetch': 0.0,   # 最近一次抓取时间（time.time()）
}


# ============================================================
# 网络请求工具
# ============================================================
_CTX_VERIFIED = ssl.create_default_context()
_CTX_UNVERIFIED = ssl._create_unverified_context()


def http_get_json(url, timeout=8):
    """GET 请求并解析 JSON；证书校验失败时自动用免校验上下文重试一次"""
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (X11; Linux aarch64) haoda-aipai/1.0',
        'Accept': 'application/json',
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_CTX_VERIFIED) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except Exception as exc:
        print('[网络] 首次请求失败(%s)，改用免证书校验重试' % exc)
        with urllib.request.urlopen(req, timeout=timeout, context=_CTX_UNVERIFIED) as resp:
            return json.loads(resp.read().decode('utf-8'))


# ============================================================
# 天气代码解析
# ============================================================
def kmh_to_beaufort(speed):
    """风速 km/h 转蒲福风级中文描述"""
    try:
        speed = float(speed)
    except Exception:
        return '微风'
    if speed < 1:
        return '微风'
    elif speed < 6:
        return '1级'
    elif speed < 12:
        return '2级'
    elif speed < 20:
        return '3级'
    elif speed < 29:
        return '4级'
    elif speed < 39:
        return '5级'
    elif speed < 50:
        return '6级'
    elif speed < 62:
        return '7级'
    elif speed < 75:
        return '8级'
    return '9级以上'


def parse_wind_direction(deg):
    """风向角度转中文方位"""
    try:
        deg = float(deg)
    except Exception:
        deg = 0
    dirs = ['北', '东北', '东', '东南', '南', '西南', '西', '西北']
    idx = int(((deg + 22.5) % 360) // 45)
    return dirs[idx]


def parse_weather_code(code):
    """WMO 天气代码转中文（Open-Meteo）"""
    try:
        code = int(code)
    except Exception:
        return WEATHER_OVERCAST
    if code == 0:
        return WEATHER_SUNNY
    elif code in (1, 2):
        return WEATHER_CLOUDY
    elif code == 3:
        return WEATHER_OVERCAST
    elif code in (45, 48):
        return WEATHER_FOG
    elif code in (51, 53, 55, 56, 57):
        return WEATHER_LIGHT_RAIN
    elif code in (61, 63, 65, 66, 67, 80, 81):
        return WEATHER_HEAVY_RAIN
    elif code in (82, 95, 96, 99):
        return WEATHER_THUNDER
    elif code in (71, 73, 75, 77):
        return WEATHER_LIGHT_SNOW
    elif code in (85, 86):
        return WEATHER_HEAVY_SNOW
    return WEATHER_CLOUDY


def parse_wwo_code(code):
    """WWO 天气代码转中文（wttr.in 备用源）"""
    try:
        code = int(code)
    except Exception:
        return WEATHER_OVERCAST
    if code == 113:
        return WEATHER_SUNNY
    elif code in (116,):
        return WEATHER_CLOUDY
    elif code in (119, 122):
        return WEATHER_OVERCAST
    elif code in (143, 248, 260):
        return WEATHER_FOG
    elif code in (176, 263, 266, 293, 296, 353):
        return WEATHER_LIGHT_RAIN
    elif code in (299, 302, 305, 308, 356, 359):
        return WEATHER_HEAVY_RAIN
    elif code in (200, 386, 389, 392, 395):
        return WEATHER_THUNDER
    elif code in (179, 182, 185, 227, 230, 317, 320, 323, 326, 329, 332, 335, 338, 350, 362, 365, 368, 371, 374, 377):
        return WEATHER_LIGHT_SNOW
    return WEATHER_CLOUDY


def uv_level(uv_index):
    """紫外线指数转中文等级"""
    try:
        v = float(uv_index)
    except Exception:
        return '弱'
    if v >= 8:
        return '极强'
    elif v >= 6:
        return '强'
    elif v >= 3:
        return '中'
    return '弱'


def aqi_level(aqi):
    """空气质量指数转中文等级"""
    try:
        v = float(aqi)
    except Exception:
        return '优'
    if v > 150:
        return '中度污染'
    elif v > 100:
        return '轻度污染'
    elif v > 50:
        return '良'
    return '优'


# ============================================================
# 数据抓取
# ============================================================
def fetch_open_meteo():
    """主数据源：Open-Meteo（免注册免 Key）"""
    url = (
        'https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s'
        '&current_weather=true'
        '&hourly=relative_humidity_2m,pressure_msl,visibility,apparent_temperature,uv_index'
        '&daily=weathercode,temperature_2m_max,temperature_2m_min,sunrise,sunset'
        '&timezone=Asia%%2FShanghai&forecast_days=6'
    ) % (CITY_LAT, CITY_LON)
    data = http_get_json(url)

    current = data.get('current_weather', {})
    hourly = data.get('hourly', {})
    daily = data.get('daily', {})

    temp = current.get('temperature', 0)
    wspeed = current.get('windspeed', 0)
    wdir = current.get('winddirection', 0)
    wcode = current.get('weathercode', 3)
    now_str = current.get('time', '')

    time_list = hourly.get('time', [])
    idx = time_list.index(now_str) if now_str in time_list else 0

    humidity = hourly.get('relative_humidity_2m', [0])[idx]
    pressure = hourly.get('pressure_msl', [0])[idx]
    visibility = hourly.get('visibility', [10000])[idx] / 1000.0
    feel_temp = hourly.get('apparent_temperature', [0])[idx]
    uv_index = hourly.get('uv_index', [0])[idx]

    high = daily.get('temperature_2m_max', [0])[0]
    low = daily.get('temperature_2m_min', [0])[0]
    sunrise = (daily.get('sunrise', [''])[0] or '')[11:16]
    sunset = (daily.get('sunset', [''])[0] or '')[11:16]

    # 空气质量（独立接口，失败不影响主数据）
    us_aqi = 50
    try:
        aqi_url = (
            'https://air-quality-api.open-meteo.com/v1/air-quality'
            '?latitude=%s&longitude=%s&current=us_aqi&timezone=Asia%%2FShanghai'
        ) % (CITY_LAT, CITY_LON)
        aqi_data = http_get_json(aqi_url, timeout=6)
        us_aqi = aqi_data.get('current', {}).get('us_aqi', 50)
    except Exception as exc:
        print('[数据] 空气质量获取失败，使用默认值: %s' % exc)

    weather_type = parse_weather_code(wcode)
    wind_scale = kmh_to_beaufort(wspeed)
    if wind_scale == '微风':
        wind_str = '微风'
    else:
        wind_str = '%s风 %s' % (parse_wind_direction(wdir), wind_scale)

    # 未来 5 日预报
    forecast = []
    d_time = daily.get('time', [])
    d_code = daily.get('weathercode', [])
    d_max = daily.get('temperature_2m_max', [])
    d_min = daily.get('temperature_2m_min', [])
    for i in range(min(5, len(d_time))):
        try:
            dt = datetime.datetime.strptime(d_time[i], '%Y-%m-%d')
        except Exception:
            continue
        week = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'][dt.weekday()]
        forecast.append({
            'label': '今日' if i == 0 else ('明日' if i == 1 else week),
            'date': '%d/%d' % (dt.month, dt.day),
            'weather': parse_weather_code(d_code[i] if i < len(d_code) else 3),
            'high': round(d_max[i] if i < len(d_max) else 0),
            'low': round(d_min[i] if i < len(d_min) else 0),
        })

    return {
        'status': 'ok',
        'source': 'Open-Meteo',
        'city': CITY_NAME,
        'temp': round(temp),
        'weather': weather_type,
        'humidity': round(humidity),
        'wind': wind_str,
        'pressure': round(pressure),
        'visibility': round(visibility, 1),
        'uv': uv_level(uv_index),
        'aqi': int(us_aqi) if us_aqi else 50,
        'quality': aqi_level(us_aqi),
        'feel': round(feel_temp),
        'high': round(high),
        'low': round(low),
        'sunrise': sunrise or '--:--',
        'sunset': sunset or '--:--',
        'forecast': forecast,
    }


def fetch_wttr():
    """备用数据源：wttr.in（免注册免 Key）"""
    url = 'https://wttr.in/%s?format=j1&lang=zh' % urllib.request.quote(CITY_NAME)
    d = http_get_json(url, timeout=10)

    cur = d.get('current_condition', [{}])[0]
    weather_list = d.get('weather', [])

    temp = cur.get('temp_C', 0)
    humidity = cur.get('humidity', 0)
    pressure = cur.get('pressure', 1013)
    visibility = float(cur.get('visibility', 10))
    uv_index = cur.get('uvIndex', 0)
    wcode = cur.get('weatherCode', 119)
    wind_kmph = cur.get('windspeedKmph', 0)
    wind_dir = cur.get('winddir16Point', 'N')

    dir_map = {
        'N': '北', 'NNE': '东北', 'NE': '东北', 'ENE': '东北',
        'E': '东', 'ESE': '东南', 'SE': '东南', 'SSE': '东南',
        'S': '南', 'SSW': '西南', 'SW': '西南', 'WSW': '西南',
        'W': '西', 'WNW': '西北', 'NW': '西北', 'NNW': '西北',
    }
    wind_scale = kmh_to_beaufort(wind_kmph)
    if wind_scale == '微风':
        wind_str = '微风'
    else:
        wind_str = '%s风 %s' % (dir_map.get(wind_dir, '北'), wind_scale)

    high = weather_list[0].get('maxtempC', 0) if weather_list else 0
    low = weather_list[0].get('mintempC', 0) if weather_list else 0
    astronomy = weather_list[0].get('astronomy', [{}])[0] if weather_list else {}

    forecast = []
    for i, item in enumerate(weather_list[:5]):
        try:
            dt = datetime.datetime.strptime(item.get('date', ''), '%Y-%m-%d')
            week = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'][dt.weekday()]
            date_label = '%d/%d' % (dt.month, dt.day)
        except Exception:
            week = '--'
            date_label = '--'
        hourly = item.get('hourly', [])
        mid_code = hourly[4].get('weatherCode', 119) if len(hourly) > 4 else 119
        forecast.append({
            'label': '今日' if i == 0 else ('明日' if i == 1 else week),
            'date': date_label,
            'weather': parse_wwo_code(mid_code),
            'high': int(item.get('maxtempC', 0)),
            'low': int(item.get('mintempC', 0)),
        })

    return {
        'status': 'ok',
        'source': 'wttr.in',
        'city': CITY_NAME,
        'temp': int(temp),
        'weather': parse_wwo_code(wcode),
        'humidity': int(humidity),
        'wind': wind_str,
        'pressure': int(pressure),
        'visibility': round(visibility, 1),
        'uv': uv_level(uv_index),
        'aqi': 50,
        'quality': '暂无',
        'feel': int(cur.get('FeelsLikeC', temp)),
        'high': int(high),
        'low': int(low),
        'sunrise': astronomy.get('sunrise', '--:--'),
        'sunset': astronomy.get('sunset', '--:--'),
        'forecast': forecast,
    }


def load_cache():
    """读取上次成功获取的天气缓存"""
    try:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, 'r', encoding='utf-8') as fp:
                data = json.load(fp)
            data['source'] = data.get('source', '缓存') + '(缓存)'
            return data
    except Exception as exc:
        print('[缓存] 读取失败: %s' % exc)
    return None


def save_cache(data):
    """保存本次成功获取的天气数据，供断网时展示"""
    try:
        with open(CACHE_FILE, 'w', encoding='utf-8') as fp:
            json.dump(data, fp, ensure_ascii=False)
    except Exception as exc:
        print('[缓存] 写入失败: %s' % exc)


def fetch_worker():
    """后台线程：抓取天气数据（不阻塞界面）"""
    data = None
    errors = []
    try:
        data = fetch_open_meteo()
        print('[数据] Open-Meteo 获取成功：%s %s°C' % (data['weather'], data['temp']))
    except Exception as exc:
        errors.append('Open-Meteo: %s' % exc)
        print('[数据] Open-Meteo 获取失败: %s' % exc)

    if data is None:
        try:
            data = fetch_wttr()
            print('[数据] wttr.in 获取成功：%s %s°C' % (data['weather'], data['temp']))
        except Exception as exc:
            errors.append('wttr.in: %s' % exc)
            print('[数据] wttr.in 获取失败: %s' % exc)

    if data is not None:
        data['updated'] = datetime.datetime.now().strftime('%H:%M:%S')
        data['stale'] = False
        STATE['data'] = data
        STATE['error'] = ''
        save_cache(data)
    else:
        STATE['error'] = ' | '.join(errors)
        # 抓取全失败时，沿用缓存数据（若有），仅标记为过期
        if STATE['data'] is None:
            cached = load_cache()
            if cached is not None:
                cached['stale'] = True
                cached['updated'] = cached.get('updated', '--:--:--')
                STATE['data'] = cached
                print('[数据] 全部数据源失败，展示缓存数据')
    STATE['version'] += 1
    STATE['fetching'] = False


def start_fetch():
    """启动一次后台抓取"""
    if STATE['fetching']:
        return
    STATE['fetching'] = True
    STATE['last_fetch'] = datetime.datetime.now().timestamp()
    t = threading.Thread(target=fetch_worker, daemon=True)
    t.start()


# ============================================================
# 资源加载（字体 / 图标 / 背景）
# ============================================================
def pick_font_path():
    """按优先级挑选可用的中文字体文件"""
    for name in FONT_CANDIDATES:
        path = os.path.join(FONT_DIR, name)
        if os.path.exists(path):
            return path
    for name in ['/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
                 '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc']:
        if os.path.exists(name):
            return name
    print('[字体] 未找到中文字体文件，中文可能显示为方块')
    return None


def make_font(font_path, size):
    """创建字体对象"""
    try:
        if font_path:
            return pygame.font.Font(font_path, size)
    except Exception as exc:
        print('[字体] 加载失败 %s: %s' % (font_path, exc))
    return pygame.font.Font(None, size)


_icon_masters = {}   # 原图缓存 {天气: Surface}
_icon_cache = {}     # 缩放缓存 {(天气, 边长): Surface}


def load_weather_icons():
    """一次性加载 icons/ 下的天气图标（必须在 set_mode 之后调用）"""
    for weather, fname in WEATHER_ICONS.items():
        path = os.path.join(ICON_DIR, fname)
        if not os.path.exists(path):
            print('[图标] 缺少天气图标（将用手绘代替）: %s' % path)
            continue
        try:
            _icon_masters[weather] = pygame.image.load(path).convert_alpha()
        except Exception as exc:
            print('[图标] 加载失败 %s: %s' % (fname, exc))


def get_weather_icon(weather, box):
    """取指定边长的天气图标 Surface（最近邻缩放，按尺寸缓存）"""
    key = (weather, box)
    if key not in _icon_cache:
        master = _icon_masters.get(weather)
        if master is None:
            return None
        _icon_cache[key] = pygame.transform.scale(master, (box, box))
    return _icon_cache[key]


def draw_weather_icon(surface, weather, center, box):
    """绘制天气图标，缺图时回退为手绘图标"""
    icon = get_weather_icon(weather, box)
    if icon is not None:
        surface.blit(icon, icon.get_rect(center=center))
        return
    draw_vector_icon(surface, weather, center, box)


def draw_vector_icon(surface, weather, center, box):
    """手绘兜底天气图标"""
    cx, cy = center
    r = box // 2

    def cloud(center_xy, radius, color, outline):
        x, y = center_xy
        pygame.draw.circle(surface, color, (x - radius // 2, y + radius // 4), max(6, radius // 2))
        pygame.draw.circle(surface, color, (x + radius // 2, y + radius // 4), max(6, radius // 2))
        pygame.draw.circle(surface, color, (x, y - radius // 4), max(8, radius // 2))
        pygame.draw.rect(surface, color, (x - radius, y, radius * 2, max(8, radius // 2)))
        pygame.draw.circle(surface, outline, (x, y - radius // 4), max(8, radius // 2), 2)

    if weather == WEATHER_SUNNY:
        for i in range(12):
            ang = i * math.pi / 6
            x1 = cx + math.cos(ang) * (r * 0.6)
            y1 = cy + math.sin(ang) * (r * 0.6)
            x2 = cx + math.cos(ang) * (r * 0.95)
            y2 = cy + math.sin(ang) * (r * 0.95)
            pygame.draw.line(surface, (255, 220, 100), (x1, y1), (x2, y2), 4)
        pygame.draw.circle(surface, (255, 220, 100), (cx, cy), int(r * 0.5))
    elif weather in (WEATHER_CLOUDY, WEATHER_OVERCAST):
        color = (245, 245, 255) if weather == WEATHER_CLOUDY else (180, 185, 200)
        cloud((cx, cy), int(r * 0.8), color, (140, 150, 175))
    elif weather in (WEATHER_LIGHT_RAIN, WEATHER_HEAVY_RAIN):
        cloud((cx, cy - int(r * 0.25)), int(r * 0.75), (200, 210, 230), (140, 150, 180))
        for i in range(4):
            x = cx - int(r * 0.6) + i * int(r * 0.4)
            pygame.draw.line(surface, (120, 180, 240), (x, cy + int(r * 0.2)), (x - 6, cy + int(r * 0.6)), 4)
    elif weather == WEATHER_THUNDER:
        cloud((cx, cy - int(r * 0.3)), int(r * 0.75), (110, 110, 140), (70, 70, 100))
        pts = [(cx - 6, cy), (cx + 14, cy), (cx, cy + 22), (cx + 12, cy + 22),
               (cx - 6, cy + int(r * 0.7)), (cx + 4, cy + 30), (cx - 10, cy + 30)]
        pygame.draw.polygon(surface, (255, 230, 80), pts)
    elif weather in (WEATHER_LIGHT_SNOW, WEATHER_HEAVY_SNOW):
        cloud((cx, cy - int(r * 0.25)), int(r * 0.75), (225, 235, 248), (160, 175, 200))
        for i in range(4):
            x = cx - int(r * 0.6) + i * int(r * 0.4)
            pygame.draw.circle(surface, (255, 255, 255), (x, cy + int(r * 0.45)), 5)
    elif weather == WEATHER_FOG:
        for i in range(3):
            y = cy - int(r * 0.4) + i * int(r * 0.4)
            offset = (i % 2) * 12
            pygame.draw.line(surface, (225, 228, 240),
                             (cx - r + offset, y), (cx + r - offset, y), 8)


# ============================================================
# 粒子系统（雨 / 雪 / 雾 动态氛围）
# ============================================================
class ParticleSystem:
    """根据天气类型生成并更新动态粒子"""

    def __init__(self):
        self.weather = None
        self.particles = []

    def switch(self, weather):
        if weather == self.weather:
            return
        self.weather = weather
        self.particles = []
        if weather in (WEATHER_LIGHT_RAIN, WEATHER_HEAVY_RAIN, WEATHER_THUNDER):
            count = 90 if weather == WEATHER_LIGHT_RAIN else 150
            for _ in range(count):
                self.particles.append({
                    'x': random.uniform(0, WIDTH), 'y': random.uniform(0, HEIGHT),
                    'vy': random.uniform(620, 900), 'vx': -80.0, 'length': random.randint(16, 34),
                })
        elif weather in (WEATHER_LIGHT_SNOW, WEATHER_HEAVY_SNOW):
            count = 60 if weather == WEATHER_LIGHT_SNOW else 110
            for _ in range(count):
                self.particles.append({
                    'x': random.uniform(0, WIDTH), 'y': random.uniform(0, HEIGHT),
                    'vy': random.uniform(40, 90), 'vx': random.uniform(-25, 25),
                    'size': random.randint(3, 7), 'phase': random.uniform(0, math.pi * 2),
                })

    def update_and_draw(self, surface, dt):
        if not self.particles:
            return
        snow = self.weather in (WEATHER_LIGHT_SNOW, WEATHER_HEAVY_SNOW)
        for p in self.particles:
            p['y'] += p['vy'] * dt
            if snow:
                p['phase'] += dt * 3.0
                p['x'] += (p['vx'] + math.sin(p['phase']) * 25) * dt
            else:
                p['x'] += p['vx'] * dt
            if p['y'] > HEIGHT:
                p['y'] = -30
                p['x'] = random.uniform(0, WIDTH)
            if p['x'] < -40:
                p['x'] = WIDTH + 40
            if snow:
                pygame.draw.circle(surface, (240, 248, 255), (int(p['x']), int(p['y'])), p['size'])
            else:
                pygame.draw.line(surface, (170, 200, 235),
                                 (p['x'], p['y']),
                                 (p['x'] + p['vx'] * 0.03, p['y'] + p['length']), 2)


# ============================================================
# 绘制工具
# ============================================================
def draw_text(surface, text, font, color, pos, anchor='topleft', shadow=True):
    """绘制带阴影的文字，返回文字矩形"""
    text_surf = font.render(text, True, color)
    rect = text_surf.get_rect(**{anchor: pos})
    if shadow:
        shadow_surf = font.render(text, True, (0, 0, 0))
        surface.blit(shadow_surf, (rect.x + 1, rect.y + 2))
    surface.blit(text_surf, rect)
    return rect


def draw_panel(surface, rect, fill_alpha=110, border=ACCENT, radius=18, border_width=2):
    """绘制半透明圆角面板"""
    x, y, w, h = rect
    panel = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(panel, (0, 0, 0, fill_alpha), panel.get_rect(), border_radius=radius)
    pygame.draw.rect(panel, border, panel.get_rect(), border_width, border_radius=radius)
    surface.blit(panel, (x, y))


def lerp_color(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


# ============================================================
# 主程序
# ============================================================
def main():
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption('杭州天气 - 好搭AI派')
    clock = pygame.time.Clock()

    font_path = pick_font_path()
    print('[字体] 使用字体: %s' % font_path)

    font_title = make_font(font_path, 58)
    font_clock = make_font(font_path, 38)
    font_sub = make_font(font_path, 22)
    font_city = make_font(font_path, 62)
    font_small = make_font(font_path, 24)
    font_temp = make_font(font_path, 168)
    font_degree = make_font(font_path, 62)
    font_weather = make_font(font_path, 54)
    font_mid = make_font(font_path, 34)
    font_label = make_font(font_path, 27)
    font_value = make_font(font_path, 40)
    font_btn = make_font(font_path, 30)
    font_fore_title = make_font(font_path, 34)
    font_fore_label = make_font(font_path, 32)
    font_fore_date = make_font(font_path, 24)
    font_fore_weather = make_font(font_path, 28)
    font_fore_temp = make_font(font_path, 32)

    # 背景图加载
    background_img = None
    if os.path.exists(BG_IMAGE):
        try:
            bg = pygame.image.load(BG_IMAGE).convert()
            background_img = pygame.transform.scale(bg, (WIDTH, HEIGHT))
            print('[背景] 已加载 %s' % BG_IMAGE)
        except Exception as exc:
            print('[背景] 加载失败 %s: %s' % (BG_IMAGE, exc))
    else:
        print('[背景] 未找到 %s，使用纯色渐变底' % BG_IMAGE)

    load_weather_icons()

    # 天气滤镜层缓存 {天气: Surface}
    overlay_cache = {}

    def get_overlay(weather):
        if weather not in overlay_cache:
            top, bottom = WEATHER_COLORS.get(weather, ((60, 70, 100), (110, 130, 170)))
            surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            step = 4
            for y in range(0, HEIGHT, step):
                t = y / float(max(1, HEIGHT - 1))
                color = lerp_color(top, bottom, t)
                pygame.draw.rect(surf, (color[0], color[1], color[2], 165), (0, y, WIDTH, step))
            overlay_cache[weather] = surf.convert_alpha()
        return overlay_cache[weather]

    # 背景合成层缓存 {天气: Surface}（背景图 + 天气滤镜 + 暗化，只构建一次）
    background_cache = {}

    def get_background(weather):
        if weather not in background_cache:
            surf = pygame.Surface((WIDTH, HEIGHT)).convert()
            if background_img is not None:
                surf.blit(background_img, (0, 0))
            else:
                surf.fill((26, 32, 46))
            surf.blit(get_overlay(weather), (0, 0))
            dark = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            dark.fill((0, 0, 0, 55))
            surf.blit(dark, (0, 0))
            background_cache[weather] = surf
        return background_cache[weather]

    particles = ParticleSystem()
    particles.switch(WEATHER_CLOUDY)

    # 内容层缓存（主卡 + 详情卡 + 预报卡，数据变化才重建）
    content_cache = {'key': None, 'surface': None}

    def build_content(data):
        """构建内容层画面（静态部分，缓存复用）"""
        surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        ok = data is not None and data.get('status') == 'ok'

        # ---------- 左侧当前天气主卡 ----------
        card = (60, 140, 760, 520)
        draw_panel(surf, card, fill_alpha=118)
        cx, cy = card[0], card[1]

        draw_text(surf, CITY_NAME, font_city, WHITE, (cx + 40, cy + 24))
        updated = data.get('updated', '--:--:--') if ok else '--:--:--'
        draw_text(surf, '更新 ' + updated, font_small, MUTED,
                  (cx + card[2] - 38, cy + 46), anchor='topright', shadow=False)

        if ok:
            temp_str = str(data['temp'])
            weather_str = data['weather']
        else:
            temp_str = '--'
            weather_str = '获取中...' if data is None else '获取失败'

        temp_rect = font_temp.render(temp_str, True, WHITE).get_rect(topleft=(cx + 34, cy + 96))
        shadow_surf = font_temp.render(temp_str, True, (0, 0, 0))
        for dx, dy in [(-2, 2), (2, 2), (0, 3)]:
            surf.blit(shadow_surf, (temp_rect.x + dx, temp_rect.y + dy))
        surf.blit(font_temp.render(temp_str, True, WHITE), temp_rect)
        draw_text(surf, '°C', font_degree, GOLD,
                  (temp_rect.right + 8, temp_rect.y + 96), anchor='topleft')

        draw_text(surf, weather_str, font_weather, ACCENT, (cx + 42, cy + 342))

        if ok:
            draw_weather_icon(surf, data['weather'], (cx + 610, cy + 210), 230)
            high_low_feel = '最高 %d°    最低 %d°    体感 %d°' % (data['high'], data['low'], data['feel'])
            draw_text(surf, high_low_feel, font_mid, LIGHT, (cx + 42, cy + 418))
            source_str = '数据来源：%s    自动刷新间隔 %d 分钟' % (data.get('source', '--'), REFRESH_SECONDS // 60)
            if data.get('stale'):
                source_str = '离线缓存数据（网络异常，正在重试）'
            draw_text(surf, source_str, font_small, MUTED, (cx + 42, cy + 476), shadow=False)
        else:
            draw_weather_icon(surf, WEATHER_OVERCAST, (cx + 610, cy + 210), 230)
            draw_text(surf, '请检查设备网络连接', font_mid, LIGHT, (cx + 42, cy + 418))
            err_text = (STATE.get('error') or '正在连接天气服务器...')[:46]
            draw_text(surf, err_text, font_small, MUTED, (cx + 42, cy + 476), shadow=False)

        # ---------- 右侧详细信息网格（2 列 x 4 行） ----------
        grid_x, grid_y, grid_w, grid_h = 860, 140, 1000, 520
        draw_panel(surf, (grid_x, grid_y, grid_w, grid_h), fill_alpha=100)
        draw_text(surf, '环境详情', font_fore_title, GOLD, (grid_x + 28, grid_y + 16))
        draw_text(surf, 'Hangzhou · Zhejiang', font_small, MUTED,
                  (grid_x + grid_w - 28, grid_y + 26), anchor='topright', shadow=False)

        if ok:
            items = [
                ('湿度', '%d %%' % data['humidity']),
                ('风力', data['wind']),
                ('气压', '%d hPa' % data['pressure']),
                ('能见度', '%s km' % data['visibility']),
                ('紫外线', data['uv']),
                ('空气质量', '%d %s' % (data['aqi'], data['quality'])),
                ('日出', data['sunrise']),
                ('日落', data['sunset']),
            ]
        else:
            items = [('湿度', '--'), ('风力', '--'), ('气压', '--'), ('能见度', '--'),
                     ('紫外线', '--'), ('空气质量', '--'), ('日出', '--'), ('日落', '--')]

        box_w, box_h = 480, 105
        for i, (label, value) in enumerate(items):
            col = i % 2
            row = i // 2
            bx = grid_x + 14 + col * (box_w + 12)
            by = grid_y + 74 + row * 110
            draw_panel(surf, (bx, by, box_w, box_h), fill_alpha=88, border=(90, 120, 165),
                       radius=12, border_width=1)
            draw_text(surf, label, font_label, MUTED, (bx + 24, by + 18), shadow=False)
            draw_text(surf, value, font_value, WHITE, (bx + box_w - 24, by + 50),
                      anchor='bottomright')

        # ---------- 底部未来 5 日预报 ----------
        fc_rect = (60, 700, 1800, 320)
        draw_panel(surf, fc_rect, fill_alpha=100)
        draw_text(surf, '未来 5 日预报', font_fore_title, GOLD, (fc_rect[0] + 28, fc_rect[1] + 14))

        forecast = data.get('forecast', []) if ok else []
        card_w, card_h = 332, 226
        for i in range(5):
            bx = fc_rect[0] + 20 + i * (card_w + 20)
            by = fc_rect[1] + 74
            draw_panel(surf, (bx, by, card_w, card_h), fill_alpha=88, border=(90, 120, 165),
                       radius=14, border_width=1)
            if i < len(forecast):
                item = forecast[i]
                label_color = GOLD if i == 0 else LIGHT
                draw_text(surf, item['label'], font_fore_label, label_color,
                          (bx + card_w // 2, by + 12), anchor='midtop')
                draw_text(surf, item['date'], font_fore_date, MUTED,
                          (bx + card_w // 2, by + 56), anchor='midtop', shadow=False)
                draw_weather_icon(surf, item['weather'], (bx + card_w // 2, by + 118), 76)
                draw_text(surf, item['weather'], font_fore_weather, WHITE,
                          (bx + card_w // 2, by + 158), anchor='midtop')
                draw_text(surf, '%d° / %d°' % (item['high'], item['low']), font_fore_temp, ACCENT,
                          (bx + card_w // 2, by + 190), anchor='midtop')
            else:
                draw_text(surf, '--', font_fore_label, MUTED,
                          (bx + card_w // 2, by + 90), anchor='midtop', shadow=False)

        return surf

    start_fetch()

    # 顶部刷新按钮
    refresh_rect = pygame.Rect(1720, 26, 140, 62)
    now_text_cache = {'key': None, 'surf': None}

    running = True
    last_time = pygame.time.get_ticks()

    while running:
        dt = (pygame.time.get_ticks() - last_time) / 1000.0
        if dt > 0.2:
            dt = 0.2
        last_time = pygame.time.get_ticks()
        mouse_pos = pygame.mouse.get_pos()
        now = datetime.datetime.now()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key in (pygame.K_r, pygame.K_F5):
                    print('[操作] 手动刷新天气数据')
                    start_fetch()
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if refresh_rect.collidepoint(event.pos):
                    print('[操作] 点击刷新按钮')
                    start_fetch()

        # 定时自动刷新（失败后按较短间隔重试）
        elapsed = datetime.datetime.now().timestamp() - STATE['last_fetch']
        interval = REFRESH_SECONDS if STATE['error'] == '' else RETRY_SECONDS
        if not STATE['fetching'] and elapsed >= interval:
            start_fetch()

        data = STATE['data']
        weather_now = data['weather'] if (data and data.get('status') == 'ok') else WEATHER_OVERCAST

        # ---------- 图层 1：背景 + 天气滤镜 ----------
        screen.blit(get_background(weather_now), (0, 0))

        # ---------- 图层 2：内容层（按版本与分钟缓存） ----------
        cache_key = (STATE['version'], now.strftime('%Y%m%d%H%M'))
        if content_cache['key'] != cache_key:
            content_cache['surface'] = build_content(data)
            content_cache['key'] = cache_key
        screen.blit(content_cache['surface'], (0, 0))

        # ---------- 图层 3：顶部标题与时钟 ----------
        draw_text(screen, '杭州天气', font_title, WHITE, (60, 28))
        draw_text(screen, '浙江 · 实时天气与未来预报', font_sub, MUTED, (64, 96), shadow=False)

        time_key = now.strftime('%Y%m%d%H%M%S')
        if now_text_cache['key'] != time_key:
            time_text = now.strftime('%Y年%m月%d日  %H:%M:%S')
            time_surf = font_clock.render(time_text, True, WHITE)
            shadow_surf = font_clock.render(time_text, True, (0, 0, 0))
            canvas = pygame.Surface((time_surf.get_width() + 4, time_surf.get_height() + 4), pygame.SRCALPHA)
            canvas.blit(shadow_surf, (2, 2))
            canvas.blit(time_surf, (0, 0))
            now_text_cache['surf'] = canvas
            now_text_cache['key'] = time_key
        screen.blit(now_text_cache['surf'], (1700 - now_text_cache['surf'].get_width(), 34))

        # 刷新按钮（带 hover 反馈）
        hovered = refresh_rect.collidepoint(mouse_pos)
        btn_color = (86, 196, 255) if hovered else (60, 130, 200)
        btn_surf = pygame.Surface(refresh_rect.size, pygame.SRCALPHA)
        pygame.draw.rect(btn_surf, btn_color, btn_surf.get_rect(), border_radius=14)
        pygame.draw.rect(btn_surf, ACCENT, btn_surf.get_rect(), 2, border_radius=14)
        screen.blit(btn_surf, refresh_rect.topleft)
        btn_text = font_btn.render('刷新' if not STATE['fetching'] else '获取中', True, WHITE)
        screen.blit(btn_text, btn_text.get_rect(center=refresh_rect.center))

        # ---------- 图层 4：天气动态粒子 ----------
        particles.switch(weather_now)
        particles.update_and_draw(screen, dt)

        pygame.display.flip()
        clock.tick(FPS)

    print('程序结束')
    try:
        sys.stdout.flush()
    except Exception:
        pass
    pygame.display.quit()
    pygame.quit()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('用户中断退出')
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print('程序异常退出: %s' % exc)
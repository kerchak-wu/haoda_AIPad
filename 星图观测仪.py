# -*- coding: utf-8 -*-
"""
星图观测仪 - 好搭AI派

功能：
  选择观测时间与观测方向，绘制该时刻的地平星图：
  星图随所选方向旋转（所选方向朝上，圆心为天顶、圆边为地平线），
  自动标注主要星座与亮星中文名，并给出恒星时、太阳高度等观测信息。

硬件：无外接外设（仅用主控屏 + 鼠标 / 键盘）
依赖：pygame-ce 2.5.2（设备已装）、标准库 math / datetime
观测地：界面可选 28 个城市（默认北京），城市表见 CITIES 常量
算法：低精度天文公式（GMST + 时角变换），恒星位置误差 < 0.1°，教学足够

窗口：1920×1080 横屏窗口模式（非全屏）
日志：logs/星图观测仪_YYYYMMDD.log
"""

import os
os.environ['LIBGL_ALWAYS_SOFTWARE'] = '1'  # 必须在 ALL import 之前

import sys

# 官方库路径（本程序不依赖厂商 .so，仅保证 SSH 直启时环境一致）
if '/home/cxdz/jupyter/lib' not in sys.path:
    sys.path.insert(0, '/home/cxdz/jupyter/lib')

import math
import datetime

import pygame
pygame.display.init()
pygame.font.init()

# ============================================================
# 日志标准模式（追加写 + 块缓冲 + stdout 分路）
# ============================================================
_LOG_DIR = 'logs'
if not os.path.exists(_LOG_DIR):
    os.makedirs(_LOG_DIR, exist_ok=True)
_LOG_FILE = os.path.join(
    _LOG_DIR,
    '星图观测仪_%s.log' % datetime.datetime.now().strftime('%Y%m%d')
)


class _Logger(object):
    def __init__(self, file_path):
        self.terminal = sys.stdout
        self.log = open(file_path, 'a', buffering=-1, encoding='utf-8')

    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)

    def flush(self):
        self.terminal.flush()
        self.log.flush()


sys.stdout = _Logger(_LOG_FILE)
sys.stderr = sys.stdout

print('=' * 60)
print('星图观测仪 启动于 %s'
      % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
print('日志文件: %s' % _LOG_FILE)
print('=' * 60)

# ============================================================
# 显示与观测参数
# ============================================================
WIDTH, HEIGHT = 1920, 1080
FPS = 30
TITLE = '星图观测仪'

# 观测地点城市列表（名称, 纬度°N, 经度°E），可在界面切换
CITIES = [
    ('北京', 39.90, 116.40),
    ('上海', 31.23, 121.47),
    ('广州', 23.13, 113.26),
    ('深圳', 22.54, 114.06),
    ('杭州', 30.27, 120.15),
    ('南京', 32.06, 118.80),
    ('成都', 30.57, 104.07),
    ('重庆', 29.56, 106.55),
    ('武汉', 30.59, 114.31),
    ('西安', 34.27, 108.95),
    ('天津', 39.13, 117.20),
    ('沈阳', 41.81, 123.43),
    ('哈尔滨', 45.80, 126.53),
    ('济南', 36.65, 117.12),
    ('郑州', 34.75, 113.62),
    ('长沙', 28.23, 112.94),
    ('福州', 26.07, 119.30),
    ('昆明', 25.04, 102.71),
    ('兰州', 36.06, 103.83),
    ('西宁', 36.62, 101.78),
    ('拉萨', 29.65, 91.13),
    ('乌鲁木齐', 43.83, 87.62),
    ('呼和浩特', 40.84, 111.75),
    ('三亚', 18.25, 109.51),
    ('香港', 22.32, 114.17),
    ('台北', 25.03, 121.57),
    ('漠河', 52.97, 122.54),
    ('喀什', 39.47, 75.99),
]
DEFAULT_CITY = 0                            # 启动城市（北京）
TZ_OFFSET = 8                               # 北京时间 UTC+8

# 数字键盘：键盘按键 -> 数字字符（弹窗内用于直接键入日期时间）
KEY_TO_CHAR = {
    pygame.K_0: '0', pygame.K_1: '1', pygame.K_2: '2', pygame.K_3: '3',
    pygame.K_4: '4', pygame.K_5: '5', pygame.K_6: '6', pygame.K_7: '7',
    pygame.K_8: '8', pygame.K_9: '9',
    pygame.K_KP0: '0', pygame.K_KP1: '1', pygame.K_KP2: '2',
    pygame.K_KP3: '3', pygame.K_KP4: '4', pygame.K_KP5: '5',
    pygame.K_KP6: '6', pygame.K_KP7: '7', pygame.K_KP8: '8',
    pygame.K_KP9: '9',
}
DIGIT_KEYS = set('0123456789')

# 星图圆心与半径（圆心=天顶，半径=地平线）
CHART_CX, CHART_CY, CHART_R = 540, 560, 318
CHART_PAD = 70          # 底盘留白（放方位刻度文字）

# 右侧面板
PANEL_X, PANEL_Y, PANEL_W, PANEL_H = 1080, 140, 810, 900

# 颜色
C_WHITE = (240, 246, 255)
C_TEXT = (206, 224, 245)
C_DIM = (130, 158, 192)
C_ACCENT = (86, 196, 255)
C_GOLD = (255, 208, 110)
C_STAR = (255, 255, 255)
C_STAR_LABEL = (178, 210, 246)
C_LINE_CONST = (62, 110, 166)
C_GRID = (52, 82, 124)
C_HORIZON = (120, 178, 230)
C_SUN = (255, 224, 120)
C_BTN = (26, 44, 76)
C_BTN_HOVER = (44, 74, 118)
C_BTN_ACTIVE = (20, 88, 126)
C_BTN_BORDER = (96, 150, 200)

# 八方位（名称, 方位角）
COMPASS = [
    ('正北', 0), ('东北', 45), ('正东', 90), ('东南', 135),
    ('正南', 180), ('西南', 225), ('正西', 270), ('西北', 315),
]

# 始终标注星名的关键星（北斗七星 + 北极星，便于对照辨认方向）
ALWAYS_LABEL = set(['a_UMa', 'b_UMa', 'g_UMa', 'd_UMa',
                    'e_UMa', 'z_UMa', 'h_UMa', 'a_UMi'])


# ============================================================
# 天文计算
# ============================================================
def julian_day(dt_utc):
    """由 UTC 时间求儒略日（含小数）"""
    y, m = dt_utc.year, dt_utc.month
    d = dt_utc.day + (dt_utc.hour + dt_utc.minute / 60.0
                      + dt_utc.second / 3600.0) / 24.0
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return (int(365.25 * (y + 4716)) + int(30.6001 * (m + 1))
            + d + b - 1524.5)


def gmst_deg(jd):
    """格林尼治平恒星时（度）"""
    d = jd - 2451545.0
    t = d / 36525.0
    return (280.46061837 + 360.98564736629 * d
            + 0.000387933 * t * t) % 360.0


def lst_deg(jd, lon_deg):
    """地方恒星时（度）"""
    return (gmst_deg(jd) + lon_deg) % 360.0


def alt_az(ra_hour, dec_deg, lat_deg, lst_degrees):
    """赤道坐标 -> 地平坐标。返回 (高度角, 方位角)，方位角自正北向东量"""
    ha = math.radians((lst_degrees - ra_hour * 15.0) % 360.0)
    dec = math.radians(dec_deg)
    lat = math.radians(lat_deg)

    sin_alt = (math.sin(dec) * math.sin(lat)
               + math.cos(dec) * math.cos(lat) * math.cos(ha))
    sin_alt = max(-1.0, min(1.0, sin_alt))
    alt = math.degrees(math.asin(sin_alt))

    denom = math.cos(math.asin(sin_alt)) * math.cos(lat)
    if abs(denom) < 1e-9:
        az = 0.0
    else:
        c = (math.sin(dec) - sin_alt * math.sin(lat)) / denom
        c = max(-1.0, min(1.0, c))
        az = math.degrees(math.acos(c))
        if math.sin(ha) > 0:          # 天体在子午线以西
            az = 360.0 - az
    return alt, az % 360.0


def sun_equatorial(jd):
    """太阳赤道坐标（低精度），返回 (赤经 小时, 赤纬 度)"""
    n = jd - 2451545.0
    mean_lon = (280.460 + 0.9856474 * n) % 360.0
    g = math.radians((357.528 + 0.9856003 * n) % 360.0)
    lam = math.radians(mean_lon + 1.915 * math.sin(g)
                       + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 0.0000004 * n)
    ra = math.degrees(math.atan2(math.cos(eps) * math.sin(lam),
                                 math.cos(lam))) % 360.0
    dec = math.degrees(math.asin(max(-1.0, min(1.0,
                                               math.sin(eps) * math.sin(lam)))))
    return ra / 15.0, dec


def local_to_utc(dt_local):
    """北京时间 -> UTC"""
    return dt_local - datetime.timedelta(hours=TZ_OFFSET)


def sidereal_string(lst_degrees):
    """恒星时显示为 hh:mm:ss"""
    total = (lst_degrees / 15.0) % 24.0
    hh = int(total)
    mm = int((total - hh) * 60)
    ss = int(round(((total - hh) * 60 - mm) * 60))
    if ss >= 60:
        ss = 0
        mm += 1
    if mm >= 60:
        mm = 0
        hh = (hh + 1) % 24
    return '%02d:%02d:%02d' % (hh, mm, ss)


def direction_name(az):
    """方位角 -> 方向文字（精确对应八方位时直接返回，否则给出偏东/偏西）"""
    az = az % 360.0
    best_name, best_deg, best_diff = COMPASS[0][0], COMPASS[0][1], 999.0
    for name, deg in COMPASS:
        diff = abs(((az - deg + 180.0) % 360.0) - 180.0)
        if diff < best_diff:
            best_name, best_deg, best_diff = name, deg, diff
    if best_diff < 3.0:
        return best_name
    delta = ((az - best_deg + 180.0) % 360.0) - 180.0
    return '%s偏%s' % (best_name, '东' if delta > 0 else '西')


def sky_brightness_text(sun_alt):
    """根据太阳高度角给出天空亮度提示"""
    if sun_alt > 0:
        return '白天（太阳高度 %+.0f°），见不到暗星' % sun_alt
    if sun_alt > -6:
        return '民用暮光（太阳高度 %+.0f°）' % sun_alt
    if sun_alt > -12:
        return '航海暮光（太阳高度 %+.0f°）' % sun_alt
    if sun_alt > -18:
        return '天文暮光（太阳高度 %+.0f°）' % sun_alt
    return '夜间（太阳高度 %+.0f°），观测条件好' % sun_alt


# ============================================================
# 恒星目录（key, 中文名, 赤经 小时, 赤纬 度, 星等）
# ============================================================
STARS = [
    # ---- 大熊座 ----
    ('a_UMa', '天枢', 11.062, 61.75, 1.79),
    ('b_UMa', '天璇', 11.031, 56.38, 2.37),
    ('g_UMa', '天玑', 11.897, 53.69, 2.44),
    ('d_UMa', '天权', 12.257, 57.03, 3.31),
    ('e_UMa', '玉衡', 12.900, 55.96, 1.77),
    ('z_UMa', '开阳', 13.398, 54.93, 2.23),
    ('h_UMa', '摇光', 13.792, 49.31, 1.86),
    # ---- 小熊座 ----
    ('a_UMi', '北极星', 2.530, 89.26, 1.97),
    ('b_UMi', '帝星', 14.845, 74.16, 2.08),
    ('g_UMi', '太子', 15.345, 71.83, 3.00),
    ('d_UMi', '勾陈四', 17.537, 86.59, 4.36),
    ('e_UMi', '勾陈二', 16.765, 82.04, 4.23),
    ('z_UMi', '勾陈三', 15.735, 77.79, 4.32),
    ('h_UMi', '勾陈增九', 16.292, 75.75, 4.95),
    # ---- 仙后座 ----
    ('b_Cas', '王良四', 0.153, 59.15, 2.28),
    ('a_Cas', '王良一', 0.675, 56.54, 2.24),
    ('g_Cas', '策', 0.945, 60.72, 2.47),
    ('d_Cas', '阁道三', 1.430, 60.24, 2.68),
    ('e_Cas', '阁道二', 1.907, 63.67, 3.38),
    # ---- 仙王座 ----
    ('a_Cep', '天钩五', 21.310, 62.59, 2.45),
    ('b_Cep', '上卫增一', 21.478, 70.56, 3.23),
    ('g_Cep', '少卫增八', 23.656, 77.63, 3.21),
    ('i_Cep', '天钩八', 22.828, 66.20, 3.52),
    ('d_Cep', '螣蛇九', 22.486, 58.42, 4.07),
    # ---- 天龙座 ----
    ('a_Dra', '右枢', 14.073, 64.38, 3.65),
    ('i_Dra', '左枢', 15.415, 58.97, 3.29),
    ('e_Dra', '上宰', 16.399, 61.51, 2.73),
    ('z_Dra', '少宰', 17.146, 65.71, 3.17),
    ('x_Dra', '上弼', 17.892, 56.87, 3.75),
    ('b_Dra', '天棓三', 17.507, 52.30, 2.79),
    ('g_Dra', '天棓四', 17.943, 51.49, 2.23),
    ('d_Dra', '天厨一', 19.209, 67.66, 3.07),
    # ---- 牧夫座 ----
    ('a_Boo', '大角', 14.262, 19.18, -0.05),
    ('e_Boo', '梗河一', 14.750, 27.07, 2.35),
    ('h_Boo', '右摄提一', 13.912, 18.40, 2.68),
    ('g_Boo', '招摇', 14.535, 38.31, 3.03),
    ('b_Boo', '七公增五', 15.032, 40.39, 3.49),
    # ---- 天琴座 ----
    ('a_Lyr', '织女一', 18.615, 38.78, 0.03),
    ('e_Lyr', '织女二', 18.738, 39.67, 3.90),
    ('z_Lyr', '织女三', 18.747, 37.60, 4.34),
    ('b_Lyr', '渐台二', 18.835, 33.36, 3.45),
    ('g_Lyr', '渐台三', 18.982, 32.69, 3.24),
    # ---- 天鹰座 ----
    ('a_Aql', '河鼓二', 19.847, 8.87, 0.76),
    ('b_Aql', '河鼓一', 19.922, 6.41, 3.71),
    ('g_Aql', '河鼓三', 19.772, 10.61, 2.72),
    ('z_Aql', '吴越', 19.090, 13.86, 2.99),
    ('d_Aql', '右旗三', 19.425, 3.11, 3.36),
    ('l_Aql', '天弁二', 19.103, -4.88, 3.43),
    # ---- 天鹅座 ----
    ('a_Cyg', '天津四', 20.690, 45.28, 1.25),
    ('g_Cyg', '天津一', 20.370, 40.26, 2.23),
    ('d_Cyg', '天津二', 19.750, 45.13, 2.87),
    ('e_Cyg', '天津三', 20.770, 33.97, 2.48),
    ('b_Cyg', '辇道增七', 19.512, 27.96, 3.05),
    ('i_Cyg', '奚仲一', 19.495, 51.73, 3.79),
    ('z_Cyg', '天津九', 21.215, 30.23, 3.21),
    # ---- 天蝎座 ----
    ('a_Sco', '心宿二', 16.490, -26.43, 1.06),
    ('s_Sco', '心宿一', 16.353, -25.59, 2.89),
    ('t_Sco', '心宿三', 16.598, -28.22, 2.82),
    ('b_Sco', '房宿四', 16.090, -19.81, 2.56),
    ('d_Sco', '房宿三', 16.005, -22.62, 2.29),
    ('pi_Sco', '房宿一', 15.982, -26.11, 2.89),
    ('e_Sco', '尾宿二', 16.836, -34.29, 2.29),
    ('m_Sco', '尾宿一', 16.865, -38.05, 3.00),
    ('zz_Sco', '尾宿三', 16.900, -42.36, 3.62),
    ('eta_Sco', '尾宿四', 17.203, -43.24, 3.33),
    ('th_Sco', '尾宿五', 17.622, -43.00, 1.86),
    ('io_Sco', '尾宿六', 17.793, -40.13, 3.03),
    ('ka_Sco', '尾宿七', 17.708, -39.03, 2.39),
    ('la_Sco', '尾宿八', 17.560, -37.10, 1.62),
    ('up_Sco', '尾宿九', 17.513, -37.30, 2.70),
    # ---- 人马座 ----
    ('e_Sgr', '箕宿三', 18.403, -34.38, 1.79),
    ('d_Sgr', '箕宿二', 18.350, -29.83, 2.70),
    ('g_Sgr', '箕宿一', 18.097, -30.42, 2.99),
    ('s_Sgr', '斗宿四', 18.922, -26.30, 2.05),
    ('t_Sgr', '斗宿五', 19.115, -27.67, 3.32),
    ('phi_Sgr', '斗宿三', 18.762, -26.99, 3.17),
    ('z_Sgr', '斗宿六', 19.043, -29.88, 2.60),
    # ---- 室女座 ----
    ('a_Vir', '角宿一', 13.420, -11.16, 0.98),
    ('z_Vir', '角宿二', 13.578, -0.60, 3.38),
    ('g_Vir', '东上相', 12.695, -1.45, 2.74),
    ('d_Vir', '太微左垣一', 12.927, 3.40, 3.38),
    ('e_Vir', '东次将', 13.037, 10.96, 2.83),
    ('i_Vir', '亢宿二', 14.267, -6.00, 4.07),
    # ---- 狮子座 ----
    ('a_Leo', '轩辕十四', 10.140, 11.97, 1.36),
    ('b_Leo', '五帝座一', 11.817, 14.57, 2.14),
    ('g_Leo', '轩辕十二', 10.333, 19.84, 2.08),
    ('d_Leo', '轩辕十三', 11.235, 20.52, 2.56),
    ('e_Leo', '轩辕十', 9.765, 23.77, 2.98),
    ('h_Leo', '轩辕九', 10.122, 16.76, 3.48),
    ('z_Leo', '轩辕十一', 10.278, 23.42, 3.44),
    ('th_Leo', '轩辕十六', 11.237, 15.43, 3.33),
    ('mu_Leo', '轩辕十五', 9.880, 26.01, 3.88),
    # ---- 双子座 ----
    ('a_Gem', '北河二', 7.577, 31.89, 1.58),
    ('b_Gem', '北河三', 7.755, 28.03, 1.14),
    ('g_Gem', '井宿三', 6.628, 16.40, 1.93),
    ('mu_Gem', '井宿一', 6.382, 22.51, 2.87),
    ('e_Gem', '井宿五', 6.732, 25.13, 2.98),
    ('nu_Gem', '井宿二', 6.482, 20.21, 4.10),
    ('d_Gem', '天樽二', 7.335, 21.98, 3.53),
    ('z_Gem', '井宿七', 7.068, 20.57, 3.90),
    # ---- 御夫座 ----
    ('a_Aur', '五车二', 5.278, 46.00, 0.08),
    ('b_Aur', '五车三', 5.992, 44.95, 1.90),
    ('i_Aur', '五车一', 4.950, 33.17, 2.69),
    ('th_Aur', '五车四', 5.995, 37.21, 2.62),
    ('e_Aur', '五车六', 5.032, 43.82, 2.99),
    # ---- 金牛座 ----
    ('a_Tau', '毕宿五', 4.598, 16.51, 0.85),
    ('b_Tau', '五车五', 5.438, 28.61, 1.65),
    ('z_Tau', '天关', 5.627, 21.14, 3.00),
    ('e_Tau', '毕宿一', 4.477, 19.18, 3.53),
    ('g_Tau', '毕宿四', 4.330, 15.63, 3.65),
    ('eta_Tau', '昴宿六', 3.792, 24.11, 2.85),
    # ---- 猎户座 ----
    ('a_Ori', '参宿四', 5.920, 7.41, 0.45),
    ('b_Ori', '参宿七', 5.242, -8.20, 0.18),
    ('g_Ori', '参宿五', 5.418, 6.35, 1.64),
    ('k_Ori', '参宿六', 5.797, -9.67, 2.07),
    ('d_Ori', '参宿三', 5.533, -0.30, 2.25),
    ('e_Ori', '参宿二', 5.603, -1.20, 1.69),
    ('z_Ori', '参宿一', 5.680, -1.94, 1.74),
    ('l_Ori', '觜宿一', 5.585, 9.93, 3.39),
    ('i_Ori', '伐三', 5.590, -5.91, 2.77),
    # ---- 大犬座 ----
    ('a_CMa', '天狼', 6.752, -16.72, -1.46),
    ('b_CMa', '军市一', 6.378, -17.96, 1.98),
    ('e_CMa', '弧矢七', 6.977, -28.97, 1.50),
    ('d_CMa', '弧矢一', 7.140, -26.39, 1.83),
    ('eta_CMa', '弧矢二', 7.402, -29.30, 2.45),
    ('zc_CMa', '弧矢增一', 6.338, -30.06, 3.02),
    # ---- 小犬座 ----
    ('a_CMi', '南河三', 7.655, 5.22, 0.38),
    ('b_CMi', '南河二', 7.453, 8.29, 2.89),
    # ---- 白羊座 ----
    ('a_Ari', '娄宿三', 2.119, 23.46, 2.00),
    ('b_Ari', '娄宿一', 1.911, 20.81, 2.64),
    ('g_Ari', '娄宿二', 1.893, 19.29, 3.86),
    # ---- 英仙座 ----
    ('a_Per', '天船三', 3.405, 49.86, 1.79),
    ('b_Per', '大陵五', 3.136, 40.96, 2.09),
    ('g_Per', '天船二', 3.080, 53.51, 2.93),
    ('d_Per', '天船五', 3.715, 47.79, 3.01),
    ('e_Per', '卷舌二', 3.964, 40.01, 2.90),
    # ---- 飞马座 ----
    ('a_Peg', '室宿一', 23.080, 15.21, 2.48),
    ('b_Peg', '室宿二', 23.063, 28.08, 2.42),
    ('g_Peg', '壁宿一', 0.220, 15.18, 2.83),
    ('eta_Peg', '离宫四', 22.717, 30.22, 2.94),
    ('z_Peg', '离宫三', 22.697, 10.83, 3.40),
    ('th_Peg', '危宿二', 22.170, 6.20, 3.53),
    # ---- 仙女座 ----
    ('a_And', '壁宿二', 0.140, 29.09, 2.06),
    ('b_And', '奎宿九', 1.162, 35.62, 2.06),
    ('g_And', '天大将军一', 2.065, 42.33, 2.10),
    # ---- 南十字座（北纬不可见，保留用于南北半球对比教学）----
    ('a_Cru', '十字架二', 12.443, -63.10, 0.77),
    ('b_Cru', '十字架三', 12.795, -59.69, 1.25),
    ('g_Cru', '十字架一', 12.519, -57.11, 1.64),
    ('d_Cru', '十字架四', 12.253, -58.75, 2.79),
]

STAR_MAP = {}
for _s in STARS:
    STAR_MAP[_s[0]] = {'name': _s[1], 'ra': _s[2], 'dec': _s[3], 'mag': _s[4]}

# ============================================================
# 星座连线（简化骨架连线）
# ============================================================
CONSTELLATIONS = [
    {'name': '大熊座', 'lines': [
        ('a_UMa', 'b_UMa'), ('b_UMa', 'g_UMa'), ('g_UMa', 'd_UMa'),
        ('d_UMa', 'a_UMa'), ('d_UMa', 'e_UMa'), ('e_UMa', 'z_UMa'),
        ('z_UMa', 'h_UMa')]},
    {'name': '小熊座', 'lines': [
        ('a_UMi', 'd_UMi'), ('d_UMi', 'e_UMi'), ('e_UMi', 'z_UMi'),
        ('z_UMi', 'b_UMi'), ('b_UMi', 'g_UMi'), ('z_UMi', 'h_UMi')]},
    {'name': '仙后座', 'lines': [
        ('b_Cas', 'a_Cas'), ('a_Cas', 'g_Cas'), ('g_Cas', 'd_Cas'),
        ('d_Cas', 'e_Cas')]},
    {'name': '仙王座', 'lines': [
        ('a_Cep', 'b_Cep'), ('b_Cep', 'g_Cep'), ('g_Cep', 'i_Cep'),
        ('i_Cep', 'a_Cep'), ('a_Cep', 'd_Cep')]},
    {'name': '天龙座', 'lines': [
        ('a_Dra', 'i_Dra'), ('i_Dra', 'z_Dra'), ('z_Dra', 'e_Dra'),
        ('e_Dra', 'x_Dra'), ('x_Dra', 'b_Dra'), ('b_Dra', 'g_Dra'),
        ('g_Dra', 'd_Dra')]},
    {'name': '牧夫座', 'lines': [
        ('a_Boo', 'e_Boo'), ('e_Boo', 'g_Boo'), ('g_Boo', 'b_Boo'),
        ('b_Boo', 'a_Boo'), ('a_Boo', 'h_Boo')]},
    {'name': '天琴座', 'lines': [
        ('a_Lyr', 'z_Lyr'), ('z_Lyr', 'b_Lyr'), ('b_Lyr', 'g_Lyr'),
        ('g_Lyr', 'z_Lyr'), ('a_Lyr', 'e_Lyr')]},
    {'name': '天鹰座', 'lines': [
        ('g_Aql', 'a_Aql'), ('a_Aql', 'b_Aql'), ('g_Aql', 'z_Aql'),
        ('z_Aql', 'd_Aql'), ('a_Aql', 'l_Aql')]},
    {'name': '天鹅座', 'lines': [
        ('a_Cyg', 'g_Cyg'), ('g_Cyg', 'b_Cyg'), ('g_Cyg', 'd_Cyg'),
        ('g_Cyg', 'e_Cyg'), ('d_Cyg', 'i_Cyg'), ('e_Cyg', 'z_Cyg')]},
    {'name': '天蝎座', 'lines': [
        ('b_Sco', 'd_Sco'), ('d_Sco', 'pi_Sco'), ('pi_Sco', 's_Sco'),
        ('s_Sco', 'a_Sco'), ('a_Sco', 't_Sco'), ('t_Sco', 'e_Sco'),
        ('e_Sco', 'm_Sco'), ('m_Sco', 'zz_Sco'), ('zz_Sco', 'eta_Sco'),
        ('eta_Sco', 'th_Sco'), ('th_Sco', 'io_Sco'), ('io_Sco', 'ka_Sco'),
        ('ka_Sco', 'la_Sco'), ('la_Sco', 'up_Sco')]},
    {'name': '人马座', 'lines': [
        ('g_Sgr', 'd_Sgr'), ('d_Sgr', 'e_Sgr'), ('e_Sgr', 'z_Sgr'),
        ('z_Sgr', 'phi_Sgr'), ('phi_Sgr', 't_Sgr'), ('t_Sgr', 's_Sgr'),
        ('s_Sgr', 'phi_Sgr'), ('s_Sgr', 'z_Sgr')]},
    {'name': '室女座', 'lines': [
        ('a_Vir', 'z_Vir'), ('z_Vir', 'i_Vir'), ('i_Vir', 'e_Vir'),
        ('e_Vir', 'd_Vir'), ('d_Vir', 'g_Vir')]},
    {'name': '狮子座', 'lines': [
        ('e_Leo', 'mu_Leo'), ('mu_Leo', 'z_Leo'), ('z_Leo', 'g_Leo'),
        ('g_Leo', 'h_Leo'), ('h_Leo', 'a_Leo'), ('a_Leo', 'th_Leo'),
        ('th_Leo', 'd_Leo'), ('d_Leo', 'b_Leo'), ('b_Leo', 'g_Leo')]},
    {'name': '双子座', 'lines': [
        ('a_Gem', 'b_Gem'), ('a_Gem', 'e_Gem'), ('e_Gem', 'mu_Gem'),
        ('mu_Gem', 'nu_Gem'), ('nu_Gem', 'g_Gem'), ('g_Gem', 'z_Gem'),
        ('a_Gem', 'd_Gem'), ('d_Gem', 'z_Gem')]},
    {'name': '御夫座', 'lines': [
        ('a_Aur', 'b_Aur'), ('b_Aur', 'th_Aur'), ('th_Aur', 'i_Aur'),
        ('i_Aur', 'a_Aur'), ('a_Aur', 'e_Aur')]},
    {'name': '金牛座', 'lines': [
        ('g_Tau', 'e_Tau'), ('e_Tau', 'a_Tau'), ('a_Tau', 'z_Tau'),
        ('z_Tau', 'b_Tau'), ('g_Tau', 'eta_Tau')]},
    {'name': '猎户座', 'lines': [
        ('a_Ori', 'g_Ori'), ('g_Ori', 'd_Ori'), ('d_Ori', 'e_Ori'),
        ('e_Ori', 'z_Ori'), ('z_Ori', 'k_Ori'), ('k_Ori', 'b_Ori'),
        ('a_Ori', 'z_Ori'), ('a_Ori', 'l_Ori'), ('z_Ori', 'i_Ori')]},
    {'name': '大犬座', 'lines': [
        ('a_CMa', 'b_CMa'), ('a_CMa', 'd_CMa'), ('d_CMa', 'e_CMa'),
        ('e_CMa', 'eta_CMa'), ('a_CMa', 'zc_CMa')]},
    {'name': '小犬座', 'lines': [('a_CMi', 'b_CMi')]},
    {'name': '白羊座', 'lines': [('a_Ari', 'b_Ari'), ('b_Ari', 'g_Ari')]},
    {'name': '英仙座', 'lines': [
        ('a_Per', 'b_Per'), ('a_Per', 'g_Per'), ('a_Per', 'd_Per'),
        ('d_Per', 'e_Per'), ('a_Per', 'e_Per')]},
    {'name': '飞马座', 'lines': [
        ('a_Peg', 'b_Peg'), ('b_Peg', 'a_And'), ('a_And', 'g_Peg'),
        ('g_Peg', 'a_Peg'), ('b_Peg', 'eta_Peg'), ('a_Peg', 'z_Peg'),
        ('a_Peg', 'th_Peg'), ('z_Peg', 'th_Peg')]},
    {'name': '仙女座', 'lines': [('a_And', 'b_And'), ('b_And', 'g_And')]},
    {'name': '南十字座', 'lines': [('a_Cru', 'g_Cru'), ('b_Cru', 'd_Cru')]},
]

# 星座成员星（由连线自动汇总）
for _c in CONSTELLATIONS:
    _members = []
    for _line in _c['lines']:
        for _k in _line:
            if _k not in _members:
                _members.append(_k)
    _c['members'] = _members


# ============================================================
# 字体与文字绘制
# ============================================================
# 统一字体方案：正文用冬青黑体（笔画清晰、小字号易读），
# 标题用苹方中黑（现代感强），全部为无衬线黑体类，避免宋体/楷体的印刷感。
FONT_PATH = None          # 正文字体
FONT_PATH_TITLE = None    # 标题字体

FONT_BODY_CANDIDATES = [
    '/home/cxdz/jupyter/assets/PingFang_Regular.ttf',
    '/home/cxdz/jupyter/assets/Deng.ttf',
    '/home/cxdz/jupyter/assets/WenQuanWeiMiHei.ttf',
    '/home/cxdz/jupyter/assets/msyh.ttc',
    '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
]

FONT_TITLE_CANDIDATES = [
    '/home/cxdz/jupyter/assets/PingFang_Medium.ttf',
    '/home/cxdz/jupyter/assets/PingFang_Semibold.ttf',
    '/home/cxdz/jupyter/assets/Dengb.ttf',
    '/home/cxdz/jupyter/assets/WenQuanWeiMiHei.ttf',
    '/home/cxdz/jupyter/assets/msyhbd.ttc',
    '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
]


def _first_existing(paths):
    for p in paths:
        if os.path.exists(p):
            return p
    return None


FONT_PATH = _first_existing(FONT_BODY_CANDIDATES)
FONT_PATH_TITLE = _first_existing(FONT_TITLE_CANDIDATES)

if FONT_PATH:
    print('正文字体: %s' % FONT_PATH)
else:
    print('未找到正文字体，中文可能显示为方块')
if FONT_PATH_TITLE:
    print('标题字体: %s' % FONT_PATH_TITLE)

_font_cache = {}
_text_cache = {}


def get_font(size, bold=False, title=False):
    """获取字体；title=True 用标题字体，bold 用伪粗体加粗"""
    key = (size, bold, title)
    f = _font_cache.get(key)
    if f is None:
        path = FONT_PATH_TITLE if (title and FONT_PATH_TITLE) else FONT_PATH
        try:
            f = pygame.font.Font(path, size) if path \
                else pygame.font.Font(None, size)
        except Exception:
            f = pygame.font.Font(None, size)
        if bold:
            f.set_bold(True)
        _font_cache[key] = f
    return f


def text_surface(txt, size, color, bold=False, title=False):
    """文字 Surface 缓存（避免每帧重复渲染）"""
    key = (txt, size, color, bold, title)
    surf = _text_cache.get(key)
    if surf is None:
        if len(_text_cache) > 1200:
            _text_cache.clear()
        surf = get_font(size, bold, title).render(txt, True, color)
        _text_cache[key] = surf
    return surf


def draw_text(dest, txt, size, color, pos, anchor='topleft', bold=False,
              shadow=True, title=False):
    surf = text_surface(txt, size, color, bold, title)
    rect = surf.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
    if shadow:
        dest.blit(text_surface(txt, size, (0, 0, 0), bold, title),
                  (rect.x + 1, rect.y + 1))
    dest.blit(surf, rect)
    return rect


def lerp_color(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return (int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t))


# ============================================================
# 星图投影与静态底盘（缓存）
# ============================================================
def project(alt, az, center_az):
    """地平坐标 -> 屏幕坐标（等距投影：圆心=天顶，圆边=地平线）"""
    if alt < 0.0:
        return None
    r = CHART_R * (90.0 - alt) / 90.0
    th = math.radians((az - center_az) % 360.0)
    return (int(CHART_CX + r * math.sin(th)),
            int(CHART_CY - r * math.cos(th)))


def mean_direction(points):
    """由若干 (alt, az) 求平均指向（单位矢量平均）"""
    sx = sy = sz = 0.0
    for alt, az in points:
        a = math.radians(alt)
        z = math.radians(az)
        sx += math.cos(a) * math.sin(z)
        sy += math.cos(a) * math.cos(z)
        sz += math.sin(a)
    if abs(sx) < 1e-9 and abs(sy) < 1e-9 and abs(sz) < 1e-9:
        return None
    alt = math.degrees(math.atan2(sz, math.sqrt(sx * sx + sy * sy)))
    az = math.degrees(math.atan2(sx, sy)) % 360.0
    return alt, az


_base_cache = {'key': None, 'surf': None}


def build_chart_base():
    """构建星图底盘：夜空渐变 + 高度圈 + 方位辐条 + 地平圈刻度（与方向无关）"""
    size = (CHART_R + CHART_PAD) * 2
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    c = CHART_R + CHART_PAD
    R = CHART_R

    # 1) 径向渐变夜空（越靠天顶越深）
    inner = (4, 7, 22)
    outer = (18, 31, 68)
    r = R
    while r > 0:
        t = 1.0 - r / float(R)
        pygame.draw.circle(surf, lerp_color(outer, inner, t), (c, c), int(r))
        r -= 4

    # 2) 高度圈（30°、60°）
    for alt in (30, 60):
        rr = R * (90.0 - alt) / 90.0
        if 6 < rr < R:
            pygame.draw.circle(surf, C_GRID, (c, c), int(rr), 1)
            lx = c + rr * math.sin(math.radians(140))
            ly = c - rr * math.cos(math.radians(140))
            draw_text(surf, '%d°' % alt, 17, C_DIM, (lx, ly), 'center',
                      shadow=False)

    # 3) 方位辐条（每 45°）
    for i in range(8):
        ang = math.radians(i * 45)
        pygame.draw.line(surf, C_GRID, (c, c),
                         (c + R * math.sin(ang), c - R * math.cos(ang)), 1)

    # 4) 地平圈
    pygame.draw.circle(surf, C_HORIZON, (c, c), int(R), 3)

    # 5) 方位刻度（每 15°，45° 为长刻度）
    for deg in range(0, 360, 15):
        long_tick = (deg % 45 == 0)
        th = math.radians(deg)
        ln = 14 if long_tick else 7
        x1 = c + (R - 2) * math.sin(th)
        y1 = c - (R - 2) * math.cos(th)
        x2 = c + (R - 2 - ln) * math.sin(th)
        y2 = c - (R - 2 - ln) * math.cos(th)
        pygame.draw.line(surf, C_HORIZON, (x1, y1), (x2, y2),
                         2 if long_tick else 1)

    # 6) 天顶标记
    pygame.draw.line(surf, (84, 124, 176), (c - 7, c), (c + 7, c), 1)
    pygame.draw.line(surf, (84, 124, 176), (c, c - 7), (c, c + 7), 1)
    draw_text(surf, '天顶', 17, C_DIM, (c, c + 10), 'midtop', shadow=False)

    return surf


def get_chart_base():
    if _base_cache['surf'] is None:
        _base_cache['surf'] = build_chart_base()
    return _base_cache['surf']


_glow_cache = {}


def get_glow(radius, color=(150, 190, 255, 55)):
    """亮星光晕 Surface（缓存，避免每帧新建）"""
    key = (radius, color)
    g = _glow_cache.get(key)
    if g is None:
        box = radius * 8
        g = pygame.Surface((box, box), pygame.SRCALPHA)
        pygame.draw.circle(g, color, (box // 2, box // 2), radius * 3)
        _glow_cache[key] = g
    return g


def mag_radius(mag):
    """星等 -> 圆点半径"""
    if mag <= 0.5:
        return 6
    if mag <= 1.5:
        return 5
    if mag <= 2.2:
        return 4
    if mag <= 3.0:
        return 3
    return 2


# ============================================================
# 按钮组件
# ============================================================
class Button(object):
    def __init__(self, rect, label, callback, size=24, active_fn=None,
                 label_fn=None):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.callback = callback
        self.size = size
        self.active_fn = active_fn
        self.label_fn = label_fn    # 动态文字回调：每帧实时求值，优先于 label
        self.hover = False

    def update(self, mouse_pos):
        self.hover = self.rect.collidepoint(mouse_pos)

    def is_active(self):
        return bool(self.active_fn and self.active_fn())

    def get_label(self):
        """取当前要显示的文字：有 label_fn 时每帧实时计算，避免文字滞留"""
        if self.label_fn is not None:
            try:
                return self.label_fn()
            except Exception:
                return self.label
        return self.label

    def draw(self, screen):
        active = self.is_active()
        if active:
            color = C_BTN_ACTIVE
        elif self.hover:
            color = C_BTN_HOVER
        else:
            color = C_BTN
        tmp = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        pygame.draw.rect(tmp, (color[0], color[1], color[2], 235),
                         tmp.get_rect(), border_radius=12)
        pygame.draw.rect(tmp, C_GOLD if active else C_BTN_BORDER,
                         tmp.get_rect(), 2, border_radius=12)
        screen.blit(tmp, self.rect.topleft)
        # 动态文字：每次绘制都重新求值（修复切换城市后按钮文字不更新）
        label = self.get_label()
        # 文字超出按钮内宽时自动降字号，保证任何文案都不会溢出按钮
        limit = self.rect.w - 16
        size = self.size
        while size > 12 and \
                text_surface(label, size, C_WHITE).get_width() > limit:
            size -= 1
        draw_text(screen, label, size,
                  C_GOLD if active else C_WHITE,
                  self.rect.center, 'center', shadow=True)

    def clicked(self, pos):
        if self.rect.collidepoint(pos):
            self.callback()
            return True
        return False


# ============================================================
# 弹窗通用件 / 时间输入解析
# ============================================================
_OVERLAY_CACHE = {'surf': None}


def get_overlay():
    """全屏半透明遮罩（全局只创建一次，避免每帧新建）"""
    if _OVERLAY_CACHE['surf'] is None:
        ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 175))
        _OVERLAY_CACHE['surf'] = ov
    return _OVERLAY_CACHE['surf']


def format_time_digits(digits):
    """数字串 -> YYYY-MM-DD HH:MM 的显示形式（随输入逐段加分隔符）"""
    n = len(digits)
    if n <= 4:
        return digits
    if n <= 6:
        return '%s-%s' % (digits[:4], digits[4:])
    if n <= 8:
        return '%s-%s-%s' % (digits[:4], digits[4:6], digits[6:])
    if n <= 10:
        return '%s-%s-%s %s' % (digits[:4], digits[4:6], digits[6:8],
                                digits[8:])
    return '%s-%s-%s %s:%s' % (digits[:4], digits[4:6], digits[6:8],
                               digits[8:10], digits[10:12])


def parse_time_digits(digits):
    """数字串 -> (datetime, 错误说明)；成功时错误说明为空串"""
    if len(digits) < 8:
        return None, '至少需要 8 位数字（年月日），例如 20261122'
    try:
        year = int(digits[0:4])
        month = int(digits[4:6])
        day = int(digits[6:8])
        hour = int(digits[8:10]) if len(digits) >= 10 else 0
        minute = int(digits[10:12]) if len(digits) >= 12 else 0
    except ValueError:
        return None, '请只输入数字'
    if year < 1900 or year > 2100:
        return None, '年份需在 1900 ~ 2100 之间'
    try:
        return datetime.datetime(year, month, day, hour, minute), ''
    except ValueError:
        return None, '日期或时间不存在，请检查月、日、时、分'


# ============================================================
# 主程序
# ============================================================
def main():
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(TITLE)
    clock = pygame.time.Clock()

    state = {
        'obs_time': datetime.datetime.now(),
        'follow': True,        # True = 跟随系统当前时刻
        'center_az': 0.0,      # 所选观测方向（画面上方）
        'city': DEFAULT_CITY,  # 所选城市索引
        'show_lines': True,    # 星座连线
        'show_names': True,    # 亮星星名
        'modal': None,         # 当前弹窗（None / city / time）
    }

    # ---------------- 基础操作 ----------------
    def set_dir(az):
        state['center_az'] = float(az) % 360.0

    def rotate(delta):
        state['center_az'] = (state['center_az'] + delta) % 360.0

    def shift_time(minutes=0, days=0):
        state['obs_time'] = state['obs_time'] + datetime.timedelta(
            minutes=minutes, days=days)
        state['follow'] = False

    def back_to_now():
        state['obs_time'] = datetime.datetime.now()
        state['follow'] = True

    def shift_city(step):
        state['city'] = (state['city'] + step) % len(CITIES)

    def pick_city(idx):
        state['city'] = idx
        state['modal'] = None

    def city_label():
        name, lat, lon = CITIES[state['city']]
        return '%s   %.2f°N  %.2f°E' % (name, lat, lon)

    # ---------------- 弹窗：按键回调 ----------------
    def modal_key(action):
        modal = state['modal']
        if modal is None:
            return
        if action in DIGIT_KEYS:
            if len(modal['digits']) < 12:
                modal['digits'] += action
            modal['err'] = ''
        elif action == 'back':
            modal['digits'] = modal['digits'][:-1]
            modal['err'] = ''
        elif action == 'clear':
            modal['digits'] = ''
            modal['err'] = ''
        elif action == 'now':
            modal['digits'] = datetime.datetime.now().strftime('%Y%m%d%H%M')
            modal['err'] = ''
        elif action == 'cancel':
            state['modal'] = None
        elif action == 'ok':
            dt, err = parse_time_digits(modal['digits'])
            if dt is None:
                modal['err'] = err
            else:
                state['obs_time'] = dt
                state['follow'] = False
                state['modal'] = None
                print('手动设定观测时间: %s'
                      % dt.strftime('%Y-%m-%d %H:%M:%S'))

    def open_time_modal():
        rect = pygame.Rect(600, 268, 720, 542)
        kw, kh, kgap = 150, 72, 14
        kx0 = rect.x + (rect.w - (kw * 4 + kgap * 3)) // 2
        ky0 = 432
        labels = [('7', '7'), ('8', '8'), ('9', '9'), ('退格', 'back'),
                  ('4', '4'), ('5', '5'), ('6', '6'), ('清空', 'clear'),
                  ('1', '1'), ('2', '2'), ('3', '3'), ('当前', 'now'),
                  ('0', '0'), ('00', '00'), ('取消', 'cancel'),
                  ('确定', 'ok')]
        btns = []
        for i, (text, action) in enumerate(labels):
            col = i % 4
            row = i // 4
            btns.append(Button(
                (kx0 + col * (kw + kgap), ky0 + row * (kh + kgap), kw, kh),
                text, (lambda a=action: modal_key(a)),
                size=30 if len(text) == 1 else 24))
        state['modal'] = {
            'kind': 'time',
            'rect': rect,
            'title': '输入观测时间（年月日时分）',
            'buttons': btns,
            'digits': state['obs_time'].strftime('%Y%m%d%H%M'),
            'err': '',
        }

    def open_city_modal():
        rect = pygame.Rect(540, 250, 840, 540)
        cols = 6
        cw, chh, gap = 126, 56, 10
        gw = cols * cw + (cols - 1) * gap
        gx0 = rect.x + (rect.w - gw) // 2
        gy0 = 330
        btns = []
        for i, item in enumerate(CITIES):
            col = i % cols
            row = i // cols
            btns.append(Button(
                (gx0 + col * (cw + gap), gy0 + row * (chh + gap), cw, chh),
                item[0], (lambda idx=i: pick_city(idx)), size=25,
                active_fn=(lambda idx=i: state['city'] == idx)))
        btns.append(Button((rect.centerx - 90, rect.bottom - 62, 180, 46),
                           '取消', (lambda: state.__setitem__('modal', None)),
                           size=24))
        state['modal'] = {
            'kind': 'city',
            'rect': rect,
            'title': '选择观测地点',
            'buttons': btns,
            'digits': '',
            'err': '',
        }

    # ---------------- 面板按钮 ----------------
    buttons = []
    inner_x = PANEL_X + 28
    inner_w = PANEL_W - 56

    # 0) 右上角退出按钮（低可视度：默认近底色，鼠标悬停才提亮）
    # 尺寸放大便于点击（触摸屏友好）：170×64，距右 24px、距顶 12px
    EXIT_RECT = pygame.Rect(WIDTH - 194, 12, 170, 64)
    exit_hover = {'on': False}

    def draw_exit_button(dest, state_ref):
        """低可视度退出按钮：常态几乎融入背景，悬停时描边与文字变亮"""
        on = state_ref['on']
        if on:
            bg = (120, 34, 40, 235)
            border = (255, 120, 120, 245)
            fg = (255, 235, 235)
            ico = (255, 150, 150)
        else:
            bg = (16, 22, 40, 120)
            border = (56, 74, 104, 160)
            fg = (104, 126, 158)
            ico = (78, 96, 124)
        tmp = pygame.Surface(EXIT_RECT.size, pygame.SRCALPHA)
        pygame.draw.rect(tmp, bg, tmp.get_rect(), border_radius=14)
        pygame.draw.rect(tmp, border, tmp.get_rect(), 2, border_radius=14)
        dest.blit(tmp, EXIT_RECT.topleft)

        # 左侧叉号图标 + 右侧文字，整体水平居中
        icon_cx = EXIT_RECT.x + 40
        icon_cy = EXIT_RECT.centery
        arm = 11
        pygame.draw.line(dest, ico, (icon_cx - arm, icon_cy - arm),
                         (icon_cx + arm, icon_cy + arm), 3)
        pygame.draw.line(dest, ico, (icon_cx - arm, icon_cy + arm),
                         (icon_cx + arm, icon_cy - arm), 3)
        draw_text(dest, '退出', 27, fg, (EXIT_RECT.x + 112, icon_cy),
                  'center', shadow=False)

    # 1) 观测地点：上一城市 / 城市名（点开列表） / 下一城市
    loc_y = 420
    loc_h = 48
    gap_l = 10
    w_small = 138
    w_name = inner_w - w_small * 2 - gap_l * 2
    lx = inner_x
    x1 = lx
    x2 = x1 + w_small + gap_l
    x3 = x2 + w_name + gap_l
    buttons.append(Button((x1, loc_y, w_small, loc_h), '上一城市',
                          (lambda: shift_city(-1)), size=22))
    buttons.append(Button((x2, loc_y, w_name, loc_h),
                          city_label, open_city_modal, size=23,
                          label_fn=city_label))
    buttons.append(Button((x3, loc_y, w_small, loc_h), '下一城市',
                          (lambda: shift_city(1)), size=22))

    # 2) 八方位罗盘（3×3，中间格显示当前方向）
    bw, bh, bggap = 148, 58, 12
    grid_w = bw * 3 + bggap * 2
    gx = PANEL_X + (PANEL_W - grid_w) // 2
    gy = 516
    dir_layout = [
        ('西北', 315, 0, 0), ('正北', 0, 1, 0), ('东北', 45, 2, 0),
        ('正西', 270, 0, 1), ('正东', 90, 2, 1),
        ('西南', 225, 0, 2), ('正南', 180, 1, 2), ('东南', 135, 2, 2),
    ]
    for name, az, col, row in dir_layout:
        buttons.append(Button(
            (gx + col * (bw + bggap), gy + row * (bh + bggap), bw, bh),
            name, (lambda a=az: set_dir(a)), size=28,
            active_fn=(lambda a=az: abs(((state['center_az'] - a + 180)
                                         % 360) - 180) < 1.0)))
    compass_center = (gx + bw + bggap + bw // 2,
                      gy + bh + bggap + bh // 2)

    # 3) 时间相对调整（两行）
    tw, tgap = 178, 13
    trow_w = tw * 4 + tgap * 3
    tx = PANEL_X + (PANEL_W - trow_w) // 2
    trow1_y = 762
    buttons.append(Button((tx, trow1_y, tw, 46), '-10 分钟',
                          (lambda: shift_time(minutes=-10)), size=23))
    buttons.append(Button((tx + tw + tgap, trow1_y, tw, 46), '+10 分钟',
                          (lambda: shift_time(minutes=10)), size=23))
    buttons.append(Button((tx + (tw + tgap) * 2, trow1_y, tw, 46), '-1 小时',
                          (lambda: shift_time(minutes=-60)), size=23))
    buttons.append(Button((tx + (tw + tgap) * 3, trow1_y, tw, 46), '+1 小时',
                          (lambda: shift_time(minutes=60)), size=23))

    row2_y = 814
    w2a, w2b, w2c, gap2 = 178, 250, 178, 16
    row2_w = w2a + w2b + w2c + gap2 * 2
    r2x = PANEL_X + (PANEL_W - row2_w) // 2
    buttons.append(Button((r2x, row2_y, w2a, 44), '-1 天',
                          (lambda: shift_time(days=-1)), size=23))
    buttons.append(Button((r2x + w2a + gap2, row2_y, w2b, 44),
                          '回到当前时刻', back_to_now, size=24,
                          active_fn=(lambda: state['follow'])))
    buttons.append(Button((r2x + w2a + gap2 + w2b + gap2, row2_y, w2c, 44),
                          '+1 天', (lambda: shift_time(days=1)), size=23))

    # 4) 精确输入时间
    row3_y = 864
    buttons.append(Button((PANEL_X + (PANEL_W - 340) // 2, row3_y, 340, 50),
                          '精确输入日期时间', open_time_modal, size=25))

    # 5) 显示开关（放在星图下方空白处）
    tog_y = 956
    tog_w, tog_gap = 240, 24
    tog_x = CHART_CX - (tog_w * 2 + tog_gap) // 2
    buttons.append(Button((tog_x, tog_y, tog_w, 50), '星座连线',
                          (lambda: state.update(
                              show_lines=not state['show_lines'])), size=23,
                          active_fn=(lambda: state['show_lines'])))
    buttons.append(Button((tog_x + tog_w + tog_gap, tog_y, tog_w, 50),
                          '亮星星名',
                          (lambda: state.update(
                              show_names=not state['show_names'])), size=23,
                          active_fn=(lambda: state['show_names'])))

    # ---------------- 弹窗事件 ----------------
    def handle_modal_event(event):
        modal = state['modal']
        if modal is None:
            return
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                state['modal'] = None
                return
            if modal['kind'] != 'time':
                return
            ch = KEY_TO_CHAR.get(event.key)
            if ch is not None:
                modal_key(ch)
            elif event.key == pygame.K_BACKSPACE:
                modal_key('back')
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                modal_key('ok')
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for b in modal['buttons']:
                if b.clicked(event.pos):
                    break
        elif event.type == pygame.MOUSEWHEEL:
            pass

    running = True
    while running:
        # ---------------- 事件 ----------------
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                continue
            if state['modal'] is not None:
                handle_modal_event(event)
                continue
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_LEFT:
                    rotate(-15)
                elif event.key == pygame.K_RIGHT:
                    rotate(15)
                elif event.key == pygame.K_UP:
                    shift_time(minutes=60)
                elif event.key == pygame.K_DOWN:
                    shift_time(minutes=-60)
                elif event.key == pygame.K_PAGEUP:
                    shift_time(minutes=10)
                elif event.key == pygame.K_PAGEDOWN:
                    shift_time(minutes=-10)
                elif event.key == pygame.K_r:
                    back_to_now()
                elif event.key == pygame.K_l:
                    state['show_lines'] = not state['show_lines']
                elif event.key == pygame.K_n:
                    state['show_names'] = not state['show_names']
                elif event.key == pygame.K_c:
                    open_city_modal()
                elif event.key == pygame.K_t:
                    open_time_modal()
                elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3,
                                   pygame.K_4, pygame.K_5, pygame.K_6,
                                   pygame.K_7, pygame.K_8):
                    set_dir((event.key - pygame.K_1) * 45)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if EXIT_RECT.collidepoint(event.pos):
                    print('点击右上角退出按钮，程序结束')
                    running = False
                    continue
                handled = False
                for b in buttons:
                    if b.clicked(event.pos):
                        handled = True
                        break
                if not handled:
                    # 点击星图圆盘内：把该方位转到上方
                    dx = event.pos[0] - CHART_CX
                    dy = event.pos[1] - CHART_CY
                    if dx * dx + dy * dy <= (CHART_R + 12) ** 2:
                        th = math.degrees(math.atan2(dx, -dy))
                        set_dir(round((th + state['center_az']) % 360.0))
            elif event.type == pygame.MOUSEWHEEL:
                rotate(15 if event.y > 0 else -15)

        mouse_pos = pygame.mouse.get_pos()
        if state['modal'] is not None:
            for b in state['modal']['buttons']:
                b.update(mouse_pos)
            exit_hover['on'] = False
        else:
            for b in buttons:
                b.update(mouse_pos)
            exit_hover['on'] = EXIT_RECT.collidepoint(mouse_pos)

        # ---------------- 时间与天文量 ----------------
        if state['follow']:
            state['obs_time'] = datetime.datetime.now()
        obs = state['obs_time'].replace(microsecond=0)

        place, obs_lat, obs_lon = CITIES[state['city']]
        jd = julian_day(local_to_utc(obs))
        lst = lst_deg(jd, obs_lon)
        sun_ra, sun_dec = sun_equatorial(jd)
        sun_alt, sun_az = alt_az(sun_ra, sun_dec, obs_lat, lst)
        center_az = state['center_az']

        # ---------------- 恒星位置 ----------------
        star_pos = {}
        star_altaz = {}
        for key, info in STAR_MAP.items():
            alt, az = alt_az(info['ra'], info['dec'], obs_lat, lst)
            star_altaz[key] = (alt, az)
            p = project(alt, az, center_az)
            if p is not None:
                star_pos[key] = p

        # ---------------- 背景 ----------------
        for y in range(0, HEIGHT, 8):
            pygame.draw.rect(screen,
                             lerp_color((6, 9, 22), (13, 19, 40),
                                        y / float(HEIGHT)),
                             (0, y, WIDTH, 8))

        # ---------------- 标题与时间 ----------------
        draw_text(screen, TITLE, 50, C_WHITE, (44, 20), title=True)
        draw_text(screen, '选择观测时间、观测地点与方向，查看该时刻的星空',
                  23, C_DIM, (46, 84))

        # 顶部正中：日期 + 时间（居中显示）
        center_x = WIDTH // 2
        draw_text(screen, obs.strftime('%H:%M:%S'), 48, (198, 226, 255),
                  (center_x, 12), 'midtop', bold=True)
        draw_text(screen, obs.strftime('%Y 年 %m 月 %d 日'), 23, C_TEXT,
                  (center_x, 72), 'midtop')

        # ---------------- 右上角退出按钮（低可视度） ----------------
        draw_exit_button(screen, exit_hover)

        # ---------------- 星图底盘 ----------------
        base = get_chart_base()
        screen.blit(base, (CHART_CX - (CHART_R + CHART_PAD),
                           CHART_CY - (CHART_R + CHART_PAD)))

        # ---------------- 方位刻度文字 ----------------
        for name, deg in COMPASS:
            diff = ((deg - center_az + 180.0) % 360.0) - 180.0
            if abs(diff) < 13:
                continue
            th = math.radians(diff)
            x = CHART_CX + (CHART_R + 30) * math.sin(th)
            y = CHART_CY - (CHART_R + 30) * math.cos(th)
            big = (deg % 90 == 0)
            draw_text(screen, name, 26 if big else 21,
                      C_ACCENT if big else C_DIM, (x, y), 'center')

        d_name = direction_name(center_az)
        draw_text(screen, '%s %.0f°' % (d_name, center_az), 28, C_GOLD,
                  (CHART_CX, CHART_CY - CHART_R - 46), 'midtop', bold=True)
        pygame.draw.polygon(screen, C_GOLD, [
            (CHART_CX, CHART_CY - CHART_R + 8),
            (CHART_CX - 11, CHART_CY - CHART_R + 26),
            (CHART_CX + 11, CHART_CY - CHART_R + 26)])

        # ---------------- 星座连线 ----------------
        if state['show_lines']:
            for cons in CONSTELLATIONS:
                for k1, k2 in cons['lines']:
                    p1 = star_pos.get(k1)
                    p2 = star_pos.get(k2)
                    if p1 and p2:
                        pygame.draw.line(screen, C_LINE_CONST, p1, p2, 2)

        # ---------------- 恒星 ----------------
        for key, p in star_pos.items():
            r = mag_radius(STAR_MAP[key]['mag'])
            if r >= 5:
                glow = get_glow(r)
                screen.blit(glow, (p[0] - glow.get_width() // 2,
                                   p[1] - glow.get_height() // 2))
            pygame.draw.circle(screen, C_STAR, p, r)

        # ---------------- 太阳 ----------------
        sun_p = project(sun_alt, sun_az, center_az)
        if sun_p is not None:
            pygame.draw.circle(screen, C_SUN, sun_p, 10)
            pygame.draw.circle(screen, (255, 252, 214), sun_p, 4)
            draw_text(screen, '太阳', 20, C_SUN, (sun_p[0] + 14, sun_p[1]),
                      'midleft')

        # ---------------- 文字标注 ----------------
        placed = []

        def has_overlap(rect):
            for r0 in placed:
                if rect.colliderect(r0):
                    return True
            return False

        def inside_chart(rect, margin=4):
            for cx0, cy0 in (rect.topleft, rect.topright,
                             rect.bottomleft, rect.bottomright):
                dx = cx0 - CHART_CX
                dy = cy0 - CHART_CY
                if dx * dx + dy * dy > (CHART_R + margin) ** 2:
                    return False
            return True

        for cons in CONSTELLATIONS:
            pts = [star_altaz[k] for k in cons['members']
                   if k in star_altaz and star_altaz[k][0] > 2.0]
            if len(pts) < 2:
                continue
            md = mean_direction(pts)
            if md is None or md[0] < 6.0:
                continue
            cp = project(md[0], md[1], center_az)
            if cp is None:
                continue
            probe = text_surface(cons['name'], 22, C_GOLD, True)
            rect = probe.get_rect(center=cp)
            chosen = None
            for dx, dy in ((0, 0), (0, -28), (0, 28), (-42, 0), (42, 0),
                           (-42, -28), (42, 28), (-42, 28), (42, -28)):
                test = rect.move(dx, dy)
                if inside_chart(test) and not has_overlap(test.inflate(4, 2)):
                    chosen = test
                    break
            if chosen is None:
                continue
            screen.blit(text_surface(cons['name'], 22, (0, 0, 0), True),
                        (chosen.x + 1, chosen.y + 1))
            screen.blit(probe, chosen)
            placed.append(chosen.inflate(2, 2))

        if state['show_names']:
            for key, p in star_pos.items():
                info = STAR_MAP[key]
                if not info['name']:
                    continue
                if not (info['mag'] <= 2.05 or key in ALWAYS_LABEL):
                    continue
                surf = text_surface(info['name'], 19, C_STAR_LABEL)
                rect = surf.get_rect(midleft=(p[0] + 9, p[1]))
                if has_overlap(rect.inflate(2, 2)) or not inside_chart(rect):
                    rect = surf.get_rect(
                        midleft=(p[0] - 9 - surf.get_width(), p[1] + 13))
                    if has_overlap(rect.inflate(2, 2)) or not inside_chart(rect):
                        continue
                screen.blit(text_surface(info['name'], 19, (0, 0, 0)),
                            (rect.x + 1, rect.y + 1))
                screen.blit(surf, rect)
                placed.append(rect.inflate(2, 2))

        # ---------------- 右侧信息面板 ----------------
        panel = pygame.Surface((PANEL_W, PANEL_H), pygame.SRCALPHA)
        pygame.draw.rect(panel, (10, 16, 34, 208), panel.get_rect(),
                         border_radius=18)
        pygame.draw.rect(panel, (70, 104, 150, 220), panel.get_rect(), 2,
                         border_radius=18)
        screen.blit(panel, (PANEL_X, PANEL_Y))

        px = inner_x
        py = PANEL_Y + 22
        info_lines = [
            ('观测地点', '%s  %.2f°N  %.2f°E' % (place, obs_lat, obs_lon)),
            ('观测时间', obs.strftime('%Y-%m-%d %H:%M:%S') + '  UTC+8'),
            ('世界时 UTC', local_to_utc(obs).strftime('%Y-%m-%d %H:%M:%S')),
            ('地方恒星时', sidereal_string(lst)),
            ('所视方向', '%s  方位角 %.0f°' % (d_name, center_az)),
            ('星图读法', '圆心=天顶，外圈=地平线，上方=所选方向'),
            ('天空状况', sky_brightness_text(sun_alt)),
        ]
        for label, value in info_lines:
            draw_text(screen, label, 22, C_DIM, (px, py), bold=True)
            draw_text(screen, value, 22, C_TEXT, (px + 142, py - 1))
            py += 30

        # 分隔线 + 小标题
        pygame.draw.line(screen, (60, 92, 134), (PANEL_X + 22, 384),
                         (PANEL_X + PANEL_W - 22, 384), 1)
        draw_text(screen, '观测地点', 23, C_ACCENT,
                  (px, 390), 'topleft', bold=True)
        draw_text(screen, '点中间按钮可打开城市列表', 19, C_DIM,
                  (PANEL_X + PANEL_W - 28, 396), 'topright', shadow=False)

        pygame.draw.line(screen, (60, 92, 134), (PANEL_X + 22, 480),
                         (PANEL_X + PANEL_W - 22, 480), 1)
        draw_text(screen, '观测方向', 23, C_ACCENT, (px, 486), 'topleft',
                  bold=True)

        pygame.draw.line(screen, (60, 92, 134), (PANEL_X + 22, 724),
                         (PANEL_X + PANEL_W - 22, 724), 1)
        draw_text(screen, '观测时间', 23, C_ACCENT, (px, 730), 'topleft',
                  bold=True)
        draw_text(screen, '可按天/小时/分钟微调，或精确输入',
                  19, C_DIM, (PANEL_X + PANEL_W - 28, 736), 'topright',
                  shadow=False)

        # 按钮
        for b in buttons:
            b.draw(screen)

        # 罗盘中心：当前方向
        draw_text(screen, d_name, 24, C_GOLD, compass_center, 'center',
                  bold=True, shadow=True)

        # ---------------- 地平线上方主要星座摘要 ----------------
        visible = []
        for cons in CONSTELLATIONS:
            best = -90.0
            for k in cons['members']:
                if k in star_altaz:
                    best = max(best, star_altaz[k][0])
            if best > 12.0:
                visible.append(cons['name'])

        pygame.draw.line(screen, (60, 92, 134), (PANEL_X + 22, 922),
                         (PANEL_X + PANEL_W - 22, 922), 1)
        draw_text(screen, '地平线上方主要星座（%d 个）' % len(visible), 21,
                  C_ACCENT, (px, 928), bold=True)
        names_text = '、'.join(visible) if visible else '（暂无）'
        line, lines = '', []
        avail = inner_w
        for ch in names_text:
            if text_surface(line + ch, 20, C_TEXT).get_width() > avail:
                lines.append(line)
                line = ch
            else:
                line += ch
        if line:
            lines.append(line)
        ly = 956
        for one in lines[:2]:
            draw_text(screen, one, 20, C_TEXT, (px, ly), shadow=False)
            ly += 26

        # ---------------- 底部操作提示 ----------------
        draw_text(screen,
                  '方向键 转方向/调时间   PgUp·PgDn 调10分钟   '
                  '数字键1~8 选八方位',
                  20, C_DIM, (CHART_CX, 1016), 'midtop')
        draw_text(screen,
                  '滚轮 转方向   R 回到现在   L 连线   N 星名   '
                  'C 城市列表   T 输入时间   ESC 或右上角"退出"结束程序',
                  20, C_DIM, (CHART_CX, 1044), 'midtop')

        # ---------------- 弹窗（最上层） ----------------
        modal = state['modal']
        if modal is not None:
            screen.blit(get_overlay(), (0, 0))
            rect = modal['rect']
            box = pygame.Surface(rect.size, pygame.SRCALPHA)
            pygame.draw.rect(box, (14, 22, 44, 252), box.get_rect(),
                             border_radius=20)
            pygame.draw.rect(box, (110, 165, 215, 245), box.get_rect(), 2,
                             border_radius=20)
            screen.blit(box, rect.topleft)
            draw_text(screen, modal['title'], 30, C_WHITE,
                      (rect.centerx, rect.y + 20), 'midtop', bold=True,
                      title=True)

            if modal['kind'] == 'time':
                field = pygame.Rect(632, 334, 656, 62)
                pygame.draw.rect(screen, (6, 12, 28), field,
                                 border_radius=10)
                pygame.draw.rect(screen, (96, 150, 200), field, 2,
                                 border_radius=10)
                shown = format_time_digits(modal['digits'])
                if not shown:
                    draw_text(screen, '请输入数字，如 202611222130', 24,
                              C_DIM, field.center, 'center', shadow=False)
                else:
                    draw_text(screen, shown, 36, C_GOLD, field.center,
                              'center', bold=True)
                if modal['err']:
                    msg, mcol = modal['err'], (255, 130, 130)
                else:
                    msg = '8 位=年月日，10 位加小时，12 位加分钟；回车确认'
                    mcol = C_DIM
                draw_text(screen, msg, 20, mcol, (rect.centerx, 404),
                          'midtop', shadow=False)

            for b in modal['buttons']:
                b.draw(screen)

        pygame.display.flip()
        clock.tick(FPS)

    pygame.display.quit()
    print('程序结束于 %s'
          % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('用户退出（Ctrl+C）')
        pygame.display.quit()
    except Exception as _e:
        print('程序异常: %s' % _e)
        import traceback
        traceback.print_exc()
        pygame.display.quit()
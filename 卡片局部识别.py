# -*- coding: utf-8 -*-
"""
卡片局部识别 —— 本地模拟版 第一版

范围（本版只做这四件事）：
  1. 1920x1080 深色科技风界面（学习/识别按钮、名称框、取景框、卡片列表、右上角退出）
  2. 学习按钮：拍当前帧 -> 检测 11x11 图案四角 -> 透视校正为 400x400 正方形 -> 存图
  3. 中文名称输入：复用 pinyin_input 拼音面板（中文模式，模态）
  4. 数据持久化：card_database/cards.json + card_database/photos/

暂未实现（后续版本）：识别按钮、多尺度模板匹配、语音播报、设备适配层

本地运行：
  python3 卡片局部识别.py                       # 有摄像头用摄像头，否则扫描 测试图片/ 目录
  python3 卡片局部识别.py <图片1> <图片2> ...    # 指定静态测试图（调试透视校正用）

设备运行（后续）：把本文件 + pinyin_input/ + images/ 拷到 /home/cxdz/jupyter/user/
"""

import os
import sys
import json
import time
import threading
import datetime

# Rockchip 兼容补丁（设备端必需，本地无害）—— 必须在 import pygame / cv2 之前设置
os.environ.setdefault('LIBGL_ALWAYS_SOFTWARE', '1')

import cv2
import numpy as np
import pygame

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_PI_DIR = os.path.join(BASE_DIR, 'pinyin_input')
if os.path.isdir(_PI_DIR) and _PI_DIR not in sys.path:
    sys.path.append(_PI_DIR)
from input_panel import PinyinInputPanel, load_font   # noqa: E402

# ---------------- 可配置项 ----------------
WIDTH, HEIGHT = 1920, 1080
CAM_W, CAM_H = 640, 480
RECTIFY_SIZE = 400            # 透视校正后正方形边长
MIN_CONTOUR_RATIO = 0.02      # 图案轮廓最小面积占比
SAT_MIN = 40                  # 彩色区域最小饱和度
CARD_DB_DIR = os.path.join(BASE_DIR, 'card_database')
PHOTO_DIR = os.path.join(CARD_DB_DIR, 'photos')
CARDS_JSON = os.path.join(CARD_DB_DIR, 'cards.json')
TEST_IMG_DIR = os.path.join(BASE_DIR, '测试图片')
LOG_DIR = os.path.join(BASE_DIR, 'logs')

# 深色科技风配色
C_BG = (11, 18, 30)
C_PANEL = (19, 30, 47)
C_PANEL2 = (25, 40, 60)
C_CYAN = (34, 211, 238)
C_CYAN_DIM = (20, 120, 140)
C_TEXT = (222, 238, 248)
C_MUTED = (125, 156, 180)
C_GREEN = (52, 211, 153)
C_RED = (248, 113, 113)
C_BTN = (26, 58, 80)
C_BTN_HOVER = (36, 82, 110)


# ---------------- 日志 ----------------
class Logger(object):
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.fp = open(path, 'a', encoding='utf-8', buffering=-1)

    def log(self, msg):
        line = '[%s] %s' % (datetime.datetime.now().strftime('%H:%M:%S'), msg)
        try:
            print(line)
        except Exception:
            pass
        try:
            self.fp.write(line + '\n')
            self.fp.flush()
        except Exception:
            pass

    def close(self):
        try:
            self.fp.close()
        except Exception:
            pass


LOG = Logger(os.path.join(LOG_DIR, '卡片局部识别_本地模拟_%s.log'
                          % datetime.datetime.now().strftime('%Y%m%d')))
LOG.log('======== 运行开始 ========')


def pick_font_path():
    for p in ('/home/cxdz/jupyter/assets/PingFang_Regular.ttf',
              os.path.join(BASE_DIR, '字体文件', 'PingFang_Regular_0.ttf'),
              'C:/Windows/Fonts/msyh.ttc',
              'C:/Windows/Fonts/simhei.ttf'):
        if os.path.exists(p):
            return p
    return None


FONT_PATH = pick_font_path()
LOG.log('字体文件: %s' % FONT_PATH)


def make_font(size, bold=False):
    if FONT_PATH:
        f = pygame.font.Font(FONT_PATH, size)
        if bold:
            f.set_bold(True)
        return f
    return pygame.font.SysFont('microsoftyahei,simhei', size, bold=bold)


F_TITLE = make_font(54, True)
F_SUB = make_font(26)
F_BTN = make_font(34, True)
F_BODY = make_font(28)
F_SMALL = make_font(22)
F_STATUS = make_font(30, True)


# ---------------- 图片读写（绕开 Windows 中文路径问题） ----------------
def imread_any(path):
    """cv2.imread 在 Windows 中文路径下静默失败，改用 np.fromfile + imdecode。"""
    try:
        data = np.fromfile(path, dtype=np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception:
        return None


def imwrite_any(path, img):
    """cv2.imwrite 在 Windows 中文路径下静默失败，改用 imencode + tofile。"""
    try:
        ext = os.path.splitext(path)[1] or '.png'
        ok, buf = cv2.imencode(ext, img)
        if not ok:
            return False
        buf.tofile(path)
        return os.path.exists(path)
    except Exception as e:
        LOG.log('图片保存失败 %s: %s' % (path, e))
        return False


# ---------------- 摄像头 / 测试图 ----------------
class FrameSource(object):
    """本地模拟输入源：摄像头优先，否则静态测试图。取帧统一加锁。"""

    def __init__(self):
        self.cap = None
        self.frame = None
        self.lock = threading.Lock()
        self.running = True
        self.mode = 'none'          # 'camera' / 'images' / 'none'
        self.image_paths = []
        self.image_index = 0
        self.desc = '未连接'

    def open_camera(self):
        if sys.platform.startswith('linux'):
            cands = ['/dev/video41', '/dev/video40', '/dev/video42', 0]
        else:
            cands = [0, 1]
        for c in cands:
            try:
                cap = cv2.VideoCapture(c)
                if not cap.isOpened():
                    cap.release()
                    continue
                ok, f = cap.read()
                if ok and f is not None and f.size > 0:
                    self.cap = cap
                    self.mode = 'camera'
                    self.desc = 'USB摄像头 %s' % c
                    LOG.log('摄像头打开成功: %s' % c)
                    return True
                cap.release()
            except Exception as e:
                LOG.log('摄像头 %s 打开失败: %s' % (c, e))
        return False

    def load_images(self, paths):
        paths = [p for p in paths if os.path.exists(p)]
        ok_paths = []
        for p in paths:
            f = imread_any(p)
            if f is not None:
                ok_paths.append(p)
                if len(ok_paths) == 1:
                    with self.lock:
                        self.frame = f
        if not ok_paths:
            return False
        self.image_paths = ok_paths
        self.image_index = 0
        self.mode = 'images'
        self.desc = '测试图 %d 张' % len(ok_paths)
        LOG.log('静态测试图模式: %d 张' % len(ok_paths))
        return True

    def next_image(self):
        if self.mode != 'images' or not self.image_paths:
            return
        self.image_index = (self.image_index + 1) % len(self.image_paths)
        f = imread_any(self.image_paths[self.image_index])
        if f is not None:
            with self.lock:
                self.frame = f
            LOG.log('切换测试图: %s' % os.path.basename(self.image_paths[self.image_index]))

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            try:
                if self.cap is not None:
                    ok, f = self.cap.read()
                    if ok and f is not None:
                        f = cv2.flip(f, 1)      # 摄像头画面水平镜像（与现有项目一致）
                        with self.lock:
                            self.frame = f
            except Exception as e:
                LOG.log('采集线程异常: %s' % e)
            time.sleep(0.05)

    def get(self):
        with self.lock:
            return None if self.frame is None else self.frame.copy()

    def close(self):
        self.running = False
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass


# ---------------- 透视校正 ----------------
def order_points(pts):
    """四点排序：左上、右上、右下、左下"""
    rect = np.zeros((4, 2), dtype='float32')
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def find_pattern_quad(frame):
    """在帧中找彩色 11x11 图案的四角。返回 (quad, contour) 或 (None, None)。"""
    if frame is None:
        return None, None
    h, w = frame.shape[:2]
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (0, SAT_MIN, 40), (179, 255, 255))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=3)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    # 取最大的彩色区域。真实照片内部细节多，必须对其【凸包】做多边形逼近，
    # 直接对原轮廓逼近会得到 10+ 个点导致四角检测失败（实测踩坑）。
    best = None
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < MIN_CONTOUR_RATIO * w * h:
            continue
        hull = cv2.convexHull(cnt)
        peri = cv2.arcLength(hull, True)
        approx = cv2.approxPolyDP(hull, 0.02 * peri, True)
        if len(approx) != 4:
            continue
        x, y, bw, bh = cv2.boundingRect(approx)
        ar = bw / float(max(bh, 1))
        if not (0.55 <= ar <= 1.8):     # 图案近似正方形
            continue
        if best is None or area > best[0]:
            best = (area, approx)
    if best is None:
        return None, None
    quad = order_points(best[1].reshape(4, 2).astype('float32'))
    return quad, best[1]


def rectify(frame, quad, out=RECTIFY_SIZE):
    dst = np.array([[0, 0], [out - 1, 0], [out - 1, out - 1], [0, out - 1]],
                   dtype='float32')
    M = cv2.getPerspectiveTransform(quad, dst)
    return cv2.warpPerspective(frame, M, (out, out))


# ---------------- 数据 ----------------
class CardStore(object):
    def __init__(self):
        os.makedirs(PHOTO_DIR, exist_ok=True)
        self.cards = []
        self.load()

    def load(self):
        if not os.path.exists(CARDS_JSON):
            return
        try:
            with open(CARDS_JSON, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, list):
                self.cards = data
                LOG.log('已加载卡片记录: %d 张' % len(self.cards))
        except Exception as e:
            LOG.log('加载 cards.json 失败: %s' % e)

    def save(self):
        try:
            with open(CARDS_JSON, 'w', encoding='utf-8') as f:
                json.dump(self.cards, f, ensure_ascii=False, indent=2)
        except Exception as e:
            LOG.log('保存 cards.json 失败: %s' % e)

    def add(self, name, rectified):
        idx = 1
        used = set(c.get('id', 0) for c in self.cards)
        while idx in used:
            idx += 1
        fn = 'card_%03d.png' % idx
        imwrite_any(os.path.join(PHOTO_DIR, fn), rectified)
        rec = {
            'id': idx,
            'name': name,
            'photo': 'photos/' + fn,
            'created': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        }
        self.cards.append(rec)
        self.save()
        LOG.log('学习成功: id=%d name=%s photo=%s' % (idx, name, fn))
        return rec


# ---------------- 界面辅助 ----------------
def draw_button(surf, rect, text, font, hover=False, disabled=False, accent=False):
    color = C_CYAN_DIM if disabled else (C_BTN_HOVER if hover else C_BTN)
    if accent and not disabled:
        color = (24, 92, 112)
    pygame.draw.rect(surf, color, rect, border_radius=12)
    pygame.draw.rect(surf, C_CYAN if (accent and not disabled) else C_CYAN_DIM,
                     rect, width=2, border_radius=12)
    label = font.render(text, True, C_TEXT if not disabled else C_MUTED)
    surf.blit(label, label.get_rect(center=rect.center))


def cv2_to_surface(frame, size):
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    rgb = np.ascontiguousarray(rgb)
    h, w = rgb.shape[:2]
    surf = pygame.image.frombuffer(rgb.tobytes(), (w, h), 'RGB')
    return pygame.transform.scale(surf, size)


def load_thumb(rel_path, size=(84, 84)):
    path = os.path.join(CARD_DB_DIR, rel_path.replace('/', os.sep))
    if not os.path.exists(path):
        return None
    f = imread_any(path)
    if f is None:
        return None
    return cv2_to_surface(f, size)


# ---------------- 主程序 ----------------
def main():
    pygame.display.init()
    pygame.font.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption('卡片局部识别 · 本地模拟版 第一版')
    clock = pygame.time.Clock()

    src = FrameSource()
    if len(sys.argv) > 1:
        src.load_images(sys.argv[1:])
    elif not src.open_camera():
        paths = []
        if os.path.isdir(TEST_IMG_DIR):
            for fn in sorted(os.listdir(TEST_IMG_DIR)):
                if fn.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp')):
                    paths.append(os.path.join(TEST_IMG_DIR, fn))
        if paths:
            src.load_images(paths)
        else:
            LOG.log('未发现摄像头，且 测试图片/ 为空；可通过命令行参数指定图片')
    src.start()

    store = CardStore()

    # 布局
    exit_rect = pygame.Rect(WIDTH - 280, 30, 240, 70)
    cam_rect = pygame.Rect(60, 150, 900, 755)
    info_rect = pygame.Rect(1000, 150, 860, 755)
    name_rect = pygame.Rect(1035, 245, 790, 80)
    learn_rect = pygame.Rect(1035, 380, 790, 96)
    next_rect = pygame.Rect(1035, 505, 380, 66)
    list_top = 620
    panel_rect = pygame.Rect((WIDTH - 1160) // 2, HEIGHT - 666, 1160, 666)

    name_text = ''
    status = '点击名称框输入中文名称，再点「学习」拍下完整卡片'
    status_color = C_CYAN
    panel_open = False
    running = True

    panel = PinyinInputPanel(panel_rect, font_path=FONT_PATH, english_only=False)

    def on_submit():
        nonlocal name_text, status, status_color, panel_open
        t = panel.take_text().strip()
        name_text = t
        panel_open = False
        status = ('名称已输入：%s' % t) if t else '名称已清空'
        status_color = C_CYAN
        LOG.log('名称输入: %s' % t)

    panel.on_submit_cb = on_submit

    def do_learn():
        nonlocal name_text, status, status_color
        if not name_text:
            status = '请先点击名称框输入名称'
            status_color = C_RED
            LOG.log('学习失败: 名称为空')
            return
        frame = src.get()
        if frame is None:
            status = '画面未就绪，请稍候'
            status_color = C_RED
            return
        quad, cnt = find_pattern_quad(frame)
        if quad is None:
            status = '未检测到彩色图案，请调整卡片后重试'
            status_color = C_RED
            LOG.log('学习失败: 未找到图案四角')
            return
        rectified = rectify(frame, quad)
        rec = store.add(name_text, rectified)
        status = '学习成功：%s（第 %d 张）' % (rec['name'], rec['id'])
        status_color = C_GREEN
        name_text = ''

    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                continue
            if panel_open:
                if panel.handle_event(event):
                    continue
                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    panel_open = False
                    continue
                if event.type == pygame.MOUSEBUTTONDOWN and not panel.rect.collidepoint(event.pos):
                    panel_open = False
                    continue
                continue
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                p = event.pos
                if exit_rect.collidepoint(p):
                    running = False
                elif name_rect.collidepoint(p):
                    panel_open = True
                    panel.set_text(name_text)
                elif learn_rect.collidepoint(p):
                    do_learn()
                elif next_rect.collidepoint(p):
                    src.next_image()

        # 绘制
        screen.fill(C_BG)
        # 顶部标题
        title = F_TITLE.render('卡片局部识别', True, C_CYAN)
        screen.blit(title, (60, 30))
        sub = F_SUB.render('本地模拟版 第一版 · 学习拍照 / 透视校正 / 中文命名', True, C_MUTED)
        screen.blit(sub, (60, 95))
        draw_button(screen, exit_rect, '退出程序', make_font(26, True),
                    hover=exit_rect.collidepoint(pygame.mouse.get_pos()))

        # 左侧画面
        pygame.draw.rect(screen, C_PANEL, cam_rect, border_radius=16)
        pygame.draw.rect(screen, C_CYAN_DIM, cam_rect, width=2, border_radius=16)
        frame = src.get()
        if frame is not None:
            disp_size = (cam_rect.w - 40, cam_rect.h - 90)
            surf = cv2_to_surface(frame, disp_size)
            screen.blit(surf, (cam_rect.x + 20, cam_rect.y + 60))
            quad, cnt = find_pattern_quad(frame)
            if quad is not None:
                # 把四角坐标从原帧映射到显示区
                sx = disp_size[0] / float(frame.shape[1])
                sy = disp_size[1] / float(frame.shape[0])
                pts = [(cam_rect.x + 20 + q[0] * sx, cam_rect.y + 60 + q[1] * sy)
                       for q in quad]
                pygame.draw.lines(screen, C_GREEN, True, pts, 3)
        cap = F_SMALL.render('画面来源：%s' % src.desc, True, C_MUTED)
        screen.blit(cap, (cam_rect.x + 22, cam_rect.y + 16))
        hint = F_SMALL.render('取景：11×11 彩色图案尽量充满画面，四角可见', True, C_CYAN_DIM)
        screen.blit(hint, (cam_rect.x + 22, cam_rect.bottom - 26))

        # 右侧信息
        pygame.draw.rect(screen, C_PANEL, info_rect, border_radius=16)
        pygame.draw.rect(screen, C_CYAN_DIM, info_rect, width=2, border_radius=16)
        lab = F_SMALL.render('卡片名称（点击输入中文）', True, C_MUTED)
        screen.blit(lab, (name_rect.x, name_rect.y - 34))
        pygame.draw.rect(screen, C_PANEL2, name_rect, border_radius=10)
        pygame.draw.rect(screen, C_CYAN, name_rect, width=2, border_radius=10)
        nt = F_BODY.render(name_text if name_text else '例如：大熊猫', True,
                           C_TEXT if name_text else C_MUTED)
        screen.blit(nt, (name_rect.x + 18, name_rect.y + 22))

        mouse = pygame.mouse.get_pos()
        draw_button(screen, learn_rect, '学 习', F_BTN,
                    hover=learn_rect.collidepoint(mouse), accent=True)
        draw_button(screen, next_rect, '切换测试图', F_SMALL,
                    hover=next_rect.collidepoint(mouse),
                    disabled=(src.mode != 'images'))

        st = F_STATUS.render(status, True, status_color)
        screen.blit(st, (info_rect.x + 24, info_rect.y + 400))

        lh = F_SMALL.render('已学习卡片（%d 张）' % len(store.cards), True, C_CYAN)
        screen.blit(lh, (info_rect.x + 24, list_top - 36))
        for i, rec in enumerate(store.cards[:6]):
            y = list_top + i * 54
            thumb = load_thumb(rec.get('photo', ''))
            if thumb is not None:
                screen.blit(thumb, (info_rect.x + 24, y - 8))
            nm = F_SMALL.render('%d. %s' % (rec.get('id', i + 1), rec.get('name', '')),
                                True, C_TEXT)
            screen.blit(nm, (info_rect.x + 120, y))

        # 底部提示
        foot = F_SMALL.render('ESC 退出 · 点击名称框拼音输入 · 学习时自动检测图案四角并透视校正',
                              True, C_MUTED)
        screen.blit(foot, (60, HEIGHT - 46))

        # 模态拼音面板
        if panel_open:
            mask = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            mask.fill((255, 255, 255, 40))
            screen.blit(mask, (0, 0))
            panel.draw(screen)

        pygame.display.flip()
        clock.tick(30)

    src.close()
    LOG.log('======== 运行结束 ========')
    LOG.close()
    pygame.quit()


if __name__ == '__main__':
    main()

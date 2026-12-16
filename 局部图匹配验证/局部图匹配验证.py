# -*- coding: utf-8 -*-
"""
局部图 ↔ 完整图 匹配验证程序（算法验证版，无 GUI）

功能：
  1. 学习完整图卡：提 SIFT 特征，存为模板（名称 + 关键点 + 描述子）
  2. 识别局部图卡：提 SIFT 特征，与每张模板做 KNN + Lowe 比值筛选 + RANSAC 单应验证
  3. 判定规则：RANSAC 内点数最多的模板胜出；内点数低于下限则报"未匹配"
  4. 批量评估：给定完整图/局部图两个目录，自动统计成功率与分差
  5. 设备摄像头交互模式：按键学习/识别，所见即所得

数据源：
  - 静态图片模式：本地 Windows / 设备均可，用于离线算法验证
  - 摄像头模式：设备外接 USB 摄像头（节点 40→41→42 自动探测）；本地 Windows 用默认摄像头 0

用法：
  python3 局部图匹配验证.py learn <名称> <完整图路径>
  python3 局部图匹配验证.py match <局部图路径>
  python3 局部图匹配验证.py batch <完整图目录> <局部图目录>
  python3 局部图匹配验证.py snap <完整图|局部图> <名称>
  python3 局部图匹配验证.py camera
  python3 局部图匹配验证.py list
  python3 局部图匹配验证.py clear

批量评估命名约定：
  - 完整图目录：文件名（去扩展名）= 类别名，如 "大熊猫.png" → 名称 "大熊猫"
  - 局部图目录：文件名按 "_" 分割取第一段 = 期望类别名，如 "大熊猫_01.png" → 期望 "大熊猫"

依赖：opencv-contrib-python 5.0.0.93（xfeatures2d 含 SIFT，已实测可用）、numpy
日志：logs/局部图匹配验证_YYYYMMDD.log（追加、块缓冲）
"""

import os
import sys
import time
import pickle
import argparse
import datetime

# Rockchip 兼容补丁（设备端必需，本地无害）—— 必须在 import cv2 之前
os.environ.setdefault('LIBGL_ALWAYS_SOFTWARE', '1')

import cv2
import numpy as np

# ---------------- 可配置项 ----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'template_database', 'templates.pkl')
LOG_DIR = os.path.join(BASE_DIR, 'logs')

N_FEATURES = 2000          # SIFT 最大特征点数
LOWE_RATIO = 0.75          # Lowe 比值筛选阈值（越小越严格；0.75 为一轮定案值，二轮盲测阴性测试对比用）
MIN_GOOD_MATCHES = 8       # 进入 RANSAC 的最少优质匹配数
RANSAC_THRESH = 5.0        # RANSAC 重投影误差阈值（像素）
MIN_INLIERS = 10           # 判定匹配成功的最少内点数
MIN_TEMPLATE_KEYPOINTS = 20  # 学习时模板最少关键点数，低于此值拒绝入库
CAM_W, CAM_H = 1280, 720   # 摄像头采集分辨率
PREVIEW_MS = 1800          # 摄像头模式识别结果叠加显示时长

<<<<<<< HEAD
# ---- 前置占比检测（2026-12-16 新增，纯程序策略）----
ENABLE_COVERAGE_GATE = True    # 总开关；实机异常时置 False 一键回退到旧流程
COVERAGE_MIN_RATIO = 0.35      # 图案外接矩形占画面面积下限，低于此值判"占比不足"
COVERAGE_ANALYZE_W = 160       # 占比分析缩放宽度（小图加速，不影响原图匹配）
COVERAGE_GRAD_THRESH = 30      # Sobel 梯度幅值阈值（判定"纹理像素"）
COVERAGE_MORPH_K = 5           # 形态学核尺寸（去噪 + 连接碎片）

# ---- 判据增强（2026-12-16 新增，小改算法）----
ENABLE_JUDGE_ENHANCE = True    # 总开关；实机异常时置 False 一键回退到旧流程
MIN_INLIER_RATIO = 0.30        # 内点率下限 inliers/good，过滤几何一致性差的匹配
MIN_INLIER_GAP = 3             # 第一名与第二名内点分差下限（类别数 < 2 时跳过）
H_SCALE_MIN = 0.20             # 单应矩阵尺度合理下限
H_SCALE_MAX = 5.00             # 单应矩阵尺度合理上限
H_PERSPECTIVE_MAX = 0.005      # 单应矩阵透视项绝对值上限（平面卡应接近 0）

=======
>>>>>>> b5bfe084329b3369e15a30fd377728e69c153d77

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


LOG = Logger(os.path.join(LOG_DIR, '局部图匹配验证_%s.log'
                          % datetime.datetime.now().strftime('%Y%m%d')))
LOG.log('======== 运行开始 %s ========'
        % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))


# ---------------- 图片读写（绕开 Windows 中文路径静默失败） ----------------
def imread_any(path):
    try:
        data = np.fromfile(path, dtype=np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception:
        return None


def imwrite_any(path, img):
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


def create_sift():
    """兼容 OpenCV 4.x/5.x：SIFT 优先主命名空间，回退 xfeatures2d。"""
    try:
        return cv2.SIFT_create(nfeatures=N_FEATURES)
    except AttributeError:
        return cv2.xfeatures2d.SIFT_create(nfeatures=N_FEATURES)


def gray_of(image):
    if image is None:
        return None
    if image.ndim == 2:
        return image
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


<<<<<<< HEAD
def estimate_card_coverage(image):
    """
    前置占比检测（纯程序策略，不调用 SIFT）：粗略估算"显著纹理区域"在画面中的占比。

    做法：缩到小图 → 灰度 → Sobel 梯度幅值 → 二值化 → 形态学闭运算连接 →
          取最大轮廓外接矩形面积 / 小图面积。

    设计取向：只拦"占比明显不足"的极端帧（二轮失败帧为 30~40% 或半张出画），
    阈值刻意取低（0.35），宁可漏拦也不误杀正常帧。返回 (ratio, bbox, used)。
    used=False 表示画面几乎无纹理（如纯色背景），此时不据此拦截。
    """
    if image is None:
        return 0.0, None, False
    h, w = image.shape[:2]
    if h < 2 or w < 2:
        return 0.0, None, False
    scale = float(COVERAGE_ANALYZE_W) / float(w)
    aw, ah = COVERAGE_ANALYZE_W, max(2, int(h * scale))
    small = cv2.resize(image, (aw, ah), interpolation=cv2.INTER_AREA)
    gray = gray_of(small)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.magnitude(gx, gy)
    mask = (mag >= COVERAGE_GRAD_THRESH).astype(np.uint8) * 255
    if int(mask.sum()) < 255:      # 纹理像素太少，判为"无有效图案"，不拦截
        return 0.0, None, False
    ksize = max(1, COVERAGE_MORPH_K)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (ksize, ksize))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return 0.0, None, False
    c = max(contours, key=cv2.contourArea)
    x, y, bw, bh = cv2.boundingRect(c)
    ratio = (float(bw * bh) / float(aw * ah))
    ratio = min(1.0, max(0.0, ratio))
    # bbox 映射回原图坐标，便于日志/调试
    bbox = (int(x / scale), int(y / scale), int(bw / scale), int(bh / scale))
    return ratio, bbox, True


def homography_is_sane(H):
    """
    单应矩阵合理性校验：挡住"几何上不成立"的匹配（如背景杂物凑出的内点）。
    返回 (是否合理, 说明字符串)。尺度取 H 第一列的模；透视项应接近 0。
    """
    if H is None:
        return False, 'H=None'
    try:
        if H.shape != (3, 3) or not np.all(np.isfinite(H)):
            return False, 'H 含非有限值或形状异常'
        h22 = float(H[2, 2])
        if abs(h22) < 1e-9:
            return False, 'H[2,2] 近似 0'
        s = float(np.hypot(H[0, 0] / h22, H[1, 0] / h22))
        if not (H_SCALE_MIN <= s <= H_SCALE_MAX):
            return False, '尺度 %.3f 超出 [%.2f, %.2f]' % (s, H_SCALE_MIN, H_SCALE_MAX)
        p1, p2 = abs(H[2, 0] / h22), abs(H[2, 1] / h22)
        if p1 > H_PERSPECTIVE_MAX or p2 > H_PERSPECTIVE_MAX:
            return False, '透视项 %.5f/%.5f 超过 %.5f' % (p1, p2, H_PERSPECTIVE_MAX)
        return True, '尺度 %.3f' % s
    except Exception as e:
        return False, 'H 校验异常: %s' % e


=======
>>>>>>> b5bfe084329b3369e15a30fd377728e69c153d77
def expected_name_from(filename):
    """局部图文件名约定：以 '_' 分割取第一段作为期望类别名。"""
    stem = os.path.splitext(os.path.basename(filename))[0]
    return stem.split('_')[0]


def list_images(folder, exts=('.jpg', '.jpeg', '.png', '.bmp')):
    if not os.path.isdir(folder):
        return []
    out = []
    for fn in sorted(os.listdir(folder)):
        if fn.lower().endswith(exts):
            out.append(os.path.join(folder, fn))
    return out


# ---------------- 核心匹配器 ----------------
class LocalImageMatcher(object):
    def __init__(self):
        self.sift = create_sift()
        self.bf = cv2.BFMatcher(cv2.NORM_L2)
        self.templates = {}   # name -> (keypoints, descriptors)
<<<<<<< HEAD
        self.last_diagnostics = {}   # 最近一次 match 的判据明细，供外部/日志查看
=======
>>>>>>> b5bfe084329b3369e15a30fd377728e69c153d77
        self.load()

    def load(self):
        if not os.path.exists(DB_PATH):
            LOG.log('模板库不存在，新建空库: %s' % DB_PATH)
            return
        try:
            with open(DB_PATH, 'rb') as f:
                data = pickle.load(f)
            if isinstance(data, dict):
                self.templates = {}
                for name, (kpl, des) in data.items():
                    if kpl and isinstance(kpl[0], tuple):
                        kp = [cv2.KeyPoint(x, y, s, a, r, o, c)
                              for (x, y, s, a, r, o, c) in kpl]
                    else:   # 旧格式（OpenCV 4 时代直接 pickle 的 KeyPoint）
                        kp = kpl
                    self.templates[name] = (kp, des)
            LOG.log('已加载模板库: %d 个类别' % len(self.templates))
        except Exception as e:
            LOG.log('模板库加载失败（按空库处理）: %s' % e)
            self.templates = {}

    def save(self):
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        # OpenCV 5 的 KeyPoint 不可 pickle，落盘前拆成元组
        data = {}
        for name, (kp, des) in self.templates.items():
            data[name] = ([(k.pt[0], k.pt[1], k.size, k.angle,
                            k.response, k.octave, k.class_id) for k in kp], des)
        with open(DB_PATH, 'wb') as f:
            pickle.dump(data, f, protocol=4)
        LOG.log('模板库已保存: %d 个类别' % len(data))

    def clear(self):
        self.templates = {}
        self.save()
        LOG.log('模板库已清空')

    def names(self):
        return sorted(self.templates.keys())

    def learn(self, name, image):
        """学习一张完整图。返回 (成功与否, 关键点数或错误说明)。"""
        gray = gray_of(image)
        if gray is None:
            return False, '图像为空'
        kp, des = self.sift.detectAndCompute(gray, None)
        if des is None or len(kp) < MIN_TEMPLATE_KEYPOINTS:
            return False, '关键点不足（%d < %d）' % (
                len(kp) if kp else 0, MIN_TEMPLATE_KEYPOINTS)
        self.templates[name] = (kp, des)
        self.save()
        LOG.log('学习成功: %s（关键点 %d）' % (name, len(kp)))
        return True, len(kp)

    def match(self, image):
        """
        识别一张局部图。
        返回 (best_name 或 None, results 列表)。
        results 每项: {name, good, inliers, H}，按 inliers 降序。
<<<<<<< HEAD

        2026-12-16 完善（均带总开关，可一键回退）：
          1) 前置占比检测：图案占画面明显不足时直接判未匹配，不进 SIFT；
          2) 判据增强：单应矩阵合理性 + 内点率 + 与次名分差。
        判据明细写入 self.last_diagnostics，便于批量评估逐项观察。
        （二轮盲测曾试多尺度 2.0x 放大，误匹配增多，已否决回退）
        """
        diag = {'coverage_ratio': None, 'coverage_used': False,
                'coverage_bbox': None, 'h_ok': None, 'h_msg': None,
                'inlier_ratio': None, 'gap': None, 'reject_reason': None,
                'coverage_gate_on': ENABLE_COVERAGE_GATE,
                'judge_enhance_on': ENABLE_JUDGE_ENHANCE}
        self.last_diagnostics = diag

        gray = gray_of(image)
        if gray is None:
            diag['reject_reason'] = '图像为空'
            return None, []

        # ---- 前置占比检测（纯程序，先于 SIFT，省算力）----
        if ENABLE_COVERAGE_GATE:
            ratio, bbox, used = estimate_card_coverage(image)
            diag['coverage_ratio'], diag['coverage_bbox'] = ratio, bbox
            diag['coverage_used'] = used
            if used and ratio < COVERAGE_MIN_RATIO:
                diag['reject_reason'] = '占比不足 %.3f < %.3f' % (
                    ratio, COVERAGE_MIN_RATIO)
                LOG.log('未匹配(占比检测): %.3f < %.3f，bbox=%s'
                        % (ratio, COVERAGE_MIN_RATIO, bbox))
                return None, []

        kp, des = self.sift.detectAndCompute(gray, None)
        if des is None or not self.templates:
            diag['reject_reason'] = '无特征或无模板'
=======
        （2026-12-16 二轮盲测曾试多尺度 2.0x 放大，误匹配增多，已否决回退）
        """
        gray = gray_of(image)
        if gray is None:
            return None, []
        kp, des = self.sift.detectAndCompute(gray, None)
        if des is None or not self.templates:
>>>>>>> b5bfe084329b3369e15a30fd377728e69c153d77
            return None, []

        results = []
        for name, (tkp, tdes) in self.templates.items():
            raw = self.bf.knnMatch(des, tdes, k=2)
            good = [m for m, n in raw if m.distance < LOWE_RATIO * n.distance]
            inliers, H = 0, None
            if len(good) >= MIN_GOOD_MATCHES:
                src = np.float32([kp[m.queryIdx].pt for m in good])
                dst = np.float32([tkp[m.trainIdx].pt for m in good])
                H, mask = cv2.findHomography(src, dst, cv2.RANSAC, RANSAC_THRESH)
                if mask is not None:
                    inliers = int(mask.sum())
            results.append({'name': name, 'good': len(good),
                            'inliers': inliers, 'H': H})

        results.sort(key=lambda x: (x['inliers'], x['good']), reverse=True)
        if not results:
<<<<<<< HEAD
            diag['reject_reason'] = '无匹配结果'
            return None, []
        best = results[0]
        if best['inliers'] < MIN_INLIERS:
            diag['reject_reason'] = '内点数 %d < 下限 %d' % (
                best['inliers'], MIN_INLIERS)
            LOG.log('未匹配: 最高内点数 %d < 下限 %d'
                    % (best['inliers'], MIN_INLIERS))
            return None, results

        # ---- 判据增强（在原有内点下限之上追加三道校验）----
        if ENABLE_JUDGE_ENHANCE:
            h_ok, h_msg = homography_is_sane(best['H'])
            diag['h_ok'], diag['h_msg'] = h_ok, h_msg
            if not h_ok:
                diag['reject_reason'] = '单应矩阵不合理: %s' % h_msg
                LOG.log('未匹配(几何校验): %s（%s）' % (h_msg, best['name']))
                return None, results

            if best['good'] > 0:
                ir = float(best['inliers']) / float(best['good'])
                diag['inlier_ratio'] = ir
                if ir < MIN_INLIER_RATIO:
                    diag['reject_reason'] = '内点率 %.3f < %.3f' % (
                        ir, MIN_INLIER_RATIO)
                    LOG.log('未匹配(内点率): %.3f < %.3f（%s）'
                            % (ir, MIN_INLIER_RATIO, best['name']))
                    return None, results

            if len(results) >= 2:
                gap = results[0]['inliers'] - results[1]['inliers']
                diag['gap'] = gap
                if gap < MIN_INLIER_GAP:
                    diag['reject_reason'] = '分差 %d < %d' % (
                        gap, MIN_INLIER_GAP)
                    LOG.log('未匹配(分差): %d < %d（%s）'
                            % (gap, MIN_INLIER_GAP, best['name']))
                    return None, results

        LOG.log('匹配成功: %s（内点 %d，优质匹配 %d，占比 %s，内点率 %s，分差 %s）'
                % (best['name'], best['inliers'], best['good'],
                   ('%.3f' % diag['coverage_ratio']
                    if diag['coverage_ratio'] is not None else 'NA'),
                   ('%.3f' % diag['inlier_ratio']
                    if diag['inlier_ratio'] is not None else 'NA'),
                   diag['gap'] if diag['gap'] is not None else 'NA'))
=======
            return None, []
        best = results[0]
        if best['inliers'] < MIN_INLIERS:
            LOG.log('未匹配: 最高内点数 %d < 下限 %d'
                    % (best['inliers'], MIN_INLIERS))
            return None, results
        LOG.log('匹配成功: %s（内点 %d，优质匹配 %d）'
                % (best['name'], best['inliers'], best['good']))
>>>>>>> b5bfe084329b3369e15a30fd377728e69c153d77
        return best['name'], results


# ---------------- 命令行子命令 ----------------
def cmd_learn(args):
    img = imread_any(args.image)
    if img is None:
        LOG.log('读取失败: %s' % args.image)
        return 1
    ok, info = MATCHER.learn(args.name, img)
    LOG.log('learn %s: %s %s' % (args.name, '成功' if ok else '失败', info))
    return 0 if ok else 1


def cmd_match(args):
    img = imread_any(args.image)
    if img is None:
        LOG.log('读取失败: %s' % args.image)
        return 1
    name, results = MATCHER.match(img)
    print('识别结果: %s' % (name if name else '未匹配'))
    print('%-12s %10s %10s' % ('类别', '优质匹配', 'RANSAC内点'))
    for r in results:
        print('%-12s %10d %10d' % (r['name'], r['good'], r['inliers']))
    if len(results) >= 2:
        print('第一名与第二名内点分差: %d'
              % (results[0]['inliers'] - results[1]['inliers']))
<<<<<<< HEAD
    d = MATCHER.last_diagnostics
    if d:
        print('判据明细: 占比=%s(%s) 单应=%s 内点率=%s 分差=%s 拒绝=%s'
              % (('%.3f' % d['coverage_ratio']
                  if d['coverage_ratio'] is not None else 'NA'),
                 '启用' if d['coverage_used'] else '无纹理',
                 ('OK' if d['h_ok'] else d['h_msg']) if d['h_ok'] is not None else 'NA',
                 ('%.3f' % d['inlier_ratio']
                  if d['inlier_ratio'] is not None else 'NA'),
                 d['gap'] if d['gap'] is not None else 'NA',
                 d['reject_reason'] or '无'))
=======
>>>>>>> b5bfe084329b3369e15a30fd377728e69c153d77
    return 0


def cmd_batch(args):
    full_dir, local_dir = args.full_dir, args.local_dir
    full_imgs, local_imgs = list_images(full_dir), list_images(local_dir)
    if not full_imgs or not local_imgs:
        LOG.log('批量评估失败：完整图或局部图目录为空')
        return 1

    MATCHER.clear()
    LOG.log('批量评估开始：完整图 %d 张，局部图 %d 张'
            % (len(full_imgs), len(local_imgs)))
    for path in full_imgs:
        name = os.path.splitext(os.path.basename(path))[0]
        img = imread_any(path)
        if img is None:
            LOG.log('完整图读取失败: %s' % path)
            continue
        ok, info = MATCHER.learn(name, img)
        if not ok:
            LOG.log('完整图学习失败: %s（%s）' % (path, info))

    total = correct = unmatched = 0
    gap_sum = 0.0
    for path in local_imgs:
        expect = expected_name_from(path)
        img = imread_any(path)
        if img is None:
            LOG.log('局部图读取失败: %s' % path)
            continue
        name, results = MATCHER.match(img)
        total += 1
        hit = (name == expect)
        if hit:
            correct += 1
        if name is None:
            unmatched += 1
        gap = (results[0]['inliers'] - results[1]['inliers']) if len(results) >= 2 else 0
        gap_sum += gap
<<<<<<< HEAD
        d = MATCHER.last_diagnostics
        LOG.log('评估 %-24s 期望=%s 预测=%s %s 内点=%d 分差=%d '
                '占比=%s 内点率=%s 几何=%s 拒绝=%s'
                % (os.path.basename(path), expect, name if name else '未匹配',
                   'OK' if hit else 'ERR',
                   results[0]['inliers'] if results else 0, gap,
                   ('%.3f' % d['coverage_ratio']
                    if d.get('coverage_ratio') is not None else 'NA'),
                   ('%.3f' % d['inlier_ratio']
                    if d.get('inlier_ratio') is not None else 'NA'),
                   ('OK' if d.get('h_ok') else d.get('h_msg'))
                   if d.get('h_ok') is not None else 'NA',
                   d.get('reject_reason') or '无'))
=======
        LOG.log('评估 %-24s 期望=%s 预测=%s %s 内点=%d 分差=%d'
                % (os.path.basename(path), expect, name if name else '未匹配',
                   'OK' if hit else 'ERR',
                   results[0]['inliers'] if results else 0, gap))
>>>>>>> b5bfe084329b3369e15a30fd377728e69c153d77

    rate = (100.0 * correct / total) if total else 0.0
    avg_gap = (gap_sum / total) if total else 0.0
    LOG.log('批量评估结束：总 %d，正确 %d，未匹配 %d，准确率 %.1f%%，平均分差 %.1f'
            % (total, correct, unmatched, rate, avg_gap))
    return 0


def open_camera():
    """设备走 USB 节点 40→41→42；本地 Windows 走默认摄像头 0。"""
    if sys.platform.startswith('win'):
        candidates = [0]
    else:
        candidates = ['/dev/video40', '/dev/video41', '/dev/video42']
    for node in candidates:
        try:
            if isinstance(node, str):
                cap = cv2.VideoCapture(node, cv2.CAP_V4L2)
            else:
                cap = cv2.VideoCapture(node)
            if not cap.isOpened():
                cap.release()
                continue
            ok, frame = cap.read()
            if ok and frame is not None and float(frame.mean()) > 8.0:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAM_W)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAM_H)
                LOG.log('摄像头已打开: %s' % node)
                return cap
            cap.release()
        except Exception as e:
            LOG.log('摄像头探测异常 %s: %s' % (node, e))
    LOG.log('摄像头不可用')
    return None


def cmd_camera(args):
    cap = open_camera()
    if cap is None:
        return 1
    cv2.namedWindow('preview', cv2.WINDOW_NORMAL)
    overlay, overlay_until = '', 0.0
    LOG.log('摄像头模式：l=学习当前帧，m=识别当前帧，q=退出')
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            time.sleep(0.03)
            continue
        show = frame.copy()
        if overlay and time.time() < overlay_until:
            cv2.putText(show, overlay, (30, 60), cv2.FONT_HERSHEY_SIMPLEX,
                        1.2, (0, 255, 255), 3, cv2.LINE_AA)
        cv2.imshow('preview', show)
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q') or key == 27:
            break
        elif key == ord('l'):
            name = input('输入类别名称（英文/拼音）后回车：').strip()
            if name:
                ok_l, info = MATCHER.learn(name, frame)
                overlay = ('已学习 %s (%s)' % (name, info)) if ok_l else ('学习失败: %s' % info)
                overlay_until = time.time() + PREVIEW_MS / 1000.0
        elif key == ord('m'):
            name, results = MATCHER.match(frame)
            overlay = ('结果: %s' % name) if name else '结果: 未匹配'
            if len(results) >= 2:
                overlay += ' | 分差 %d' % (results[0]['inliers'] - results[1]['inliers'])
            overlay_until = time.time() + PREVIEW_MS / 1000.0
    cap.release()
    cv2.destroyAllWindows()
    return 0


def cmd_snap(args):
    """拍一帧并保存到 测试图片/：
    完整图 → <名称>.png（同名覆盖，batch 每类只认一张完整图模板）
    局部图 → <名称>_NN.png（自动递增编号，不覆盖）
    """
    kind = args.kind
    if kind not in ('完整图', '局部图'):
        LOG.log('snap 类型必须是 完整图 或 局部图: %s' % kind)
        return 1
    name = args.name.strip()
    if not name:
        LOG.log('snap 名称不能为空')
        return 1
    out_dir = os.path.join(BASE_DIR, '测试图片', kind)
    os.makedirs(out_dir, exist_ok=True)
    if kind == '完整图':
        path = os.path.join(out_dir, name + '.png')
    else:
        seq = 1
        while os.path.exists(os.path.join(out_dir, '%s_%02d.png' % (name, seq))):
            seq += 1
        path = os.path.join(out_dir, '%s_%02d.png' % (name, seq))

    cap = open_camera()
    if cap is None:
        return 1
    for _ in range(5):   # 预热丢帧，等曝光/白平衡稳定
        cap.read()
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        LOG.log('snap 取帧失败')
        return 1
    if imwrite_any(path, frame):
        LOG.log('已保存: %s' % path)
        return 0
    LOG.log('snap 保存失败: %s' % path)
    return 1


def cmd_list(args):
    names = MATCHER.names()
    print('已学习类别（%d）:' % len(names))
    for n in names:
        print('  - %s' % n)
    return 0


def cmd_clear(args):
    MATCHER.clear()
    return 0


MATCHER = None


def main():
    global MATCHER
    parser = argparse.ArgumentParser(description='局部图 ↔ 完整图 匹配验证程序')
    sub = parser.add_subparsers(dest='cmd')

    p = sub.add_parser('learn', help='学习一张完整图')
    p.add_argument('name')
    p.add_argument('image')
    p.set_defaults(func=cmd_learn)

    p = sub.add_parser('match', help='识别一张局部图')
    p.add_argument('image')
    p.set_defaults(func=cmd_match)

    p = sub.add_parser('batch', help='批量评估成功率')
    p.add_argument('full_dir')
    p.add_argument('local_dir')
    p.set_defaults(func=cmd_batch)

    p = sub.add_parser('camera', help='摄像头交互模式')
    p.set_defaults(func=cmd_camera)

    p = sub.add_parser('snap', help='拍一帧保存：snap <完整图|局部图> <名称>')
    p.add_argument('kind')
    p.add_argument('name')
    p.set_defaults(func=cmd_snap)

    p = sub.add_parser('list', help='列出已学类别')
    p.set_defaults(func=cmd_list)

    p = sub.add_parser('clear', help='清空模板库')
    p.set_defaults(func=cmd_clear)

    args = parser.parse_args()
    MATCHER = LocalImageMatcher()
    if not hasattr(args, 'func'):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == '__main__':
    try:
        sys.exit(main())
    finally:
        LOG.log('======== 运行结束 ========')
        LOG.close()

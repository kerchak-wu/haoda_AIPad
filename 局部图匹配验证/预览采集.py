# -*- coding: utf-8 -*-
"""
预览采集：设备主屏实时显示摄像头画面，SSH 侧写触发文件保存当前帧。

用法（设备上，DISPLAY=:0 后台运行）：
  nohup python3 预览采集.py >/tmp/preview.log 2>&1 &

SSH 触发保存（两行：类型 名称）：
  printf '%s\n%s' 完整图 东北虎 > /tmp/snap_cmd
  printf '%s\n%s' 局部图 大熊猫 > /tmp/snap_cmd

命名规则与 局部图匹配验证.py snap 子命令一致：
  完整图 → 测试图片/完整图/<名称>.png（同名覆盖）
  局部图 → 测试图片/局部图/<名称>_NN.png（自动递增）

退出：touch /tmp/preview_quit，或预览窗口按 q。
注意：预览运行期间摄像头被独占，不要再运行 snap 子命令。
"""

import os
import sys
import time

os.environ.setdefault('LIBGL_ALWAYS_SOFTWARE', '1')

import cv2

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SNAP_CMD = '/tmp/snap_cmd'
QUIT_FLAG = '/tmp/preview_quit'
WIN_NAME = 'preview'

# 复用主程序的摄像头探测与保存逻辑（导入仅初始化日志，无其他副作用）
from 局部图匹配验证 import open_camera, imwrite_any


def save_frame(kind, name, frame):
    out_dir = os.path.join(BASE_DIR, '测试图片', kind)
    os.makedirs(out_dir, exist_ok=True)
    if kind == '完整图':
        path = os.path.join(out_dir, name + '.png')
    else:
        seq = 1
        while os.path.exists(os.path.join(out_dir, '%s_%02d.png' % (name, seq))):
            seq += 1
        path = os.path.join(out_dir, '%s_%02d.png' % (name, seq))
    if not imwrite_any(path, frame):
        raise IOError('保存失败: %s' % path)
    return path


def main():
    cap = open_camera()
    if cap is None:
        print('摄像头不可用', flush=True)
        return 1
    try:   # 720p 裸流超出 USB2 带宽会导致取帧停摆，改用 MJPG 压缩流
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
    except Exception as e:
        print('MJPG 设置失败（继续用默认格式）: %s' % e, flush=True)
    for flag in (SNAP_CMD, QUIT_FLAG):
        if os.path.exists(flag):
            os.remove(flag)
    cv2.namedWindow(WIN_NAME, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WIN_NAME, 960, 540)
    try:
        cv2.startWindowThread()
    except Exception:
        pass
    overlay_until = 0.0
    overlay = ''
    print('预览开始。触发: 写 %s；退出: 写 %s 或窗口按 q' % (SNAP_CMD, QUIT_FLAG), flush=True)
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            time.sleep(0.03)
            continue
        if os.path.exists(QUIT_FLAG):
            os.remove(QUIT_FLAG)
            break
        if os.path.exists(SNAP_CMD):
            try:
                lines = open(SNAP_CMD, encoding='utf-8').read().strip().splitlines()
                kind, name = lines[0].strip(), lines[1].strip()
                path = save_frame(kind, name, frame)
                overlay = 'SAVED: ' + (os.path.basename(path).encode('ascii', 'replace').decode())
                print('已保存: %s' % path, flush=True)
            except Exception as e:
                overlay = 'SAVE FAILED'
                print('保存失败: %s' % e, flush=True)
            os.remove(SNAP_CMD)
            overlay_until = time.time() + 1.5
        show = frame.copy()
        if overlay and time.time() < overlay_until:
            cv2.putText(show, overlay, (30, 60), cv2.FONT_HERSHEY_SIMPLEX,
                        1.2, (0, 255, 255), 3, cv2.LINE_AA)
        cv2.imshow(WIN_NAME, show)
        if (cv2.waitKey(1) & 0xFF) == ord('q'):
            break
    cap.release()
    cv2.destroyAllWindows()
    print('预览结束', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())

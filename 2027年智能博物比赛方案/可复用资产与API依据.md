# 可复用资产与 API 依据（开发前必读）

> 本文件只记录资料中**已核实**的现成资产、确切 API 名与踩坑。写代码前对照，避免臆造接口。
> 来源：本资料库内各项目说明文档、`camera_vision_system_v3_API分析报告.md`、`好搭AI派项目开发指南.md`、`好搭AI派范例代码.md`、`project_memory.md`。

---

## 一、确切 API 名（已核实）

### 视觉系统 V3（USB 摄像头，camera_id=-1 自动探测 40→41→42）
- 初始化：`create_vision_system_v3(camera_id=-1, width=1280, height=720, enable_basic=False, enable_advanced=False)` → `open_camera()` → `detection_config.enable_XXX` → `_init_detectors()` → 后台检测 → 读前 `refresh_results()`。
- **只用 USB 摄像头，不用主摄**；禁止直接 `cv2.VideoCapture` 走 SDK（OCR 等纯 cv2 场景除外，见下）。
- 分辨率三档：320x240 / 640x480 / 1280x720，默认 1280x720。
- 人脸：`learn_new_face(frame=None)`（支持外部传帧 ndarray）；结果 `get_face_recognition_results()`；无 `delete_face`，清空用 `clear_face_database()` 或删整个 `face_database/`。
- 物体：`add_object_recognition_class(frame=, class_name=)` / `add_object_recognition_sample(frame=, class_name=)`（支持外部传帧）；结果 `get_object_recognition_class_name()` / `get_object_recognition_success()` / `get_object_recognition_confidence()`。**没有 `get_object_name()` / `get_object_recognition_count()`；一次只识别 1 个物体**。

### OCR
- `from text_recognition import TextRecognizer as _TextRecognizer`；`recognize_text(image_input, confidence_threshold=0.5)`。
- **模块级 `recognize_image_text()` / `extract_text_from_image()` 可用；没有 `set_language` / `set_region` / `angle_classify`**。
- 纯 OCR 场景（如文字识别播报器）用纯 cv2：`cv2.VideoCapture('/dev/video40', cv2.CAP_V4L2)` 显式路径 + V4L2 后端，毫秒级；**不要传 int 40/41/42**（FFMPEG 32 项限制，每次卡 4~6 秒）。
- OCR 必须在 pygame / cv2 / camera_vision_system_v3 之前导入，否则 `'utils' is not a package`。

### ESP32 扩展板（board = ESP32(); board.start() 自动探测串口，不硬编码节点）
- 单色 LED：`board.digitalWrite((GPIO_IO_xx), (1 或 0))`（范例代码已验证）。
- 舵机：`board.servo((GPIO_IO_xx), angle)`，角度 0~180（fan_control.py、唐诗宋词朗读器.py 已验证）。
- 电机：`motor_MA` / `motor_MB`，值域 0~1023，正反方向相同。
- 巡线：`Line_Sensor` 模块，I²C 固定地址 82，`readline_all(li)` / `readline(li)` / `linecalibrate()`；外接 4 线 4 探头。
- WS2812：本题不用，备查 `ws2812Init(pin, 10)` / `ws2812Write(pin, idx, r, g, b)`（5 参数，早先 6 参数写法有 bug）。

### OpenCV 5（cv2 5.0.0，2026-12-16 局部图匹配验证实测）
- SIFT：`cv2.SIFT_create(nfeatures=N)` 主命名空间可用（回退 `cv2.xfeatures2d.SIFT_create`）；匹配 `cv2.BFMatcher(cv2.NORM_L2)` + `knnMatch(k=2)`；几何验证 `cv2.findHomography(src, dst, cv2.RANSAC, 5.0)`。
- **`cv2.KeyPoint` 在 5.0 不可 pickle**（4.x 可以）：模板落盘须拆 `(x, y, size, angle, response, octave, class_id)` 元组，加载用 `cv2.KeyPoint(...)` 重建，否则 `TypeError: cannot pickle 'cv2.KeyPoint' object`。
- **720p 裸 YUY2 流超出 USB2 带宽**，连续取帧会停摆（画面卡死）：预览/连续流必须先 `cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))`；实际采集维持 640×480（720p 档协商不上）。
- **Lowe 比值不得放宽到 ≥0.80**：无卡背景阴性测试实测 0.80 误配大熊猫（10 内点）、0.85 误配东北虎（16 内点）——比赛镜头扫到非卡片区域会乱报，定案 0.75。
- SIFT 对"同源裁切"局部图匹配可靠（三轮 110 帧实测 93.3%~100%）；对平滑纹理卡（熊猫脸部）单帧内点余量薄，程序层用多帧多数表决兜底。

### voice_api（联网）
- LLM：`llm_chat(text)`；401 时重新 `get_token(user, password)`；未登录返回 `None`（不抛异常），要判空。
- 英→中翻译：`llm_chat('把下面这句英文翻译成中文，只输出中文译文，不要解释和引号：' + text)`（实测正确）。
- **不可用**：`translate_english()` 只中→英；`llm_chat_znbw_2025` 不遵循翻译指令。

---

## 二、可复用项目资产

| 资产 | 路径 | 复用点 |
|---|---|---|
| 人脸学习 | `人脸学习.py` / 说明文档 | `learn_new_face` 外部传帧 + face_id→姓名映射 + 中文拼音面板（需改 english_only=False 以录中文姓名职业）+ 自动清空库顺序 |
| 物体学习 | `物体学习.py` / 说明文档 | 完整图卡学习（验证 A 路线 A1，实测未采用）；外部传帧模式 |
| 局部图匹配 | `局部图匹配验证/局部图匹配验证.py` | **任务 3 定案算法**：`LocalImageMatcher`（`learn/match/clear/names`，可直接 import 复用）；模板库 `template_database/templates.pkl`；`snap` 子命令拍帧；`预览采集.py` 设备屏实时预览 + SSH 写 `/tmp/snap_cmd` 原子触发拍照；设备已部署 `~/local_match_verify/`（含 3 类模板与三轮 110 帧实测样本） |
| 卡片局部识别 | `卡片局部识别.py` | 11×11 彩色图案四角检测 + 透视校正 400×400 + 中文命名 + cards.json（路线 A2 最终改用独立程序 `局部图匹配验证/` 实现，实测无需透视校正；本程序仅备查） |
| 文字识别播报器 | `文字识别播报器.py` / 说明文档 | OCR 正确初始化顺序、纯 cv2 + V4L2 取帧、后台线程取帧与失败降频 |
| 巡线调度框架 | `智能博物常规挑战实现框架.md` | 路口判定、双状态机、speed_map、route_config、car_tune、异常停车、公共库初始化清单（**注意其 TTS 部分本题不用**） |
| 演示窗口 | 同上框架第 179 行 | 独立大字显示窗（去掉播报部分） |
| 拼音输入 | `pinyin_input/` | 中文姓名/职业/名称/类别/中文话录入（english_only=False）；部署在 user 下的英文子文件夹 |
| 风扇控制 | `fan_control.py` | 舵机 API 用法 |
| 设备与环境 | `好搭AI派基本情况.md` / `好搭AI派项目开发指南.md` | 路径、串口、PyInstaller 管理器、网络、IO 资源 |

---

## 三、工程硬约束（必须遵守）

1. **import 顺序**：`os.environ['LIBGL_ALWAYS_SOFTWARE']='1'` → `text_recognition`（若用 OCR）→ `pygame` → `cv2`，乱序触发 Mali GPU 报错。
2. **pygame 初始化**：只用 `pygame.display.init()` + `pygame.font.init()`，禁止全量 `pygame.init()`。
3. **清空人脸库顺序**：先删 `face_database/` 文件、后初始化 V3，规避"全清后必须重启 Python"。
4. **数据两层存储**：人脸/物体特征在 SDK 库，姓名/类别映射在应用层 JSON；删单条只删映射行。
5. **日志**：一律进 `logs/`，追加写，StreamHandler 用 stdout；禁止散落根目录。
6. **凭据外置**：语音 API 账号密码放设备本地 `credentials.py`，不进源码，日志脱敏。
7. **board 串口竞争**：任何 `board.digitalRead` / `board.digitalWrite` / `ws2812Write` 之间要加共享 `board_lock`；高频读取放后台线程轮询 + 主线程读缓存（智慧阅读角踩坑）。
8. **硬件开关**：好搭AI派右下角开关拨到左侧才启用外设接口。
9. **环境**：Python 3.8.10；pygame-ce 固定 2.5.2（与原版互斥）。

---

## 四、已知坑（摘要）

- V3 初始化时加载特征库，先删文件再启动 V3 才干净；反序会内存/磁盘不一致。
- 物体识别一次只返回 1 个结果，没有 count 接口。
- `stop_background_detection` 在 `vision_system.threaded_system` 下，不在顶层。
- `get_object_name()` 不存在，用 `get_object_recognition_class_name()`。
- 分类模型类别数/id 顺序必须与配置一一对应并实测（实跑教训：2 类模型配 3 类配置，第 3 类永不触发）。
- 色块检测 `center` 恒为 (0,0)（库 bug），自己算 x+w//2。
- Windows 中文路径下 `cv2.imread` 静默失败，用 `np.fromfile + imdecode`（`卡片局部识别.py` 已封装）。

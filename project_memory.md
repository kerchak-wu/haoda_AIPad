# project_memory · 好搭AI派默认约定集 + 索引

> **定位（2026-10-09 修订）**：本文件**不是**唯一 / 单一信源，而是「**默认约定集 + 索引**」，供新项目快速取默认值。
> **权威顺序（A0 最高）**：用户裁决 + 设备实测 > 两份基线报告（`系统环境与非视觉官方库探测报告.md`、`camera_vision_system_v3_API分析报告.md`）> 现有可运行代码 > 本文件 / `haoda-aipai-dev_SKILL.md` > 其他文档。
> 每条口径的定案依据见文末「口径决议记录」。

## Hard Constraints
- SoC: **Rockchip RK3588S**（device-tree: rockchip,rk3588s-tablet-f12-v11），**NOT RK3566**。CPU = 4×Cortex-A76 + 4×Cortex-A55 大小核异构；GPU = Mali-G610 MP4；NPU = 6 TOPS @ INT8（3 核），支持 INT4/INT8/INT16/FP16。板载显示屏原生 = 8 寸 1200×1920 竖屏（DSI-1），运行时横向 1920×1200
- **Default UI resolution: 1920×1080 landscape windowed (non-fullscreen)**. Do NOT adapt to native 1200×1920 unless explicitly required by the user. Accept the black bars on top/bottom; do not spend effort eliminating them. 窗口上限 **1920×1280**
- Only the main branch should be kept; all other branches must be deleted
- On rockchip platform, **prefer** the `camera_vision_system_v3` SDK for camera access to avoid V4L2 device-descriptor conflicts with SDL2; use `cv2.VideoCapture` **only in 纯 cv2 独占模式（模式 A：MediaPipe / dt-apriltags / 百度云等第三方算法）**, and only **after** the pygame display mode has been set — never bind the V3 SDK and `cv2.VideoCapture` to the same node at the same time
- All OpenCV (cv2) imports must come after pygame imports to prevent OpenGL initialization conflicts
- Set environment variable `LIBGL_ALWAYS_SOFTWARE=1` to force software rendering and avoid rockchip GPU driver errors; **must be set before ALL imports** (including `text_recognition`/`pygame`/`cv2`), otherwise PaddleOCR triggers Mali GPU driver loading on import, causing `libGL error: failed to create dri screen` / `failed to load driver: rockchip`
- Python version is locked to **3.8.10** (no other versions available on device). Any new dependency must support Python 3.8
- cv2 version is **5.0.0** (not 4.x) — the installed distribution is **`opencv-contrib-python 5.0.0.93`** (`xfeatures2d`/`face`/`ximgproc`/`aruco` all available, i.e. a contrib feature set). **Do NOT install, uninstall, or replace the existing OpenCV distribution** (a swap risks breaking these features / ABI). Verify API compatibility when using newer OpenCV features; fall back to v4-style calls if an error occurs
- AudioPlayer (official lib) has NO pause/resume/stop/volume control; if playback control is needed, use pygame.mixer or pyaudio directly instead
- **SSH 登录口径（2026-10-10 用户确定）**：用户名固定 `cxdz`；设备 **IP 不固定**，每次登录前向用户确认（也可在设备主控屏右上角查看当前 IP）；**密码不写入任何文档**，登录前向用户索取。命令模板 `ssh cxdz@<设备IP>`。文档中出现的 `192.168.0.109` 仅为历史记录，不作现值使用
- **凭据存储口径（2026-11-04 用户再次强调）**：用户名/密码（如 `VOICE_USERNAME`、`VOICE_PASSWORD`、SSH 密码等）**禁止写入本地同步文件夹及 GitHub 仓库的任何文档/代码**；**仅允许写在好搭AI派设备本地保存的程序副本中**。本地/仓库副本一律留空（如 `VOICE_USERNAME = ''`），并注释提示凭据只保存在设备副本中；若发现本地文件含明文凭据，需清空并核实历史提交。已同步写入《好搭AI派项目开发指南》第 3 章红线 14、《好搭AI派项目开发规范》§2.8 凭据安全检查
- **文档同步规则（2026-11-04 用户确定）**：凡涉及项目开发规范要求的内容，必要部分**必须同步写入《好搭AI派项目开发规范》与《好搭AI派项目开发指南》**，与 project_memory.md 保持一致；同步时注意不含凭据明文（凭据存储口径）
- VoiceAPI token auto-refresh does NOT exist; if HTTP 401 occurs, re-call `VoiceAPI.get_token(user, password)` instead of looking for `refresh_token`
- Use `pygame-ce` (Community Edition) instead of original `pygame` — they are mutually exclusive and cannot be installed simultaneously
- `pygame-ce` version must be fixed at **2.5.2** (newer versions ≥2.5.4 drop Python 3.8 support)
- Face & object data paths are **locked to V3 SDK database directories**: application-layer JSON mapping files must live inside the same folder as V3 SDK binary feature databases, never at project root. Standard layout: `face_database/face_records.json` (side-by-side with V3 face feature files) and `object_database/object_records.json` (side-by-side with V3 object feature files). `object_data/` is a historical leftover — never reference it.

## Engineering Conventions
- **所有新建/生成的 `.md` 文件必须使用 UTF-8 no BOM 编码**，禁止使用带 BOM 的 UTF-8 或其他编码
- Pygame init (calibrated 2026-09-12): use `pygame.display.init()` + `pygame.font.init()` (segmented init); add `try: pygame.mixer.init()/except` **only when audio is needed**, and init mixer **once per process** (repeat init/quit ⇒ silent playback with no error). `pygame.init()` is **not an error** — it never raises (failures are collected in its return value) — but it also brings up mixer/joystick/CDROM. This device's audio driver carries a documented exception / V4L2-deadlock **risk** (doc-level claim, no controlled experiment; 11 workspace programs call `pygame.init()`, 3 of them with a camera but none with audio, all working). **Camera + audio ⇒ segmented init is mandatory.**
- Camera initialization must occur after pygame display mode is set to prevent SDL2 from resetting V4L2 device descriptors
- Baidu API image parameters should be **explicitly specified per requirement**; the current working reference is `人脸表情识别（云算法）.py` (JPEG quality **85**, detection interval **1.5 s**). The old `160×120 / JPEG 60 / 5 s` figures are obsolete.
- ESP32 sensor reads have BUILT-IN retry: `__max_retry_count=3`, `__sync_timeout=2.0s`, plus `safe_operation()` wrapper. Do NOT wrap in another retry layer unless custom logic is required
- ESP32 async Callback APIs (8 methods: digitalReadCallback/analogReadCallback/dhtReadTemperatureCallback/dhtReadHumidityCallback/ds18b20ReadCallback/ultrasonicReadCallback/bmp280ReadPressCallback/bmp280ReadTemperatureCallback) are preferred over blocking reads when UI responsiveness matters
- USB webcam device node is **/dev/video40 / 41 / 42** (uvcvideo driver); detection order is **40 → 41 → 42**, each step verified by `os.path.exists` + `cv2.VideoCapture(node, cv2.CAP_V4L2)` + `gray.mean()` frame check (2026-10-09 measured: **first usable = /dev/video40**; video42 absent; video41 opens but yields no frame). **Node numbers change with port/enumeration — always re-probe on site.** Internal MIPI/ISP nodes occupy video0~video39 (skip; note `/dev/video0` can also return a frame on this unit but is not the webcam path). V3 `open_camera()` takes NO arguments (auto-detect via `CameraConfig.backup_camera_ids=[40,41,42,43]`)
- ESP32 connection: this unit exposes **BOTH** the internal UART **/dev/ttyS9** (febc0000, 1500000 baud) and the CH341 USB bridge **/dev/ttyCH341USB0 / /dev/ttyCH341USB1** (`lsmod` shows `ch341`); all three are openable. **Code must call `board.start()` and let it auto-detect — do NOT hard-code a node** (on 2026-10-09 `board.start()` actually connected via `/dev/ttyCH341USB1`). Do not hard-code `/dev/ttyS9`, nor `/dev/ttyUSB*` (ttyUSB* does not exist on this unit)
- text_recognition.TextRecognizer ONLY exposes `recognize_text(image_input, confidence_threshold=0.5)`; module-level `recognize_image_text()` and `extract_text_from_image()` are available for convenience; there is NO set_language/set_region/angle_classify support
- VoiceAPI provides TWO LLM backends: `llm_chat(text)` and `llm_chat_znbw_2025(text)`; prefer the latter for newer models unless older compatibility is required
- AudioRecorder default format is sample_rate=16000, channels=1, dtype='float32' — this matches VoiceAPI.voice_recognition() input requirements exactly; no resampling needed
- **CORRECT V3 INITIALIZATION FLOW (CRITICAL)**: Step 1: `create_vision_system_v3(camera_id=-1, width=1280, height=720, enable_basic=False, enable_advanced=False)`; Step 2: `vs.open_camera()`; Step 3: `vs.detection_config.enable_XXX = True` for needed algorithms; Step 4: `vs._init_detectors()` (loads RKNN models); Step 5: For color_recognition: append regions with **640x480 coordinates** (actual processing resolution); Step 6: `vs.threaded_system.start_background_detection(show_preview=True)`; Step 7: `vs.result_accessor.refresh_results()` before reads
- **ALL log files MUST go to project-root `logs/` folder** — never in project root. Standard pattern: `_log_dir = 'logs'`; `os.makedirs(_log_dir, exist_ok=True)` before `open()`; LOG_FILE = `'%s/<程序名>_YYYYMMDD.log' % _log_dir`. Scattered `.txt`/`.log` files at project root are forbidden
- `pygame.display.set_mode()` window height must account for overlay text area (frame height + top/bottom UI rows); 640x480 frame needs ~640x620 window to avoid clipping status/gui
- **Face learning & recognition data flow (2-tier storage)**: Tier 1 (V3 SDK internal, auto-managed): `face_database/` (binary features), loaded by `learn_new_face()`, cleared by `clear_face_database()`. Tier 2 (application JSON): `face_database/face_records.json` (JSON array `[{name, face_info:{success,face_id,message}}]`), `face_id` is association key. Save: `os.makedirs('face_database', exist_ok=True)` before JSON access. Single delete: only remove the JSON row. **V3 has NO `delete_face`** — calling it raises `AttributeError` (the old "corrupts the model" warning came from an application-layer private implementation). Full wipe: use `清空人脸数据库.py` in order, must restart Python after
- **Object learning & recognition data flow (2-tier storage, symmetric to face)**: Tier 1 (V3 SDK internal, auto-managed): `object_database/` (binary features + classifier), loaded by `add_object_recognition_class/sample`. Tier 2 (application JSON): `object_database/object_records.json` (JSON array `[{name,sample_count,first_learned,last_learned}]`), `name` is association key. Save: `os.makedirs('object_database', exist_ok=True)` before JSON access. Single delete: only remove the JSON row. `delete_object_recognition_class` **exists** but is intended only for the official full-wipe tool (`清空物体数据库.py`, deletes classes one by one) — do NOT use it for routine single-row deletes. Full wipe: use `清空物体数据库.py` in order, must restart Python after

## Lessons Learned
- **官方 TTS 英文短词拼读 bug（2026-11-04 实时翻译项目实测）**：好搭 TTS 引擎会把英文 `in`/`is`/`be` 按字母拼读（大小写无关，服务端行为无参数可控）；修正法 = 送 TTS 前整词替换为同音写法 `in→inn`、`is→iss`、`be→bee`（句中时长缩短 0.19~0.46s，发音相同）。`to/no/by/do/it/at/on/the/of` 正常按词读，无需替换；伪词替换（itt/onn/att）会读错，禁用。判定法：TTS 合成 wav 的时长对比（拼读 ≈ 两字母朗读时长 ~0.8-0.9s，按词读明显更短）
- **VoiceAPI 翻译口径（2026-11-04 实时翻译项目实测）**：中→英用 `translate_english()`（官方专用接口）；英→中只能用 `llm_chat('把下面这句英文翻译成中文，只输出中文译文，不要解释和引号：' + text)`，实测正确。`llm_chat_znbw_2025` 是专用提示模型，不遵循翻译指令（返回"XX正在描述XXX"类提示语），**不能用于翻译**
- **SSH 直启设备程序**：官方库靠 `PYTHONPATH=/home/cxdz/jupyter/lib`，SSH 会话无此变量会 `ModuleNotFoundError: voice_api`；程序内显式 `sys.path.insert(0, '/home/cxdz/jupyter/lib')` 可保证管理器/SSH 两种方式都能启动（实时翻译.py 已内置）
- Using `cv2.VideoCapture` directly causes 'ioctl(VIDIOC_QBUF): Bad file descriptor' errors on rockchip due to SDL2 video subsystem interference
- V3 `color_recognition_regions` must use 640x480 coordinates (internal processing resolution), not 1280x720; out-of-range coordinates cause '无效的区域坐标' errors
- V3 facial expression `engagement='Engaged'` does NOT mean 'looking at screen'; use `emotion` (8-class) instead for meaningful state differentiation
- V3 detectors work when initialized correctly (previously empty due to missing `_init_detectors()` call)
- MediaPipe Hands (15-19 FPS) and cv2.QRCodeDetector are proven alternatives to V3 built-in detectors if needed
- V3 color_block `get_color_block_center()` always returns `(0, 0)` — compute manually from `get_color_block_position()`
- V3 callback system confirmed: detection and frame callbacks fire at the same rate; 2026-10-09 measured **46 callbacks / 6 s (≈8/sec)** with color+face enabled (rate varies with the number of enabled algorithms); frame callback receives `(ndarray(480,640,3), dict)`
- Deleting entire `face_database/` or `object_database/` is a NON-DESTRUCTIVE reset — V3 recreates directory on first write, only data loss
- `object_data/object_db.json` is a historical leftover (not present on this device, 2026-10-09); safe to delete; note it is still referenced by `好搭AI派基本情况.md` (to be corrected)
- If tier-2 JSON is lost but V3 tier-1 DB intact, reconstruct mapping by appending new rows with current user name when V3 returns existing `face_id`/`class_name`
- **LIBGL_ALWAYS_SOFTWARE import order trap**: `text_recognition` (PaddleOCR) must be imported before `pygame`/`cv2` (utils package conflict), but `LIBGL_ALWAYS_SOFTWARE=1` must be set before `text_recognition` — otherwise PaddleOCR import triggers Mali GPU driver loading. Correct order: `os.environ` → `text_recognition` → `pygame` → `cv2`. Found in 智慧阅读角.py, 文字识别播报器.py, 文字识别视频播放器.py, 文字识别播视频qoder.py (all fixed 2026-08-15)
- **Terminal [错误] red tag issue**: 好搭AI派 terminal marks ALL stderr output as red「[错误]」, even normal INFO from third-party libs (color_block_detector, PIL, ESP32, V3 SDK). Fix for programs using `logging`: ① `StreamHandler(sys.stdout)` instead of default stderr; ② redirect `sys.stderr` to a logger wrapper; ③ `logger.propagate = False` to prevent root logger bubble; ④ eliminate all `print(msg)` + `logger.info(msg)` dual output patterns

## 口径决议记录

> 规则：每条 = 结论 + 依据（A0 用户裁决 / A0 实测日志 / A1 基线 / A2 代码）+ 日期 + 核验方式。
> 本条的用途：**当下次有人质疑某条口径时，能立刻看到它是怎么定下来的、以及怎么复核。**
> 日志依据：`探测工具/logs_探测_待定项核对_20261009_084459.log`（2026-10-09 设备实测）。

| # | 条目 | 决议 | 依据层级 | 日期 | 核验方式 |
|---|---|---|---|---|---|
| 1 | 日志扩展名 | `.log` | A0 用户裁决 | 2026-09-12 | 用户确认；日志 B 节 `logs/` 直方图 8×`.log` vs 3×`.txt`（历史产物） |
| 2 | 摄像头候选顺序 | `40 → 41 → 42` + 每步 `os.path.exists`/`CAP_V4L2`/`gray.mean()` 帧验证（**D2 于 2026-10-09 修订**） | A0 用户裁决（2026-10-09 覆盖 D2） + 日志 D 节 | 2026-10-09 | 日志 D 节：video42 不存在、video41 打开无帧、首个可用 `/dev/video40` |
| 3 | 板载按键 | 无（`GPIO_BUTTON` / `GPIO_IO_00` 代码一律删除） | A0 用户裁决 | 2026-09-12 | 目视确认 |
| 4 | 窗口口径 | 默认 1920×1080 横屏窗口模式（非全屏），上限 1920×1280 | A0 用户裁决 | 2026-09-12 | 目视 + 日志 M 节（`xrandr` max 16384×16384，current 1920×1200） |
| 5 | 数字 IO 数量 | 8（`GPIO_IO_01~08`） | A0 用户裁决 + 日志 G 节 | 2026-09-12 | 目视 + `dir(ESP32)`（`esp32_gpio_count=8`） |
| 6 | ADC 路数 | 8（8 个口都能作 ADC） | A0 用户裁决 + 日志 G 节 | 2026-09-12 | 目视 + `dir(ESP32)`（`esp32_adc_count=8`） |
| 7 | 右下角开关 | 两位：左=启用外设(ESP32)，右=充电；无第三档 | A0 用户裁决 | 2026-09-12 | 目视确认 |
| 8 | 充电口 | 独立 Type-C，与 USB 数据口不同 | A0 用户裁决 | 2026-09-12 | 目视确认 |
| 9 | 摄像头插口 | 扩展板 USB 母口（2 个任选，换口会变节点号） | A0 用户裁决 | 2026-09-12 | 目视确认 |
| 10 | ESP32 串口 | **双路径**：内部 UART `/dev/ttyS9` 与 CH341 USB `/dev/ttyCH341USB0/1` 并存；代码一律 `board.start()` 自动探测，**不硬编码节点** | A0 用户裁决（2026-10-09） + 日志 C/G 节 | 2026-10-09 | 三节点均实测可打开；`board.start()` 实连 `/dev/ttyCH341USB1` |
| 11 | OpenCV 发行包 | **不得安装 / 卸载 / 替换**（现状 `opencv-contrib-python 5.0.0.93`） | A1 基线 + 日志 A 节 | 2026-10-09 | `cv2.__file__` + `xfeatures2d`/`face`/`ximgproc`/`aruco` 均为 True |
| 12 | V3 算法开关 | 仅 13 个真名；**无** `enable_yolov8` / `enable_resnet`（旧口径；写错静默失效） | A1 基线 + 日志 E 节 | 2026-10-09 | `enable_switch_count=13`；`enable_has_object_detection/image_classification=True` |
| 13 | 色块目标颜色字段 | `color_block_target`（值 `红色`），非 `color_block_target_color` | A1 基线 + 日志 E 节 | 2026-10-09 | `field_color_block_target=True`、`field_color_block_target_color=False` |
| 14 | 颜色识别坐标 | 640×480（V3 内部处理分辨率） | A1 基线 + 日志 F 节 | 2026-10-09 | `color_recognition_image_info={'width':640,'height':480}` |
| 15 | `get_face_id()` | 成功为 `str`、无人脸为 `None` | A0 实测 | 2026-10-09 | 日志 F 节 `get_face_id_repr = None (NoneType)` |
| 16 | AudioPlayer | 无 `play()` / 无播放控制（pause/resume/stop/volume）；用 `play_file(...)` / `play_audio(...)` | A1 基线 + 日志 J 节 | 2026-10-09 | 反射 `audio_player_has_play=False` |
| 17 | 录音 → ASR | 必须先落盘再调 `voice_recognition(路径)`；`record_fixed_duration`/`save_audio` 存在 | A1 基线 | 2026-10-09 | 日志 I 节（本次落盘测试因 `recordings/recordings/` 目录 bug 未生成 wav，**待重跑确认**） |
| 18 | `delete_face` | V3 **不存在**该方法（调用 → `AttributeError`） | A1 基线 + A2（`清空人脸数据库.py`） | 2026-10-09 | 日志 F 节反射 + API 报告 §8.1 |
| 19 | `delete_object_recognition_class` | 存在，仅用于官方清库流程（`清空物体数据库.py`） | A2（`清空物体数据库.py:118-123`） | 2026-09-12 | 反射 + 代码 |
| 20 | `.md` 编码 | UTF-8 no BOM（现有文件全量合规） | A0 本机校验 | 2026-09-12 | BOM 扫描无输出 |
| 21 | 回调频率 | detection 与 frame 同频；约 **8 次/秒**（2026-10-09 实测 46 次 / 6 s，随启用算法数浮动） | A0 实测 | 2026-10-09 | 日志 F 节 `callback_detection_in_6s=46` |
| 22 | `vs_has_stop_background_top` | `False` → 停检测用 `vs.threaded_system.stop_background_detection()` | A0 实测 | 2026-10-09 | 日志 E 节反射 |
| 23 | `get_largest_color_block_index` | 空场景返回 `-1` | A0 实测 | 2026-10-09 | 日志 F 节 |
| 24 | 屏幕物理分辨率 | 1920×1200（DSI-1 原生竖屏旋转）；D4 上限 1920×1280 成立 | A0 实测 | 2026-10-09 | 日志 M 节 `xrandr` |
| 25 | V3 结果 dict | 14 个 key（13 检测算法 + `timestamp`） | A1 基线 + 日志 F 节 | 2026-10-09 | `detection_dict_keys=14` |
| 26 | ESP32 方法数 | 56（原文档"50+"） | A0 实测 | 2026-10-09 | 日志 G 节 `esp32_method_count=56` |
| 27 | text_recognition | 仅 `recognize_text`；无 `set_language`/`set_region`/`angle_classify` | A1 基线 + 日志 K 节 | 2026-10-09 | 日志 K 节反射 |
| 28 | `remove_callback` | 可用签名 `remove_callback("detection", cb)` | A0 实测 | 2026-10-09 | 日志 F 节 `remove_callback_sig` |
| 29 | pygame 版本 | 运行时 **pygame-ce 2.5.2**（`pip list` 另见 `pygame 2.6.1`，但实际 import 为 pygame-ce 2.5.2） | A0 实测 | 2026-10-09 | `pygame.version.ver` + 启动 banner |
| 30 | `qrcode` 生成库 | **已安装且可用**（纯 Python，不影响 cv2/pygame 红线）；无 `__version__` 属性属正常，以生成矩阵成功为准 | A0 实测 | 2026-11-17 | 拼音输入应用设备实测：`QRCode().make()` 成功（25×25 矩阵） |
| 31 | 拼音输入应用部署形态 | 位于 `user/pinyin_input/`（**英文子文件夹**）；程序启动自动 `chdir` 自目录，`data/ logs/ recordings/` 均落子文件夹内，不污染 user 根目录；其他程序调用先 `sys.path.append('/home/cxdz/jupyter/user/pinyin_input')` | A0 用户裁决 + A0 实测 | 2026-11-17 | 设备实测从 user 根目录启动，资源定位正确 |
| 32 | 拼音离线词典 | `pinyin_input/data/pinyin_dict.json`（9.4MB，26 万音节键）；Python 3.8 设备加载 **1.75s**，单次候选查询 ≤2.5ms；重建用 `构建拼音词典.py`（数据源下载地址在其头部注释） | A0 实测 | 2026-11-17 | 设备端 `/tmp/device_test.py` 输出 |
| 33 | 手机辅助页端口 | **每次启动系统随机分配**（`ThreadingHTTPServer(('0.0.0.0',0))` + `server_port` 回填），无固定端口选项（局域网多设备不串）；`self.url` 在 `start()` 成功后才有值 | A0 用户裁决 + A0 实测 | 2026-11-17 | 双实例实测 33081/35599 不同端口，HTTP 推送往返成功 |
| 34 | 拼音输入面板嵌入宿主（标准做法） | 嵌入程序**相对自身文件位置** `sys.path.append(<程序目录>/pinyin_input)` 后导入 `PinyinInputPanel/load_font/VoiceInput/PhoneBridge`（**禁止复制平铺到 user 根目录、禁止改 pinyin_input 内容**）；面板尺寸与独立程序一致 `Rect(60,110,1160,666)`（2026-11-18 起两宿主改用 `english_only=True` + 居中贴底位置 `Rect(380,414,1160,666)`，见口径 37）；模态事件 `panel.handle_event(event)` 返回 True 宿主必须跳过（防点击穿透）；提交用 `take_text()` 形态（`on_submit_cb` 回调），不用 `on_commit` 逐词上屏；语音接 `voice_press_cb/voice_release_cb` + 子线程识别 `append_text()`；嵌入宿主运行时重定向 `voice_input.RECORDINGS_DIR = pinyin_input/recordings/`（模块属性覆盖，不改组件文件）；凭据仍只存设备 `pinyin_input/credentials.py` | A0 用户裁决 + A0 实测 | 2026-11-17 | 人脸学习.py + 物体学习.py 两宿主真机验收：拼音提交/语音识别/手机推送三项均通过；部署 MD5 一致 |
| 35 | 拼音输入面板候选体验（三轮迭代终版） | ①键盘页无候选时拼音串从第一个词槽起显示（避开 ◀ 键）；②语音/手机页轻量候选条每页最多 9 词、两端 ◀/▶ 翻页键仅在打拼音时生成（空置不残留）、页码 x/10 在 ▶ 左侧、点词直接上屏；③PageUp/PageDown 三页通用翻页（与 ◀/▶、页码联动）；④**`engine.choose()` 优先用最近一次 `candidates(limit)` 返回的完整列表**（面板查 90 条、choose 原先只查默认 10 条会导致翻页后选词错位/选不中，现所见即所得）；⑤退格三页统一：正在打拼音先删拼音字母、删完再删上屏文字；⑥候选条背景先于按键绘制（否则白底横条会盖住两端翻页键） | A0 实测 + 用户验收 | 2026-11-17 | 本地无头测试 9 项全通过；设备真机验证通过，input_panel.py / pinyin_engine.py 本地与设备 MD5 一致 |
| 36 | 物体学习外部传帧模式（v1.8 重构） | 「物体学习必须 open_camera + start_background_detection」为**认知误区**（API 分析报告 8.4 节：`add_object_recognition_class/sample` 均支持 `frame=ndarray` 外部传帧）。物体学习.py 已重构为人脸学习同款架构：视觉系统仅 `_init_detectors`（不占摄像头、不跑后台检测），画面 cv2 直读（640×480@30fps，MJPG+超时+雪花检测探测 41→40），`learn_current_frame(name, frame)` 显式传帧（创建类别/追加样本均传，所见即所得）。旧行为卡顿根因=显示帧刷新被后台识别推理封顶 | A0 实测 + 用户实机验收 | 2026-11-17 | 真机验证通过：外部传帧创建类别/追加样本均 `success: True`、测试类别可删除不留残留、cv2 直读 30fps；用户确认画面流畅、学习正常；持续 CPU ≈2.2 核（llvmpipe 软渲染 1.4 + 主循环 0.5 + 采集 0.6），属人脸学习同款架构固有成本；设备部署 MD5 一致（b5d8bc7362d8bbb37c6a3dad099f7448） |
| 37 | 拼音输入面板英文锁定模式（english_only） | `PinyinInputPanel` 新增 `english_only=False` 参数（默认关闭，独立拼音输入法不受影响）：①强制 `mode_cn=False` 并禁止中/EN 切换（shift 键标签显示 EN、不高亮、`toggle_mode` 直接 return）；②标签行仅保留键盘页（语音/手机页隐藏，宿主语音/手机回调代码无需删除，页面不可达自然不触发）；③符号面板固定英文半角页（`sym_more` 失效、锁定时不渲染「更多」按钮）；④`append_text/set_text/take_text` 统一过 `_filter_ascii`（仅保留可打印 ASCII，汉字/全角符号一律过滤，即使宿主从语音/手机链路写入也拦得住）；⑤锁定模式下键盘页**不生成 ◀/▶ 候选翻页键**（无候选无翻页）。人脸学习.py / 物体学习.py 构造处各加一行 `english_only=True`；**弹出面板位置改为左右居中、底边贴窗口底边**（`Rect((WIDTH-1160)//2, HEIGHT-666, 1160, 666)`，1920×1080 下即 Rect(380,414,1160,666)） | A0 实现 + 本地无头测试 + 用户真机验收 | 2026-11-18 | 本地无头逻辑测试全通过（模式锁定/切换拦截/中文过滤/半角符号页/标签行/翻页键移除/默认模式不受影响）；三文件 py_compile 通过；设备已部署（2026-11-18，IP 192.168.2.36），最新 MD5 一致（人脸学习 991e579b…、物体学习 085c5878…、input_panel 724f6145…），设备 Python 3.8.10 语法检查通过；**用户真机验收通过（确认英文锁定生效、面板居中贴底、无翻页键）** |
| 38 | 局部图匹配算法定案（2027 智能博物任务 3） | 算法：SIFT（2000 点）+ BFMatcher(NORM_L2) KNN + Lowe 比值 + RANSAC 单应（阈值 5px），按 RANSAC 内点数最多者胜出，内点 <10 判「未匹配」；**LOWE_RATIO 定案 0.75**（0.80/0.85 在无卡背景阴性测试中误报：0.80 误配大熊猫 10 内点、0.85 误配东北虎 16 内点，比赛扫到非卡片区域乱报不可接受）；N_FEATURES 上调 4000 无效、多尺度 2.0x 放大误配增多，均否决；完整图满屏正对学习、每类 1 张模板；局部卡图案必须占画面 ≥50%；比赛程序触发识别时**连抓 3~5 帧取多数表决**（应对熊猫脸部等平滑纹理卡单帧内点波动，不改算法、不引误报）；OpenCV 5 的 `cv2.KeyPoint` 不可 pickle，模板库落盘拆元组、加载重建；实际采集 640×480（720p YUY2 协商不上，连续流需先设 MJPG） | A0 实测（三轮共 110 帧真实样本） | 2026-12-16 | 一轮 20/20=100%（局部占画面≥50%）；二轮盲测 56/60=93.3%（3 卡随机顺序+极端姿势，拍摄者盲拍按用户记录对答案）；三轮盲测 29/30=96.7%（贴近比赛姿势、不重学模板，唯一失败为熊猫脸部卡单帧 10:8 险败）；阴性测试 0.75 通过（背景帧 6 内点<10）；明细见 `局部图匹配验证/局部图匹配验证方案说明.md` 第七节 |

## 待实测登记（需实物 / 需人眼；未来项目实测后回填）

> 以下项**必须用真实素材、人眼观感或专项实验**才能定案，本轮设备端探测日志无法覆盖；**明细表（含逐条实测方法 + 状态列）见 `好搭AI派文档矛盾与问题分析报告.md` §11**。
> 汇总（12 项）：V1 `qr_code`、V2 `apriltag`、V3 `black_line`、V4 `plate_recognition`、V5 `pose_detection`、V6 `object_recognition` 真实返回结构；V7 `color_block_target` 可接受枚举；V8 `get_color_recognition_color` 完整标签枚举；V9 传感器/执行器量程；V10 人脸库容量/重复注册；V11（人眼）`show_preview` 观感；**V12 `has_face_id` 实参类型（int `target_id` vs str `face_id`——日志 F 节传 str 直接 `TypeError`，文档口径写"传 face_id"）**。
> **回填规则**：实测后把 §11 对应行状态改为 `✅ 已实测（日期 + 依据）`，并把结论回写本文件 / 基线 / 指南 / SKILL。
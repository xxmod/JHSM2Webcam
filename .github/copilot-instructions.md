# Copilot Instructions for `driver`

## 项目定位与入口
- 这是 Windows 下的工业相机到虚拟摄像头桥接工具：采集帧后输出到 `pyvirtualcam`，并通过 FastAPI 提供控制面。
- 当前是单文件架构，核心都在 `main.py`：CLI、采集线程、SDK 封装、Web API、内嵌前端 `WEB_HTML`。
- 启动主链路：`parse_args()` → `CameraBridge.start()` → `create_app()` → `uvicorn.run()`。

## 核心架构与数据流
- `CameraBridge` 是状态与生命周期中心：保存相机参数、当前帧、错误状态、虚拟摄像头状态。
- `_capture_loop()` 在后台线程持续采集；FastAPI 路由在主线程读取/更新状态。
- 并发约束：
  - `cap_lock`：保护相机对象和参数应用（重开、FPS、曝光）。
  - `frame_lock`：保护 `latest_frame`（采集写入、`/stream.mjpg` 读取）。
- 输出链路：采集帧 → 更新 `latest_frame` → 按 `target_fps` 节流发送到虚拟摄像头（发送 FPS 固定按 `pyvirtualcam.Camera(..., fps=60)` 初始化）。

## 后端与设备边界
- 支持 `--backend sdk|dshow`，默认 `sdk`。
- `sdk` 路径依赖 `JHCap2.dll`（`JHCameraSDK` 使用 `ctypes.WinDLL` + `Camera*` API）。
- `dshow` 路径固定 `cv2.CAP_DSHOW`（Windows 专用语义）。
- 虚拟设备候选来自 `list_virtual_device_candidates()`：PowerShell 枚举 + 内置常见名称（如 `OBS Virtual Camera`）。

## Web/API 协议（改动时保持一致）
- 路由定义集中在 `create_app()`：`/`, `/api/state`, `/api/cameras`, `/api/virtual-devices`, `/api/control`, `/stream.mjpg`。
- 新增控制项时必须联动更新：`ControlPayload`、`CameraBridge.update_controls()`、`CameraBridge.get_state()`、`WEB_HTML` 中表单与 JS。
- `POST /api/control` 是热更新入口；涉及分辨率或相机序号时通过 `reopen_requested` 延迟重开设备。

## 参数与行为约定（项目特有）
- 统一在 `update_controls()` 做 clamp：`fps` 限制 `1~60`，`exposure` 限制 `1~32768`，宽高下限分别为 `160/120`。
- DShow 曝光语义必须保持：自动曝光 `cv2.CAP_PROP_AUTO_EXPOSURE = 0.75`，手动 `0.25`。
- SDK 曝光通过 `CameraSetAEC` / `CameraSetExposure`，不要混用 OpenCV 曝光属性。
- 虚拟摄像头初始化失败不应中断服务：仅更新 `virtual_camera_ok/virtual_camera_error`，采集与 API 继续运行。

## 开发与调试工作流
- 安装依赖：`pip install -r requirements.txt`
- 语法检查：`python -m py_compile .\main.py`
- 列设备：
  - SDK：`python main.py --backend sdk --list-cameras`
  - DShow：`python main.py --backend dshow --list-cameras --max-list-index 10`
- 常用联调：`python main.py --backend sdk --camera-index 0 --width 1280 --height 720 --fps 30 --preview`
- API 快速自检示例：`Invoke-RestMethod http://127.0.0.1:9888/api/state`

## 修改风格建议
- 优先小改 `main.py` 既有结构，不拆分模块、不引入前端构建链。
- 若改设备发现逻辑，优先保持 CLI 与 `/api/cameras`、`/api/virtual-devices` 返回结构兼容（`{"items": [...]}`）。
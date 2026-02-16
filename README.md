# 京杭JHSM300m 工业相机 Webcam

本项目用于把 JH 工业相机画面输出到系统虚拟摄像头，并提供 Web 控制端。

## 功能概览

- 使用 JHCap2 SDK 取流（仅 SDK）
- 画面输出到虚拟摄像头（`pyvirtualcam`）
- Web 控制端（默认 `http://127.0.0.1:9888`）
- 曝光控制（自动/手动）
  - `CameraSetAEC` / `CameraSetExposure`

## 环境要求

- Windows 10/11
- Python 3.9+
- 虚拟摄像头后端（推荐下载新版带有虚拟摄像头的OBS））

## 安装

1.克隆仓库到本地

2.安装依赖

```bash
pip install -r requirements.txt
```

## 启动方式

### 1) 指定 SDK DLL 路径

```bash
python main.py --sdk-dll "C:\\JHCap2\\SDK64\\JHCap2.dll" //一般情况软件已自动配置好dll位置
```

如果 `JHCap2.dll` 已在系统 `PATH`，可省略 `--sdk-dll`：

```bash
python main.py
```

默认 SDK DLL 路径为：

```text
.\JHCap2_64.dll
```

### 2) 最简启动

```bash
python main.py
```

## Web 控制端

启动后访问：

```text
http://127.0.0.1:9888
```

可控制项：

- 相机序号（下拉）
- SDK DLL（下拉选择）
- 虚拟输出设备（下拉）
- 宽度/高度
- 目标帧率（1~60）
- 自动曝光开关
- 手动曝光值（1~32768）

说明：

- 页面状态每秒刷新，但不会覆盖你正在编辑的输入值。
- 点击“刷新设备列表”会更新输入/输出设备下拉项。

## API

- `GET /`：Web 控制页面
- `GET /api/state`：当前运行状态
- `GET /api/cameras`：输入相机候选列表
- `GET /api/virtual-devices`：虚拟输出设备候选列表
- `POST /api/control`：更新控制参数
- `GET /stream.mjpg`：MJPEG 预览流

`POST /api/control` 示例：

```json
{
	"camera_index": 0,
	"width": 1280,
	"height": 720,
	"fps": 30,
	"auto_exposure": false,
	"exposure": 1200,
	"virtual_device": "OBS Virtual Camera"
}
```

## 常用命令

列出相机（CLI）：

```bash
python main.py --list-cameras
```

指定端口/地址：

```bash
python main.py --host 0.0.0.0 --port 9888
```

## 常见问题

### 1) 启动即退出 / DLL 加载失败

- 确认 `--sdk-dll` 路径正确。
- 确认 Python 与 DLL 位数一致（64 位 Python 对应 64 位 DLL）。

### 2) 选择某些相机序号报错（如 `Enumerate Camera Failed Status = -11`）

- 常见于驱动层设备被占用、索引映射变化或虚拟设备冲突。
- 建议关闭占用相机的软件后重试，必要时切换序号。

### 3) 看不到 OBS 虚拟设备

- 先确认 OBS 已启用 Virtual Camera。
- Web 下拉已内置 `OBS Virtual Camera` 候选；若仍失败，检查系统设备管理器中该设备是否存在。

## 备注

- 当前主逻辑在 `main.py`。
- 本项目目标是“采集线程 + Web 控制面”，适合快速联调与部署。

import argparse
import ctypes
import os
import subprocess
import sys
import threading
import time
from typing import Dict, List, Optional

import cv2
import numpy as np
import pyvirtualcam
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel


WINDOW_NAME = "Industrial Camera Preview"
WEB_HTML = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>JHSM300m 控制台</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 20px; }
    .row { margin: 8px 0; }
    label { display: inline-block; width: 180px; }
    img { max-width: 960px; width: 100%; border: 1px solid #ddd; }
    .box { border: 1px solid #ddd; padding: 12px; margin-bottom: 12px; }
  </style>
</head>
<body>
  <h2>工业相机 Web 控制端</h2>
  <div class="box">
        <div class="row"><label>相机序号:</label><select id="camera_index"></select></div>
    <div class="row"><label>SDK DLL:</label><input id="sdk_dll" list="sdk_dll_list" /></div>
    <datalist id="sdk_dll_list"></datalist>
        <div class="row"><label>虚拟输出设备:</label><select id="virtual_device"></select></div>
        <div class="row"><label>宽度:</label><input id="width" type="number" min="160" step="1" /></div>
        <div class="row"><label>高度:</label><input id="height" type="number" min="120" step="1" /></div>
    <div class="row"><label>目标帧率 (1~60):</label><input id="fps" type="number" min="1" max="60" step="1" /></div>
    <div class="row"><label>自动曝光:</label><input id="auto_exposure" type="checkbox" /></div>
    <div class="row"><label>手动曝光值 (1~32768):</label><input id="exposure" type="number" min="1" max="32768" step="1" /></div>
    <button onclick="applyControl()">应用参数</button>
        <button onclick="refreshDeviceLists()">刷新设备列表</button>
    <div class="row" id="msg"></div>
  </div>
  <div class="box">
    <div id="state"></div>
  </div>
  <img src="/stream.mjpg" alt="camera stream" />

  <script>
        async function loadCameraOptions(selectedIndex) {
            const select = document.getElementById('camera_index');
            const current = selectedIndex ?? Number(select.value || 0);

            let items = [];
            try {
                const res = await fetch('/api/cameras');
                const data = await res.json();
                items = Array.isArray(data.items) ? data.items : [];
            } catch (err) {
                items = [];
            }

            if (!items.length) {
                for (let i = 0; i <= 10; i++) {
                    items.push({index: i, name: `Camera ${i}`, available: false});
                }
            }

            select.innerHTML = '';
            for (const cam of items) {
                const option = document.createElement('option');
                option.value = cam.index;
                option.text = `${cam.index} - ${cam.name} (${cam.available ? '可用' : '未知'})`;
                if (Number(cam.index) === Number(current)) {
                    option.selected = true;
                }
                select.appendChild(option);
            }
        }

        async function loadVirtualDeviceOptions(selectedName) {
            const select = document.getElementById('virtual_device');
            const current = selectedName ?? select.value ?? '';

            let items = [];
            try {
                const res = await fetch('/api/virtual-devices');
                const data = await res.json();
                items = Array.isArray(data.items) ? data.items : [];
            } catch (err) {
                items = [];
            }

            select.innerHTML = '';

            const autoOption = document.createElement('option');
            autoOption.value = '';
            autoOption.text = '自动选择';
            if (!current) {
                autoOption.selected = true;
            }
            select.appendChild(autoOption);

            for (const item of items) {
                const option = document.createElement('option');
                option.value = item.name;
                option.text = item.name;
                if (item.name === current) {
                    option.selected = true;
                }
                select.appendChild(option);
            }
        }

        async function loadSdkDllOptions(selectedValue) {
            const input = document.getElementById('sdk_dll');
            const list = document.getElementById('sdk_dll_list');
            const current = selectedValue ?? input.value ?? '.\\JHCap2_64.dll';

            let items = [];
            try {
                const res = await fetch('/api/sdk-dlls');
                const data = await res.json();
                items = Array.isArray(data.items) ? data.items : [];
            } catch (err) {
                items = [];
            }

            list.innerHTML = '';

            const normalized = new Set(items.map(x => String(x.path || '')));
            if (!normalized.has(current)) {
                items.unshift({path: current});
            }

            for (const item of items) {
                const option = document.createElement('option');
                option.value = item.path;
                list.appendChild(option);
            }

            input.value = current;
        }

        async function refreshDeviceLists() {
            const selectedCamera = Number(document.getElementById('camera_index').value || 0);
            const selectedVirtual = document.getElementById('virtual_device').value || '';
            const selectedDll = document.getElementById('sdk_dll').value || '.\\JHCap2_64.dll';
            await loadCameraOptions(selectedCamera);
            await loadVirtualDeviceOptions(selectedVirtual);
            await loadSdkDllOptions(selectedDll);
        }

        async function loadControls() {
      const res = await fetch('/api/state');
      const data = await res.json();
            await loadCameraOptions(data.camera_index);
            await loadVirtualDeviceOptions(data.virtual_device || '');
            await loadSdkDllOptions(data.sdk_dll || '.\\JHCap2_64.dll');
            document.getElementById('width').value = data.width;
            document.getElementById('height').value = data.height;
      document.getElementById('fps').value = Math.round(data.target_fps);
      document.getElementById('auto_exposure').checked = data.auto_exposure;
      document.getElementById('exposure').value = Math.round(data.target_exposure);
        }

        async function refreshState() {
            const res = await fetch('/api/state');
            const data = await res.json();
      document.getElementById('state').innerText =
                `当前状态: 相机=${data.camera_index}, 分辨率=${data.width}x${data.height}, 输出FPS=${data.output_fps.toFixed(2)}, 目标FPS=${data.target_fps}, 自动曝光=${data.auto_exposure}, 曝光=${data.target_exposure}, 相机打开=${data.camera_open}, 相机错误=${data.camera_error || '-'}, 虚拟摄像头=${data.virtual_camera_ok}, 输出设备=${data.virtual_device || '自动'}`;
    }

        async function applyControl() {
      const payload = {
                camera_index: Number(document.getElementById('camera_index').value),
                width: Number(document.getElementById('width').value),
                height: Number(document.getElementById('height').value),
        fps: Number(document.getElementById('fps').value),
        auto_exposure: document.getElementById('auto_exposure').checked,
                exposure: Number(document.getElementById('exposure').value),
                virtual_device: document.getElementById('virtual_device').value,
                sdk_dll: document.getElementById('sdk_dll').value
      };
      const res = await fetch('/api/control', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      document.getElementById('msg').innerText = data.message || 'ok';
        await refreshDeviceLists();
            await refreshState();
    }

    setInterval(refreshState, 1000);
        loadControls();
    refreshState();
  </script>
</body>
</html>
"""


class ControlPayload(BaseModel):
    camera_index: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[float] = None
    auto_exposure: Optional[bool] = None
    exposure: Optional[float] = None
    virtual_device: Optional[str] = None
    sdk_dll: Optional[str] = None


class JHCameraSDK:
    API_OK = 0
    CAMERA_IMAGE_RGB24 = 0x4
    CAMERA_IMAGE_BGR = 0x100
    CAMERA_IMAGE_SYNC = 0x10000

    def __init__(self, dll_path: Optional[str] = None) -> None:
        candidate = dll_path or "JHCap2.dll"
        self.dll_path = candidate
        self.lib = ctypes.WinDLL(candidate)

        self._bind("CameraGetCount", [ctypes.POINTER(ctypes.c_int)])
        self._bind("CameraInit", [ctypes.c_int])
        self._bind("CameraFree", [ctypes.c_int])
        self._bind("CameraGetImageSize", [ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)])
        self._bind("CameraGetImageBufferSize", [ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.c_int])
        self._bind("CameraQueryImage", [ctypes.c_int, ctypes.POINTER(ctypes.c_ubyte), ctypes.POINTER(ctypes.c_int), ctypes.c_int])
        self._bind("CameraSetExposure", [ctypes.c_int, ctypes.c_int])
        self._bind("CameraGetExposure", [ctypes.c_int, ctypes.POINTER(ctypes.c_int)])
        self._bind("CameraSetAEC", [ctypes.c_int, ctypes.c_bool])
        self._bind("CameraGetAEC", [ctypes.c_int, ctypes.POINTER(ctypes.c_bool)])

    def _bind(self, name: str, argtypes: List[object]) -> None:
        fn = getattr(self.lib, name)
        fn.argtypes = argtypes
        fn.restype = ctypes.c_int
        setattr(self, name, fn)

    def get_count(self) -> int:
        count = ctypes.c_int(0)
        status = self.CameraGetCount(ctypes.byref(count))
        if status != self.API_OK:
            return 0
        return max(0, int(count.value))

    def set_auto_exposure(self, device_id: int, enabled: bool) -> bool:
        status = self.CameraSetAEC(device_id, bool(enabled))
        return status == self.API_OK

    def set_exposure(self, device_id: int, exposure: int) -> bool:
        status = self.CameraSetExposure(device_id, int(exposure))
        return status == self.API_OK

    def get_exposure(self, device_id: int) -> Optional[int]:
        value = ctypes.c_int(0)
        status = self.CameraGetExposure(device_id, ctypes.byref(value))
        if status != self.API_OK:
            return None
        return int(value.value)


class CameraBridge:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.cap_lock = threading.Lock()
        self.frame_lock = threading.Lock()

        self.sdk: Optional[JHCameraSDK] = None
        self.sdk_inited = False
        self.sdk_device_id: Optional[int] = None
        self.sdk_dll = args.sdk_dll if args.sdk_dll else ".\\JHCap2_64.dll"
        self.sdk_img_option = JHCameraSDK.CAMERA_IMAGE_RGB24 | JHCameraSDK.CAMERA_IMAGE_BGR | JHCameraSDK.CAMERA_IMAGE_SYNC
        self.sdk_buf: Optional[ctypes.Array] = None
        self.sdk_buf_size = 0
        self.sdk_width = 0
        self.sdk_height = 0

        self.camera_index = int(args.camera_index)
        self.width = int(args.width)
        self.height = int(args.height)
        self.target_fps = float(max(1, min(60, args.fps)))
        self.auto_exposure = bool(args.auto_exposure)
        self.target_exposure = float(args.exposure) if args.exposure is not None else 120.0
        self.reopen_requested = False

        self.latest_frame = None
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.camera_open = False
        self.camera_error = ""

        self.virtual_camera_ok = False
        self.virtual_camera_name = ""
        self.virtual_camera_error = ""
        self.virtual_device: Optional[str] = None
        self.virtual_reopen_requested = False

        self.output_fps = 0.0
        self._stat_frames = 0
        self._stat_last = time.perf_counter()

    def start(self) -> None:
        self.running = True
        self.thread = threading.Thread(target=self._capture_loop, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.running = False
        if self.thread is not None:
            self.thread.join(timeout=2)

        if self.sdk is not None and self.sdk_inited:
            try:
                free_id = self.sdk_device_id if self.sdk_device_id is not None else self.camera_index
                self.sdk.CameraFree(free_id)
            except Exception:
                pass
            self.sdk_inited = False
            self.sdk_device_id = None

        if self.args.preview:
            cv2.destroyAllWindows()

    def _apply_exposure_to_camera(self) -> None:
        if self.sdk is None or not self.sdk_inited:
            return
        self.sdk.set_auto_exposure(self.camera_index, self.auto_exposure)
        if not self.auto_exposure:
            exposure_value = int(max(1, min(32768, self.target_exposure)))
            self.sdk.set_exposure(self.camera_index, exposure_value)

    def _ensure_sdk(self) -> bool:
        if self.sdk is not None:
            return True
        try:
            dll_path = self.sdk_dll.strip() if self.sdk_dll else ".\\JHCap2_64.dll"
            self.sdk = JHCameraSDK(dll_path)
            return True
        except Exception as exc:
            fallback = self.sdk_dll if self.sdk_dll else ".\\JHCap2_64.dll"
            self.camera_error = f"加载SDK失败({fallback}): {exc}"
            return False

    def _open_camera_sdk(self) -> bool:
        if not self._ensure_sdk() or self.sdk is None:
            self.camera_open = False
            return False

        if self.sdk_inited:
            try:
                free_id = self.sdk_device_id if self.sdk_device_id is not None else self.camera_index
                self.sdk.CameraFree(free_id)
            except Exception:
                pass
            self.sdk_inited = False
            self.sdk_device_id = None

        init_status = self.sdk.CameraInit(self.camera_index)
        if init_status != JHCameraSDK.API_OK:
            self.camera_open = False
            self.camera_error = f"SDK初始化相机失败 index={self.camera_index}, status={init_status}"
            return False

        self.sdk_inited = True
        self.sdk_device_id = self.camera_index

        width = ctypes.c_int(0)
        height = ctypes.c_int(0)
        size = ctypes.c_int(0)

        size_status = self.sdk.CameraGetImageSize(self.camera_index, ctypes.byref(width), ctypes.byref(height))
        if size_status != JHCameraSDK.API_OK or width.value <= 0 or height.value <= 0:
            self.camera_open = False
            self.camera_error = f"SDK获取图像尺寸失败 index={self.camera_index}, status={size_status}"
            return False

        buf_status = self.sdk.CameraGetImageBufferSize(self.camera_index, ctypes.byref(size), self.sdk_img_option)
        if buf_status != JHCameraSDK.API_OK or size.value <= 0:
            self.camera_open = False
            self.camera_error = f"SDK获取图像缓存大小失败 index={self.camera_index}, status={buf_status}"
            return False

        self.sdk_width = int(width.value)
        self.sdk_height = int(height.value)
        self.sdk_buf_size = int(size.value)
        self.sdk_buf = (ctypes.c_ubyte * self.sdk_buf_size)()

        self.camera_open = True
        self.camera_error = ""
        self._apply_exposure_to_camera()
        return True

    def _open_camera(self) -> bool:
        return self._open_camera_sdk()

    def update_controls(self, payload: ControlPayload) -> None:
        need_reopen = False

        if payload.camera_index is not None:
            new_index = max(0, int(payload.camera_index))
            if new_index != self.camera_index:
                self.camera_index = new_index
                need_reopen = True

        if payload.width is not None:
            new_width = max(160, int(payload.width))
            if new_width != self.width:
                self.width = new_width
                need_reopen = True

        if payload.height is not None:
            new_height = max(120, int(payload.height))
            if new_height != self.height:
                self.height = new_height
                need_reopen = True

        if payload.fps is not None:
            self.target_fps = float(max(1, min(60, payload.fps)))
        if payload.auto_exposure is not None:
            self.auto_exposure = bool(payload.auto_exposure)
        if payload.exposure is not None:
            self.target_exposure = float(max(1, min(32768, payload.exposure)))
        if payload.virtual_device is not None:
            value = payload.virtual_device.strip()
            selected = value if value else None
            if selected != self.virtual_device:
                self.virtual_device = selected
                self.virtual_reopen_requested = True
        if payload.sdk_dll is not None:
            new_sdk_dll = payload.sdk_dll.strip() if payload.sdk_dll.strip() else ".\\JHCap2_64.dll"
            if new_sdk_dll != self.sdk_dll:
                self.sdk_dll = new_sdk_dll
                if self.sdk is not None and self.sdk_inited:
                    try:
                        free_id = self.sdk_device_id if self.sdk_device_id is not None else self.camera_index
                        self.sdk.CameraFree(free_id)
                    except Exception:
                        pass
                self.sdk = None
                self.sdk_inited = False
                self.sdk_device_id = None
                self.sdk_buf = None
                self.sdk_buf_size = 0
                need_reopen = True

        with self.cap_lock:
            if need_reopen:
                self.reopen_requested = True
            if self.sdk_inited and not need_reopen:
                self._apply_exposure_to_camera()

    def get_state(self) -> Dict[str, object]:
        return {
            "backend": "sdk",
            "camera_index": self.camera_index,
            "width": self.width,
            "height": self.height,
            "target_fps": self.target_fps,
            "auto_exposure": self.auto_exposure,
            "target_exposure": self.target_exposure,
            "output_fps": self.output_fps,
            "camera_open": self.camera_open,
            "camera_error": self.camera_error,
            "virtual_camera_ok": self.virtual_camera_ok,
            "virtual_camera_name": self.virtual_camera_name,
            "virtual_camera_error": self.virtual_camera_error,
            "virtual_device": self.virtual_device,
            "sdk_dll": self.sdk_dll,
        }

    def get_latest_jpeg(self) -> Optional[bytes]:
        with self.frame_lock:
            if self.latest_frame is None:
                return None
            frame = self.latest_frame.copy()

        ok, buf = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if not ok:
            return None
        return buf.tobytes()

    def _capture_loop(self) -> None:
        vcam = None
        vcam_size = (0, 0)
        vcam_device_in_use: Optional[str] = None

        last_send = time.perf_counter()
        retry_at = 0.0
        try:
            while self.running:
                if self.reopen_requested:
                    with self.cap_lock:
                        self._open_camera()
                        self.reopen_requested = False

                with self.cap_lock:
                    if not self.sdk_inited or self.sdk is None or self.sdk_buf is None:
                        now = time.perf_counter()
                        if now >= retry_at:
                            self._open_camera()
                            retry_at = now + 1.0
                        ok, frame = False, None
                    else:
                        try:
                            length = ctypes.c_int(self.sdk_buf_size)
                            status = self.sdk.CameraQueryImage(
                                self.camera_index,
                                self.sdk_buf,
                                ctypes.byref(length),
                                self.sdk_img_option,
                            )
                            if status == JHCameraSDK.API_OK and length.value > 0:
                                buf = ctypes.string_at(self.sdk_buf, int(length.value))
                                img = np.frombuffer(buf, dtype=np.uint8)
                                frame = img.reshape((self.sdk_height, self.sdk_width, 3))
                                ok = True
                            else:
                                ok, frame = False, None
                                self.camera_error = f"SDK取流失败 index={self.camera_index}, status={status}"
                        except Exception as exc:
                            ok, frame = False, None
                            self.camera_error = f"SDK取流异常 index={self.camera_index}: {exc}"
                        if not ok:
                            self.camera_open = False
                            if self.sdk is not None and self.sdk_inited:
                                try:
                                    free_id = self.sdk_device_id if self.sdk_device_id is not None else self.camera_index
                                    self.sdk.CameraFree(free_id)
                                except Exception:
                                    pass
                                self.sdk_inited = False
                                self.sdk_device_id = None
                            retry_at = time.perf_counter() + 1.0

                if not ok:
                    time.sleep(0.02)
                    continue

                with self.frame_lock:
                    self.latest_frame = frame

                now = time.perf_counter()
                interval = 1.0 / max(1.0, self.target_fps)
                if now - last_send >= interval:
                    h, w = frame.shape[:2]
                    if self.virtual_reopen_requested:
                        if vcam is not None:
                            vcam.close()
                            vcam = None
                            vcam_size = (0, 0)
                            vcam_device_in_use = None
                        self.virtual_reopen_requested = False

                    desired_device = self.virtual_device
                    if vcam is None or vcam_size != (w, h) or vcam_device_in_use != desired_device:
                        if vcam is not None:
                            vcam.close()
                        try:
                            if desired_device:
                                vcam = pyvirtualcam.Camera(width=w, height=h, fps=60, device=desired_device)
                            else:
                                vcam = pyvirtualcam.Camera(width=w, height=h, fps=60)
                            vcam_size = (w, h)
                            vcam_device_in_use = desired_device
                            self.virtual_camera_ok = True
                            self.virtual_camera_name = vcam.device
                            self.virtual_camera_error = ""
                            print(f"Virtual camera started: {vcam.device} ({w}x{h})")
                        except Exception as exc:
                            vcam = None
                            vcam_size = (0, 0)
                            vcam_device_in_use = None
                            self.virtual_camera_ok = False
                            self.virtual_camera_error = str(exc)

                    if vcam is not None:
                        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        vcam.send(rgb)
                    last_send = now

                    self._stat_frames += 1
                    if now - self._stat_last >= 1.0:
                        self.output_fps = self._stat_frames / (now - self._stat_last)
                        self._stat_last = now
                        self._stat_frames = 0

                if self.args.preview:
                    cv2.imshow(WINDOW_NAME, frame)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (27, ord('q')):
                        self.running = False
                        break
        finally:
            if vcam is not None:
                vcam.close()


def get_windows_virtual_device_names() -> List[str]:
    commands = [
        "Get-PnpDevice -Class Camera,Image,Media | Select-Object -ExpandProperty FriendlyName",
        "Get-CimInstance Win32_PnPEntity | Select-Object -ExpandProperty Name",
    ]
    keywords = ["virtual", "obs", "unitycapture", "webcam", "iriun", "droidcam", "manycam", "capture", "camera", "视频"]

    names: List[str] = []
    seen = set()
    for command in commands:
        try:
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-Command", command],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
            for line in lines:
                low = line.lower()
                if any(k in low for k in keywords) and line not in seen:
                    seen.add(line)
                    names.append(line)
        except Exception:
            continue

    return names


def list_available_cameras_sdk(sdk_dll: str) -> List[Dict[str, object]]:
    try:
        sdk = JHCameraSDK(sdk_dll)
        count = sdk.get_count()
        return [
            {"index": idx, "available": True, "name": f"JH Camera {idx}", "error": ""}
            for idx in range(count)
        ]
    except Exception as exc:
        return [{"index": 0, "available": False, "name": "JH Camera 0", "error": str(exc)}]


def list_sdk_dll_candidates(current_sdk_dll: str) -> List[Dict[str, str]]:
    candidates: List[str] = []

    defaults = [
        ".\\JHCap2_64.dll",
        "JHCap2_64.dll",
        ".\\JHCap2_32.dll",
        "JHCap2_32.dll",
        ".\\JHCap2.dll",
        "JHCap2.dll",
    ]
    for item in defaults:
        if item not in candidates:
            candidates.append(item)

    try:
        for name in os.listdir("."):
            if name.lower().startswith("jhcap2") and name.lower().endswith(".dll"):
                path = f".\\{name}"
                if path not in candidates:
                    candidates.append(path)
    except Exception:
        pass

    current = current_sdk_dll.strip() if current_sdk_dll else ".\\JHCap2_64.dll"
    if current not in candidates:
        candidates.insert(0, current)

    return [{"path": item} for item in candidates]


def list_virtual_device_candidates() -> List[Dict[str, str]]:
    names = get_windows_virtual_device_names()
    keywords = ["virtual", "obs", "unitycapture", "webcam", "iriun", "droidcam", "manycam"]
    preferred_virtuals = [
        "OBS Virtual Camera",
        "Unity Video Capture",
        "ManyCam Virtual Webcam",
        "Iriun Webcam",
    ]
    seen = set()
    items: List[Dict[str, str]] = []

    for name in preferred_virtuals:
        if name not in seen:
            seen.add(name)
            items.append({"name": name})

    for name in names:
        low = name.lower()
        if any(k in low for k in keywords) and name not in seen:
            seen.add(name)
            items.append({"name": name})

    for name in names:
        if name not in seen:
            seen.add(name)
            items.append({"name": name})

    return items


def create_app(bridge: CameraBridge) -> FastAPI:
    app = FastAPI(title="JHSM300m Web Controller")

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        return WEB_HTML

    @app.get("/api/state")
    def state() -> JSONResponse:
        return JSONResponse(bridge.get_state())

    @app.get("/api/cameras")
    def cameras() -> JSONResponse:
        try:
            return JSONResponse({"items": list_available_cameras_sdk(bridge.sdk_dll)})
        except Exception as exc:
            return JSONResponse({"items": [], "error": str(exc)}, status_code=200)

    @app.get("/api/sdk-dlls")
    def sdk_dlls() -> JSONResponse:
        return JSONResponse({"items": list_sdk_dll_candidates(bridge.sdk_dll)})

    @app.get("/api/virtual-devices")
    def virtual_devices() -> JSONResponse:
        items = list_virtual_device_candidates()
        active_name = bridge.virtual_camera_name.strip() if bridge.virtual_camera_name else ""
        if active_name and not any(item.get("name") == active_name for item in items):
            items.insert(0, {"name": active_name})
        return JSONResponse({"items": items})

    @app.post("/api/control")
    def control(payload: ControlPayload) -> JSONResponse:
        bridge.update_controls(payload)
        return JSONResponse({"ok": True, "message": "参数已应用", "state": bridge.get_state()})

    @app.get("/stream.mjpg")
    def stream() -> StreamingResponse:
        def generate():
            while bridge.running:
                jpg = bridge.get_latest_jpeg()
                if jpg is None:
                    time.sleep(0.03)
                    continue
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
                time.sleep(0.01)

        return StreamingResponse(generate(), media_type="multipart/x-mixed-replace; boundary=frame")

    return app


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="工业相机画面转虚拟 Webcam，并支持曝光控制")
    parser.add_argument("--sdk-dll", default=".\\JHCap2_64.dll", help="JHCap2 SDK DLL 路径或文件名")
    parser.add_argument("--camera-index", type=int, default=0, help="工业相机索引")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--auto-exposure", action="store_true", help="启用自动曝光")
    parser.add_argument("--exposure", type=float, default=None, help="手动曝光值")
    parser.add_argument("--preview", action="store_true", help="显示本地预览窗口")
    parser.add_argument("--list-cameras", action="store_true", help="列出可用相机")
    parser.add_argument("--host", default="0.0.0.0", help="Web 控制端绑定地址")
    parser.add_argument("--port", type=int, default=9888, help="Web 控制端端口")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if args.list_cameras:
        cams = list_available_cameras_sdk(args.sdk_dll)
        print("Index\tAvailable\tName")
        for cam in cams:
            print(f"{cam['index']}\t{cam['available']}\t{cam['name']}")
        return 0

    bridge = CameraBridge(args)
    bridge.start()

    app = create_app(bridge)
    print(f"Web 控制端已启动: http://127.0.0.1:{args.port}")
    try:
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    except KeyboardInterrupt:
        pass
    finally:
        bridge.stop()

    return 0


if __name__ == "__main__":
    sys.exit(main())

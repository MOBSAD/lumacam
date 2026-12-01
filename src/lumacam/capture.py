"""Captura V4L2 isolada da interface gráfica."""
from __future__ import annotations
from dataclasses import dataclass
import threading
import time
import cv2
import numpy as np

@dataclass(frozen=True)
class Frame:
    image: np.ndarray
    number: int
    captured_at: float

class CameraCapture:
    """Mantém somente o frame mais recente, reduzindo latência e uso de memória."""
    def __init__(self, device: str, width: int, height: int, fps: int) -> None:
        self._device, self._width, self._height, self._fps = device, width, height, fps
        self._lock = threading.Lock(); self._latest: Frame | None = None; self._error: str | None = None
        self._stop = threading.Event(); self._thread: threading.Thread | None = None; self._camera: cv2.VideoCapture | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="v4l2-capture", daemon=True); self._thread.start()

    def _run(self) -> None:
        camera = cv2.VideoCapture(self._device, cv2.CAP_V4L2); self._camera = camera
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1); camera.set(cv2.CAP_PROP_FRAME_WIDTH, self._width)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, self._height); camera.set(cv2.CAP_PROP_FPS, self._fps)
        if not camera.isOpened():
            with self._lock: self._error = f"Não foi possível abrir {self._device}"
            return
        number = 0
        while not self._stop.is_set():
            ok, image = camera.read()
            if not ok:
                with self._lock: self._error = "Falha ao ler um frame da webcam"
                time.sleep(0.02); continue
            number += 1
            with self._lock: self._latest = Frame(image=image, number=number, captured_at=time.monotonic())
        camera.release(); self._camera = None

    def latest(self) -> Frame | None:
        with self._lock: return self._latest
    @property
    def error(self) -> str | None:
        with self._lock: return self._error
    def close(self) -> None:
        self._stop.set()
        if self._thread: self._thread.join(timeout=2)
        if self._camera is not None: self._camera.release()

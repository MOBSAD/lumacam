
"""Captura V4L2 com configurações solicitadas e efetivas."""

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
    def __init__(
        self,
        device: str,
        width: int,
        height: int,
        fps: int,
        fourcc: str = "MJPG",
    ) -> None:
        self._device = device
        self._width = width
        self._height = height
        self._fps = fps
        self._fourcc = fourcc.upper()

        self._lock = threading.Lock()
        self._latest: Frame | None = None
        self._error: str | None = None
        self._actual_settings: dict | None = None
        self._set_results: dict = {}

        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._camera: cv2.VideoCapture | None = None

    @property
    def requested_settings(self) -> dict:
        return {
            "device": self._device,
            "width": self._width,
            "height": self._height,
            "fps": self._fps,
            "fourcc": self._fourcc,
        }

    @property
    def actual_settings(self) -> dict | None:
        with self._lock:
            return (
                dict(self._actual_settings)
                if self._actual_settings
                else None
            )

    @property
    def set_results(self) -> dict:
        with self._lock:
            return dict(self._set_results)

    @property
    def error(self) -> str | None:
        with self._lock:
            return self._error

    def latest(self) -> Frame | None:
        with self._lock:
            return self._latest

    @staticmethod
    def _read_fourcc(camera: cv2.VideoCapture) -> str:
        value = int(camera.get(cv2.CAP_PROP_FOURCC))

        return "".join(
            chr((value >> (8 * index)) & 0xFF)
            for index in range(4)
        ).strip()

    def _read_actual_settings(
        self,
        camera: cv2.VideoCapture,
    ) -> dict:
        return {
            "device": self._device,
            "width": int(camera.get(cv2.CAP_PROP_FRAME_WIDTH)),
            "height": int(camera.get(cv2.CAP_PROP_FRAME_HEIGHT)),
            "fps": camera.get(cv2.CAP_PROP_FPS),
            "fourcc": self._read_fourcc(camera),
        }

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return

        self._stop.clear()

        self._thread = threading.Thread(
            target=self._run,
            name="lumacam-capture",
            daemon=True,
        )

        self._thread.start()

    def _run(self) -> None:
        camera = cv2.VideoCapture(
            self._device,
            cv2.CAP_V4L2,
        )

        self._camera = camera

        if not camera.isOpened():
            with self._lock:
                self._error = (
                    f"Não foi possível abrir {self._device}"
                )
            camera.release()
            self._camera = None
            return

        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        requested_fourcc = cv2.VideoWriter_fourcc(
            *self._fourcc[:4].ljust(4)
        )

        results = {
            "fourcc": camera.set(
                cv2.CAP_PROP_FOURCC,
                requested_fourcc,
            ),
            "width": camera.set(
                cv2.CAP_PROP_FRAME_WIDTH,
                self._width,
            ),
            "height": camera.set(
                cv2.CAP_PROP_FRAME_HEIGHT,
                self._height,
            ),
            "fps": camera.set(
                cv2.CAP_PROP_FPS,
                self._fps,
            ),
        }

        actual = self._read_actual_settings(camera)

        with self._lock:
            self._set_results = results
            self._actual_settings = actual
            self._error = None

        number = 0

        try:
            while not self._stop.is_set():
                ok, image = camera.read()

                if not ok:
                    with self._lock:
                        self._error = "Falha ao ler frame da webcam"

                    time.sleep(0.02)
                    continue

                number += 1

                frame = Frame(
                    image=image,
                    number=number,
                    captured_at=time.monotonic(),
                )

                with self._lock:
                    self._latest = frame
                    self._error = None

        finally:
            camera.release()
            self._camera = None

    def close(self) -> None:
        self._stop.set()

        if self._thread:
            self._thread.join(timeout=3)

            if self._thread.is_alive() and self._camera:
                self._camera.release()
                self._thread.join(timeout=2)

        self._thread = None
        self._camera = None

        with self._lock:
            self._latest = None
            self._actual_settings = None

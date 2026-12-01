"""Gravação assíncrona de frames em H.264 via ffmpeg."""
from __future__ import annotations
from pathlib import Path
import queue
import subprocess
import threading
import numpy as np

class VideoRecorder:
    def __init__(self, output: Path, width: int, height: int, fps: int) -> None:
        self.output = output; self._queue: queue.Queue[np.ndarray | None] = queue.Queue(maxsize=8)
        self._process = subprocess.Popen([
            "ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)], stdin=subprocess.PIPE)
        self._thread = threading.Thread(target=self._write_frames, name="ffmpeg-writer", daemon=True); self._thread.start()
    def submit(self, frame: np.ndarray) -> None:
        try: self._queue.put_nowait(frame.copy())
        except queue.Full: pass  # Perder frame é preferível a atrasar o preview.
    def _write_frames(self) -> None:
        try:
            while (frame := self._queue.get()) is not None:
                if self._process.stdin: self._process.stdin.write(frame.tobytes())
        except (BrokenPipeError, OSError): pass
        finally:
            if self._process.stdin: self._process.stdin.close()
    def close(self) -> None:
        self._queue.put(None); self._thread.join(timeout=5)
        try: self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._process.terminate(); self._process.wait(timeout=2)

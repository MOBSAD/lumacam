"""Interface SDL2 simples, executada pelo compositor Wayland."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
import time
import cv2
import numpy as np
import pygame
from .capture import CameraCapture, Frame
from .recording import VideoRecorder
from .v4l2 import adjust

class LumaCamApp:
    def __init__(self, device: str = "/dev/video0", width: int = 1280, height: int = 720, fps: int = 30) -> None:
        self.device, self.width, self.height, self.fps = device, width, height, fps
        self.output_dir = Path.home() / "Imagens" / "Webcam"; self.camera = CameraCapture(device, width, height, fps)
        self.mirrored = False; self.frozen = False; self.frozen_frame: Frame | None = None; self.recorder: VideoRecorder | None = None; self.last_recorded = 0
        self.message = "S foto  R vídeo  M espelho  F congelar  Q sair"; self.message_until = 0.0
    def _show_message(self, message: str) -> None: self.message, self.message_until = message, time.monotonic() + 3
    def _timestamped_path(self, suffix: str) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True); return self.output_dir / f"webcam-{datetime.now():%Y%m%d-%H%M%S}.{suffix}"
    def _display_image(self, image: np.ndarray) -> np.ndarray: return cv2.flip(image, 1) if self.mirrored else image
    def _save_photo(self, frame: np.ndarray) -> None:
        path = self._timestamped_path("jpg"); cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 95]); self._show_message(f"Foto salva: {path.name}")
    def _toggle_recording(self, frame: np.ndarray) -> None:
        if self.recorder:
            path = self.recorder.output; self.recorder.close(); self.recorder = None; self._show_message(f"Vídeo salvo: {path.name}"); return
        path = self._timestamped_path("mp4"); h, w = frame.shape[:2]; self.recorder = VideoRecorder(path, w, h, self.fps); self.last_recorded = 0; self._show_message(f"REC: {path.name}")
    def _handle_key(self, key: int, frame: Frame | None) -> bool:
        if key in (pygame.K_ESCAPE, pygame.K_q): return False
        if key == pygame.K_m: self.mirrored = not self.mirrored; self._show_message("Espelho ligado" if self.mirrored else "Espelho desligado")
        elif key == pygame.K_f: self.frozen = not self.frozen; self.frozen_frame = frame if self.frozen else None; self._show_message("Frame congelado" if self.frozen else "Preview retomado")
        elif key == pygame.K_s and frame: self._save_photo(self._display_image(frame.image))
        elif key == pygame.K_r and frame: self._toggle_recording(self._display_image(frame.image))
        elif pygame.key.get_mods() & pygame.KMOD_CTRL:
            controls = {pygame.K_UP: ("brightness", 5), pygame.K_DOWN: ("brightness", -5), pygame.K_RIGHT: ("contrast", 5), pygame.K_LEFT: ("contrast", -5)}
            if key in controls: self._show_message(adjust(self.device, *controls[key]))
        return True
    def run(self) -> None:
        pygame.init(); pygame.display.set_caption("LumaCam"); screen = pygame.display.set_mode((self.width, self.height), pygame.RESIZABLE); font = pygame.font.Font(None, 26); self.camera.start(); running = True
        try:
            while running:
                frame = self.frozen_frame if self.frozen else self.camera.latest()
                for event in pygame.event.get():
                    if event.type == pygame.QUIT: running = False
                    elif event.type == pygame.KEYDOWN: running = self._handle_key(event.key, frame)
                if self.camera.error: self._show_message(self.camera.error)
                if frame:
                    image = self._display_image(frame.image)
                    if self.recorder and not self.frozen and frame.number != self.last_recorded: self.recorder.submit(image); self.last_recorded = frame.number
                    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB); surface = pygame.image.frombuffer(rgb.tobytes(), (rgb.shape[1], rgb.shape[0]), "RGB")
                    view_w, view_h = screen.get_size(); scale = min(view_w / rgb.shape[1], view_h / rgb.shape[0]); target = pygame.transform.smoothscale(surface, (int(rgb.shape[1] * scale), int(rgb.shape[0] * scale)))
                    screen.fill((12, 12, 12)); screen.blit(target, ((view_w - target.get_width()) // 2, (view_h - target.get_height()) // 2))
                if self.recorder: screen.blit(font.render("● REC", True, (235, 55, 55)), (16, 14))
                text = self.message if time.monotonic() < self.message_until else "S foto  R vídeo  M espelho  F congelar  Q sair"; screen.blit(font.render(text, True, (235, 235, 235)), (16, screen.get_height() - 34)); pygame.display.flip(); pygame.time.wait(5)
        finally:
            if self.recorder: self.recorder.close()
            self.camera.close(); pygame.quit()

"""Interface SDL2 leve, desenhada para Wayland."""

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


BACKGROUND = (12, 15, 21)
PANEL = (23, 28, 38)
PANEL_BORDER = (47, 56, 72)
TEXT = (232, 236, 243)
MUTED = (155, 165, 182)
ACCENT = (94, 201, 181)
RECORDING = (250, 85, 92)


class LumaCamApp:
    def __init__(self, device: str = "/dev/video0", width: int = 1280, height: int = 720, fps: int = 30) -> None:
        self.device, self.width, self.height, self.fps = device, width, height, fps
        self.output_dir = Path.home() / "Imagens" / "Webcam"
        self.camera = CameraCapture(device, width, height, fps)
        self.mirrored = False
        self.frozen = False
        self.frozen_frame: Frame | None = None
        self.recorder: VideoRecorder | None = None
        self.last_recorded = 0
        self.message = "Pronto para capturar"
        self.message_until = 0.0
        self.last_camera_error: str | None = None

    def _show_message(self, message: str) -> None:
        self.message = message
        self.message_until = time.monotonic() + 3

    def _timestamped_path(self, suffix: str) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        return self.output_dir / f"webcam-{datetime.now():%Y%m%d-%H%M%S}.{suffix}"

    def _display_image(self, image: np.ndarray) -> np.ndarray:
        return cv2.flip(image, 1) if self.mirrored else image

    def _save_photo(self, frame: np.ndarray) -> None:
        path = self._timestamped_path("jpg")
        cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
        self._show_message(f"Foto salva em {path.name}")

    def _toggle_recording(self, frame: np.ndarray) -> None:
        if self.recorder:
            path = self.recorder.output
            self.recorder.close()
            self.recorder = None
            self._show_message(f"Vídeo salvo em {path.name}")
            return
        path = self._timestamped_path("mp4")
        height, width = frame.shape[:2]
        self.recorder = VideoRecorder(path, width, height, self.fps)
        self.last_recorded = 0
        self._show_message("Gravação iniciada")

    def _handle_key(self, key: int, frame: Frame | None) -> bool:
        if key in (pygame.K_ESCAPE, pygame.K_q):
            return False
        if key == pygame.K_m:
            self.mirrored = not self.mirrored
            self._show_message("Espelho ativado" if self.mirrored else "Espelho desativado")
        elif key == pygame.K_f:
            self.frozen = not self.frozen
            self.frozen_frame = frame if self.frozen else None
            self._show_message("Frame congelado" if self.frozen else "Preview retomado")
        elif key == pygame.K_s and frame:
            self._save_photo(self._display_image(frame.image))
        elif key == pygame.K_r and frame:
            self._toggle_recording(self._display_image(frame.image))
        elif pygame.key.get_mods() & pygame.KMOD_CTRL:
            controls = {
                pygame.K_UP: ("brightness", 5), pygame.K_DOWN: ("brightness", -5),
                pygame.K_RIGHT: ("contrast", 5), pygame.K_LEFT: ("contrast", -5),
            }
            if key in controls:
                self._show_message(adjust(self.device, *controls[key]))
        return True

    @staticmethod
    def _text(font: pygame.font.Font, value: str, color: tuple[int, int, int]) -> pygame.Surface:
        return font.render(value, True, color)

    def _draw_header(self, screen: pygame.Surface, fonts: dict[str, pygame.font.Font]) -> None:
        width, _ = screen.get_size()
        pygame.draw.rect(screen, PANEL, (0, 0, width, 70))
        pygame.draw.line(screen, PANEL_BORDER, (0, 69), (width, 69))
        screen.blit(self._text(fonts["title"], "LumaCam", TEXT), (24, 17))
        screen.blit(self._text(fonts["small"], self.device, MUTED), (26, 45))
        status, color = ("REC", RECORDING) if self.recorder else ("AO VIVO", ACCENT)
        label = self._text(fonts["small"], status, color)
        badge = pygame.Rect(width - label.get_width() - 54, 20, label.get_width() + 30, 30)
        pygame.draw.rect(screen, (43, 30, 38) if self.recorder else (25, 48, 47), badge, border_radius=15)
        pygame.draw.circle(screen, color, (badge.x + 15, badge.centery), 5)
        screen.blit(label, (badge.x + 27, badge.y + 7))

    def _preview_area(self, screen: pygame.Surface) -> pygame.Rect:
        width, height = screen.get_size()
        return pygame.Rect(24, 88, width - 48, height - 208)

    def _draw_preview(self, screen: pygame.Surface, image: np.ndarray, fonts: dict[str, pygame.font.Font]) -> None:
        area = self._preview_area(screen)
        pygame.draw.rect(screen, PANEL, area, border_radius=14)
        pygame.draw.rect(screen, PANEL_BORDER, area, width=1, border_radius=14)
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        source = pygame.image.frombuffer(rgb.tobytes(), (rgb.shape[1], rgb.shape[0]), "RGB")
        scale = min(area.width / rgb.shape[1], area.height / rgb.shape[0])
        target = pygame.transform.smoothscale(source, (int(rgb.shape[1] * scale), int(rgb.shape[0] * scale)))
        screen.blit(target, target.get_rect(center=area.center))
        if self.frozen:
            label = self._text(fonts["small"], "PAUSADO", TEXT)
            badge = pygame.Rect(area.x + 16, area.y + 16, label.get_width() + 26, 28)
            pygame.draw.rect(screen, (78, 65, 33), badge, border_radius=14)
            screen.blit(label, (badge.x + 13, badge.y + 6))

    def _draw_empty_preview(self, screen: pygame.Surface, fonts: dict[str, pygame.font.Font]) -> None:
        area = self._preview_area(screen)
        pygame.draw.rect(screen, PANEL, area, border_radius=14)
        pygame.draw.rect(screen, PANEL_BORDER, area, width=1, border_radius=14)
        message = self._text(fonts["body"], "Conectando à webcam…", MUTED)
        screen.blit(message, message.get_rect(center=area.center))

    def _draw_footer(self, screen: pygame.Surface, fonts: dict[str, pygame.font.Font]) -> None:
        width, height = screen.get_size()
        pygame.draw.rect(screen, PANEL, (0, height - 100, width, 100))
        pygame.draw.line(screen, PANEL_BORDER, (0, height - 100), (width, height - 100))
        hints = "[S] Foto    [R] Gravar    [M] Espelho    [F] Congelar    [Q] Sair"
        screen.blit(self._text(fonts["body"], hints, TEXT), (24, height - 74))
        screen.blit(self._text(fonts["small"], "Ctrl + setas: brilho e contraste", MUTED), (24, height - 45))
        if time.monotonic() < self.message_until:
            message = self._text(fonts["small"], self.message, ACCENT)
            screen.blit(message, (width - message.get_width() - 24, height - 45))

    def run(self) -> None:
        pygame.init()
        pygame.display.set_caption("LumaCam")
        screen = pygame.display.set_mode((self.width, self.height), pygame.RESIZABLE)
        fonts = {"title": pygame.font.Font(None, 31), "body": pygame.font.Font(None, 24), "small": pygame.font.Font(None, 20)}
        clock = pygame.time.Clock()
        self.camera.start()
        running = True
        try:
            while running:
                frame = self.frozen_frame if self.frozen else self.camera.latest()
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                    elif event.type == pygame.KEYDOWN:
                        running = self._handle_key(event.key, frame)
                if self.camera.error and self.camera.error != self.last_camera_error:
                    self.last_camera_error = self.camera.error
                    self._show_message(self.camera.error)
                screen.fill(BACKGROUND)
                self._draw_header(screen, fonts)
                if frame:
                    image = self._display_image(frame.image)
                    if self.recorder and not self.frozen and frame.number != self.last_recorded:
                        self.recorder.submit(image)
                        self.last_recorded = frame.number
                    self._draw_preview(screen, image, fonts)
                else:
                    self._draw_empty_preview(screen, fonts)
                self._draw_footer(screen, fonts)
                pygame.display.flip()
                clock.tick(60)
        finally:
            if self.recorder:
                self.recorder.close()
            self.camera.close()
            pygame.quit()

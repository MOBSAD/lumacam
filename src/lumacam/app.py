
"""Interface SDL2 do LumaCam para Linux e Wayland."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import glob
import os
import time

import cv2
import numpy as np
import pygame

from .capture import CameraCapture, Frame
from .recording import VideoRecorder
from .v4l2 import adjust, discover


BACKGROUND = (12, 15, 21)
PANEL = (23, 28, 38)
PANEL_BORDER = (47, 56, 72)
TEXT = (232, 236, 243)
MUTED = (155, 165, 182)
ACCENT = (94, 201, 181)
RECORDING = (250, 85, 92)
HOVER = (39, 47, 61)


def listar_cameras() -> list[dict[str, str]]:
    cameras = []
    encontrados = set()

    caminhos = sorted(glob.glob("/dev/v4l/by-id/*-video-index0"))

    for caminho in caminhos:
        real = os.path.realpath(caminho)

        if real in encontrados:
            continue

        captura = cv2.VideoCapture(real, cv2.CAP_V4L2)
        disponivel = captura.isOpened()
        captura.release()

        if disponivel:
            nome = Path(caminho).name.removeprefix("usb-")
            nome = nome.removesuffix("-video-index0").replace("_", " ")
            cameras.append({"nome": nome, "caminho": real})
            encontrados.add(real)

    if not cameras:
        for caminho in sorted(glob.glob("/dev/video*")):
            captura = cv2.VideoCapture(caminho, cv2.CAP_V4L2)
            disponivel = captura.isOpened()
            captura.release()

            if disponivel and caminho not in encontrados:
                cameras.append({
                    "nome": Path(caminho).name,
                    "caminho": caminho,
                })
                encontrados.add(caminho)

    return cameras


class LumaCamApp:
    def __init__(
        self,
        device: str = "/dev/video0",
        width: int = 1280,
        height: int = 720,
        fps: int = 30,
    ) -> None:
        self.device = device
        self.width = width
        self.height = height
        self.fps = fps
        self.fourcc = "MJPG"

        self.output_dir = Path.home() / "Imagens" / "Webcam"
        self.photo_quality = 95

        self.cameras = listar_cameras()

        if not any(c["caminho"] == device for c in self.cameras):
            self.cameras.insert(0, {
                "nome": Path(device).name,
                "caminho": device,
            })

        self.camera = CameraCapture(
            device, width, height, fps, self.fourcc
        )

        self.capabilities: dict = {"formats": [], "controls": []}
        self.resolutions: list[dict] = []
        self.fps_options: list[int] = []

        self.mirrored = False
        self.frozen = False
        self.frozen_frame: Frame | None = None

        self.recorder: VideoRecorder | None = None
        self.last_recorded = 0

        self.message = "Pronto para capturar"
        self.message_until = 0.0
        self.last_camera_error: str | None = None

        self.menu_aberto = False
        self.config_aberta = False

        self.botao_camera = pygame.Rect(250, 15, 260, 40)
        self.botao_config = pygame.Rect(520, 15, 130, 40)

        self.itens_menu: list[tuple[pygame.Rect, str]] = []
        self.itens_config: list[tuple[pygame.Rect, str]] = []

        self._discover_camera()

    def _show_message(self, message: str) -> None:
        self.message = message
        self.message_until = time.monotonic() + 4

    def _discover_camera(self) -> None:
        try:
            self.capabilities = discover(self.device)
            self._update_options()
        except (RuntimeError, ValueError) as error:
            self.capabilities = {"formats": [], "controls": []}
            self.resolutions = []
            self.fps_options = []
            self._show_message(f"Erro ao consultar câmera: {error}")

    def _update_options(self) -> None:
        formats = self.capabilities.get("formats", [])

        selected = next(
            (item for item in formats if item["fourcc"] == self.fourcc),
            None,
        )

        if selected is None and formats:
            selected = formats[0]
            self.fourcc = selected["fourcc"]

        self.resolutions = selected["sizes"] if selected else []

        resolution = next(
            (
                item for item in self.resolutions
                if item["width"] == self.width
                and item["height"] == self.height
            ),
            None,
        )

        if resolution is None and self.resolutions:
            resolution = self.resolutions[0]
            self.width = resolution["width"]
            self.height = resolution["height"]

        self.fps_options = (
            sorted({
                max(1, round(interval["fps"]))
                for interval in resolution["intervals"]
                if interval["fps"] > 0
            })
            if resolution else []
        )

        if self.fps_options and self.fps not in self.fps_options:
            self.fps = self.fps_options[-1]

    def _timestamped_path(self, suffix: str) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        return self.output_dir / (
            f"webcam-{datetime.now():%Y%m%d-%H%M%S}.{suffix}"
        )

    def _display_image(self, image: np.ndarray) -> np.ndarray:
        return cv2.flip(image, 1) if self.mirrored else image

    def _save_photo(self, frame: np.ndarray) -> None:
        path = self._timestamped_path("jpg")
        ok = cv2.imwrite(
            str(path),
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, self.photo_quality],
        )

        self._show_message(
            f"Foto salva: {path.name}" if ok
            else "Não foi possível salvar a foto"
        )

    def _toggle_recording(self, frame: np.ndarray) -> None:
        if self.recorder:
            path = self.recorder.output
            self.recorder.close()
            self.recorder = None
            self._show_message(f"Vídeo salvo: {path.name}")
            return

        path = self._timestamped_path("mp4")
        height, width = frame.shape[:2]

        self.recorder = VideoRecorder(
            path, width, height, self.fps
        )

        self.last_recorded = 0
        self._show_message("Gravação iniciada")

    def _reconfigure_camera(self) -> None:
        if self.recorder:
            self.recorder.close()
            self.recorder = None
            self._show_message("Gravação encerrada para reconfiguração")

        self.camera.close()

        self.frozen = False
        self.frozen_frame = None
        self.last_camera_error = None

        self.camera = CameraCapture(
            self.device,
            self.width,
            self.height,
            self.fps,
            self.fourcc,
        )

        self.camera.start()
        self._show_message(
            f"{self.fourcc} • {self.width}x{self.height} • {self.fps} FPS"
        )

    def _trocar_camera(self, dispositivo: str) -> None:
        if dispositivo == self.device:
            self.menu_aberto = False
            return

        self.camera.close()
        self.device = dispositivo

        self._discover_camera()

        self.frozen = False
        self.frozen_frame = None
        self.last_camera_error = None

        self.camera = CameraCapture(
            self.device,
            self.width,
            self.height,
            self.fps,
            self.fourcc,
        )

        self.camera.start()
        self.menu_aberto = False

        self._show_message(f"Câmera selecionada: {dispositivo}")

    def _cycle_format(self) -> None:
        formats = self.capabilities.get("formats", [])

        if not formats:
            self._show_message("Nenhum formato disponível")
            return

        current = next(
            (
                index for index, item in enumerate(formats)
                if item["fourcc"] == self.fourcc
            ),
            0,
        )

        selected = formats[(current + 1) % len(formats)]
        self.fourcc = selected["fourcc"]

        self._update_options()
        self._reconfigure_camera()

    def _cycle_resolution(self) -> None:
        if not self.resolutions:
            self._show_message("Nenhuma resolução disponível")
            return

        current = next(
            (
                index for index, item in enumerate(self.resolutions)
                if item["width"] == self.width
                and item["height"] == self.height
            ),
            -1,
        )

        selected = self.resolutions[(current + 1) % len(self.resolutions)]

        self.width = selected["width"]
        self.height = selected["height"]

        self._update_options()
        self._reconfigure_camera()

    def _cycle_fps(self) -> None:
        if not self.fps_options:
            self._show_message("Nenhum FPS disponível")
            return

        try:
            current = self.fps_options.index(self.fps)
        except ValueError:
            current = -1

        self.fps = self.fps_options[(current + 1) % len(self.fps_options)]
        self._reconfigure_camera()

    def _handle_key(self, key: int, frame: Frame | None) -> bool:
        if key in (pygame.K_ESCAPE, pygame.K_q):
            return False

        if key == pygame.K_m:
            self.mirrored = not self.mirrored
            self._show_message(
                "Espelho ativado" if self.mirrored
                else "Espelho desativado"
            )

        elif key == pygame.K_f:
            self.frozen = not self.frozen
            self.frozen_frame = frame if self.frozen else None
            self._show_message(
                "Frame congelado" if self.frozen
                else "Preview retomado"
            )

        elif key == pygame.K_s and frame:
            self._save_photo(self._display_image(frame.image))

        elif key == pygame.K_r and frame:
            self._toggle_recording(self._display_image(frame.image))

        elif key == pygame.K_c:
            self.config_aberta = not self.config_aberta
            self.menu_aberto = False

        elif self.config_aberta:
            if key == pygame.K_1:
                self._cycle_format()
            elif key == pygame.K_2:
                self._cycle_resolution()
            elif key == pygame.K_3:
                self._cycle_fps()

        elif pygame.key.get_mods() & pygame.KMOD_CTRL:
            controls = {
                pygame.K_UP: ("brightness", 5),
                pygame.K_DOWN: ("brightness", -5),
                pygame.K_RIGHT: ("contrast", 5),
                pygame.K_LEFT: ("contrast", -5),
            }

            if key in controls:
                try:
                    self._show_message(adjust(self.device, *controls[key]))
                except (RuntimeError, ValueError) as error:
                    self._show_message(str(error))

        return True

    @staticmethod
    def _text(font, value, color) -> pygame.Surface:
        return font.render(str(value), True, color)

    def _draw_button(self, screen, rect, label, fonts, selected=False):
        pygame.draw.rect(
            screen,
            (35, 65, 59) if selected else (30, 35, 46),
            rect,
            border_radius=8,
        )
        pygame.draw.rect(
            screen, PANEL_BORDER, rect, 1, border_radius=8
        )

        text = self._text(fonts["small"], label, TEXT)
        screen.blit(text, text.get_rect(center=rect.center))

    def _draw_header(self, screen, fonts) -> None:
        width, _ = screen.get_size()

        pygame.draw.rect(screen, PANEL, (0, 0, width, 70))
        pygame.draw.line(screen, PANEL_BORDER, (0, 69), (width, 69))

        screen.blit(
            self._text(fonts["title"], "LumaCam", TEXT),
            (24, 17),
        )

        self.botao_camera = pygame.Rect(180, 15, 260, 40)
        self.botao_config = pygame.Rect(450, 15, 150, 40)

        camera_atual = next(
            (
                camera["nome"] for camera in self.cameras
                if camera["caminho"] == self.device
            ),
            self.device,
        )

        self._draw_button(
            screen, self.botao_camera, camera_atual, fonts,
            self.menu_aberto,
        )
        self._draw_button(
            screen, self.botao_config, "Configurações [C]", fonts,
            self.config_aberta,
        )

        status, color = (
            ("REC", RECORDING) if self.recorder
            else ("AO VIVO", ACCENT)
        )

        label = self._text(fonts["small"], status, color)
        badge = pygame.Rect(
            width - label.get_width() - 54,
            20,
            label.get_width() + 30,
            30,
        )

        pygame.draw.rect(
            screen,
            (43, 30, 38) if self.recorder else (25, 48, 47),
            badge,
            border_radius=15,
        )
        pygame.draw.circle(screen, color, (badge.x + 15, badge.centery), 5)
        screen.blit(label, (badge.x + 27, badge.y + 7))

    def _draw_camera_menu(self, screen, fonts) -> None:
        self.itens_menu.clear()

        if not self.menu_aberto:
            return

        x, y = self.botao_camera.x, 76
        item_height = 42
        width = self.botao_camera.width
        height = max(48, len(self.cameras) * item_height + 12)

        menu = pygame.Rect(x, y, width, height)
        pygame.draw.rect(screen, PANEL, menu, border_radius=10)
        pygame.draw.rect(screen, PANEL_BORDER, menu, 1, border_radius=10)

        for index, camera in enumerate(self.cameras):
            item = pygame.Rect(
                x + 6, y + 6 + index * item_height,
                width - 12, item_height,
            )

            selected = camera["caminho"] == self.device
            pygame.draw.rect(
                screen,
                (35, 65, 59) if selected else PANEL,
                item,
                border_radius=7,
            )

            label = self._text(
                fonts["small"], camera["nome"],
                ACCENT if selected else TEXT,
            )
            screen.blit(label, (item.x + 10, item.y + 12))
            self.itens_menu.append((item, camera["caminho"]))

    def _draw_settings(self, screen, fonts) -> None:
        self.itens_config.clear()

        if not self.config_aberta:
            return

        width, height = screen.get_size()
        panel = pygame.Rect(width - 340, 82, 316, min(310, height - 190))

        pygame.draw.rect(screen, PANEL, panel, border_radius=12)
        pygame.draw.rect(screen, PANEL_BORDER, panel, 1, border_radius=12)

        screen.blit(
            self._text(fonts["body"], "Configurações da câmera", TEXT),
            (panel.x + 16, panel.y + 16),
        )

        options = [
            ("1  Formato", self.fourcc, "format"),
            ("2  Resolução", f"{self.width}x{self.height}", "resolution"),
            ("3  FPS", f"{self.fps}", "fps"),
        ]

        for index, (label, value, action) in enumerate(options):
            y = panel.y + 60 + index * 66

            screen.blit(
                self._text(fonts["small"], label, MUTED),
                (panel.x + 16, y),
            )

            rect = pygame.Rect(panel.x + 16, y + 23, panel.width - 32, 34)
            self._draw_button(screen, rect, value + "  ›", fonts)
            self.itens_config.append((rect, action))

        actual = self.camera.actual_settings

        if actual:
            status = (
                f"Aplicado: {actual['width']}x{actual['height']} "
                f"@ {actual['fps']:.0f} FPS"
            )
            screen.blit(
                self._text(fonts["small"], status, ACCENT),
                (panel.x + 16, panel.bottom - 28),
            )

    def _handle_mouse(self, position) -> None:
        if self.menu_aberto:
            for rect, device in self.itens_menu:
                if rect.collidepoint(position):
                    self._trocar_camera(device)
                    return

            self.menu_aberto = False
            return

        if self.botao_camera.collidepoint(position):
            self.menu_aberto = True
            self.config_aberta = False
            return

        if self.botao_config.collidepoint(position):
            self.config_aberta = not self.config_aberta
            self.menu_aberto = False
            return

        if self.config_aberta:
            for rect, action in self.itens_config:
                if rect.collidepoint(position):
                    if action == "format":
                        self._cycle_format()
                    elif action == "resolution":
                        self._cycle_resolution()
                    elif action == "fps":
                        self._cycle_fps()
                    return

    def _preview_area(self, screen) -> pygame.Rect:
        width, height = screen.get_size()
        return pygame.Rect(24, 88, width - 48, height - 208)

    def _draw_preview(self, screen, image, fonts) -> None:
        area = self._preview_area(screen)

        pygame.draw.rect(screen, PANEL, area, border_radius=14)
        pygame.draw.rect(screen, PANEL_BORDER, area, 1, border_radius=14)

        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        source = pygame.image.frombuffer(
            rgb.tobytes(), (rgb.shape[1], rgb.shape[0]), "RGB"
        )

        scale = min(
            area.width / rgb.shape[1],
            area.height / rgb.shape[0],
        )

        target = pygame.transform.smoothscale(
            source,
            (
                max(1, int(rgb.shape[1] * scale)),
                max(1, int(rgb.shape[0] * scale)),
            ),
        )

        screen.blit(target, target.get_rect(center=area.center))

        if self.frozen:
            label = self._text(fonts["small"], "PAUSADO", TEXT)
            screen.blit(label, (area.x + 20, area.y + 20))

    def _draw_empty_preview(self, screen, fonts) -> None:
        area = self._preview_area(screen)

        pygame.draw.rect(screen, PANEL, area, border_radius=14)
        pygame.draw.rect(screen, PANEL_BORDER, area, 1, border_radius=14)

        message = (
            "Erro ao conectar à câmera"
            if self.camera.error else "Conectando à webcam…"
        )

        label = self._text(fonts["body"], message, MUTED)
        screen.blit(label, label.get_rect(center=area.center))

    def _draw_footer(self, screen, fonts) -> None:
        width, height = screen.get_size()

        pygame.draw.rect(screen, PANEL, (0, height - 100, width, 100))
        pygame.draw.line(
            screen, PANEL_BORDER,
            (0, height - 100), (width, height - 100),
        )

        hints = (
            "[S] Foto    [R] Gravar    [M] Espelho    "
            "[F] Congelar    [C] Configurações    [Q] Sair"
        )

        screen.blit(
            self._text(fonts["body"], hints, TEXT),
            (24, height - 74),
        )

        screen.blit(
            self._text(
                fonts["small"],
                "Ctrl + setas: brilho e contraste",
                MUTED,
            ),
            (24, height - 45),
        )

        if time.monotonic() < self.message_until:
            message = self._text(fonts["small"], self.message, ACCENT)
            screen.blit(
                message,
                (width - message.get_width() - 24, height - 45),
            )

    def run(self) -> None:
        pygame.init()
        pygame.display.set_caption("LumaCam")

        screen = pygame.display.set_mode(
            (self.width, self.height), pygame.RESIZABLE
        )

        fonts = {
            "title": pygame.font.Font(None, 31),
            "body": pygame.font.Font(None, 24),
            "small": pygame.font.Font(None, 20),
        }

        clock = pygame.time.Clock()
        self.camera.start()

        running = True

        try:
            while running:
                frame = (
                    self.frozen_frame
                    if self.frozen else self.camera.latest()
                )

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False

                    elif event.type == pygame.KEYDOWN:
                        running = self._handle_key(event.key, frame)

                    elif event.type == pygame.MOUSEBUTTONDOWN:
                        if event.button == 1:
                            self._handle_mouse(event.pos)

                if (
                    self.camera.error
                    and self.camera.error != self.last_camera_error
                ):
                    self.last_camera_error = self.camera.error
                    self._show_message(self.camera.error)

                screen.fill(BACKGROUND)
                self._draw_header(screen, fonts)

                if frame:
                    image = self._display_image(frame.image)

                    if (
                        self.recorder
                        and not self.frozen
                        and frame.number != self.last_recorded
                    ):
                        self.recorder.submit(image)
                        self.last_recorded = frame.number

                    self._draw_preview(screen, image, fonts)
                else:
                    self._draw_empty_preview(screen, fonts)

                self._draw_footer(screen, fonts)
                self._draw_camera_menu(screen, fonts)
                self._draw_settings(screen, fonts)

                pygame.display.flip()
                clock.tick(60)

        finally:
            if self.recorder:
                self.recorder.close()

            self.camera.close()
            pygame.quit()

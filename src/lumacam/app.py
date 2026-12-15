
"""Interface SDL2 leve, desenhada para Wayland."""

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
from .v4l2 import adjust


BACKGROUND = (12, 15, 21)
PANEL = (23, 28, 38)
PANEL_BORDER = (47, 56, 72)
TEXT = (232, 236, 243)
MUTED = (155, 165, 182)
ACCENT = (94, 201, 181)
RECORDING = (250, 85, 92)
HOVER = (39, 47, 61)


def listar_cameras() -> list[dict[str, str]]:
    """Localiza câmeras físicas usando os identificadores V4L2."""

    cameras = []
    encontrados = set()

    # Prioriza os identificadores persistentes do Linux.
    caminhos = sorted(
        glob.glob("/dev/v4l/by-id/*-video-index0")
    )

    for caminho in caminhos:
        caminho_real = os.path.realpath(caminho)

        if caminho_real in encontrados:
            continue

        nome = Path(caminho).name
        nome = nome.removeprefix("usb-")
        nome = nome.removesuffix("-video-index0")
        nome = nome.replace("_", " ")

        captura = cv2.VideoCapture(caminho_real, cv2.CAP_V4L2)
        disponivel = captura.isOpened()
        captura.release()

        if disponivel:
            cameras.append({
                "nome": nome,
                "caminho": caminho_real,
            })
            encontrados.add(caminho_real)

    # Fallback para dispositivos sem identificador by-id.
    if not cameras:
        for caminho in sorted(glob.glob("/dev/video*")):
            if caminho in encontrados:
                continue

            captura = cv2.VideoCapture(caminho, cv2.CAP_V4L2)
            disponivel = captura.isOpened()
            captura.release()

            if disponivel:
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

        self.output_dir = Path.home() / "Imagens" / "Webcam"

        self.cameras = listar_cameras()

        if not any(c["caminho"] == device for c in self.cameras):
            self.cameras.insert(0, {
                "nome": Path(device).name,
                "caminho": device,
            })

        self.camera = CameraCapture(device, width, height, fps)

        self.mirrored = False
        self.frozen = False
        self.frozen_frame: Frame | None = None

        self.recorder: VideoRecorder | None = None
        self.last_recorded = 0

        self.message = "Pronto para capturar"
        self.message_until = 0.0
        self.last_camera_error: str | None = None

        self.menu_aberto = False
        self.botao_camera = pygame.Rect(250, 15, 320, 40)
        self.itens_menu: list[tuple[pygame.Rect, str]] = []

    def _show_message(self, message: str) -> None:
        self.message = message
        self.message_until = time.monotonic() + 3

    def _timestamped_path(self, suffix: str) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        return self.output_dir / (
            f"webcam-{datetime.now():%Y%m%d-%H%M%S}.{suffix}"
        )

    def _display_image(self, image: np.ndarray) -> np.ndarray:
        return cv2.flip(image, 1) if self.mirrored else image

    def _save_photo(self, frame: np.ndarray) -> None:
        path = self._timestamped_path("jpg")
        cv2.imwrite(
            str(path),
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, 95],
        )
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

        self.recorder = VideoRecorder(
            path,
            width,
            height,
            self.fps,
        )

        self.last_recorded = 0
        self._show_message("Gravação iniciada")

    def _trocar_camera(self, dispositivo: str) -> None:
        if dispositivo == self.device:
            self.menu_aberto = False
            return

        if self.recorder:
            self.recorder.close()
            self.recorder = None
            self._show_message("Gravação encerrada por troca de câmera")

        self.camera.close()

        self.device = dispositivo
        self.camera = CameraCapture(
            dispositivo,
            self.width,
            self.height,
            self.fps,
        )

        self.frozen = False
        self.frozen_frame = None
        self.last_camera_error = None

        self.camera.start()
        self.menu_aberto = False

        self._show_message(
            f"Câmera selecionada: {dispositivo}"
        )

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
            self._save_photo(
                self._display_image(frame.image)
            )

        elif key == pygame.K_r and frame:
            self._toggle_recording(
                self._display_image(frame.image)
            )

        elif pygame.key.get_mods() & pygame.KMOD_CTRL:
            controls = {
                pygame.K_UP: ("brightness", 5),
                pygame.K_DOWN: ("brightness", -5),
                pygame.K_RIGHT: ("contrast", 5),
                pygame.K_LEFT: ("contrast", -5),
            }

            if key in controls:
                self._show_message(
                    adjust(self.device, *controls[key])
                )

        return True

    @staticmethod
    def _text(
        font: pygame.font.Font,
        value: str,
        color: tuple[int, int, int],
    ) -> pygame.Surface:
        return font.render(value, True, color)

    def _draw_header(
        self,
        screen: pygame.Surface,
        fonts: dict[str, pygame.font.Font],
    ) -> None:
        width, _ = screen.get_size()

        pygame.draw.rect(screen, PANEL, (0, 0, width, 70))
        pygame.draw.line(
            screen,
            PANEL_BORDER,
            (0, 69),
            (width, 69),
        )

        screen.blit(
            self._text(fonts["title"], "LumaCam", TEXT),
            (24, 17),
        )

        # Botão de seleção de câmera.
        self.botao_camera = pygame.Rect(250, 15, 320, 40)

        pygame.draw.rect(
            screen,
            HOVER if self.menu_aberto else (30, 35, 46),
            self.botao_camera,
            border_radius=9,
        )

        pygame.draw.rect(
            screen,
            PANEL_BORDER,
            self.botao_camera,
            width=1,
            border_radius=9,
        )

        camera_atual = next(
            (
                camera["nome"]
                for camera in self.cameras
                if camera["caminho"] == self.device
            ),
            self.device,
        )

        nome_surface = self._text(
            fonts["small"],
            camera_atual,
            TEXT,
        )

        screen.blit(
            nome_surface,
            (self.botao_camera.x + 12, self.botao_camera.y + 12),
        )

        seta = self._text(fonts["small"], "v", MUTED)
        screen.blit(
            seta,
            (self.botao_camera.right - 24, self.botao_camera.y + 11),
        )

        status, color = (
            ("REC", RECORDING)
            if self.recorder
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

        pygame.draw.circle(
            screen,
            color,
            (badge.x + 15, badge.centery),
            5,
        )

        screen.blit(
            label,
            (badge.x + 27, badge.y + 7),
        )

    def _draw_camera_menu(
        self,
        screen: pygame.Surface,
        fonts: dict[str, pygame.font.Font],
    ) -> None:
        self.itens_menu.clear()

        if not self.menu_aberto:
            return

        largura = 320
        altura_item = 42
        x = self.botao_camera.x
        y = 76

        altura = max(48, len(self.cameras) * altura_item + 12)

        menu = pygame.Rect(x, y, largura, altura)

        pygame.draw.rect(
            screen,
            PANEL,
            menu,
            border_radius=10,
        )

        pygame.draw.rect(
            screen,
            PANEL_BORDER,
            menu,
            width=1,
            border_radius=10,
        )

        if not self.cameras:
            texto = self._text(
                fonts["small"],
                "Nenhuma câmera encontrada",
                MUTED,
            )
            screen.blit(texto, (x + 12, y + 16))
            return

        for indice, camera in enumerate(self.cameras):
            item = pygame.Rect(
                x + 6,
                y + 6 + indice * altura_item,
                largura - 12,
                altura_item,
            )

            selecionada = camera["caminho"] == self.device

            if selecionada:
                cor = (35, 65, 59)
            else:
                cor = PANEL

            pygame.draw.rect(
                screen,
                cor,
                item,
                border_radius=7,
            )

            texto = self._text(
                fonts["small"],
                camera["nome"],
                ACCENT if selecionada else TEXT,
            )

            screen.blit(
                texto,
                (item.x + 10, item.y + 12),
            )

            if selecionada:
                check = self._text(
                    fonts["small"],
                    "✓",
                    ACCENT,
                )
                screen.blit(
                    check,
                    (item.right - 24, item.y + 11),
                )

            self.itens_menu.append(
                (item, camera["caminho"])
            )

    def _handle_mouse(self, position: tuple[int, int]) -> None:
        if not self.menu_aberto:
            if self.botao_camera.collidepoint(position):
                self.menu_aberto = True
            return

        for item, dispositivo in self.itens_menu:
            if item.collidepoint(position):
                self._trocar_camera(dispositivo)
                return

        self.menu_aberto = False

    def _preview_area(self, screen: pygame.Surface) -> pygame.Rect:
        width, height = screen.get_size()
        return pygame.Rect(24, 88, width - 48, height - 208)

    def _draw_preview(
        self,
        screen: pygame.Surface,
        image: np.ndarray,
        fonts: dict[str, pygame.font.Font],
    ) -> None:
        area = self._preview_area(screen)

        pygame.draw.rect(
            screen,
            PANEL,
            area,
            border_radius=14,
        )

        pygame.draw.rect(
            screen,
            PANEL_BORDER,
            area,
            width=1,
            border_radius=14,
        )

        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

        source = pygame.image.frombuffer(
            rgb.tobytes(),
            (rgb.shape[1], rgb.shape[0]),
            "RGB",
        )

        scale = min(
            area.width / rgb.shape[1],
            area.height / rgb.shape[0],
        )

        target = pygame.transform.smoothscale(
            source,
            (
                int(rgb.shape[1] * scale),
                int(rgb.shape[0] * scale),
            ),
        )

        screen.blit(
            target,
            target.get_rect(center=area.center),
        )

        if self.frozen:
            label = self._text(fonts["small"], "PAUSADO", TEXT)

            badge = pygame.Rect(
                area.x + 16,
                area.y + 16,
                label.get_width() + 26,
                28,
            )

            pygame.draw.rect(
                screen,
                (78, 65, 33),
                badge,
                border_radius=14,
            )

            screen.blit(
                label,
                (badge.x + 13, badge.y + 6),
            )

    def _draw_empty_preview(
        self,
        screen: pygame.Surface,
        fonts: dict[str, pygame.font.Font],
    ) -> None:
        area = self._preview_area(screen)

        pygame.draw.rect(
            screen,
            PANEL,
            area,
            border_radius=14,
        )

        pygame.draw.rect(
            screen,
            PANEL_BORDER,
            area,
            width=1,
            border_radius=14,
        )

        mensagem = (
            "Erro ao conectar à câmera"
            if self.camera.error
            else "Conectando à webcam…"
        )

        texto = self._text(fonts["body"], mensagem, MUTED)

        screen.blit(
            texto,
            texto.get_rect(center=area.center),
        )

    def _draw_footer(
        self,
        screen: pygame.Surface,
        fonts: dict[str, pygame.font.Font],
    ) -> None:
        width, height = screen.get_size()

        pygame.draw.rect(
            screen,
            PANEL,
            (0, height - 100, width, 100),
        )

        pygame.draw.line(
            screen,
            PANEL_BORDER,
            (0, height - 100),
            (width, height - 100),
        )

        hints = (
            "[S] Foto    [R] Gravar    [M] Espelho    "
            "[F] Congelar    [Q] Sair"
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
            message = self._text(
                fonts["small"],
                self.message,
                ACCENT,
            )

            screen.blit(
                message,
                (width - message.get_width() - 24, height - 45),
            )

    def run(self) -> None:
        pygame.init()

        pygame.display.set_caption("LumaCam")

        screen = pygame.display.set_mode(
            (self.width, self.height),
            pygame.RESIZABLE,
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
                    if self.frozen
                    else self.camera.latest()
                )

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False

                    elif event.type == pygame.KEYDOWN:
                        running = self._handle_key(
                            event.key,
                            frame,
                        )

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

                # Desenha o menu por cima do restante da interface.
                self._draw_camera_menu(screen, fonts)

                pygame.display.flip()
                clock.tick(60)

        finally:
            if self.recorder:
                self.recorder.close()

            self.camera.close()
            pygame.quit()

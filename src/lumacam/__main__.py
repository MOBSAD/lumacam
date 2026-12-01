from __future__ import annotations

import argparse
import os


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Preview de webcam V4L2 leve para Wayland")
    parser.add_argument("--device", default="/dev/video0", help="dispositivo V4L2 (padrão: /dev/video0)")
    parser.add_argument("--width", type=int, default=1280, help="largura solicitada (padrão: 1280)")
    parser.add_argument("--height", type=int, default=720, help="altura solicitada (padrão: 720)")
    parser.add_argument("--fps", type=int, default=30, help="FPS solicitado (padrão: 30)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("SDL_VIDEODRIVER", "wayland")
    from .app import LumaCamApp

    LumaCamApp(args.device, args.width, args.height, args.fps).run()


if __name__ == "__main__":
    main()

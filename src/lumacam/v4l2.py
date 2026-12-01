"""Controles V4L2 opcionais: uma webcam pode não expor todos eles."""
from __future__ import annotations
import subprocess

def adjust(device: str, control: str, delta: int) -> str:
    result = subprocess.run(["v4l2-ctl", "-d", device, "--get-ctrl", control], text=True, capture_output=True)
    if result.returncode != 0 or ":" not in result.stdout: return f"{control}: indisponível"
    try: current = int(result.stdout.split(":", 1)[1].strip())
    except ValueError: return f"{control}: indisponível"
    value = current + delta
    result = subprocess.run(["v4l2-ctl", "-d", device, "--set-ctrl", f"{control}={value}"], text=True, capture_output=True)
    return f"{control}: {value}" if result.returncode == 0 else f"{control}: indisponível"

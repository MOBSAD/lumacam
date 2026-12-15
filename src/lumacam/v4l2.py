
"""Descoberta dinâmica de capacidades e controles V4L2."""

from __future__ import annotations

import re
import subprocess
from typing import Any


def _executar(device: str, argumento: str) -> str:
    try:
        resultado = subprocess.run(
            ["v4l2-ctl", "-d", device, argumento],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as erro:
        raise RuntimeError(f"Falha ao consultar {device}: {erro}") from erro

    if resultado.returncode != 0:
        raise RuntimeError(
            resultado.stderr.strip() or
            f"v4l2-ctl falhou ao consultar {device}"
        )

    return resultado.stdout


def _parse_formats(output: str) -> list[dict[str, Any]]:
    formats: list[dict[str, Any]] = []
    current_format = None
    current_size = None

    for line in output.splitlines():
        format_match = re.search(
            r"\[\d+\]:\s+'([^']+)'\s+\((.*?)\)",
            line,
        )

        if format_match:
            current_format = {
                "fourcc": format_match.group(1).strip(),
                "description": format_match.group(2).strip(),
                "sizes": [],
            }
            formats.append(current_format)
            current_size = None
            continue

        size_match = re.search(
            r"Size:\s+(Discrete|Stepwise|Continuous)\s+(\d+)x(\d+)",
            line,
        )

        if size_match and current_format:
            current_size = {
                "type": size_match.group(1).lower(),
                "width": int(size_match.group(2)),
                "height": int(size_match.group(3)),
                "intervals": [],
            }
            current_format["sizes"].append(current_size)
            continue

        interval_match = re.search(
            r"Interval:\s+(Discrete|Stepwise|Continuous)\s+"
            r"([\d.]+)s(?:\s+\(([\d.]+)\s+fps\))?",
            line,
        )

        if interval_match and current_size:
            seconds = float(interval_match.group(2))
            fps = (
                float(interval_match.group(3))
                if interval_match.group(3)
                else round(1 / seconds, 2) if seconds else 0
            )

            current_size["intervals"].append({
                "type": interval_match.group(1).lower(),
                "seconds": seconds,
                "fps": fps,
            })

    return formats


def _parse_controls(output: str) -> list[dict[str, Any]]:
    controls = []

    for line in output.splitlines():
        match = re.match(
            r"\s*([a-zA-Z0-9_]+)\s+"
            r"(0x[0-9a-fA-F]+)\s+\(([^)]+)\)\s*:\s*(.*)",
            line,
        )

        if not match:
            continue

        name, control_id, control_type, details = match.groups()

        def number(key: str):
            found = re.search(
                rf"(?:^|\s){key}=(-?\d+)",
                details,
            )
            return int(found.group(1)) if found else None

        controls.append({
            "name": name,
            "id": control_id,
            "type": control_type,
            "minimum": number("min"),
            "maximum": number("max"),
            "step": number("step"),
            "default": number("default"),
            "value": number("value"),
            "inactive": "inactive" in details,
            "read_only": "read-only" in details,
            "details": details,
        })

    return controls


def discover(device: str) -> dict[str, Any]:
    """Retorna formatos, resoluções, FPS e controles anunciados."""

    formats_output = _executar(device, "--list-formats-ext")

    try:
        controls_output = _executar(device, "--list-ctrls")
    except RuntimeError:
        controls_output = ""

    return {
        "device": device,
        "formats": _parse_formats(formats_output),
        "controls": _parse_controls(controls_output),
    }


def set_control(device: str, control: str, value: int) -> str:
    """Aplica um controle respeitando os limites informados pelo driver."""

    info = discover(device)

    item = next(
        (
            control_item
            for control_item in info["controls"]
            if control_item["name"] == control
        ),
        None,
    )

    if not item:
        raise ValueError(f"Controle não disponível: {control}")

    if item["read_only"] or item["inactive"]:
        raise ValueError(f"Controle indisponível: {control}")

    minimum = item["minimum"]
    maximum = item["maximum"]
    step = item["step"] or 1

    if minimum is not None:
        value = max(minimum, value)

    if maximum is not None:
        value = min(maximum, value)

    if minimum is not None:
        value = minimum + round((value - minimum) / step) * step

    _executar(device, f"--set-ctrl={control}={value}")

    return f"{control}: {value}"


def adjust(device: str, control: str, delta: int) -> str:
    """Ajusta um controle relativamente ao valor atual."""

    info = discover(device)

    item = next(
        (
            control_item
            for control_item in info["controls"]
            if control_item["name"] == control
        ),
        None,
    )

    if not item or item["value"] is None:
        raise ValueError(f"Controle indisponível: {control}")

    return set_control(
        device,
        control,
        item["value"] + delta,
    )

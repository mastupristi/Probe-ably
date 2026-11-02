"""Build and verify FT2232H EEPROM images with ftdi_eeprom, without a device.

ftdi_eeprom always opens a device, so it runs against the fake FT2232H
(tools/fake_ftdi), which answers EEPROM reads like a blank 93C56. Each image is
then read back through the fake and the decoded fields are compared with the
configuration. Nothing is flashed.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import fake_ftdi

TEMPLATE = Path(__file__).resolve().parent / "probe-ably.conf"
SERIAL_PREFIX = "PA"
SERIAL_DIGITS = 6
IMAGE_BYTES = 256  # 93C56 layout chosen by libftdi for eeprom_type=0x56
_TIMEOUT_S = 60


class ImageError(Exception):
    """An image could not be built, or it does not decode to the configuration."""


@dataclass(frozen=True, slots=True)
class BoardImage:
    serial: str
    config: Path
    image: Path


def serial_number(index: int) -> str:
    if not 0 < index < 10**SERIAL_DIGITS:
        raise ImageError(f"board number {index} outside 1..{10**SERIAL_DIGITS - 1}")
    return f"{SERIAL_PREFIX}{index:0{SERIAL_DIGITS}d}"


def board_config(template: str, serial: str, filename: str) -> str:
    """The template with this board's serial and output file name."""
    text = _replace_setting(template, "serial", f'"{serial}"')
    return _replace_setting(text, "filename", f'"{filename}"')


def build(indices: range, out_dir: Path) -> list[BoardImage]:
    template = TEMPLATE.read_text(encoding="utf-8")
    expected = _settings(template)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    with fake_ftdi.library() as library:
        for index in indices:
            serial = serial_number(index)
            config = out_dir / f"probe-ably_{serial}.conf"
            image = out_dir / f"probe-ably_{serial}.bin"
            config.write_text(board_config(template, serial, image.name), encoding="utf-8")
            _ftdi_eeprom(library, ["--build-eeprom", config.name], cwd=out_dir)
            verify(library, image, {**expected, "serial": serial})
            results.append(BoardImage(serial, config, image))
    return results


def verify(library: Path, image: Path, expected: dict[str, str]) -> None:
    """Read the image back through the fake FT2232H and compare the decoded fields."""
    size = image.stat().st_size
    if size != IMAGE_BYTES:
        raise ImageError(f"{image.name}: {size} bytes, expected {IMAGE_BYTES} (93C56 layout)")
    with tempfile.TemporaryDirectory(prefix="eeprom_readback_") as tmp:
        readback = Path(tmp) / "readback.conf"
        readback.write_text(
            f"vendor_id={expected['vendor_id']}\nproduct_id={expected['product_id']}\n"
            'filename="readback.bin"\n',
            encoding="utf-8",
        )
        output = _ftdi_eeprom(
            library, ["--read-eeprom", "--verbose", readback.name], cwd=Path(tmp), eeprom=image
        )
    mismatches = check_decoded(parse_decoded(output), expected)
    if mismatches:
        raise ImageError(f"{image.name} does not decode as configured: " + "; ".join(mismatches))


def parse_decoded(output: str) -> dict[str, str]:
    """'Key: value' lines and 'Channel X has Mode Y' lines printed by ftdi_eeprom --verbose."""
    fields: dict[str, str] = {}
    for line in output.splitlines():
        channel = re.match(r"Channel (\w) has Mode (.+)$", line.strip())
        if channel:
            fields[f"channel {channel.group(1)}"] = channel.group(2).strip()
        elif ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    return fields


def check_decoded(fields: dict[str, str], expected: dict[str, str]) -> list[str]:
    wanted = {
        "VID": f"0x{int(expected['vendor_id'], 0):04x}",
        "PID": f"0x{int(expected['product_id'], 0):04x}",
        "Manufacturer": expected["manufacturer"],
        "Product": expected["product"],
        "Serial": expected["serial"],
        "Bus Powered": f"{expected['max_power']} mA",
        "Attached EEPROM": f"93x{int(expected['eeprom_type'], 0):x}",
        "channel A": expected["cha_type"] + (" VCP" if expected["cha_vcp"] == "true" else ""),
        "channel B": expected["chb_type"] + (" VCP" if expected["chb_vcp"] == "true" else ""),
    }
    problems = [f"{k} is {fields.get(k)!r}, expected {v!r}" for k, v in wanted.items() if fields.get(k) != v]
    if any("mismatch" in v.lower() for v in fields.values()):
        problems.append("checksum mismatch reported")
    return problems


def _settings(config: str) -> dict[str, str]:
    settings = {}
    for line in config.splitlines():
        match = re.match(r'^\s*(\w+)\s*=\s*("([^"]*)"|\S+)', line)
        if match:
            settings[match.group(1)] = match.group(3) if match.group(3) is not None else match.group(2)
    return settings


def _replace_setting(config: str, key: str, value: str) -> str:
    pattern = re.compile(rf"^{key}=.*$", re.MULTILINE)
    if len(pattern.findall(config)) != 1:
        raise ImageError(f"the template must set '{key}' exactly once")
    return pattern.sub(f"{key}={value}", config)


def _ftdi_eeprom(library: Path, args: list[str], *, cwd: Path, eeprom: Path | None = None) -> str:
    env = {**os.environ, "LD_PRELOAD": str(library), "FAKE_FTDI_LOG": os.devnull}
    if eeprom is not None:
        env["FAKE_FTDI_EEPROM"] = str(eeprom)
    try:
        done = subprocess.run(
            ["ftdi_eeprom", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True, timeout=_TIMEOUT_S
        )
    except FileNotFoundError as exc:
        raise ImageError("ftdi_eeprom not found (sudo apt install ftdi-eeprom)") from exc
    except subprocess.CalledProcessError as exc:
        raise ImageError(f"ftdi_eeprom {' '.join(args)} failed: {(exc.stdout + exc.stderr).strip()[-500:]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ImageError(f"ftdi_eeprom did not finish in {_TIMEOUT_S} s") from exc
    return done.stdout + done.stderr

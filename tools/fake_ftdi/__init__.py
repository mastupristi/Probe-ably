"""Build the fake FT2232H (fake_ftdi.c) as a shared library for LD_PRELOAD."""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / "fake_ftdi.c"
LIBUSB_INCLUDE = "/usr/include/libusb-1.0"
_TIMEOUT_S = 60


class FakeFtdiError(Exception):
    """The fake FT2232H could not be built."""


@contextmanager
def library() -> Iterator[Path]:
    """Yield the path of a freshly built libfake_ftdi.so, removed afterwards."""
    with tempfile.TemporaryDirectory(prefix="fake_ftdi_") as tmp:
        out = Path(tmp) / "libfake_ftdi.so"
        command = ["gcc", "-shared", "-fPIC", "-O2", f"-I{LIBUSB_INCLUDE}", "-o", str(out), str(SOURCE)]
        try:
            subprocess.run(command, check=True, capture_output=True, text=True, timeout=_TIMEOUT_S)
        except FileNotFoundError as exc:
            raise FakeFtdiError("gcc not found") from exc
        except subprocess.CalledProcessError as exc:
            raise FakeFtdiError(f"building the fake FT2232H failed: {exc.stderr.strip()}") from exc
        except subprocess.TimeoutExpired as exc:
            raise FakeFtdiError(f"gcc did not finish in {_TIMEOUT_S} s") from exc
        yield out

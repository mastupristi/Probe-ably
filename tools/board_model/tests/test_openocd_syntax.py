"""OpenOCD itself must accept the cfg: the model parses only the commands it needs."""

from __future__ import annotations

import shutil
import subprocess

import pytest

from board_model.cli import DEFAULT_CFG

_TIMEOUT_S = 30


@pytest.mark.parametrize("transport", ["swd", "jtag"])
def test_openocd_accepts_the_cfg(transport: str) -> None:
    if shutil.which("openocd") is None:
        pytest.skip("openocd not installed")
    command = ["openocd", "-f", str(DEFAULT_CFG), "-c", f"transport select {transport}", "-c", "shutdown"]
    done = subprocess.run(command, capture_output=True, text=True, timeout=_TIMEOUT_S)
    assert done.returncode == 0, done.stderr

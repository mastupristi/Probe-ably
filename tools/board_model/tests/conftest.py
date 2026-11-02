from __future__ import annotations

import shutil

import pytest

from board_model.cli import DEFAULT_CFG, DEFAULT_SCHEMATIC
from board_model.kicad import exported_netlist
from board_model.netlist import Netlist, load_kicad_xml


@pytest.fixture(scope="session")
def netlist() -> Netlist:
    """Netlist of the real schematic, exported once on a temporary copy."""
    if shutil.which("kicad-cli") is None:
        pytest.skip("kicad-cli not installed")
    with exported_netlist(DEFAULT_SCHEMATIC) as path:
        return load_kicad_xml(path)


@pytest.fixture(scope="session")
def cfg_text() -> str:
    return DEFAULT_CFG.read_text(encoding="utf-8")

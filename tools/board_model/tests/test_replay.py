"""Replay of the real OpenOCD against the fake FT2232H (tools/fake_ftdi)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from board_model.board import build_board
from board_model.cli import DEFAULT_CFG
from board_model.netlist import Netlist
from board_model.ocd import Gpio, parse_cfg
from board_model.replay import SESSIONS, Recorded, parse_log, prediction_results, record, replay_scenarios
from board_model.scenarios import run
from board_model.simulate import Severity

needs_tools = pytest.mark.skipif(
    shutil.which("gcc") is None or shutil.which("openocd") is None, reason="needs gcc and openocd"
)


def test_parse_log_keeps_bitmode_state_and_drops_repeats() -> None:
    log = "claim 0 0 0\ncontrol 11 0x020b 1\ngpio 0x0048 0x00eb\ngpio 0x0048 0x00eb\nclock 8 data\ngpio 0x0c48 0x0eeb\n"
    assert parse_log(log) == [Gpio(0, 0x0B), Gpio(0x0048, 0x00EB), Gpio(0x0C48, 0x0EEB)]


def test_missing_prediction_fails(cfg_text: str) -> None:
    cfg = parse_cfg(cfg_text)
    empty = [Recorded(s.name, (Gpio(0, 0),)) for s in SESSIONS]
    assert all(r.severity is Severity.FAIL for r in prediction_results(cfg, empty))


def _replay_failures(netlist: Netlist, cfg_path: Path) -> list[str]:
    recordings = record(cfg_path)
    board = build_board(netlist)
    results = [r for s in replay_scenarios(netlist, recordings) for r in run(board, netlist, s)]
    results += prediction_results(parse_cfg(cfg_path.read_text(encoding="utf-8")), recordings)
    return [f"{r.scenario}: {r.message}" for r in results if r.severity is Severity.FAIL]


@needs_tools
def test_real_openocd_states_pass_on_the_real_design(netlist: Netlist) -> None:
    assert _replay_failures(netlist, DEFAULT_CFG) == []


@needs_tools
def test_replay_catches_swdio_write_enabled_at_init(netlist: Netlist, cfg_text: str, tmp_path: Path) -> None:
    broken = tmp_path / "broken.cfg"
    broken.write_text(cfg_text.replace("layout_init 0x0c48 0x0eeb", "layout_init 0x0c08 0x0eeb"), encoding="utf-8")
    assert any("outputs drive the node" in f for f in _replay_failures(netlist, broken))

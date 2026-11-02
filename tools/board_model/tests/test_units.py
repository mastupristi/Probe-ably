"""Unit tests of the building blocks, independent of the schematic."""

from __future__ import annotations

import pytest

from board_model.board import parse_ohm
from board_model.circuit import Logic, Source, Strength, Thresholds, solve
from board_model.netlist import NetlistError
from board_model.ocd import CfgError, Gpio, Level, OcdError, Signal, parse_cfg, set_signal


@pytest.mark.parametrize(
    ("text", "ohm"), [("100", 100.0), ("4k7", 4700.0), ("0R", 0.0), ("100k", 100e3), ("5k1", 5100.0), ("1M", 1e6)]
)
def test_parse_ohm(text: str, ohm: float) -> None:
    assert parse_ohm(text) == ohm


def test_parse_ohm_rejects_garbage() -> None:
    with pytest.raises(NetlistError):
        parse_ohm("10uF")


def test_set_signal_ndata_with_same_oe_switches_direction() -> None:
    """ftdi.c v0.12.0 lines 192-193: oe_mask == data_mask drives the direction bit."""
    nsrst = Signal("nSRST", data_mask=0x20, invert_data=True, oe_mask=0x20)
    gpio = Gpio(output=0, direction=0x20)
    asserted = set_signal(gpio, nsrst, Level.LOW)
    assert (asserted.output & 0x20, asserted.direction & 0x20) == (0x20, 0x20)
    released = set_signal(asserted, nsrst, Level.HI_Z)
    assert released.direction & 0x20 == 0


def test_set_signal_without_oe_cannot_tristate() -> None:
    with pytest.raises(OcdError, match="can't tri-state"):
        set_signal(Gpio(0, 0), Signal("nSRST", data_mask=0x20, invert_data=True), Level.HI_Z)


def test_parse_cfg_reads_init_signals_and_reset_type() -> None:
    cfg = parse_cfg(
        "ftdi layout_init 0x0c48 0x0eeb  # comment\n"
        "ftdi layout_signal SWD_EN -data 0x0080\n"
        "reset_config srst_only srst_push_pull\n"
    )
    assert (cfg.output_init, cfg.direction_init) == (0x0C48, 0x0EEB)
    assert cfg.signals["SWD_EN"] == Signal("SWD_EN", data_mask=0x80)
    assert cfg.srst_type.value == "srst_push_pull"


def test_parse_cfg_requires_layout_init() -> None:
    with pytest.raises(CfgError):
        parse_cfg("ftdi layout_signal SWD_EN -data 0x0080\n")


def test_two_drivers_on_one_node_are_a_conflict() -> None:
    states = solve(
        [Source("a", Strength.DRIVER, 3.3, "U1.1"), Source("b", Strength.DRIVER, 0.0, "U2.1")],
        links=[("a", "b")],
        nets=["a", "b"],
    )
    assert "2 outputs drive the node" in states["a"].conflict


def test_pull_resistors_form_a_divider() -> None:
    states = solve(
        [Source("g", Strength.PULL, 3.3, "Rpu", 40e3), Source("g", Strength.PULL, 0.0, "R29", 4.7e3)],
        links=[],
        nets=["g"],
    )
    assert states["g"].volts == pytest.approx(3.3 * 4.7 / 44.7)


def test_output_into_a_rail_at_another_level_is_a_short() -> None:
    states = solve(
        [Source("GND", Strength.RAIL, 0.0, "GND"), Source("GND", Strength.DRIVER, 1.8, "U5.12")],
        links=[],
        nets=["GND"],
    )
    assert "shorted" in states["GND"].conflict


@pytest.mark.parametrize(("volts", "level"), [(None, Logic.FLOATING), (0.2, Logic.LOW), (1.2, Logic.UNDEFINED), (2.5, Logic.HIGH)])
def test_thresholds_classify(volts: float | None, level: Logic) -> None:
    assert Thresholds(0.8, 2.0).classify(volts) is level

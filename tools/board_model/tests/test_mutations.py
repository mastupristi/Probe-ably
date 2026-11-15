"""The model must pass the real design and fail each deliberately broken variant."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable

import pytest

from board_model.cli import check
from board_model.netlist import Netlist, PinRef, mark_dnp, rewire
from board_model.ocd import parse_cfg
from board_model.scenarios import Result
from board_model.simulate import Severity


def failures(netlist: Netlist, cfg_text: str, severity: Severity = Severity.FAIL) -> list[Result]:
    return [r for r in check(netlist, parse_cfg(cfg_text)) if r.severity is severity]


def test_real_design_has_no_failures(netlist: Netlist, cfg_text: str) -> None:
    assert failures(netlist, cfg_text) == []


POWER = "power budget and USB limits"
# Accepted power warnings (input capacitance of C1 at 5 V, about 100 mA before USB configuration
# like every bus-powered FT2232H, suspend current): anything else must be looked at.
ACCEPTED_POWER_WARNINGS = ("LDO input capacitance", "before USB configuration", "suspend at least")


def test_real_design_has_no_logic_warnings(netlist: Netlist, cfg_text: str) -> None:
    assert [r for r in failures(netlist, cfg_text, Severity.WARN) if r.scenario != POWER] == []


def test_only_accepted_power_warnings(netlist: Netlist, cfg_text: str) -> None:
    warnings = [r.message for r in failures(netlist, cfg_text, Severity.WARN) if r.scenario == POWER]
    assert all(any(a in w for a in ACCEPTED_POWER_WARNINGS) for w in warnings), warnings


def _with_value(n: Netlist, ref: str, value: str) -> Netlist:
    comp = dataclasses.replace(n.components[ref], value=value)
    return dataclasses.replace(n, components={**n.components, ref: comp})


@pytest.mark.parametrize(
    "variant",
    [
        pytest.param(lambda n: mark_dnp(n, "R38"), id="R38 (FT_TDI pull-down) not fitted"),
        pytest.param(lambda n: _with_value(n, "R38", "100k"), id="R38 100k: divider with the FT pull-up"),
    ],
)
def test_weak_or_missing_ft_pull_down_warns(
    netlist: Netlist, cfg_text: str, variant: Callable[[Netlist], Netlist]
) -> None:
    """A disabled channel input left floating or between thresholds is a warning."""
    assert failures(variant(netlist), cfg_text, Severity.WARN)


def _swap_oe_lines(n: Netlist) -> Netlist:
    n = rewire(n, PinRef("U6", "14"), "/NOE_SWD")
    return rewire(n, PinRef("U6", "15"), "/NOE_JTAG")


def _swap_selector_inputs(n: Netlist) -> Netlist:
    n = rewire(n, PinRef("U7", "1"), "/TDO_A")
    return rewire(n, PinRef("U7", "3"), "/SWDIO_RD_A")


NETLIST_MUTATIONS: dict[str, Callable[[Netlist], Netlist]] = {
    "U6 nOE_SWD and nOE_JTAG swapped": _swap_oe_lines,
    "U6 2DIR tied to GND": lambda n: rewire(n, PinRef("U6", "3"), "GND"),
    "U5 1DIR tied to GND": lambda n: rewire(n, PinRef("U5", "2"), "GND"),
    "U7 B1 and B2 swapped": _swap_selector_inputs,
    "R33 (nOE_JTAG pull-up) not fitted": lambda n: mark_dnp(n, "R33"),
    "R29 (Q1 gate pull-down) not fitted": lambda n: mark_dnp(n, "R29"),
    "J3 pin 4 on the TDO net": lambda n: rewire(n, PinRef("J3", "4"), "/T_TDO"),
    "C1 on VBUS at 22 uF (USB allows 10 uF)": lambda n: _with_value(n, "C1", "22uF"),
    "U5 VCCB on +3V3 instead of VTref": lambda n: rewire(n, PinRef("U5", "16"), "+3V3"),
    "U6 VCCB on +3V3 instead of VTref": lambda n: rewire(n, PinRef("U6", "16"), "+3V3"),
    "R36 (nRESET pull-up) to +3V3 instead of VTref": lambda n: rewire(n, PinRef("R36", "1"), "+3V3"),
    "U6 TDI and TMS outputs swapped": lambda n: rewire(  # 2B1 (11) TMS_B, 2B2 (10) TDI_B
        rewire(n, PinRef("U6", "11"), "/TDI_B"), PinRef("U6", "10"), "/TMS_B"
    ),
    # found by the systematic scan (board_model.mutation_scan), 2026-11-04
    "J3 pin 6 (TDO) open": lambda n: rewire(n, PinRef("J3", "6"), "/__open"),
    "U6 2DIR on FT_TMS, 2A1 on +3V3 (conflict only with TMS low)": lambda n: rewire(  # FT_TMS on 2A1 (6)
        rewire(n, PinRef("U6", "3"), "/FT_TMS"), PinRef("U6", "6"), "+3V3"
    ),
    "U6 VCCA on FT_TMS": lambda n: rewire(rewire(n, PinRef("U6", "1"), "/FT_TMS"), PinRef("U6", "6"), "+3V3"),
    "FT2232H VCCIO pin 20 on GND": lambda n: rewire(n, PinRef("U4", "20"), "GND"),
    "FT2232H D+ and D- swapped": lambda n: rewire(rewire(n, PinRef("U4", "7"), "/USB_D+"), PinRef("U4", "8"), "/USB_D-"),
    "FT2232H REF resistor 1k2": lambda n: _with_value(n, "R9", "1k2"),
    "EEPROM DI and CLK swapped": lambda n: rewire(rewire(n, PinRef("U3", "3"), "/EECLK"), PinRef("U3", "4"), "/EEDATA"),
    "USB-C CC2 without Rd": lambda n: mark_dnp(n, "R2"),
    "J2 VTref and GND swapped": lambda n: rewire(rewire(n, PinRef("J2", "1"), "GND"), PinRef("J2", "3"), "/T_VTREF"),
    "T_TCK without ESD channel": lambda n: rewire(n, PinRef("U8", "2"), "GND"),  # T_TCK on U8 pin 2
    "U8 flow-through pin 9 on T_TDO instead of T_TCK": lambda n: rewire(n, PinRef("U8", "9"), "/T_TDO"),
    # B-side bias resistors: pull-ups to VTref on TMS/SWDIO and TDI, pull-down on TCK
    "R23 (SWDIO/TMS bias) back to GND": lambda n: rewire(n, PinRef("R23", "2"), "GND"),
    "R25 (TDI bias) back to GND": lambda n: rewire(n, PinRef("R25", "2"), "GND"),
    "R25 (TDI bias) to +3V3 instead of VTref": lambda n: rewire(n, PinRef("R25", "2"), "+3V3"),
    "R21 (TCK pull-down) to VTref": lambda n: rewire(n, PinRef("R21", "2"), "/VTREF"),
    # Target sense
    "Q2 emitter on +3V3": lambda n: rewire(n, PinRef("Q2", "2"), "+3V3"),
    "R41 (sense base) from +3V3 instead of VTref": lambda n: rewire(n, PinRef("R41", "1"), "+3V3"),
    "R42 (sense threshold) not fitted": lambda n: mark_dnp(n, "R42"),
    "R43 (sense pull-up) not fitted": lambda n: mark_dnp(n, "R43"),
    "Q2 collector off ACBUS6": lambda n: rewire(n, PinRef("Q2", "3"), "/__open"),
    # SWO on channel B (R11, R12)
    "R12 (TDO_A pull-down) back to 100k with R11 fitted": lambda n: _with_value(n, "R12", "100k"),
    "R11 0R: no limit against BDBUS1 as an output": lambda n: _with_value(n, "R11", "0R"),
    # found by the systematic scan, 2026-11-10
    "Q2 base directly on VTref": lambda n: rewire(n, PinRef("Q2", "1"), "/VTREF"),
    "R41 470k: no drive at VTref 1.65 V": lambda n: _with_value(n, "R41", "470k"),
    "R41 4k7: VTref load": lambda n: _with_value(n, "R41", "4k7"),
    "R42 10k: threshold above VTref": lambda n: _with_value(n, "R42", "10k"),
    # VTREF LED on the sense collector
    "R44 (VTREF LED) 1k: Q2 cannot sink the LED": lambda n: _with_value(n, "R44", "1k"),
    "D5 (VTREF LED) anode resistor to GND": lambda n: rewire(n, PinRef("R44", "1"), "GND"),
}

CFG_MUTATIONS: dict[str, tuple[str, str]] = {
    "ADBUS2 (TDO) set as output in layout_init": ("layout_init 0x2c48 0x2eeb", "layout_init 0x2c48 0x2eef"),
    "SWDIO write enabled in layout_init": ("layout_init 0x2c48 0x2eeb", "layout_init 0x2c08 0x2eeb"),
    "nSRST without -oe": ("nSRST -ndata 0x0020 -oe 0x0020", "nSRST -ndata 0x0020"),
    "SWD_EN with inverted polarity": ("SWD_EN -data 0x0080", "SWD_EN -ndata 0x0080"),
    "LED_USER1 on the activity LED pin": ("LED_USER1 -ndata 0x0400", "LED_USER1 -ndata 0x0800"),
    "LED_USER2 on ACBUS4, not connected": ("LED_USER2 -ndata 0x2000", "LED_USER2 -ndata 0x1000"),
    "nSRST on ADBUS4": ("nSRST -ndata 0x0020 -oe 0x0020", "nSRST -ndata 0x0010 -oe 0x0010"),
    "adapter speed 15 MHz, beyond the timing budget": ("adapter speed 5000", "adapter speed 15000"),
    "LED mask also on ADBUS5 (reset with every blink)": ("LED -ndata 0x0800", "LED -ndata 0x0820"),
    "SWDIO_OE mask also on TMS": ("SWDIO_OE -ndata 0x0040", "SWDIO_OE -ndata 0x0048"),
    "TCK starts high (AN_129: low)": ("layout_init 0x2c48 0x2eeb", "layout_init 0x2c49 0x2eeb"),
    "TGT_PRESENT on ACBUS7, not the sense pin": ("TGT_PRESENT -ninput 0x4000", "TGT_PRESENT -ninput 0x8000"),
    "TGT_PRESENT not inverted": ("TGT_PRESENT -ninput 0x4000", "TGT_PRESENT -input 0x4000"),
    "ACBUS6 (sense) set as output in layout_init": ("layout_init 0x2c48 0x2eeb", "layout_init 0x2c48 0x6eeb"),
    "TGT_PRESENT missing": ("ftdi layout_signal TGT_PRESENT -ninput 0x4000", ""),
}


@pytest.mark.parametrize("name", NETLIST_MUTATIONS)
def test_netlist_mutation_is_caught(netlist: Netlist, cfg_text: str, name: str) -> None:
    assert failures(NETLIST_MUTATIONS[name](netlist), cfg_text), name


def test_series_resistors_enter_the_timing_budget(netlist: Netlist, cfg_text: str) -> None:
    """1 k in series instead of 100 ohm, at 6 MHz: within budget (6.7 MHz) only with 100 ohm (5.9 MHz)."""
    fast = cfg_text.replace("adapter speed 5000", "adapter speed 6000")
    assert not failures(netlist, fast)
    slow = netlist
    for ref in ("R15", "R16", "R17", "R18", "R19", "R20"):
        slow = _with_value(slow, ref, "1k")
    assert failures(slow, fast)


@pytest.mark.parametrize("name", CFG_MUTATIONS)
def test_cfg_mutation_is_caught(netlist: Netlist, cfg_text: str, name: str) -> None:
    old, new = CFG_MUTATIONS[name]
    assert old in cfg_text, f"mutation {name!r} no longer matches the cfg"
    assert failures(netlist, cfg_text.replace(old, new)), name

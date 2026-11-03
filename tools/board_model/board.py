"""Which nets each modelled part touches, read from the netlist.

Pin numbers come from the manufacturers' datasheets; the part names are the
KiCad libsource names in the netlist. Parts not listed here (connectors, LEDs,
capacitors, ESD arrays, LDO, EEPROM) are passive for this model.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from board_model.netlist import Netlist, NetlistError, PinRef

FT2232H_PART = "FT2232HL"
TRANSCEIVER_PART = "SN74AVC4T245PW"
SWITCH_PART = "74LVC1G3157"
NMOS_PART = "BSS138"

# TI SN74AVC4T245 datasheet (SCES576), Table 4-1
_AVC_VCCA, _AVC_VCCB = "1", "16"
_AVC_HALVES = {
    1: {"dir": "2", "oe": "15", "a": ("4", "5"), "b": ("13", "12")},
    2: {"dir": "3", "oe": "14", "a": ("6", "7"), "b": ("11", "10")},
}
# TI SN74LVC1G3157 datasheet (SCES424), Table 4-1, DBV package
_SWITCH_PINS = {"b2": "1", "b1": "3", "a": "4", "vcc": "5", "s": "6"}
# BSS138 page 1, same for hongjiacheng (LCSC C7420339) and onsemi (BSS138/D)
_NMOS_PINS = {"gate": "1", "source": "2", "drain": "3"}

_FT_GPIO = re.compile(r"^A([DC])BUS([0-7])(?:_|$)")
_VALUE = re.compile(r"^(\d+)([RKM]?)(\d*)$", re.IGNORECASE)
_MULTIPLIER = {"": 1.0, "R": 1.0, "K": 1e3, "M": 1e6}


@dataclass(frozen=True, slots=True)
class TransceiverHalf:
    """One 2-bit section of a 74AVC4T245: shared DIR and OE, A side on VCCA, B on VCCB."""

    name: str  # "U5/1"
    ref: str
    vcca: str
    vccb: str
    dir: str
    oe: str
    a: tuple[str, str]
    b: tuple[str, str]
    a_pins: tuple[str, str]
    b_pins: tuple[str, str]


@dataclass(frozen=True, slots=True)
class Switch:
    ref: str
    a: str
    b1: str
    b2: str
    s: str
    vcc: str


@dataclass(frozen=True, slots=True)
class Nmos:
    ref: str
    gate: str
    source: str
    drain: str


@dataclass(frozen=True, slots=True)
class Resistor:
    ref: str
    net_a: str
    net_b: str
    ohm: float


@dataclass(frozen=True, slots=True)
class Board:
    ft_ref: str
    ft_gpio: Mapping[int, str]  # GPIO bit (ADBUS0 = 0 ... ACBUS7 = 15) -> net
    halves: tuple[TransceiverHalf, ...]
    switches: tuple[Switch, ...]
    nmos: tuple[Nmos, ...]
    resistors: tuple[Resistor, ...]
    nets: frozenset[str]


def build_board(netlist: Netlist) -> Board:
    ft_refs = netlist.refs_with_part(FT2232H_PART)
    if len(ft_refs) != 1:
        raise NetlistError(f"expected one {FT2232H_PART}, found {ft_refs}")
    return Board(
        ft_ref=ft_refs[0],
        ft_gpio=_ft_gpio(netlist, ft_refs[0]),
        halves=tuple(h for ref in netlist.refs_with_part(TRANSCEIVER_PART) for h in _halves(netlist, ref)),
        switches=tuple(_switch(netlist, ref) for ref in netlist.refs_with_part(SWITCH_PART)),
        nmos=tuple(_nmos(netlist, ref) for ref in netlist.refs_with_part(NMOS_PART)),
        resistors=tuple(_resistors(netlist)),
        nets=frozenset(netlist.pin_net.values()),
    )


def gpio_name(bit: int) -> str:
    return f"{'ADBUS' if bit < 8 else 'ACBUS'}{bit % 8}"


def parse_ohm(value: str) -> float:
    """KiCad resistor value ('100', '4k7', '0R', '100k') -> ohm."""
    match = _VALUE.match(value.strip())
    if match is None:
        raise NetlistError(f"resistor value {value!r} not understood")
    whole, unit, fraction = match.groups()
    number = float(f"{whole}.{fraction}" if fraction else whole)
    return number * _MULTIPLIER[unit.upper()]


def _ft_gpio(netlist: Netlist, ref: str) -> dict[int, str]:
    gpio: dict[int, str] = {}
    for pin, net in netlist.pins_of(ref).items():
        match = _FT_GPIO.match(netlist.pin_function.get(PinRef(ref, pin), ""))
        if match and not net.startswith("unconnected"):
            port, index = match.groups()
            gpio[int(index) + (8 if port == "C" else 0)] = net
    return gpio


def _halves(netlist: Netlist, ref: str) -> list[TransceiverHalf]:
    def net(pin: str) -> str:
        return netlist.net_of(ref, pin)

    return [
        TransceiverHalf(
            name=f"{ref}/{half}",
            ref=ref,
            vcca=net(_AVC_VCCA),
            vccb=net(_AVC_VCCB),
            dir=net(pins["dir"]),
            oe=net(pins["oe"]),
            a=(net(pins["a"][0]), net(pins["a"][1])),
            b=(net(pins["b"][0]), net(pins["b"][1])),
            a_pins=pins["a"],
            b_pins=pins["b"],
        )
        for half, pins in _AVC_HALVES.items()
    ]


def _switch(netlist: Netlist, ref: str) -> Switch:
    return Switch(ref, **{role: netlist.net_of(ref, pin) for role, pin in _SWITCH_PINS.items()})


def _nmos(netlist: Netlist, ref: str) -> Nmos:
    return Nmos(ref, **{role: netlist.net_of(ref, pin) for role, pin in _NMOS_PINS.items()})


def _resistors(netlist: Netlist) -> list[Resistor]:
    resistors = []
    for ref, comp in sorted(netlist.components.items()):
        if not ref.startswith("R") or comp.dnp:
            continue
        pins = netlist.pins_of(ref)
        resistors.append(Resistor(ref, pins["1"], pins["2"], parse_ohm(comp.value)))
    return resistors

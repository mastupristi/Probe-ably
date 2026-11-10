"""The part of the OpenOCD 0.12.0 ftdi driver that decides the GPIO pin states.

Mirrors src/jtag/drivers/ftdi.c at tag v0.12.0; each function names the code it
follows. Only the commands used by tools/openocd/probe-ably.cfg are parsed.
"""

from __future__ import annotations

import dataclasses
import shlex
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum


class CfgError(Exception):
    """The cfg file cannot be understood by this model."""


class OcdError(Exception):
    """OpenOCD itself would report an error here (same message where possible)."""


class SrstType(Enum):
    PUSH_PULL = "srst_push_pull"
    OPEN_DRAIN = "srst_open_drain"  # OpenOCD default (manual, 9.3 reset_config)


class Level(Enum):
    LOW = "0"
    HIGH = "1"
    HI_Z = "z"


@dataclass(frozen=True, slots=True)
class Signal:
    name: str
    data_mask: int = 0
    invert_data: bool = False
    oe_mask: int = 0
    invert_oe: bool = False
    input_mask: int = 0
    invert_input: bool = False


@dataclass(frozen=True, slots=True)
class AdapterConfig:
    output_init: int
    direction_init: int
    signals: Mapping[str, Signal]
    srst_type: SrstType
    speed_khz: int | None = None


@dataclass(frozen=True, slots=True)
class Gpio:
    """Channel A GPIO registers: bit n of the low byte is ADBUSn, of the high byte ACBUSn."""

    output: int
    direction: int

    def with_output_bit(self, bit: int, high: bool) -> Gpio:
        mask = 1 << bit
        return Gpio(self.output | mask if high else self.output & ~mask, self.direction)


_DATA_OPTIONS = {"-data": False, "-ndata": True}
_OE_OPTIONS = {"-oe": False, "-noe": True}
_INPUT_OPTIONS = {"-input": False, "-ninput": True}


def parse_cfg(text: str) -> AdapterConfig:
    init: tuple[int, int] | None = None
    signals: dict[str, Signal] = {}
    srst_type = SrstType.OPEN_DRAIN
    speed_khz: int | None = None
    for line_no, line in enumerate(text.splitlines(), start=1):
        words = shlex.split(line, comments=True)
        if words[:2] == ["ftdi", "layout_init"]:
            init = (_number(words, 2, line_no), _number(words, 3, line_no))
        elif words[:2] == ["ftdi", "layout_signal"]:
            signal = _signal(words[2:], line_no)
            signals[signal.name] = signal
        elif words[:2] == ["adapter", "speed"]:
            speed_khz = _number(words, 2, line_no)
        elif words[:1] == ["reset_config"]:
            for srst in SrstType:
                if srst.value in words:
                    srst_type = srst
    if init is None:
        raise CfgError("no 'ftdi layout_init' in the cfg")
    return AdapterConfig(init[0], init[1], signals, srst_type, speed_khz)


def with_srst_type(cfg: AdapterConfig, srst_type: SrstType) -> AdapterConfig:
    """As if a target cfg ran 'reset_config <srst_type>' after the interface cfg."""
    return dataclasses.replace(cfg, srst_type=srst_type)


def set_signal(gpio: Gpio, signal: Signal, level: Level) -> Gpio:
    """ftdi_set_signal(), ftdi.c v0.12.0 lines 152-197."""
    if signal.data_mask == 0 and signal.oe_mask == 0:
        raise OcdError(f"interface doesn't provide signal '{signal.name}'")
    if level is Level.HIGH and signal.data_mask == 0:
        raise OcdError(f"interface can't drive '{signal.name}' high")
    if level is Level.HI_Z and signal.oe_mask == 0:
        raise OcdError(f"interface can't tri-state '{signal.name}'")
    data = signal.invert_data if level is not Level.HIGH else not signal.invert_data
    oe = signal.invert_oe if level is Level.HI_Z else not signal.invert_oe
    output = _apply(gpio.output, signal.data_mask, data)
    direction = gpio.direction
    if signal.oe_mask == signal.data_mask:
        direction = _apply(direction, signal.oe_mask, oe)
    else:
        output = _apply(output, signal.oe_mask, oe)
    return Gpio(output, direction)


def set_named(gpio: Gpio, cfg: AdapterConfig, name: str, level: Level) -> Gpio:
    """'ftdi set_signal <name> <level>' and the driver's own use of named signals."""
    return set_signal(gpio, _find(cfg, name), level)


def initial_gpio(cfg: AdapterConfig, *, swd: bool) -> Gpio:
    """GPIO after ftdi_initialize(), ftdi.c v0.12.0 lines 671-686."""
    gpio = Gpio(cfg.output_init, cfg.direction_init)
    if swd:
        swd_en = cfg.signals.get("SWD_EN")
        if swd_en is None:
            raise OcdError("SWD mode is active but SWD_EN signal is not defined")
        if swd_en.data_mask:
            gpio = set_signal(gpio, swd_en, Level.HIGH)
    return gpio


def reset(gpio: Gpio, cfg: AdapterConfig, *, asserted: bool) -> Gpio:
    """SRST part of ftdi_reset(), ftdi.c v0.12.0 lines 546-557."""
    nsrst = cfg.signals.get("nSRST")
    if nsrst is None:
        raise OcdError("Can't assert SRST: nSRST signal is not defined")
    if asserted:
        return set_signal(gpio, nsrst, Level.LOW)
    released = Level.HIGH if cfg.srst_type is SrstType.PUSH_PULL else Level.HI_Z
    return set_signal(gpio, nsrst, released)


def swdio_enable(gpio: Gpio, cfg: AdapterConfig, *, enable: bool) -> Gpio:
    """ftdi_swd_swdio_en(), ftdi.c v0.12.0 lines 1042-1058."""
    oe = cfg.signals.get("SWDIO_OE")
    if oe is None:
        return gpio
    if oe.data_mask:
        return set_signal(gpio, oe, Level.HIGH if enable else Level.LOW)
    tdi_bit = 0x0002
    if enable:
        return Gpio(gpio.output, gpio.direction | (cfg.direction_init & tdi_bit))
    return Gpio(gpio.output, gpio.direction & ~tdi_bit)


def _apply(register: int, mask: int, high: bool) -> int:
    return register | mask if high else register & ~mask


def _find(cfg: AdapterConfig, name: str) -> Signal:
    try:
        return cfg.signals[name]
    except KeyError:
        raise OcdError(f"signal '{name}' is not defined in the cfg") from None


def _number(words: list[str], index: int, line_no: int) -> int:
    try:
        return int(words[index], 0)
    except (IndexError, ValueError):
        raise CfgError(f"line {line_no}: expected a number in {' '.join(words)!r}") from None


def _signal(words: list[str], line_no: int) -> Signal:
    if not words or len(words) % 2 != 1:
        raise CfgError(f"line {line_no}: malformed layout_signal")
    signal = Signal(words[0])
    for option, value in zip(words[1::2], words[2::2]):
        if option in _DATA_OPTIONS:
            signal = dataclasses.replace(
                signal, data_mask=int(value, 0), invert_data=_DATA_OPTIONS[option]
            )
        elif option in _OE_OPTIONS:
            signal = dataclasses.replace(
                signal, oe_mask=int(value, 0), invert_oe=_OE_OPTIONS[option]
            )
        elif option in _INPUT_OPTIONS:
            signal = dataclasses.replace(
                signal, input_mask=int(value, 0), invert_input=_INPUT_OPTIONS[option]
            )
        else:
            raise CfgError(f"line {line_no}: layout_signal option {option} is not modelled")
    return signal

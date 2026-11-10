"""Probe-ably scenarios: what OpenOCD sets on the pins and what must reach the target.

Expectations are anchored to physical endpoints: FT2232H channel A GPIO bits on
one side, pin numbers of the Arm debug connectors J2 and J3 on the other. Net
names are never used as expectations, so a mislabelled net cannot pass.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from board_model import ocd
from board_model.board import Board, gpio_name
from board_model.circuit import Logic, Thresholds
from board_model.netlist import Netlist
from board_model.ocd import AdapterConfig, Gpio, Level, OcdError, SrstType
from board_model.simulate import Evaluation, FtPin, Severity, Stimulus, evaluate

CONNECTORS = ("J2", "J3")  # in parallel

# MPSSE pins, FT2232H datasheet section 3.1.2
TCK, TDI_DO, TDO_DI, TMS = 0, 1, 2, 3
# User LEDs on ACBUS2 and ACBUS5, activity LED on ACBUS3
LED_USER1_BIT, LED_ACT_BIT, LED_USER2_BIT = 10, 11, 13

# Arm Cortex debug connector pins, same on the 10- and 20-pin headers
SWDIO_TMS, SWCLK_TCK, SWO_TDO, TDI, NRESET = "2", "4", "6", "8", "10"
TARGET_SIGNAL_PINS = (SWDIO_TMS, SWCLK_TCK, SWO_TDO, TDI, NRESET)
TARGET_OVERVOLTAGE_MARGIN_V = 0.3  # typical absolute maximum: VCC + 0.3 V

FT_THRESHOLDS = Thresholds(0.8, 2.0)  # FT2232H Table 5.3, LVTTL
FT_RPU_MIN_OHM = 40e3  # FT2232H Table 5.3, input pull-up, minimum
FT_RPU_TYP_OHM = 75e3  # ... typical; ** pins have it by default
FT_RPU_MAX_OHM = 190e3  # ... maximum
# Unknown internal pull-up on the other inputs: none, or anywhere in the datasheet range
FT_PULLUP_CASES = (None, FT_RPU_MIN_OHM, FT_RPU_TYP_OHM, FT_RPU_MAX_OHM)
TARGET_NRESET_PULLUP_OHM = 40e3  # typical MCU internal pull-up (STM32 RPU)
VTREF_CASES_V = (3.3, 1.8)

# FT2232H channel A in its default UART mode (blank EEPROM), datasheet section 3.1.2.
# bit -> (is output, idle level high); None = "**" pin: input with the 75 kohm pull-up.
_UART_PINS: dict[int, tuple[bool, bool] | None] = {
    0: (True, True),  # TXD
    1: (False, False),  # RXD
    2: (True, True),  # RTS#
    3: (False, False),  # CTS#
    4: (True, True),  # DTR#
    5: (False, False),  # DSR#
    6: (False, False),  # DCD#
    7: (False, False),  # RI#
    8: (True, False),  # TXDEN
    9: None,
    10: None,
    11: (True, True),  # RXLED#
    12: (True, True),  # TXLED#
    13: None,
    14: None,
    15: None,
}


@dataclass(frozen=True, slots=True)
class Result:
    scenario: str
    severity: Severity | None  # None = pass
    message: str


@dataclass(frozen=True, slots=True)
class FtEnd:
    bit: int

    def __str__(self) -> str:
        return gpio_name(self.bit)


@dataclass(frozen=True, slots=True)
class TargetEnd:
    pin: str

    def __str__(self) -> str:
        return f"target pin {self.pin}"


Endpoint = FtEnd | TargetEnd


@dataclass(frozen=True, slots=True)
class Context:
    board: Board
    netlist: Netlist
    stimulus: Stimulus


Check = Callable[[Context], list[str]]  # returns failure messages


@dataclass(frozen=True, slots=True)
class Scenario:
    name: str
    stimulus: Callable[[], Stimulus]  # may raise OcdError
    checks: tuple[Check, ...] = field(default_factory=tuple)


def run(board: Board, netlist: Netlist, scenario: Scenario) -> list[Result]:
    try:
        stimulus = scenario.stimulus()
    except OcdError as exc:
        return [Result(scenario.name, Severity.FAIL, f"OpenOCD would stop: {exc}")]
    evaluation = evaluate(board, stimulus)
    results = [Result(scenario.name, i.severity, i.message) for i in evaluation.issues]
    context = Context(board, netlist, stimulus)
    results += [Result(scenario.name, Severity.FAIL, m) for m in overvoltage(context, evaluation)]
    for check in scenario.checks:
        results += [Result(scenario.name, Severity.FAIL, m) for m in check(context)]
    if not results:
        results.append(Result(scenario.name, None, f"{len(scenario.checks)} checks"))
    return results


def pin_state_scenario(
    netlist: Netlist,
    name: str,
    gpio: Gpio,
    *,
    vtref: float,
    input_pullup_ohm: float | None,
    checks: tuple[Check, ...] = (),
) -> Scenario:
    """Any GPIO state, e.g. one recorded from OpenOCD: the checks that always apply
    (output conflicts, undefined inputs, overvoltage on the target pins) plus `checks`."""
    return Scenario(name, lambda: _stimulus(netlist, vtref, _from_gpio(gpio, input_pullup_ohm)), checks)


def jtag_idle_stimulus(netlist: Netlist, cfg: AdapterConfig, *, vtref: float = 3.3) -> Stimulus:
    """Pins as OpenOCD leaves them after init in JTAG, with a typical target."""
    return _stimulus(netlist, vtref, _from_gpio(ocd.initial_gpio(cfg, swd=False), None))


def all_scenarios(netlist: Netlist, cfg: AdapterConfig) -> list[Scenario]:
    scenarios: list[Scenario] = []
    for vtref in VTREF_CASES_V:
        scenarios += _power_on(netlist, cfg, vtref)
        scenarios += _jtag_and_swd(netlist, cfg, vtref)
        scenarios += _reset(netlist, cfg, vtref)
    scenarios += _leds(netlist, cfg)
    scenarios += _no_target(netlist, cfg)
    return scenarios


# --- scenario groups ------------------------------------------------------------


def _power_on(netlist: Netlist, cfg: AdapterConfig, vtref: float) -> Iterator[Scenario]:
    quiet = (not_driven(SWDIO_TMS), not_driven(SWCLK_TCK), not_driven(TDI), not_driven(NRESET))
    released = _expect(TargetEnd(NRESET), Logic.HIGH)
    # Rest levels from the probe's own bias resistors, no target pull-up assumed:
    # IEEE 1149.1 and SWD want TMS/SWDIO and TDI high and SWCLK low when nobody drives them.
    rest = (
        _expect(TargetEnd(SWDIO_TMS), Logic.HIGH),
        _expect(TargetEnd(TDI), Logic.HIGH),
        _expect(TargetEnd(SWCLK_TCK), Logic.LOW),
    )
    for pullup in FT_PULLUP_CASES:
        tag = _pullup_tag(pullup)
        yield Scenario(
            f"power-on, UART default, {tag}, VTref {vtref} V",
            lambda p=pullup: _stimulus(netlist, vtref, _uart_pins(p)),
            (*quiet, *rest, released),
        )
        yield Scenario(
            f"MPSSE entry, all FT pins inputs, {tag}, VTref {vtref} V",
            lambda p=pullup: _stimulus(netlist, vtref, _all_inputs(p)),
            (*quiet, *rest, released),
        )


def _jtag_and_swd(netlist: Netlist, cfg: AdapterConfig, vtref: float) -> Iterator[Scenario]:
    released = _expect(TargetEnd(NRESET), Logic.HIGH)

    def gpio_stimulus(make_gpio: Callable[[], Gpio]) -> Callable[[], Stimulus]:
        return lambda: _stimulus(netlist, vtref, _from_gpio(make_gpio(), None))

    yield Scenario(
        f"JTAG, VTref {vtref} V",
        gpio_stimulus(lambda: ocd.initial_gpio(cfg, swd=False)),
        (
            follows(FtEnd(TCK), TargetEnd(SWCLK_TCK)),
            follows(FtEnd(TDI_DO), TargetEnd(TDI)),
            follows(FtEnd(TMS), TargetEnd(SWDIO_TMS)),
            follows(TargetEnd(SWO_TDO), FtEnd(TDO_DI)),
            released,
        ),
    )
    init = ocd.initial_gpio
    yield Scenario(
        f"SWD write, VTref {vtref} V",
        gpio_stimulus(lambda: ocd.swdio_enable(init(cfg, swd=True), cfg, enable=True)),
        (
            follows(FtEnd(TCK), TargetEnd(SWCLK_TCK)),
            follows(FtEnd(TDI_DO), TargetEnd(SWDIO_TMS)),
            not_driven(TDI),
            released,
        ),
    )
    yield Scenario(
        f"SWD read, VTref {vtref} V",
        gpio_stimulus(lambda: ocd.swdio_enable(init(cfg, swd=True), cfg, enable=False)),
        (
            follows(FtEnd(TCK), TargetEnd(SWCLK_TCK)),
            follows(TargetEnd(SWDIO_TMS), FtEnd(TDO_DI)),
            not_driven(SWDIO_TMS),
            not_driven(TDI),
            released,
        ),
    )


def _reset(netlist: Netlist, cfg: AdapterConfig, vtref: float) -> Iterator[Scenario]:
    for srst in SrstType:
        variant = ocd.with_srst_type(cfg, srst)

        def gpio(asserted: bool, c: AdapterConfig = variant) -> Gpio:
            return ocd.reset(ocd.initial_gpio(c, swd=False), c, asserted=asserted)

        yield Scenario(
            f"reset asserted, {srst.value}, VTref {vtref} V",
            lambda g=gpio: _stimulus(netlist, vtref, _from_gpio(g(True), None)),
            (_expect(TargetEnd(NRESET), Logic.LOW),),
        )
        for pullup in (None, FT_RPU_MIN_OHM):
            for target_pullup in (TARGET_NRESET_PULLUP_OHM, None):
                tag = _pullup_tag(pullup)
                tag += ", target pull-up" if target_pullup else ", no target pull-up"
                yield Scenario(
                    f"reset released, {srst.value}, {tag}, VTref {vtref} V",
                    lambda g=gpio, p=pullup, t=target_pullup: _stimulus(
                        netlist, vtref, _from_gpio(g(False), p), nreset_pullup_ohm=t
                    ),
                    (_expect(TargetEnd(NRESET), Logic.HIGH),),
                )


def _leds(netlist: Netlist, cfg: AdapterConfig) -> Iterator[Scenario]:
    for signal, bit in (("LED_USER1", LED_USER1_BIT), ("LED_USER2", LED_USER2_BIT), ("LED", LED_ACT_BIT)):
        for on in (True, False):
            level = Level.HIGH if on else Level.LOW

            def gpio(s: str = signal, lv: Level = level) -> Gpio:
                return ocd.set_named(ocd.initial_gpio(cfg, swd=False), cfg, s, lv)

            yield Scenario(
                f"{signal} {'on' if on else 'off'}",
                lambda g=gpio: _stimulus(netlist, 3.3, _from_gpio(g(), None)),
                (
                    _expect(FtEnd(bit), Logic.LOW if on else Logic.HIGH),
                    _led_cathode_on(FtEnd(bit)),
                    _expect(TargetEnd(NRESET), Logic.HIGH),  # a LED never moves the reset
                ),
            )


def _no_target(netlist: Netlist, cfg: AdapterConfig) -> Iterator[Scenario]:
    quiet = (not_driven(SWDIO_TMS), not_driven(SWCLK_TCK), not_driven(TDI))
    yield Scenario(
        "JTAG, no target (VTref 0 V)",
        lambda: _stimulus(netlist, 0.0, _from_gpio(ocd.initial_gpio(cfg, swd=False), None)),
        quiet,
    )
    yield Scenario(
        "SWD write, no target (VTref 0 V)",
        lambda: _stimulus(
            netlist,
            0.0,
            _from_gpio(ocd.swdio_enable(ocd.initial_gpio(cfg, swd=True), cfg, enable=True), None),
        ),
        quiet,
    )


# --- stimulus helpers ----------------------------------------------------------


def _pullup_tag(pullup_ohm: float | None) -> str:
    return "no FT pull-up" if pullup_ohm is None else f"FT pull-up {pullup_ohm / 1e3:.0f}k"


def _stimulus(
    netlist: Netlist,
    vtref: float,
    ft_pins: dict[int, FtPin],
    *,
    nreset_pullup_ohm: float | None = TARGET_NRESET_PULLUP_OHM,
) -> Stimulus:
    supplies = {"GND": 0.0, "+3V3": 3.3, "+1V8": 1.8, "/VTREF": vtref, "/T_VTREF": vtref}
    pullups = {}
    if vtref > 0 and nreset_pullup_ohm is not None:
        pullups[_target_net(netlist, NRESET)] = nreset_pullup_ohm
    return Stimulus(ft_pins, supplies, vtref, {}, pullups)


def _from_gpio(gpio: Gpio, input_pullup_ohm: float | None) -> dict[int, FtPin]:
    return {
        bit: FtPin(True, bool(gpio.output >> bit & 1))
        if gpio.direction >> bit & 1
        else FtPin(False, pullup_ohm=input_pullup_ohm)
        for bit in range(16)
    }


def _uart_pins(unknown_pullup_ohm: float | None) -> dict[int, FtPin]:
    pins = {}
    for bit, spec in _UART_PINS.items():
        if spec is None:
            pins[bit] = FtPin(False, pullup_ohm=FT_RPU_TYP_OHM)
        elif spec[0]:
            pins[bit] = FtPin(True, spec[1])
        else:
            pins[bit] = FtPin(False, pullup_ohm=unknown_pullup_ohm)
    return pins


def _all_inputs(pullup_ohm: float | None) -> dict[int, FtPin]:
    return {bit: FtPin(False, pullup_ohm=pullup_ohm) for bit in range(16)}


def _target_net(netlist: Netlist, pin: str) -> str:
    return netlist.net_of(CONNECTORS[0], pin)


def _target_thresholds(vtref: float) -> Thresholds:
    return Thresholds(0.3 * vtref, 0.7 * vtref)


# --- checks --------------------------------------------------------------------


def overvoltage(ctx: Context, evaluation: Evaluation) -> list[str]:
    """No target signal pin above VTref: run on every evaluation, not only on request.

    With no target (VTref 0 V) any voltage from the probe would back-power it.
    """
    limit = ctx.stimulus.vtref_v + TARGET_OVERVOLTAGE_MARGIN_V
    failures = []
    for pin in TARGET_SIGNAL_PINS:
        for ref in CONNECTORS:
            volts = evaluation.states[ctx.netlist.net_of(ref, pin)].volts
            if volts is not None and not math.isnan(volts) and volts > limit:
                failures.append(
                    f"target pin {pin} ({ref}) at {volts:.2f} V, above VTref {ctx.stimulus.vtref_v} V"
                )
    return failures


def follows(source: Endpoint, destination: Endpoint) -> Check:
    """Destination copies source, for source low and high (path and polarity)."""

    def check(ctx: Context) -> list[str]:
        failures = []
        # A target-side source is driven through each connector in turn: J2 and J3
        # are separate paths, a fault on one must not hide behind the other.
        via = CONNECTORS if isinstance(source, TargetEnd) else (None,)
        for connector in via:
            label = f"{source} ({connector})" if connector else str(source)
            for high in (False, True):
                stimulus = _drive(ctx, source, high, connector)
                if isinstance(stimulus, str):
                    return [stimulus]
                evaluation = evaluate(ctx.board, stimulus)
                failures += overvoltage(Context(ctx.board, ctx.netlist, stimulus), evaluation)
                # conflicts and undefined inputs that appear only with the source at this level
                failures += [
                    f"{label} at {int(high)}: {i.message}" for i in evaluation.issues if i.severity is Severity.FAIL
                ]
                expected = Logic.HIGH if high else Logic.LOW
                for net, level in _levels(ctx, evaluation, destination):
                    if level is not expected:
                        failures.append(
                            f"{label} -> {destination}: source {expected.value}, {net} is {level.value}"
                        )
        return failures

    return check


def not_driven(pin: str) -> Check:
    """No probe output drives this target pin (on J2 and J3)."""

    def check(ctx: Context) -> list[str]:
        evaluation = evaluate(ctx.board, ctx.stimulus)
        failures = []
        for ref in CONNECTORS:
            net = ctx.netlist.net_of(ref, pin)
            drivers = evaluation.probe_drivers(net)
            if drivers:
                origins = ", ".join(d.origin for d in drivers)
                failures.append(f"target pin {pin} ({ref}, {net}) is driven by the probe: {origins}")
        return failures

    return check


def _expect(endpoint: Endpoint, expected: Logic) -> Check:
    def check(ctx: Context) -> list[str]:
        evaluation = evaluate(ctx.board, ctx.stimulus)
        return [
            f"{endpoint} ({net}) is {level.value}, expected {expected.value}"
            for net, level in _levels(ctx, evaluation, endpoint)
            if level is not expected
        ]

    return check


def _led_cathode_on(endpoint: FtEnd) -> Check:
    """The LED is active low: its cathode is on the FT2232H pin."""

    def check(ctx: Context) -> list[str]:
        net = ctx.board.ft_gpio.get(endpoint.bit)
        cathodes = [
            pin
            for pin, n in ctx.netlist.pin_net.items()
            if n == net and pin.ref.startswith("D") and ctx.netlist.pin_function.get(pin, "").startswith("K")
        ]
        return [] if cathodes else [f"no LED cathode on {endpoint} ({net})"]

    return check


def _drive(ctx: Context, source: Endpoint, high: bool, connector: str | None = None) -> Stimulus | str:
    stim = ctx.stimulus
    if isinstance(source, FtEnd):
        pin = stim.ft_pins.get(source.bit)
        if pin is None or not pin.output:
            return f"{source} is not an output in this state"
        return dataclasses.replace(stim, ft_pins={**stim.ft_pins, source.bit: FtPin(True, high)})
    net = ctx.netlist.net_of(connector or CONNECTORS[0], source.pin)
    return dataclasses.replace(stim, target_drives={**stim.target_drives, net: high})


def _levels(ctx: Context, evaluation: Evaluation, endpoint: Endpoint) -> list[tuple[str, Logic]]:
    if isinstance(endpoint, FtEnd):
        net = ctx.board.ft_gpio.get(endpoint.bit)
        if net is None:  # the MPSSE pin is not connected to anything
            return [(f"{endpoint} (not connected)", Logic.FLOATING)]
        return [(net, FT_THRESHOLDS.classify(evaluation.states[net].volts))]
    thresholds = _target_thresholds(ctx.stimulus.vtref_v)
    nets = [ctx.netlist.net_of(ref, endpoint.pin) for ref in CONNECTORS]
    return [(f"{ref}.{endpoint.pin}", thresholds.classify(evaluation.states[n].volts)) for ref, n in zip(CONNECTORS, nets)]

"""Evaluate the board for one stimulus (FT2232H pins, supplies, target) in two phases.

Phase 1 resolves the control nets (OE, DIR, selector S, MOSFET gate) from the
FT2232H, the pull resistors and the rails only. Phase 2 fixes which outputs are
enabled and how the switch is set, then propagates data until it settles. A
guard checks that no data output reaches a control net, which phase 1 assumes.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import Enum

from board_model.board import Board, Nmos, Switch, TransceiverHalf, gpio_name
from board_model.circuit import Logic, NodeState, Source, Strength, Thresholds, solve

SERIES_MAX_OHM = 1000.0  # at or below: the resistor joins its two nets into one node
FT_VCCIO_V = 3.3
VCC_MIN_V = 1.2  # SN74AVC4T245 Table 5.3, minimum VCCA and VCCB
NMOS_VTH_MIN_V = 0.8  # BSS138 hongjiacheng C7420339, VGS(th) at 250 uA, minimum (onsemi: 0.8 V at 1 mA)
NMOS_VTH_MAX_V = 1.6  # ... maximum (onsemi: 1.5 V)
_MAX_PASSES = 12
_TARGET = "target"


class ModelError(Exception):
    """The board does something this model cannot represent."""


class Severity(Enum):
    WARN = "WARN"
    FAIL = "FAIL"


@dataclass(frozen=True, slots=True)
class Issue:
    severity: Severity
    message: str


@dataclass(frozen=True, slots=True)
class FtPin:
    output: bool
    high: bool = False
    pullup_ohm: float | None = None  # inputs only; None = no pull-up assumed


@dataclass(frozen=True, slots=True)
class Stimulus:
    ft_pins: Mapping[int, FtPin]
    supplies: Mapping[str, float]  # rail net -> volts
    vtref_v: float = 0.0
    target_drives: Mapping[str, bool] = field(default_factory=dict)  # net -> high
    target_pullups: Mapping[str, float] = field(default_factory=dict)  # net -> ohm to VTref


@dataclass(frozen=True, slots=True)
class Evaluation:
    states: Mapping[str, NodeState]
    issues: tuple[Issue, ...]
    gate_volts: Mapping[str, float | None]
    ignored_resistors: tuple[str, ...]

    def probe_drivers(self, net: str) -> list[Source]:
        """Outputs of the probe (not rails, not the target) that drive the node of `net`."""
        return [
            d
            for d in self.states[net].drivers
            if d.strength is Strength.DRIVER and not d.origin.startswith(_TARGET)
        ]


def avc_thresholds(vcc_v: float) -> Thresholds:
    """SN74AVC4T245 Table 5.3, data, DIR and OE inputs."""
    if vcc_v <= 1.95:
        return Thresholds(0.35 * vcc_v, 0.65 * vcc_v)
    if vcc_v <= 2.7:
        return Thresholds(0.7, 1.6)
    return Thresholds(0.8, 2.0)


def switch_thresholds(vcc_v: float) -> Thresholds:
    """SN74LVC1G3157 control input S, VCC 2.3 V to 5.5 V."""
    return Thresholds(0.3 * vcc_v, 0.7 * vcc_v)


@dataclass(frozen=True, slots=True)
class _HalfPlan:
    half: TransceiverHalf
    powered: bool
    enabled: bool
    a_to_b: bool
    vcca_v: float
    vccb_v: float


def evaluate(board: Board, stimulus: Stimulus) -> Evaluation:
    base, links, ignored = _base(board, stimulus)
    control = solve(base, links, board.nets)
    issues: list[Issue] = []
    plans = [_plan_half(h, control, issues) for h in board.halves]
    switch_links = [link for s in board.switches for link in _switch_link(s, control, issues)]
    gates = {m.ref: _gate_volts(m, control) for m in board.nmos}
    nmos_sources = [s for m in board.nmos for s in _nmos_source(m, gates[m.ref], issues)]
    states = _propagate(board, base + nmos_sources, links + switch_links, plans)
    _guard_control_nets(board, states)
    issues += _conflicts(states)
    issues += _floating_inputs(plans, states)
    return Evaluation(states, tuple(issues), gates, tuple(ignored))


def _base(board: Board, stim: Stimulus) -> tuple[list[Source], list[tuple[str, str]], list[str]]:
    supplies = {net: v for net, v in stim.supplies.items() if net in board.nets}
    sources = [Source(net, Strength.RAIL, v, net) for net, v in supplies.items()]
    links: list[tuple[str, str]] = []
    ignored: list[str] = []
    for r in board.resistors:
        if r.net_a in supplies and r.net_b in supplies:
            continue
        if r.net_a in supplies or r.net_b in supplies:
            rail, other = (r.net_a, r.net_b) if r.net_a in supplies else (r.net_b, r.net_a)
            sources.append(Source(other, Strength.PULL, supplies[rail], r.ref, r.ohm))
        elif r.ohm <= SERIES_MAX_OHM:
            links.append((r.net_a, r.net_b))
        else:
            ignored.append(r.ref)
    for bit, net in board.ft_gpio.items():
        pin = stim.ft_pins.get(bit, FtPin(output=False))
        origin = f"{board.ft_ref}.{gpio_name(bit)}"
        if pin.output:
            sources.append(Source(net, Strength.DRIVER, FT_VCCIO_V if pin.high else 0.0, origin))
        elif pin.pullup_ohm is not None:
            sources.append(Source(net, Strength.PULL, FT_VCCIO_V, origin, pin.pullup_ohm))
    for net, high in stim.target_drives.items():
        sources.append(Source(net, Strength.DRIVER, stim.vtref_v if high else 0.0, _TARGET))
    for net, ohm in stim.target_pullups.items():
        sources.append(Source(net, Strength.PULL, stim.vtref_v, f"{_TARGET} pull-up", ohm))
    return sources, links, ignored


def _volts(states: Mapping[str, NodeState], net: str) -> float:
    volts = states[net].volts
    return 0.0 if volts is None or math.isnan(volts) else volts


def _plan_half(h: TransceiverHalf, control: Mapping[str, NodeState], issues: list[Issue]) -> _HalfPlan:
    vcca, vccb = _volts(control, h.vcca), _volts(control, h.vccb)
    powered = vcca >= VCC_MIN_V and vccb >= VCC_MIN_V  # else VCC isolation: all outputs Hi-Z
    thresholds = avc_thresholds(vcca)
    oe = thresholds.classify(control[h.oe].volts)
    direction = thresholds.classify(control[h.dir].volts)
    for name, level in (("OE", oe), ("DIR", direction)):
        if powered and level not in (Logic.LOW, Logic.HIGH):
            issues.append(Issue(Severity.FAIL, f"{h.name} {name} input is {_describe(level)}"))
    enabled = powered and oe is Logic.LOW and direction in (Logic.LOW, Logic.HIGH)
    return _HalfPlan(h, powered, enabled, direction is Logic.HIGH, vcca, vccb)


def _switch_link(s: Switch, control: Mapping[str, NodeState], issues: list[Issue]) -> list[tuple[str, str]]:
    level = switch_thresholds(_volts(control, s.vcc)).classify(control[s.s].volts)
    if level is Logic.LOW:
        return [(s.a, s.b1)]
    if level is Logic.HIGH:
        return [(s.a, s.b2)]
    issues.append(Issue(Severity.FAIL, f"{s.ref} select input is {_describe(level)}"))
    return []


def _gate_volts(m: Nmos, control: Mapping[str, NodeState]) -> float | None:
    gate = control[m.gate].volts
    return None if gate is None else gate - _volts(control, m.source)


def _nmos_source(m: Nmos, vgs: float | None, issues: list[Issue]) -> list[Source]:
    if vgs is None:
        issues.append(Issue(Severity.FAIL, f"{m.ref} gate is floating"))
        return [Source(m.drain, Strength.DRIVER, math.nan, f"{m.ref}.D")]
    if vgs >= NMOS_VTH_MAX_V:
        return [Source(m.drain, Strength.DRIVER, 0.0, f"{m.ref}.D")]
    if vgs <= NMOS_VTH_MIN_V:
        return []
    issues.append(
        Issue(Severity.FAIL, f"{m.ref} VGS {vgs:.2f} V is between VGS(th) min and max")
    )
    return [Source(m.drain, Strength.DRIVER, math.nan, f"{m.ref}.D")]


def _propagate(
    board: Board, fixed: list[Source], links: list[tuple[str, str]], plans: list[_HalfPlan]
) -> Mapping[str, NodeState]:
    outputs: list[Source] = []
    for _ in range(_MAX_PASSES):
        states = solve(fixed + outputs, links, board.nets)
        new_outputs = [s for p in plans if p.enabled for s in _half_outputs(p, states)]
        if _same_sources(new_outputs, outputs):
            return states
        outputs = new_outputs
    raise ModelError(f"data propagation did not settle in {_MAX_PASSES} passes")


def _half_outputs(p: _HalfPlan, states: Mapping[str, NodeState]) -> Iterable[Source]:
    h = p.half
    if p.a_to_b:
        inputs, outputs, pins, vcci, vcco = h.a, h.b, h.b_pins, p.vcca_v, p.vccb_v
    else:
        inputs, outputs, pins, vcci, vcco = h.b, h.a, h.a_pins, p.vccb_v, p.vcca_v
    for in_net, out_net, pin in zip(inputs, outputs, pins):
        level = avc_thresholds(vcci).classify(states[in_net].volts)
        volts = {Logic.HIGH: vcco, Logic.LOW: 0.0}.get(level, math.nan)
        yield Source(out_net, Strength.DRIVER, volts, f"{h.ref}.{pin}")


def _same_sources(a: list[Source], b: list[Source]) -> bool:
    def key(s: Source) -> tuple[str, str, str]:
        return (s.origin, s.net, "nan" if math.isnan(s.volts) else f"{s.volts:.3f}")

    return sorted(map(key, a)) == sorted(map(key, b))


def _guard_control_nets(board: Board, states: Mapping[str, NodeState]) -> None:
    control_nets = {n for h in board.halves for n in (h.oe, h.dir)}
    control_nets |= {s.s for s in board.switches} | {m.gate for m in board.nmos}
    data_refs = {h.ref for h in board.halves} | {m.ref for m in board.nmos}
    for net in sorted(control_nets):
        if any(d.strength is Strength.RAIL for d in states[net].drivers):
            continue  # tied to a supply; outputs into a rail are reported as conflicts
        for driver in states[net].drivers:
            if driver.origin.split(".")[0] in data_refs:
                raise ModelError(
                    f"control net {net} is driven by {driver.origin}: two-phase evaluation does not hold"
                )


def _conflicts(states: Mapping[str, NodeState]) -> list[Issue]:
    seen: set[frozenset[str]] = set()
    issues = []
    for state in states.values():
        if state.conflict and state.nets not in seen:
            seen.add(state.nets)
            issues.append(Issue(Severity.FAIL, f"{_nets(state)}: {state.conflict}"))
    return issues


def _floating_inputs(plans: list[_HalfPlan], states: Mapping[str, NodeState]) -> list[Issue]:
    """TI: input circuits of the data I/Os are always active, also with OE high."""
    issues = []
    for p in plans:
        if not p.powered:
            continue
        h = p.half
        inputs, pins, vcci = (h.a, h.a_pins, p.vcca_v) if p.a_to_b else (h.b, h.b_pins, p.vccb_v)
        for net, pin in zip(inputs, pins):
            level = avc_thresholds(vcci).classify(states[net].volts)
            if level in (Logic.FLOATING, Logic.UNDEFINED):
                severity = Severity.FAIL if p.enabled else Severity.WARN
                state = "enabled" if p.enabled else "disabled"
                issues.append(
                    Issue(severity, f"{h.ref}.{pin} input ({net}, {state} channel) is {_describe(level)}")
                )
    return issues


def _describe(level: Logic) -> str:
    return {
        Logic.FLOATING: "floating",
        Logic.UNDEFINED: "undefined (unknown level or between thresholds)",
        Logic.LOW: "low",
        Logic.HIGH: "high",
    }[level]


def _nets(state: NodeState) -> str:
    return "node " + "+".join(sorted(state.nets))

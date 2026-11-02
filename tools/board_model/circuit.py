"""Static node resolution: rails beat drivers, drivers beat pull resistors.

A node is a set of nets joined by low-value series resistors or closed switches.
Voltages are only computed where they matter for thresholds: a driven node takes
the driver voltage, a node with only pulls takes the resistor-divider voltage.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, IntEnum

_RAIL_TOLERANCE_V = 0.05
_MIN_PULL_OHM = 1e-3


class Strength(IntEnum):
    PULL = 1
    DRIVER = 2
    RAIL = 3


class Logic(Enum):
    LOW = "0"
    HIGH = "1"
    UNDEFINED = "X"  # driven to an unknown level or between the input thresholds
    FLOATING = "Z"  # nothing drives or pulls the node


@dataclass(frozen=True, slots=True)
class Source:
    """Something that sets a net: a rail, an output, or a pull resistor to a rail."""

    net: str
    strength: Strength
    volts: float  # math.nan: driven, level unknown
    origin: str  # "U5.13", "R29", "target", "+3V3"
    ohm: float = 0.0  # PULL only


@dataclass(frozen=True, slots=True)
class NodeState:
    nets: frozenset[str]
    volts: float | None  # None: floating
    drivers: tuple[Source, ...]  # RAIL and DRIVER sources
    conflict: str = ""


@dataclass(frozen=True, slots=True)
class Thresholds:
    vil_v: float
    vih_v: float

    def classify(self, volts: float | None) -> Logic:
        if volts is None:
            return Logic.FLOATING
        if math.isnan(volts) or self.vil_v < volts < self.vih_v:
            return Logic.UNDEFINED
        return Logic.HIGH if volts >= self.vih_v else Logic.LOW


def solve(
    sources: Iterable[Source], links: Iterable[tuple[str, str]], nets: Iterable[str]
) -> dict[str, NodeState]:
    """Net name -> state of the node it belongs to."""
    groups = _join(nets, links)
    by_node: dict[frozenset[str], list[Source]] = defaultdict(list)
    for source in sources:
        by_node[groups[source.net]].append(source)
    states = {node: _resolve(node, by_node.get(node, [])) for node in set(groups.values())}
    return {net: states[node] for net, node in groups.items()}


def _join(nets: Iterable[str], links: Iterable[tuple[str, str]]) -> dict[str, frozenset[str]]:
    parent: dict[str, str] = {}

    def root(net: str) -> str:
        parent.setdefault(net, net)
        while parent[net] != net:
            parent[net] = parent[parent[net]]
            net = parent[net]
        return net

    for net in nets:
        root(net)
    for a, b in links:
        parent[root(a)] = root(b)
    members: dict[str, set[str]] = defaultdict(set)
    for net in list(parent):
        members[root(net)].add(net)
    return {net: frozenset(members[root(net)]) for net in parent}


def _resolve(nets: frozenset[str], sources: list[Source]) -> NodeState:
    rails = [s for s in sources if s.strength is Strength.RAIL]
    drivers = [s for s in sources if s.strength is Strength.DRIVER]
    pulls = [s for s in sources if s.strength is Strength.PULL]
    driving = tuple(rails + drivers)
    if rails:
        return NodeState(nets, rails[0].volts, driving, _rail_conflict(rails, drivers))
    if drivers:
        conflict = ""
        if len(drivers) > 1:
            conflict = f"{len(drivers)} outputs drive the node: " + ", ".join(
                f"{d.origin}={_fmt(d.volts)}" for d in drivers
            )
        return NodeState(nets, drivers[0].volts, driving, conflict)
    if pulls:
        conductance = [1.0 / max(p.ohm, _MIN_PULL_OHM) for p in pulls]
        volts = sum(g * p.volts for g, p in zip(conductance, pulls)) / sum(conductance)
        return NodeState(nets, volts, driving)
    return NodeState(nets, None, driving)


def _rail_conflict(rails: list[Source], drivers: list[Source]) -> str:
    level = rails[0].volts
    fighting = [
        s for s in rails[1:] + drivers if math.isnan(s.volts) or abs(s.volts - level) > _RAIL_TOLERANCE_V
    ]
    if not fighting:
        return ""
    return f"{rails[0].origin} ({_fmt(level)}) shorted by " + ", ".join(
        f"{s.origin}={_fmt(s.volts)}" for s in fighting
    )


def _fmt(volts: float) -> str:
    return "?" if math.isnan(volts) else f"{volts:.2f} V"

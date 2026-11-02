"""KiCad XML netlist (kicad-cli sch export netlist --format kicadxml) as plain data."""

from __future__ import annotations

import dataclasses
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class NetlistError(Exception):
    """The netlist cannot be read or lacks something the model needs."""


@dataclass(frozen=True, slots=True)
class PinRef:
    ref: str
    pin: str

    def __str__(self) -> str:
        return f"{self.ref}.{self.pin}"


@dataclass(frozen=True, slots=True)
class Component:
    ref: str
    value: str
    part: str
    dnp: bool


@dataclass(frozen=True, slots=True)
class Netlist:
    components: Mapping[str, Component]
    pin_net: Mapping[PinRef, str]
    pin_function: Mapping[PinRef, str]

    def net_of(self, ref: str, pin: str) -> str:
        try:
            return self.pin_net[PinRef(ref, pin)]
        except KeyError:
            raise NetlistError(f"pin {ref}.{pin} is not in the netlist") from None

    def pins_of(self, ref: str) -> dict[str, str]:
        """Pin number -> net name for one component."""
        return {p.pin: net for p, net in self.pin_net.items() if p.ref == ref}

    def refs_with_part(self, part: str) -> list[str]:
        return sorted(r for r, c in self.components.items() if c.part == part and not c.dnp)


def load_kicad_xml(path: Path) -> Netlist:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise NetlistError(f"cannot read netlist {path}: {exc}") from exc
    components = {c.ref: c for c in (_component(e) for e in root.iter("comp"))}
    pin_net: dict[PinRef, str] = {}
    pin_function: dict[PinRef, str] = {}
    for net in root.iter("net"):
        for node in net.iter("node"):
            pin = PinRef(node.get("ref", ""), node.get("pin", ""))
            pin_net[pin] = net.get("name", "")
            pin_function[pin] = node.get("pinfunction") or ""
    return Netlist(components, pin_net, pin_function)


def rewire(netlist: Netlist, pin: PinRef, net: str) -> Netlist:
    """Copy of the netlist with one pin moved to another net (what-if and tests)."""
    if pin not in netlist.pin_net:
        raise NetlistError(f"pin {pin} is not in the netlist")
    return dataclasses.replace(netlist, pin_net={**netlist.pin_net, pin: net})


def mark_dnp(netlist: Netlist, ref: str) -> Netlist:
    """Copy of the netlist with one component not fitted."""
    comp = netlist.components[ref]
    return dataclasses.replace(
        netlist, components={**netlist.components, ref: dataclasses.replace(comp, dnp=True)}
    )


def _component(elem: ET.Element) -> Component:
    lib = elem.find("libsource")
    part = lib.get("part", "") if lib is not None else ""
    dnp = any(p.get("name") == "dnp" for p in elem.iter("property"))
    return Component(elem.get("ref", ""), elem.findtext("value") or "", part, dnp)

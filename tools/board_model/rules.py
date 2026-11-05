"""Connection rules from the datasheets, and single-bit rules for the cfg masks.

The logic model (scenarios.py) follows signals through the board; it does not
look at the pins that only need the right connection: supplies, ground, USB,
crystal, EEPROM, REF, TEST, CC. The systematic mutation scan (mutation_scan.py)
showed that swapping or opening any of them went unnoticed. These rules close
that gap.

Every expectation comes from a datasheet table or an application note, cited
next to the rule; rails are identified through the part that makes them (the
LDO output is +3.3 V, the FT2232H VREGOUT is +1.8 V), never by net name.
Pin numbers are those of the datasheet pin tables, cross-checked against the
EasyEDA symbols with tools/footprint_check.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from board_model.board import parse_ohm
from board_model.netlist import Netlist, NetlistError, PinRef
from board_model.ocd import AdapterConfig

SCENARIO = "datasheet connection rules"
CFG_SCENARIO = "cfg signal masks"


@dataclass(frozen=True)
class Parts:
    ft: str
    ldo: str
    eeprom: str
    usb_esd: str
    usb: str
    crystal: str
    translators: tuple[str, ...]
    switch: str
    nmos: str
    tvs: tuple[str, ...]
    connectors: tuple[str, ...]


def _one(n: Netlist, part: str) -> str:
    refs = n.refs_with_part(part)
    if len(refs) != 1:
        raise NetlistError(f"expected one {part}, found {refs}")
    return refs[0]


def find_parts(n: Netlist) -> Parts:
    return Parts(
        ft=_one(n, "FT2232HL"),
        ldo=_one(n, "TLV76733DRVx"),
        eeprom=_one(n, "93LCxxBxxOT"),
        usb_esd=_one(n, "USBLC6-2SC6"),
        usb=_one(n, "USB_C_Receptacle_USB2.0_16P"),
        crystal=_one(n, "Crystal_GND24"),
        translators=tuple(n.refs_with_part("SN74AVC4T245PW")),
        switch=_one(n, "74LVC1G3157"),
        nmos=_one(n, "BSS138"),
        tvs=tuple(n.refs_with_part("TPD4E02B04DQA")),
        connectors=(_one(n, "Conn_ARM_JTAG_SWD_10"), _one(n, "Conn_ARM_Cortex_Debug_ETM_20_Parallel")),
    )


class _Graph:
    """Two-pin passives as edges between nets."""

    def __init__(self, n: Netlist) -> None:
        self.n = n
        self.edges: list[tuple[str, str, str, str]] = []  # ref, kind, net1, net2
        for ref, comp in n.components.items():
            if comp.dnp or not ref[:2].rstrip("0123456789") in ("R", "C", "FB"):
                continue
            pins = n.pins_of(ref)
            if set(pins) == {"1", "2"}:
                kind = "FB" if ref.startswith("FB") else ref[0]
                self.edges.append((ref, kind, pins["1"], pins["2"]))

    def across(self, net: str, kind: str) -> list[tuple[str, str]]:
        """(ref, other net) for every passive of this kind on the net."""
        out = []
        for ref, k, a, b in self.edges:
            if k == kind and net in (a, b):
                out.append((ref, b if a == net else a))
        return out

    def resistor_to(self, net: str, other: str, ohm: float | None = None, tol: float = 0.05) -> list[str]:
        refs = []
        for ref, o in self.across(net, "R"):
            if o != other:
                continue
            if ohm is None or abs(parse_ohm(self.n.components[ref].value) / ohm - 1) <= tol:
                refs.append(ref)
        return refs


def check_connections(n: Netlist) -> list[str]:
    """Failure messages; empty when every rule holds."""
    return list(_rules(n))


def _rules(n: Netlist) -> Iterator[str]:
    p = find_parts(n)
    g = _Graph(n)

    def net(ref: str, pin: str) -> str:
        return n.net_of(ref, pin)

    def expect(cond: bool, msg: str) -> Iterator[str]:
        if not cond:
            yield msg

    def on(ref: str, pins: Iterable[str], target: str, what: str, src: str) -> Iterator[str]:
        for pin in pins:
            got = net(ref, pin)
            if got != target:
                yield f"{ref}.{pin} ({what}) on {got}, expected {target} [{src}]"

    # Rails, identified by the part that makes them
    gnd = net(p.ldo, "3")              # TLV767 DRV (fixed) pin 3 GND, datasheet Figure 5-2
    v33 = net(p.ldo, "1")              # TLV767 OUT
    v18 = net(p.ft, "49")              # FT2232H VREGOUT, DS_FT2232H Table 3.1
    yield from expect(len({gnd, v33, v18}) == 3, f"GND, 3.3 V and 1.8 V rails are not distinct: {gnd}, {v33}, {v18}")

    # TLV767 fixed, DRV (datasheet Figure 5-2, Table 5-1)
    ldo_in = net(p.ldo, "6")
    yield from on(p.ldo, ["5"], gnd, "GND", "TLV767 Figure 5-2: pin 5 GND")
    yield from on(p.ldo, ["7"], gnd, "thermal pad", "TLV767 Table 5-1: connect to ground")
    yield from on(p.ldo, ["2"], v33, "SNS", "TLV767 Table 5-1: SNS to OUT, do not float")
    yield from expect(net(p.ldo, "4") == ldo_in, f"{p.ldo}.4 (EN) not tied to IN ({ldo_in}) [TLV767 8.4]")
    vbus = net(p.usb, "A4")
    yield from expect(any(o == vbus for _r, o in g.across(ldo_in, "FB")),
                      f"{p.ldo} IN ({ldo_in}) not fed from USB VBUS ({vbus}) through a ferrite")
    yield from expect(bool(g.across(ldo_in, "C")), f"no capacitor on {p.ldo} IN [TLV767 6.3: 1 uF]")
    yield from expect(bool(g.across(v33, "C")), f"no capacitor on {p.ldo} OUT [TLV767 6.3]")

    # FT2232H, DS_FT2232H v2.10 Table 3.1 and 3.4, section 6 (configurations)
    ft = p.ft
    yield from on(ft, ["1", "5", "11", "15", "25", "35", "47", "51"], gnd, "GND", "DS_FT2232H Table 3.1")
    yield from on(ft, ["10"], gnd, "AGND", "DS_FT2232H Table 3.1")
    yield from on(ft, ["13"], gnd, "TEST", "DS_FT2232H Table 3.1: TEST to GND")
    yield from on(ft, ["20", "31", "42", "56"], v33, "VCCIO", "DS_FT2232H Table 3.1: all VCCIO at +3.3 V")
    yield from on(ft, ["50"], v33, "VREGIN", "DS_FT2232H Table 3.1: VREGIN +3.3 V")
    yield from on(ft, ["12", "37", "64"], v18, "VCORE", "DS_FT2232H Table 3.1: VCORE from VREGOUT")
    yield from expect(any(True for _ in g.across(v18, "C")), "no capacitor on VREGOUT/VCORE [DS_FT2232H: 3.3 uF]")
    for pin, name in (("4", "VPHY"), ("9", "VPLL")):
        filt = net(ft, pin)
        yield from expect(filt != v33 and any(o == v33 for _r, o in g.across(filt, "FB")),
                          f"{ft}.{pin} ({name}) on {filt}: expected +3.3 V through a ferrite (LC filter) [DS_FT2232H 6.x]")
        yield from expect(any(o == gnd for _r, o in g.across(filt, "C")), f"no capacitor to GND on {name} ({filt})")
    ref_net = net(ft, "6")
    yield from expect(bool(g.resistor_to(ref_net, gnd, 12e3, 0.011)),
                      f"{ft}.6 (REF, {ref_net}) has no 12 k resistor to GND [DS_FT2232H Table 3.1: 12 k 1%]")
    rst = net(ft, "14")
    yield from expect(rst == v33 or any(parse_ohm(n.components[r].value) <= 10e3 for r in g.resistor_to(rst, v33)),
                      f"{ft}.14 (RESET#, {rst}) not pulled to +3.3 V")
    # crystal on OSCI/OSCO with load capacitors (Table 3.1, section 6.x)
    osci, osco = net(ft, "2"), net(ft, "3")
    xpins = {net(p.crystal, "1"), net(p.crystal, "3")}
    yield from expect(xpins == {osci, osco}, f"crystal {p.crystal} pins 1/3 on {sorted(xpins)}, expected OSCI/OSCO")
    yield from on(p.crystal, ["2", "4"], gnd, "case", "crystal datasheet")
    for x in (osci, osco):
        yield from expect(any(o == gnd for _r, o in g.across(x, "C")), f"no load capacitor to GND on {x}")
    # USB through the USBLC6 (flow-through: pins 1/6 I/O1, 3/4 I/O2, ST USBLC6-2 pinout)
    dp, dm = net(ft, "8"), net(ft, "7")
    conn_dp = {net(p.usb, "A6"), net(p.usb, "B6")}
    conn_dm = {net(p.usb, "A7"), net(p.usb, "B7")}
    yield from expect(len(conn_dp) == 1 and len(conn_dm) == 1 and conn_dp != conn_dm,
                      f"USB-C D+ (A6/B6 {sorted(conn_dp)}) or D- (A7/B7 {sorted(conn_dm)}) not paired")
    esd = p.usb_esd
    for ft_net, conn, pins, name in ((dp, conn_dp, ("3", "4"), "D+"), (dm, conn_dm, ("1", "6"), "D-")):
        side = {net(esd, pins[0]), net(esd, pins[1])}
        yield from expect(side == {ft_net, *conn},
                          f"{name}: FT2232H {ft_net} and connector {sorted(conn)} not on {esd} pins {'/'.join(pins)} ({sorted(side)})")
    yield from on(esd, ["2"], gnd, "GND", "USBLC6-2 pinout")
    yield from expect(net(esd, "5") in (vbus, ldo_in), f"{esd}.5 (VBUS) on {net(esd, '5')}, expected VBUS")
    # USB-C receptacle, USB Type-C spec 4.11 (Rd = 5.1 k on each CC, sink)
    yield from on(p.usb, ["A1", "A12", "B1", "B12"], gnd, "GND", "USB Type-C pinout")
    yield from on(p.usb, ["A9", "B4", "B9"], vbus, "VBUS", "USB Type-C pinout")
    cc_res = []
    for pin in ("A5", "B5"):
        cc = net(p.usb, pin)
        rs = g.resistor_to(cc, gnd, 5.1e3, 0.1)
        yield from expect(len(rs) == 1, f"{p.usb}.{pin} (CC, {cc}) needs its own 5.1 k Rd to GND, found {rs} [Type-C 4.11]")
        cc_res += rs
    yield from expect(len(set(cc_res)) == len(cc_res) and net(p.usb, "A5") != net(p.usb, "B5"),
                      "CC1 and CC2 share a resistor or a net [Type-C 4.11: one Rd per CC]")
    # EEPROM, DS_FT2232H Table 3.4: DI direct, DO through 2.2 k, DO pulled up 10 k
    ee = p.eeprom   # Microchip 93LC56B SOT-23-6 (OT): 1 DO, 2 VSS, 3 DI, 4 CLK, 5 CS, 6 VCC
    yield from on(ee, ["5"], net(ft, "63"), "CS", "DS_FT2232H Table 3.4")
    yield from on(ee, ["4"], net(ft, "62"), "CLK", "DS_FT2232H Table 3.4")
    yield from on(ee, ["3"], net(ft, "61"), "DI", "DS_FT2232H Table 3.4: Data-In direct to EEDATA")
    yield from on(ee, ["6"], v33, "VCC", "93LC56B pinout")
    yield from on(ee, ["2"], gnd, "VSS", "93LC56B pinout")
    do = net(ee, "1")
    yield from expect(do != net(ft, "61") and bool(g.resistor_to(do, net(ft, "61"), 2.2e3, 0.1)),
                      f"EEPROM DO ({do}) not on EEDATA through 2.2 k [DS_FT2232H Table 3.4]")
    yield from expect(bool(g.resistor_to(do, v33, 10e3, 0.1)), f"EEPROM DO ({do}) has no 10 k pull-up [DS_FT2232H Table 3.4]")
    for pin, name in (("63", "EECS"), ("62", "EECLK")):
        yield from expect(bool(g.resistor_to(net(ft, pin), v33, 10e3, 0.1)),
                          f"{name} ({net(ft, pin)}) has no 10 k pull-up [DS_FT2232H section 6, EEPROM figures: 3 x 10 k]")
    yield from on(p.usb, ["SH"], gnd, "shield", "sibling boards: shield on GND")
    # LEDs: anode through a resistor to +3.3 V, cathode on GND (power) or on an FT2232H pin (activity and user LEDs)
    for ref in sorted(r for r in n.components if r.startswith("D") and not n.components[r].dnp):
        pins = n.pins_of(ref)
        anode = next((net for pin, net in pins.items() if n.pin_function.get(PinRef(ref, pin), "").startswith("A")), None)
        cathode = next((net for pin, net in pins.items() if n.pin_function.get(PinRef(ref, pin), "").startswith("K")), None)
        ft_nets = set(n.pins_of(ft).values())
        yield from expect(anode is not None and bool(g.resistor_to(anode, v33)),
                          f"{ref} anode ({anode}) has no resistor to +3.3 V")
        yield from expect(cathode == gnd or cathode in ft_nets, f"{ref} cathode ({cathode}) neither on GND nor on an FT2232H pin")

    # SWO option: BDBUS1 is channel B RXD (DS_FT2232H Table 3.x, UART mode), to the
    # A side of target pin 6 through R11 (not fitted by default, so DNP parts count here)
    swo = net(ft, "39")
    tdo_a = net(p.switch, "3")    # SN74LVC1G3157 B1: TDO path, selected in JTAG
    swo_links = [r for r, c in n.components.items() if r.startswith("R")
                 and set(n.pins_of(r).values()) == {swo, tdo_a} and parse_ohm(c.value) <= 1e3]
    yield from expect(bool(swo_links), f"{ft}.39 (BDBUS1, SWO input) on {swo}: no resistor to {tdo_a} [SWO on channel B]")

    # Translators, TI SN74AVC4T245 Table 4-1: VCCA 1, VCCB 16, GND 8 and 9
    vtref = _vtref_chain(n, g, p)
    for u in p.translators:
        yield from on(u, ["1"], v33, "VCCA", "SN74AVC4T245 Table 4-1: A side on the FT2232H VCCIO")
        yield from on(u, ["8", "9"], gnd, "GND", "SN74AVC4T245 Table 4-1")
        yield from expect(net(u, "16") in vtref,
                          f"{u}.16 (VCCB) on {net(u, '16')}, expected the target VTref (connector pin 1)")
    # Selector, TI SN74LVC1G3157 Table 4-1 (DBV): 2 GND, 5 VCC
    yield from on(p.switch, ["5"], v33, "VCC", "SN74LVC1G3157 Table 4-1")
    yield from on(p.switch, ["2"], gnd, "GND", "SN74LVC1G3157 Table 4-1")
    # Reset MOSFET source on GND (BSS138: 1 G, 2 S, 3 D)
    yield from on(p.nmos, ["2"], gnd, "source", "BSS138 SOT-23 pinout")
    # Target ESD, TI TPD4E02B04 Table 4-1: GND 3 and 8
    for u in p.tvs:
        yield from on(u, ["3", "8"], gnd, "GND", "TPD4E02B04 Table 4-1")

    # Arm debug connectors (Arm CoreSight connectors, 10-pin and 20-pin Cortex Debug(+ETM))
    j10, j20 = p.connectors
    for j, gnd_pins in ((j10, ("3", "5")), (j20, ("3", "5", "15", "17", "19"))):
        yield from on(j, gnd_pins, gnd, "GND", "Arm Cortex debug connector pinout")
        yield from expect(net(j, "1") in vtref, f"{j}.1 (VTref) on {net(j, '1')}, not the translators' VCCB chain")
        det = net(j, "9")
        zero_ohm = [r for r, o in g.across(det, "R") if o == gnd and parse_ohm(n.components[r].value) <= 1]
        yield from expect(det == gnd or bool(zero_ohm),
                          f"{j}.9 (GNDDetect) not to GND [Arm 10-pin pinout; R31 0 ohm]")
    # Requirement (doc/design.en.md): every signal towards the target has ESD protection and a series
    # resistor between the connector and the probe's drivers (100 ohm).
    tvs_io = {net(u, pin) for u in p.tvs for pin in ("1", "2", "4", "5")}   # TPD4E02B04 IO1-IO4
    for pin, name in (("1", "VTref"), ("2", "SWDIO/TMS"), ("4", "SWCLK/TCK"), ("6", "SWO/TDO"), ("8", "TDI"), ("10", "nRESET")):
        sig = net(j10, pin)
        yield from expect(sig in tvs_io, f"{j10}.{pin} ({name}, {sig}) has no TPD4E02B04 channel [requirement: ESD on every target signal]")
        if pin == "1":
            continue
        series = [r for r, o in g.across(sig, "R") if o != gnd and 22 <= parse_ohm(n.components[r].value) <= 1e3]
        yield from expect(bool(series), f"{j10}.{pin} ({name}, {sig}) has no series resistor towards the probe [requirement]")
    for pin in ("1", "2", "4", "6", "8", "9", "10"):
        yield from expect(net(j10, pin) == net(j20, pin),
                          f"{j10}.{pin} and {j20}.{pin} on different nets ({net(j10, pin)}, {net(j20, pin)}): the connectors are in parallel")


def _vtref_chain(n: Netlist, g: _Graph, p: Parts) -> set[str]:
    """Connector pin 1 net plus whatever is joined to it by a resistor of at most 100 ohm."""
    start = n.net_of(p.connectors[0], "1")
    chain = {start}
    for ref, other in g.across(start, "R"):
        if parse_ohm(n.components[ref].value) <= 100:
            chain.add(other)
    return chain


def series_ohm(n: Netlist) -> float:
    """Largest series resistor between a target signal pin and the probe (for the timing budget)."""
    p = find_parts(n)
    g = _Graph(n)
    gnd = n.net_of(p.ldo, "3")
    values = [parse_ohm(n.components[r].value)
              for pin in ("2", "4", "6", "8") for r, o in g.across(n.net_of(p.connectors[0], pin), "R") if o != gnd]
    return max(values) if values else 0.0


def check_cfg_masks(cfg: AdapterConfig, n: Netlist) -> list[str]:
    """Each layout_signal mask is one bit on a connected pin; layout_init follows AN_129.

    A second bit in a mask makes OpenOCD move another pin with the signal (for
    example the reset gate with every activity blink); nothing else would see it.
    """
    from board_model.board import build_board, gpio_name
    board = build_board(n)
    failures = []
    for sig in cfg.signals.values():
        for kind, mask in (("data", sig.data_mask), ("oe", sig.oe_mask)):
            if mask == 0:
                continue
            bits = [b for b in range(16) if mask >> b & 1]
            if len(bits) != 1:
                failures.append(f"{sig.name} -{kind} 0x{mask:04x} has {len(bits)} bits: "
                                + ", ".join(gpio_name(b) for b in bits))
                continue
            if bits[0] not in board.ft_gpio:
                failures.append(f"{sig.name} -{kind} 0x{mask:04x}: {gpio_name(bits[0])} is not connected")
    # FTDI AN_129 section 3.4 (MPSSE JTAG set-up): value 0x08, direction 0x0B on ADBUS0-3:
    # TCK low, TDI low, TMS high, TDO input.
    low_out, low_dir = cfg.output_init & 0x0F, cfg.direction_init & 0x0F
    if low_dir != 0x0B:
        failures.append(f"layout_init direction ADBUS0-3 = 0x{low_dir:x}, AN_129 uses 0xB (TCK, TDI, TMS out, TDO in)")
    if low_out & 0x09 != 0x08:
        failures.append(f"layout_init value ADBUS0-3 = 0x{low_out:x}: TCK must start low and TMS high (AN_129: 0x8)")
    return failures

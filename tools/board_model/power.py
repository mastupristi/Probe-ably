"""Power budget: 3.3 V rail, LDO, VBUS and USB limits, load on the target's VTref.

Datasheet figures are cited where they are used. Resistor and LED currents come
from the board model: the node voltages of a pin state (JTAG idle as left by
OpenOCD, or the worst of the modelled scenarios). LED forward voltages are not in
any datasheet in the repository: they are assumptions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from board_model.board import Board, parse_ohm
from board_model.netlist import Netlist, PinRef
from board_model.simulate import Evaluation, Severity, Stimulus, evaluate

RAIL_V = 3.3
VBUS_NETS = ("VBUS", "/VBUS_F")  # joined by FB1
LDO_OUTPUT_NETS = ("+3V3", "/VPHY_F", "/VPLL_F")  # joined by FB2, FB3
LDO_INPUT_NET = "/VBUS_F"

# USB 2.0: 10 uF max on VBUS without inrush limiting (7.2.4.1); one unit load
# (100 mA) before configuration; VBUS 4.40-5.25 V at the device (7.2.1, table 7-7);
# suspend 2.5 mA (Suspend Current ECN). FTDI DS_FT2232H section 4.12 note 2:
# 500 uA in suspend when remote wake-up is disabled.
USB_VBUS_MAX_UF = 10.0
USB_UNCONFIGURED_MA = 100.0
USB_VBUS_MIN_V, USB_VBUS_MAX_V = 4.40, 5.25
USB_SUSPEND_MA = 2.5
FTDI_SUSPEND_NO_WAKEUP_MA = 0.5

# TLV76733 (TI TLV767 datasheet, DRV package): 1 A; dropout 1.4 V max at 1 A
# (DRV, 6.5), CMOS pass element so it scales with the current (8.3.2: RDS(ON) = VDO / IRATED);
# COUT 1-220 uF, 2.2 uF nominal (6.3); CIN 1 uF (6.3); RthJA 77.7 C/W (DRV, 6.4); TJ 125 C;
# quiescent current, fixed output, 60 uA typical, 95 uA max (6.5).
LDO_MAX_MA = 1000.0
LDO_DROPOUT_OHM = 1.4  # 1.4 V / 1 A, maximum
LDO_COUT_UF = (1.0, 220.0)
LDO_CIN_MIN_UF = 1.0
CERAMIC_DERATING = 0.5
LDO_RTHJA_C_PER_W = 77.7
LDO_TJ_MAX_C = 125.0
LDO_IGND_MA = 0.095
AMBIENT_C = 50.0  # inside a small enclosure, assumption

EEPROM_CONF = Path(__file__).resolve().parents[1] / "eeprom_image" / "probe-ably.conf"
LED_VF_V = {"KT-0805G": 2.0, "NCD0805R1": 1.9, "KT-0805Y": 2.0}  # green, red, yellow: typical, assumed


@dataclass(frozen=True, slots=True)
class Load:
    name: str
    typ_ma: float
    max_ma: float
    source: str


# Fixed loads on the 3.3 V rail, from the datasheets
FIXED_LOADS = (
    Load("FT2232H core (VREGIN)", 70.0, 150.0, "DS_FT2232H Table 5.2: Icc1 70 mA typ; max = Ireg 150 mA"),
    Load("FT2232H PHY + PLL", 30.0, 60.0, "DS_FT2232H Table 5.4: Iccphy 30 typ, 60 max"),
    Load("FT2232H I/O switching", 1.3, 4.0, "4 lines x 10 pF x 3.3 V x 10 MHz; max at 30 MHz"),
    Load("SN74AVC4T245 x2, A side", 2.0, 6.0, "CpdA 15 pF x 4 channels x 3.3 V x 10 MHz; max at 30 MHz"),
    Load("93LC56B, 1G3157, LDO ground", 0.06, 0.6, "93LC56 ICC standby 1 uA, read 0.5 mA; TLV767 IQ 60 uA typ, 95 max"),
)
SUSPEND_FIXED = (
    Load("FT2232H in suspend", 0.5, 0.55, "DS_FT2232H Table 5.2 Icc1s 500 uA, Table 5.4 PHY 10-50 uA"),
    Load("LDO, translators, EEPROM, switch", 0.09, 0.13, "TLV767 IQ 60 uA typ, 95 max; ICCA+ICCB 16 uA x2, 1 uA"),
)


@dataclass(frozen=True, slots=True)
class PowerReport:
    loads_typ: tuple[Load, ...]
    total_typ_ma: float
    total_max_ma: float
    suspend_min_ma: float
    suspend_idle_ma: float
    vbus_uf: float
    ldo_input_uf: float
    ldo_output_uf: float
    declared_ma: float
    ldo_tj_max_c: float
    ldo_headroom_v: float
    target_load_ma: float


def capacitance_uf(netlist: Netlist, nets: tuple[str, ...]) -> float:
    total = 0.0
    for ref, comp in netlist.components.items():
        if not ref.startswith("C") or comp.dnp:
            continue
        if set(netlist.pins_of(ref).values()) & set(nets):
            total += _farad(comp.value) * 1e6
    return total


def build_report(netlist: Netlist, board: Board, idle: Stimulus, worst: list[Stimulus]) -> PowerReport:
    idle_eval = evaluate(board, idle)
    # the VTREF LED (D5) is lit by the sense transistor, which the logic model does not simulate:
    # count it whenever the stimulus has the target powered
    sense_led = _sense_led_ma(netlist)
    lit = lambda st: sense_led if st.vtref_v >= SENSE_LED_VTREF_V else 0.0
    idle_resistors = _resistor_and_led_ma(netlist, board, idle_eval) + lit(idle)
    worst_resistors = max(_resistor_and_led_ma(netlist, board, evaluate(board, s)) + lit(s) for s in [idle, *worst])
    fixed_typ = sum(load.typ_ma for load in FIXED_LOADS)
    fixed_max = sum(load.max_ma for load in FIXED_LOADS)
    resistors = Load("pull resistors and LEDs (model)", idle_resistors, worst_resistors, "board model node voltages")
    total_typ, total_max = fixed_typ + idle_resistors, fixed_max + worst_resistors
    dissipation_w = (USB_VBUS_MAX_V - RAIL_V) * total_max * 1e-3
    led_always_ma = _always_on_led_ma(netlist)
    suspend_min = sum(load.typ_ma for load in SUSPEND_FIXED) + led_always_ma
    return PowerReport(
        loads_typ=(*FIXED_LOADS, resistors),
        total_typ_ma=total_typ,
        total_max_ma=total_max,
        suspend_min_ma=suspend_min,
        suspend_idle_ma=sum(load.max_ma for load in SUSPEND_FIXED) + idle_resistors,
        vbus_uf=capacitance_uf(netlist, VBUS_NETS),
        ldo_input_uf=capacitance_uf(netlist, (LDO_INPUT_NET,)),
        ldo_output_uf=capacitance_uf(netlist, LDO_OUTPUT_NETS),
        declared_ma=_declared_max_power_ma(),
        ldo_tj_max_c=AMBIENT_C + LDO_RTHJA_C_PER_W * dissipation_w,
        ldo_headroom_v=USB_VBUS_MIN_V - RAIL_V - LDO_DROPOUT_OHM * total_max * 1e-3,
        target_load_ma=_target_load_ma(idle_eval, board, idle.vtref_v),
    )


def problems(r: PowerReport) -> list[tuple[Severity, str]]:
    found: list[tuple[Severity, str]] = []

    def check(ok: bool, severity: Severity, message: str) -> None:
        if not ok:
            found.append((severity, message))

    check(r.vbus_uf <= USB_VBUS_MAX_UF, Severity.FAIL, f"{r.vbus_uf:.1f} uF on VBUS, USB allows {USB_VBUS_MAX_UF:.0f} uF")
    low, high = LDO_COUT_UF
    check(low <= r.ldo_output_uf <= high, Severity.FAIL, f"LDO output capacitance {r.ldo_output_uf:.1f} uF outside {low}-{high} uF")
    check(
        r.ldo_input_uf * CERAMIC_DERATING >= LDO_CIN_MIN_UF,
        Severity.WARN,
        f"LDO input capacitance {r.ldo_input_uf:.1f} uF nominal, about {r.ldo_input_uf * CERAMIC_DERATING:.1f} uF "
        f"at 5 V after DC-bias derating; TI asks for {LDO_CIN_MIN_UF:.0f} uF or more",
    )
    check(r.total_max_ma <= LDO_MAX_MA, Severity.FAIL, f"worst-case {r.total_max_ma:.0f} mA above the LDO {LDO_MAX_MA:.0f} mA")
    check(r.total_max_ma <= r.declared_ma, Severity.FAIL, f"worst-case {r.total_max_ma:.0f} mA above the {r.declared_ma:.0f} mA in the EEPROM")
    check(r.ldo_tj_max_c <= LDO_TJ_MAX_C, Severity.FAIL, f"LDO junction {r.ldo_tj_max_c:.0f} C above {LDO_TJ_MAX_C:.0f} C")
    check(r.ldo_headroom_v > 0, Severity.FAIL, f"LDO in dropout at VBUS {USB_VBUS_MIN_V} V")
    check(
        r.total_typ_ma <= USB_UNCONFIGURED_MA,
        Severity.WARN,
        f"typical {r.total_typ_ma:.0f} mA above the {USB_UNCONFIGURED_MA:.0f} mA allowed before USB configuration "
        "(the FT2232H alone is 100 mA typical)",
    )
    check(
        r.suspend_idle_ma <= USB_SUSPEND_MA,
        Severity.WARN,
        f"suspend {r.suspend_idle_ma:.1f} mA with the pins as OpenOCD leaves them, USB allows {USB_SUSPEND_MA} mA",
    )
    check(
        r.suspend_min_ma <= FTDI_SUSPEND_NO_WAKEUP_MA,
        Severity.WARN,
        f"suspend at least {r.suspend_min_ma:.2f} mA; FTDI asks {FTDI_SUSPEND_NO_WAKEUP_MA} mA with remote wake-up "
        f"disabled (USB 2.0 suspend ECN: {USB_SUSPEND_MA} mA)",
    )
    return found


def text(r: PowerReport) -> str:
    lines = ["3.3 V rail, typical / worst case (mA):"]
    lines += [f"  {load.name:<34}{load.typ_ma:7.1f} / {load.max_ma:6.1f}   {load.source}" for load in r.loads_typ]
    lines += [
        f"  {'total':<34}{r.total_typ_ma:7.1f} / {r.total_max_ma:6.1f}   EEPROM declares {r.declared_ma:.0f} mA",
        f"LDO: junction {r.ldo_tj_max_c:.0f} C at {r.total_max_ma:.0f} mA, VBUS {USB_VBUS_MAX_V} V, ambient {AMBIENT_C:.0f} C;"
        f" {r.ldo_headroom_v:.2f} V above dropout at VBUS {USB_VBUS_MIN_V} V",
        f"Capacitance: VBUS {r.vbus_uf:.1f} uF (LDO input {r.ldo_input_uf:.1f} uF), LDO output {r.ldo_output_uf:.1f} uF",
        f"USB suspend: at least {r.suspend_min_ma:.2f} mA; {r.suspend_idle_ma:.2f} mA with the pins as OpenOCD leaves them",
        f"Load on the target's VTref (static, JTAG idle): {r.target_load_ma:.2f} mA; add about 1 mA at 10 MHz for the B-side outputs",
    ]
    return "\n".join(lines)


def _resistor_and_led_ma(netlist: Netlist, board: Board, ev: Evaluation) -> float:
    """Current taken from the 3.3 V rail by pull resistors and LEDs in this state."""
    total = 0.0
    for r in board.resistors:
        nets = {r.net_a, r.net_b}
        if len(nets) == 1:
            continue  # both ends on one net: no current
        if "+3V3" in nets:
            other = (nets - {"+3V3"}).pop()
            volts = _volts(ev, other)
            if volts is not None:
                total += max(0.0, RAIL_V - volts) / max(r.ohm, 1.0) * 1e3
        elif "GND" in nets:
            other = (nets - {"GND"}).pop()
            if _driven_from_3v3(ev, other, board):
                total += (_volts(ev, other) or 0.0) / max(r.ohm, 1.0) * 1e3
    return total + _switched_led_ma(netlist, board, ev)


def _switched_led_ma(netlist: Netlist, board: Board, ev: Evaluation) -> float:
    """LEDs with the cathode on an FT2232H pin: lit when the pin drives low."""
    total = 0.0
    for net in board.ft_gpio.values():
        for pin, n in netlist.pin_net.items():
            if n != net or not pin.ref.startswith("D") or not netlist.pin_function.get(pin, "").startswith("K"):
                continue
            volts = _volts(ev, net)
            if volts is not None and volts < 0.5:
                total += _led_ma(netlist, pin.ref)
    return total


SENSE_LED_VTREF_V = 1.4   # VTref above which the sense transistor is on (spice/tgt_sense_led.py: 0.8-1.4 V)


def _sense_led_ma(netlist: Netlist) -> float:
    """LEDs with the cathode on the collector of the target-sense NPN (MMBT3904): lit with the target."""
    collectors = {net for pin, net in netlist.pin_net.items()
                  if pin.pin == "3" and "MMBT3904" in (netlist.components[pin.ref].value or "")}
    return sum(
        _led_ma(netlist, pin.ref)
        for pin, net in netlist.pin_net.items()
        if net in collectors and pin.ref.startswith("D") and not netlist.components[pin.ref].dnp
        and netlist.pin_function.get(pin, "").startswith("K")
    )


def _always_on_led_ma(netlist: Netlist) -> float:
    return sum(
        _led_ma(netlist, ref)
        for ref in netlist.components
        if ref.startswith("D") and "GND" in netlist.pins_of(ref).values()
    )


def _led_ma(netlist: Netlist, led_ref: str) -> float:
    """(3.3 V - Vf) / R for the resistor in series with the LED anode."""
    anode = next(net for pin, net in netlist.pins_of(led_ref).items() if netlist.pin_function.get(PinRef(led_ref, pin), "").startswith("A"))
    for ref, comp in netlist.components.items():
        nets = set(netlist.pins_of(ref).values())
        if ref.startswith("R") and anode in nets and "+3V3" in nets:
            vf = LED_VF_V.get(netlist.components[led_ref].value, 2.0)
            return (RAIL_V - vf) / parse_ohm(comp.value) * 1e3
    return 0.0


def _target_load_ma(ev: Evaluation, board: Board, vtref: float) -> float:
    total = 0.016 * 2  # SN74AVC4T245 ICCB 8 uA each, static
    for r in board.resistors:
        nets = {r.net_a, r.net_b}
        if len(nets) == 1:
            continue
        if "/VTREF" in nets and "GND" in nets:
            total += vtref / max(r.ohm, 1.0) * 1e3
        elif "/VTREF" in nets:
            other = (nets - {"/VTREF"}).pop()
            volts = _volts(ev, other)
            if volts is not None:
                total += max(0.0, vtref - volts) / max(r.ohm, 1.0) * 1e3
    return total


def _driven_from_3v3(ev: Evaluation, net: str, board: Board) -> bool:
    a_pins = {f"{h.ref}.{p}" for h in board.halves for p in h.a_pins}
    return any(d.origin.startswith(board.ft_ref) or d.origin in a_pins for d in ev.states[net].drivers)


def _volts(ev: Evaluation, net: str) -> float | None:
    volts = ev.states[net].volts
    return None if volts is None or volts != volts else volts


def _declared_max_power_ma() -> float:
    match = re.search(r"^max_power=(\d+)", EEPROM_CONF.read_text(encoding="utf-8"), re.MULTILINE)
    return float(match.group(1)) if match else 0.0


def _farad(value: str) -> float:
    match = re.match(r"^(\d+(?:\.\d+)?)\s*([pnuµm]?)F?$", value.strip())
    if match is None:
        return 0.0
    scale = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "": 1.0}[match.group(2)]
    return float(match.group(1)) * scale

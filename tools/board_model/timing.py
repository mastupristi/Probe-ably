"""Worst-case timing budget of the TCK/TDO loop and the highest safe TCK.

Datasheet values (maximum delays, minimum setup) for VCCA = 3.3 V:
- FT2232H MPSSE, Table 4.3: TDO/DI setup t6 = 11 ns, hold t5 = 0.
- SN74AVC4T245, section 5.11: tpd A->B and B->A for each VCCB range.
- SN74LVC1G3157 at VCC 3.3 V: tpd through the switch 0.8 ns.
OpenOCD 0.12.0 ftdi.c lines 77-79: data out on the falling edge; TDO sampled on
the rising edge (JTAG_MODE, SWD_MODE) or the falling edge (JTAG_MODE_ALT,
"ftdi tdo_sample_edge falling").

Cable, pin capacitance and the target's own output delay are not in any of these
datasheets: they are explicit assumptions, varied in the report.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

FT_SETUP_NS = 11.0  # t6
SWITCH_TPD_NS = 0.8
SERIES_OHM = 100.0  # R15-R20
MPSSE_BASE_HZ = 60e6  # FT2232H MPSSE clock, divide-by-5 off: f = 60 MHz / 2 / (1 + divisor)

# SN74AVC4T245 section 5.11, VCCA = 3.3 V: VCCB upper bound -> (A->B max, B->A max) in ns
_AVC_TPD_NS = ((1.6, (5.6, 4.2)), (1.95, (4.5, 3.4)), (2.7, (3.3, 3.0)), (3.6, (2.9, 2.8)))


class Sampling(Enum):
    JTAG_RISING = "JTAG, TDO sampled on the rising edge (default)"
    JTAG_FALLING = "JTAG, ftdi tdo_sample_edge falling"
    SWD = "SWD, target drives on the rising edge, probe samples on the next rising edge"


@dataclass(frozen=True, slots=True)
class Assumptions:
    cable_m: float = 0.15
    cable_ns_per_m: float = 5.5  # flat ribbon, velocity factor about 0.6
    target_pin_pf: float = 10.0  # target pin, board trace, connector
    probe_input_pf: float = 7.0  # AVC input, ESD 0.25 pF, trace
    target_output_delay_ns: float = 20.0  # TCK edge to TDO/SWDIO valid at the target


@dataclass(frozen=True, slots=True)
class Budget:
    loop_ns: float  # TCK edge at the FT2232H pin to TDO valid at its input, plus setup
    window_fraction: float  # fraction of the TCK period available for the loop
    max_tck_hz: float
    mpsse_tck_hz: float  # highest MPSSE frequency not above max_tck_hz


def avc_tpd_ns(vccb_v: float) -> tuple[float, float]:
    """(A->B, B->A) maximum delay in ns for VCCA = 3.3 V."""
    for upper, delays in _AVC_TPD_NS:
        if vccb_v <= upper:
            return delays
    raise ValueError(f"VCCB {vccb_v} V outside the SN74AVC4T245 range")


def budget(vtref_v: float, sampling: Sampling, a: Assumptions, series_ohm: float = SERIES_OHM) -> Budget:
    to_target_ns, to_probe_ns = avc_tpd_ns(vtref_v)
    flight_ns = a.cable_m * a.cable_ns_per_m
    rc_out_ns = math.log(2) * series_ohm * a.target_pin_pf * 1e-3
    rc_back_ns = math.log(2) * series_ohm * a.probe_input_pf * 1e-3
    loop_ns = (
        to_target_ns + flight_ns + rc_out_ns
        + a.target_output_delay_ns
        + flight_ns + rc_back_ns + to_probe_ns + SWITCH_TPD_NS
        + FT_SETUP_NS
    )  # fmt: skip
    window = 0.5 if sampling is Sampling.JTAG_RISING else 1.0
    max_hz = window / (loop_ns * 1e-9)
    return Budget(loop_ns, window, max_hz, mpsse_frequency_at_most(max_hz))


def mpsse_frequency_at_most(hz: float) -> float:
    divisor = max(0, math.ceil(MPSSE_BASE_HZ / 2 / hz) - 1)
    return MPSSE_BASE_HZ / 2 / (1 + divisor)


# Conservative case for the default speed in the cfg: long cable, slow target, 1.8 V
SPEED_CHECK = Assumptions(cable_m=0.30, target_output_delay_ns=50.0)
SPEED_CHECK_VTREF_V = 1.8


def speed_problem(speed_khz: int | None, series_ohm: float = SERIES_OHM) -> str | None:
    """Why the cfg speed is unsafe in the conservative case, or None if it is safe.

    series_ohm: the series resistors actually in the netlist (rules.series_ohm)."""
    if speed_khz is None:
        return "no 'adapter speed' in the cfg"
    limit = budget(SPEED_CHECK_VTREF_V, Sampling.JTAG_RISING, SPEED_CHECK, series_ohm)
    if speed_khz * 1e3 > limit.max_tck_hz:
        return (
            f"adapter speed {speed_khz} kHz above {limit.max_tck_hz / 1e3:.0f} kHz, the JTAG limit with "
            f"{SPEED_CHECK.cable_m * 100:.0f} cm cable and a target answering in "
            f"{SPEED_CHECK.target_output_delay_ns:.0f} ns at VTref {SPEED_CHECK_VTREF_V} V"
        )
    return None


def report(vtrefs: tuple[float, ...] = (1.8, 2.5, 3.3), delays_ns: tuple[float, ...] = (10.0, 20.0, 30.0, 50.0)) -> str:
    base = Assumptions()
    lines = [
        "Max TCK (MHz), worst case. Assumed: cable "
        f"{base.cable_m * 100:.0f} cm, target pin {base.target_pin_pf:.0f} pF, probe input {base.probe_input_pf:.0f} pF.",
        "Each cell: limit / highest MPSSE step at or below it.",
    ]
    for sampling in Sampling:
        lines.append(f"\n{sampling.value}")
        lines.append("  target output delay " + "".join(f"{d:>14.0f} ns" for d in delays_ns))
        for vtref in vtrefs:
            cells = []
            for d in delays_ns:
                b = budget(vtref, sampling, Assumptions(target_output_delay_ns=d))
                cells.append(f"{b.max_tck_hz / 1e6:7.1f}/{b.mpsse_tck_hz / 1e6:5.1f}  ")
            lines.append(f"  VTref {vtref} V".ljust(22) + "".join(f"{c:>17}" for c in cells))
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())

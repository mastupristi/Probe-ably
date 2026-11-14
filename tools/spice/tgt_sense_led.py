"""Target sense with the VTREF LED on the collector of Q2, with ngspice.

Sense circuit: VTREF -> R41 47k -> base of Q2, R42 100k base-GND, emitter to
GND, collector = TGT_SENSE with R43 100k to +3V3 and the FT2232H ACBUS6 pull-up.
Added: +3V3 -> R44 10k -> LED (green, like D1) -> collector, so the LED is lit
when the target is powered.

Assumptions (worst cases of the sense design, no LED datasheet curve at these currents):
  Q2: SPICE model 2N3904 with BF forced to 40 (MMBT3904 hFE minimum region)
  ACBUS6 internal pull-up 40 kohm (DS_FT2232H Table 5.3, minimum), +3V3 = 3.3 V
  LED: Vf 2.6 V (low) or 3.1 V (high) at 5 mA, emission coefficient 2;
       "shorted" = R44 alone, an upper bound on the LED current; it is a fault
       case (shorted LED), reported but not part of the pass/fail
Limits: TGT_SENSE below VIL 0.8 V with the target present (VTref >= 1.65 V),
above VIH 2.0 V without it (DS_FT2232H Table 5.3).

Usage (from tools/): python3 spice/tgt_sense_led.py     (needs ngspice)
"""
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

Q = (".model QN NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=40 NE=1.259 ISE=6.734f "
     "IKF=66.78m XTB=1.5 BR=.7371 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p MJC=.3085 VJC=.75 "
     "FC=.5 CJE=4.493p MJE=.2593 VJE=.75 TR=239.5n TF=301.2p ITF=.4 VTF=4 XTF=2 RB=10)")
VT = 0.02585


def led_is(vf, i=5e-3, n=2.0):
    return i / math.exp(vf / (n * VT))


LEDS = {
    "no LED": None,
    "LED Vf 2.6 V": f"DL k5 c D5\n.model D5 D(IS={led_is(2.6):.3e} N=2)",
    "LED Vf 3.1 V": f"DL k5 c D5\n.model D5 D(IS={led_is(3.1):.3e} N=2)",
    "LED shorted (bound)": "Rshort k5 c 1m",
}
NET = """* target sense
Vdd vdd 0 3.3
Vt vt 0 {vt}
R41 vt b 47k
R42 b 0 100k
Q2 c b 0 QN
R43 vdd c 100k
Rpu vdd c 40k
{led}
{q}
.temp {temp}
.op
.end
"""
TEMPS = (-40, 25, 85)
VIL, VIH = 0.8, 2.0


def solve(tmp, led, vt, temp):
    body = ("R44 vdd k5 10k\n" + led) if led else ""
    cir = tmp / "s.cir"
    cir.write_text(NET.format(vt=vt, led=body, q=Q, temp=temp))
    out = subprocess.run(["ngspice", "-b", str(cir)], capture_output=True, text=True, check=True).stdout
    vc = float(re.search(r"^\s*c\s+([-\d.e+]+)", out, re.M).group(1))
    m = re.search(r"^\s*k5\s+([-\d.e+]+)", out, re.M)
    iled = (3.3 - float(m.group(1))) / 10e3 if m else 0.0
    return vc, iled


def threshold(tmp, led, temp):
    lo, hi = 0.0, 3.6   # VTref where TGT_SENSE crosses VIL
    for _ in range(30):
        mid = (lo + hi) / 2
        if solve(tmp, led, mid, temp)[0] > VIL:
            lo = mid
        else:
            hi = mid
    return hi


def main() -> int:
    bad = []
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        print(f"{'case':22s} {'T':>4s}  {'Vc@1.65V':>9s} {'I_LED@1.65V':>11s} {'I_LED@3.6V':>10s}"
              f" {'Vc@0V':>6s} {'VTref at VIL':>12s}")
        for name, led in LEDS.items():
            for t in TEMPS:
                vc, i1 = solve(tmp, led, 1.65, t)
                _, i2 = solve(tmp, led, 3.6, t)
                v0, _ = solve(tmp, led, 0.0, t)
                th = threshold(tmp, led, t)
                print(f"{name:22s} {t:4d}  {vc:8.3f}V {i1 * 1e6:9.1f}uA {i2 * 1e6:8.1f}uA {v0:5.2f}V {th:10.2f}V")
                if (vc >= VIL or v0 <= VIH) and "bound" not in name:
                    bad.append(f"{name} at {t} C")
    print("FAIL: " + ", ".join(bad) if bad else f"all cases: TGT_SENSE < {VIL} V at VTref 1.65 V, > {VIH} V without VTref")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

"""VBUS hot plug: peak at the LDO input, with ngspice.

Lumped model, idealized: the cable is a series R-L, the source a 100 ns step
(contact closure; no bounce), no load until the LDO starts. It gives an upper
bound; contact bounce and cable loss lower the real peak by an amount that only
a measurement can tell (roadmap section 8).

Assumed values (none of them is in a datasheet):
  cable loop L 0.3 / 0.8 / 1.5 uH, loop R 0.05 / 0.15 / 0.4 ohm (1 m USB cable)
  FB1 GZ2012D601TF: DCR 0.2 ohm, low-frequency L 0.5 / 1 / 2.5 uH, 600 ohm in parallel
  C1 CL21A475KAQNNNE 4.7 uF 25 V 0805: 3.8 uF effective at 5 V (DC bias), ESR 5 mohm; C25 100 nF
  USBLC6 VBUS clamp: BV 6.0 V at 1 mA (TECH PUBLIC minimum), 4 ohm (about 10 V at 1 A)
Limit: TLV755P VIN absolute maximum 6.0 V (datasheet 5.1).

Usage (from tools/): python3 spice/vbus_hotplug.py     (needs ngspice)
"""
import itertools
import re
import subprocess
import sys
import tempfile
from pathlib import Path

NET = """* VBUS hot plug
V1 src 0 PWL(0 0 {tr} {vs})
Rc src a {rc}
Lc a vbus {lc}
D1 0 vbus DZ
.model DZ D(BV=6.0 IBV=1m RS=4 CJO=50p)
Rfb vbus b 0.2
Lfb b n1 {lfb}
Rfbp vbus n1 600
{stage}
C25 vbusf 0 100n
Rload vbusf 0 1e6
.tran 5n 300u
.meas tran vmax MAX v(vbusf)
.end
"""
VARIANTS = {
    "as drawn: C1 4.7 uF ceramic": "Rser n1 vbusf 1m\nC1 vbusf c1n 3.8u\nResr1 c1n 0 5m",
    "1 ohm in series after FB1": "Rser n1 vbusf 1.0\nC1 vbusf c1n 3.8u\nResr1 c1n 0 5m",
    "2.2 ohm in series after FB1": "Rser n1 vbusf 2.2\nC1 vbusf c1n 3.8u\nResr1 c1n 0 5m",
    "1 uF ceramic + 8.2 uF with 1 ohm (RC damping)": "Rser n1 vbusf 1m\nC1 vbusf c1n 0.8u\nResr1 c1n 0 5m\nCs vbusf cs 8.2u\nRs cs 0 1.0",
}
CORNERS = list(itertools.product((5.25, 5.5), ("0.3u", "0.8u", "1.5u"), (0.05, 0.15, 0.4), ("0.5u", "1u", "2.5u")))
MODERATE = dict(vs=5.25, lc="0.8u", rc=0.3, lfb="1u", tr="1u")
LIMIT_V = 6.0


def peak(tmp: Path, **p) -> float:
    cir = tmp / "hp.cir"
    cir.write_text(NET.format(**p))
    out = subprocess.run(["ngspice", "-b", str(cir)], capture_output=True, text=True, check=True).stdout
    return float(re.search(r"vmax\s*=\s*([-\d.e+]+)", out).group(1))


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for name, stage in VARIANTS.items():
            worst = max((peak(tmp, vs=vs, lc=lc, rc=rc, lfb=lfb, tr="100n", stage=stage), (vs, lc, rc, lfb))
                        for vs, lc, rc, lfb in CORNERS)
            mod = peak(tmp, stage=stage, **MODERATE)
            over = "OVER" if worst[0] > LIMIT_V else "ok"
            print(f"{name:48s} worst {worst[0]:5.2f} V {over:4s} (Vs, Lcable, Rcable, Lfb = {worst[1]});"
                  f" moderate corner {mod:5.2f} V")
    print(f"limit: TLV755P VIN absolute maximum {LIMIT_V} V; TLV767 18 V")
    return 0


if __name__ == "__main__":
    sys.exit(main())

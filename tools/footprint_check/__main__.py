"""Compare KiCad footprints and symbol pin names with independent EasyEDA data.

For every fitted part whose LCSC code is in easyeda_reference.json:
  * pin names: symbol pin name in the KiCad netlist against the EasyEDA symbol;
  * pad layout: pad centres of the KiCad footprint against the EasyEDA
    footprint, after the best translation and rotation (0/90/180/270).
    A mirrored layout fits better than the unmirrored one only if the
    numbering is reversed, which is reported as an error.

Usage (from tools/):  python3 -m footprint_check [--netlist FILE]
Without --netlist the netlist is exported from a temporary copy of the project.
Exit status 1 if any check fails.
"""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
PROJECT = REPO / "Probe-ably"
STOCK = Path("/usr/share/kicad/footprints")
POS_TOL = 0.15   # mm, pad centre
SIZE_TOL = 0.25  # mm, informational

EQUIV = [
    {"GND", "VSS", "AGND", "G", "EP", "PAD", "SH", "SHIELD"},
    {"SNS", "FB/SNS"},
    {"D+", "DP", "DP1", "DP2"},
    {"D-", "DM", "DN1", "DN2"},
    {"I/O1", "IO1"}, {"I/O2", "IO2"},
    {"SWDIO/TMS", "SWDCLK/TCK", "SWCLK/TCK"},
    {"1", "IN/OUT"}, {"3", "OUT/IN"},   # crystal terminals (ECS Y1)
]


def norm(name):
    n = name.upper().replace("~{", "").replace("}", "").replace("#", "")
    n = n.replace("NOE", "OE").replace("N_", "")
    return n


def same_name(kicad, easy, ref):
    a, b = norm(kicad), norm(easy)
    if a == b or a.rstrip("0123456789") == b:
        return True
    for group in EQUIV:
        if a in group and b in group:
            return True
    # 2~{OE} vs 2#OE, RESET# vs ~{RESET}
    if a.replace("OE", "") == b.replace("OE", ""):
        return True
    if not b or b.isdigit():          # EasyEDA names the pins by number only
        return True
    if norm(easy) in ("A", "B1", "B2", "S") and not a:   # unnamed KiCad pins
        return None
    return False


def export_netlist():
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(PROJECT, tmp / "Probe-ably")
    out = tmp / "netlist.xml"
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
                    "-o", str(out), str(tmp / "Probe-ably" / "Probe-ably.kicad_sch")],
                   check=True, capture_output=True)
    return out


def read_netlist(path):
    root = ET.parse(path).getroot()
    parts = {}
    for c in root.find("components"):
        fields = {f.get("name"): f.text for f in c.iter("field")}
        dnp = any(p.get("name") == "dnp" for p in c.iter("property"))
        parts[c.get("ref")] = {"fp": c.findtext("footprint"), "lcsc": fields.get("LCSC"),
                               "dnp": dnp, "pins": {}}
    for net in root.find("nets"):
        for node in net.findall("node"):
            func = node.get("pinfunction") or ""
            name = re.sub(r"_[A-Z]?\d+$", "", func) if func else ""
            parts[node.get("ref")]["pins"][node.get("pin")] = name
    return parts


def footprint_file(fp):
    lib, name = fp.split(":")
    base = PROJECT / f"{lib}.pretty" if lib == "Probe-ably" else STOCK / f"{lib}.pretty"
    return base / f"{name}.kicad_mod"


PAD_RE = re.compile(r'\(pad\s+"([^"]*)"\s+(\w+)\s+(\w+)\s*\n?\s*\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)\s*'
                    r'(?:\(locked [^)]*\)\s*)?\(size\s+([-\d.]+)\s+([-\d.]+)\)', re.S)


def kicad_pads(path):
    pads = []
    for m in PAD_RE.finditer(path.read_text()):
        num, kind, _shape, x, y, rot, w, h = m.groups()
        if not num or kind == "np_thru_hole":
            continue
        w, h = float(w), float(h)
        if rot and round(float(rot)) % 180 == 90:
            w, h = h, w
        pads.append((num, float(x), float(y), w, h, kind))
    return pads


def lqfp_pads(spec):
    n, p, off, (pw, pl) = spec["pins"], spec["pitch"], spec["row_offset"], spec["pad"]
    side = n // 4
    first = -(side - 1) * p / 2
    pads = []
    for i in range(n):
        s, k = divmod(i, side)
        t = first + k * p
        if s == 0:
            pads.append((str(i + 1), -off, t, pl, pw))
        elif s == 1:
            pads.append((str(i + 1), t, off, pw, pl))
        elif s == 2:
            pads.append((str(i + 1), off, -t, pl, pw))
        else:
            pads.append((str(i + 1), -t, -off, pw, pl))
    return pads


def expand_usb(easy_pads):
    """EasyEDA joins A1/B12 and A4/B9 in one pad; KiCad has two pads on top of each other."""
    out = []
    for num, x, y, w, h in easy_pads:
        m = re.fullmatch(r"([AB]\d+)([AB]\d+)", num)
        for n in (m.groups() if m else (num,)):
            out.append((n, x, y, w, h))
    return out


def transforms():
    for mirror in (False, True):
        for rot in (0, 90, 180, 270):
            yield mirror, rot


def apply(pt, mirror, rot):
    x, y = pt
    if mirror:
        x = -x
    c, s = round(math.cos(math.radians(rot))), round(math.sin(math.radians(rot)))
    return x * c - y * s, x * s + y * c


def best_fit(kpads, epads):
    kmap = {}
    for p in kpads:
        kmap.setdefault(p[0], []).append(p)
    common = [e for e in epads if e[0] in kmap]
    if not common:
        return None
    results = []
    for mirror, rot in transforms():
        moved = [(e[0], *apply((e[1], e[2]), mirror, rot)) for e in common]
        kpts = [(min(kmap[n], key=lambda k: (k[1] - x) ** 2 + (k[2] - y) ** 2)) for n, x, y in moved]
        # translation: average offset
        dx = sum(k[1] - m[1] for k, m in zip(kpts, moved)) / len(moved)
        dy = sum(k[2] - m[2] for k, m in zip(kpts, moved)) / len(moved)
        err = 0.0
        for (n, x, y) in moved:
            k = min(kmap[n], key=lambda k: (k[1] - x - dx) ** 2 + (k[2] - y - dy) ** 2)
            err = max(err, math.hypot(k[1] - x - dx, k[2] - y - dy))
        results.append((err, mirror, rot, (dx, dy)))
    results.sort()
    return results, len(common), len(kmap)


def inside_check(kpads, epads, fit):
    """Each EasyEDA pad centre inside a KiCad pad with the same number, and the reverse."""
    _err, mirror, rot, (dx, dy) = fit
    swap = rot % 180 == 90
    moved = []
    for n, x, y, w, h in epads:
        mx, my = apply((x, y), mirror, rot)
        moved.append((n, mx + dx, my + dy, (h, w) if swap else (w, h)))
    bad = []
    for n, x, y, (w, h) in moved:
        ks = [k for k in kpads if k[0] == n]
        if ks and not any(abs(x - k[1]) <= k[3] / 2 and abs(y - k[2]) <= k[4] / 2 for k in ks):
            bad.append(f"EasyEDA {n}")
        for k in ks:
            if k[3] * k[4] < 0.5 * max(kk[3] * kk[4] for kk in ks):
                continue          # paste or via sub-pads of an exposed pad
            if not (abs(k[1] - x) <= w / 2 and abs(k[2] - y) <= h / 2):
                bad.append(f"KiCad {n}")
                break
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--netlist")
    args = ap.parse_args(argv)
    ref = json.loads((HERE / "easyeda_reference.json").read_text())
    parts = read_netlist(Path(args.netlist) if args.netlist else export_netlist())
    failures = 0
    for r in sorted(parts, key=lambda s: (re.sub(r"\d", "", s), int(re.sub(r"\D", "", s) or 0))):
        p = parts[r]
        data = ref.get(p["lcsc"] or "")
        if p["dnp"] or not data:
            continue
        print(f"== {r} {p['lcsc']} {data['mpn']}  ->  {p['fp']}")
        # pin names
        bad = []
        unknown = []
        for pin, kname in sorted(p["pins"].items()):
            ename = data["pins"].get(pin)
            if ename is None and re.fullmatch(r"[AB]\d+", pin):
                ename = next((v for k, v in data["pins"].items() if pin in re.findall(r"[AB]\d+", k)), None)
            if ename is None and pin == "SH":
                ename = "EH"
            if ename is None:
                unknown.append(pin)
                continue
            ok = same_name(kname, ename, r) if ename != "EH" else True
            if ok is False:
                bad.append(f"pin {pin}: KiCad '{kname}' / EasyEDA '{ename}'")
            elif ok is None:
                unknown.append(f"{pin} (KiCad unnamed, EasyEDA {ename})")
        print(f"   pin names: {len(p['pins']) - len(bad) - len(unknown)} match"
              + (f", {len(bad)} DIFFER" if bad else "")
              + (f", not compared: {', '.join(unknown)}" if unknown else ""))
        for b in bad:
            print("     !", b)
        failures += bool(bad)
        # pads
        kp = kicad_pads(footprint_file(p["fp"]))
        ep = lqfp_pads(data["lqfp"]) if "lqfp" in data else expand_usb(data["pads"])
        fit = best_fit(kp, ep)
        if not fit:
            print("   pads: no common pad numbers  FAIL")
            failures += 1
            continue
        res, ncommon, nk = fit
        err, mirror, rot, _ = res[0]
        unmirrored = min(x for x in res if not x[1])
        outside = inside_check(kp, ep, unmirrored)
        status = "ok"
        if mirror and res[0][0] + 0.05 < unmirrored[0]:
            status = "FAIL: numbering is mirrored"
        elif outside:
            status = "FAIL: pad centre outside the other footprint's copper: " + ", ".join(outside)
        failures += status != "ok"
        print(f"   pads: {ncommon} compared (KiCad has {nk} numbers), best rotation {unmirrored[2]} deg, "
              f"max centre offset {unmirrored[0]:.3f} mm  {status}")
        # pad sizes, informational
        diffs = []
        kmap = {}
        for k in kp:
            if k[0] not in kmap or k[3] * k[4] > kmap[k[0]][3] * kmap[k[0]][4]:
                kmap[k[0]] = k
        for e in ep:
            k = kmap.get(e[0])
            if not k:
                continue
            ew, eh = (e[3], e[4]) if unmirrored[2] % 180 == 0 else (e[4], e[3])
            if abs(k[3] - ew) > SIZE_TOL or abs(k[4] - eh) > SIZE_TOL:
                diffs.append(f"{e[0]} KiCad {k[3]:.2f}x{k[4]:.2f} / EasyEDA {ew:.2f}x{eh:.2f}")
        if diffs:
            print(f"   pad size differs by more than {SIZE_TOL} mm (check against the maker's land pattern): "
                  + "; ".join(diffs[:4]) + (" ..." if len(diffs) > 4 else ""))
    print(f"\n{'FAIL' if failures else 'PASS'}: {failures} part(s) with errors")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

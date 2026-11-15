"""Routing checks the DRC does not do (2026-11-15), for hand-routed or autorouted boards.

1. No B.Cu (L4) track over both L3 zones: a track that crosses the +3V3/VTREF
   split of In2.Cu loses its reference plane. Holes in the fill
   around vias (antipads, about 0.8 mm) are not crossings and are not reported.
2. No non-GND track or via inside the edge ring band on F/B.
The PCB is copied to a temporary folder and its zones refilled there with
kicad-cli; the project is not changed. KiCad may stay open (saved file only).

Usage: python3 tools/pcb/route_check.py Probe-ably/Probe-ably.kicad_pcb
Exit 1 if a check fails.
"""
import collections
import os
import shutil
import subprocess
import sys
import tempfile

import pcbnew

mm = pcbnew.ToMM


def main(path):
    with tempfile.TemporaryDirectory() as tmp:
        proj = os.path.join(tmp, "p")
        shutil.copytree(os.path.dirname(os.path.abspath(path)), proj,
                        ignore=shutil.ignore_patterns("*-backups", "~*.lck", "3dModels", "*.pdf"))
        copy = os.path.join(proj, os.path.basename(path))
        subprocess.run(["kicad-cli", "pcb", "drc", "--refill-zones", "--save-board", "-o",
                        os.path.join(tmp, "drc.rpt"), copy], capture_output=True)
        b = pcbnew.LoadBoard(copy)
        fills = [(z.GetZoneName(), z.GetFilledPolysList(pcbnew.In2_Cu)) for z in b.Zones() if z.IsOnLayer(pcbnew.In2_Cu)]
        split = collections.defaultdict(list)
        for t in b.GetTracks():
            if t.GetClass() != "PCB_TRACK" or t.GetLayer() != pcbnew.B_Cu:
                continue
            s, e = t.GetStart(), t.GetEnd()
            n = max(2, int(mm(t.GetLength()) / 0.05))
            zs = set()
            for i in range(n + 1):
                p = pcbnew.VECTOR2I(int(s.x + (e.x - s.x) * i / n), int(s.y + (e.y - s.y) * i / n))
                zs |= {name for name, poly in fills if poly.Contains(p)}
            if len(zs) > 1:
                split[t.GetNetname()].append((round(mm(s.x) - 100, 2), round(mm(s.y) - 100, 2)))
        ring = [z for z in b.Zones() if z.GetZoneName() == "edge_ring_cu"][0].Outline()
        inring = collections.defaultdict(list)
        for t in b.GetTracks():
            if t.GetNetname() == "GND":
                continue
            if t.GetClass() != "PCB_VIA" and t.GetLayer() not in (pcbnew.F_Cu, pcbnew.B_Cu):
                continue
            pts = [t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd(), (t.GetStart() + t.GetEnd()) / 2]
            hit = [p for p in pts if ring.Contains(p)]
            if hit:
                inring[t.GetNetname()].append((round(mm(hit[0].x) - 100, 2), round(mm(hit[0].y) - 100, 2)))
    print("B.Cu tracks over both L3 zones:", dict(split) or "none")
    print("non-GND items in the edge ring:", dict(inring) or "none")
    return 1 if split or inring else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))

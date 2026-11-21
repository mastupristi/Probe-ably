"""Track shape check: acute corners, short jogs, narrow tracks (2026-11-21).

The KiCad 10.0.4 DRC does not see these: `track_angle` is parsed but reports
nothing, `track_segment_length` reports every short stub, the plane-via stubs
included. Freerouting leaves them when its optimizer does not run.

At the corners where exactly two segments of the same net and layer meet,
away from pads and vias, prints:
  ACUTE   the interior angle is below 90 deg (the track turns back);
  ZIGZAG  a segment shorter than --short (default 0.6 mm) between two corners
          that turn in opposite directions: a sidestep or the leg of a bump.
          A chamfered 90 deg corner (two turns the same way) is not reported;
and every segment narrower than its net class width that is not entirely inside one courtyard
(NARROW). ZERO: segment of zero length. Read-only: works on any .kicad_pcb, the project one included.

Usage: python3 tools/pcb/track_shape.py BOARD.kicad_pcb [--short 0.25] [--nets NET ...]
Exit code 1 when something is found.
"""
import argparse
import collections
import json
import math
import os
import sys

import pcbnew

mm = pcbnew.ToMM


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("--short", type=float, default=0.6, help="zigzag segment length limit, mm")
    ap.add_argument("--nets", nargs="*", default=None, help="only these nets")
    a = ap.parse_args()
    b = pcbnew.LoadBoard(a.board)
    # net class widths from the .kicad_pro next to the board, else from the project
    pro = os.path.splitext(a.board)[0] + ".kicad_pro"
    if not os.path.exists(pro):
        pro = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Probe-ably", "Probe-ably.kicad_pro")
    classes = {c["name"]: pcbnew.FromMM(c["track_width"])
               for c in json.load(open(pro))["net_settings"]["classes"]}

    segs = [t for t in b.GetTracks() if t.GetClass() == "PCB_TRACK"
            and (a.nets is None or t.GetNetname() in a.nets)]
    vias = {(v.GetPosition().x, v.GetPosition().y, v.GetNetCode()) for v in b.GetTracks()
            if v.GetClass() == "PCB_VIA"}
    pads = [p for f in b.GetFootprints() for p in f.Pads()]
    courtyards = [f.GetCourtyard(pcbnew.F_CrtYd) for f in b.GetFootprints()] + \
                 [f.GetCourtyard(pcbnew.B_CrtYd) for f in b.GetFootprints()]

    def on_pad_or_via(pt, net, layer):
        if (pt.x, pt.y, net) in vias:
            return True
        return any(p.GetNetCode() == net and p.IsOnLayer(layer) and p.HitTest(pt) for p in pads)

    nodes = collections.defaultdict(list)
    for t in segs:
        for end, other in ((t.GetStart(), t.GetEnd()), (t.GetEnd(), t.GetStart())):
            nodes[(end.x, end.y, t.GetNetCode(), t.GetLayer())].append((t, other))

    def corner(t, end):
        """The other segment at a free corner (two segments, no pad/via), else None."""
        key = (end.x, end.y, t.GetNetCode(), t.GetLayer())
        lst = nodes[key]
        if len(lst) != 2 or on_pad_or_via(end, t.GetNetCode(), t.GetLayer()):
            return None
        return next((u, o) for u, o in lst if u is not t)

    def where(t, pt):
        return f"{t.GetNetname():14s} {b.GetLayerName(t.GetLayer()):5s} ({mm(pt.x):7.2f}; {mm(pt.y):7.2f})"

    found = []
    seen = set()
    for t in segs:
        s0, e0 = t.GetStart(), t.GetEnd()
        if s0 == e0:
            found.append(f"ZERO   {where(t, s0)}  zero-length segment")
            continue
        # ACUTE: interior angle below 90 deg at a free corner (each corner once)
        for end, far in ((s0, e0), (e0, s0)):
            c = corner(t, end)
            if not c:
                continue
            k = (end.x, end.y, t.GetNetCode(), t.GetLayer())
            if k in seen:
                continue
            seen.add(k)
            u = (far.x - end.x, far.y - end.y)
            v = (c[1].x - end.x, c[1].y - end.y)
            lu, lv = math.hypot(*u), math.hypot(*v)
            if lu and lv:
                ang = math.degrees(math.acos(max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1]) / (lu * lv)))))
                if ang < 89.5:
                    found.append(f"ACUTE  {where(t, end)}  angle {ang:5.1f} deg")
        # ZIGZAG: short segment whose two corners turn in opposite directions
        # (a sidestep or the leg of a bump); a chamfered 90 deg corner turns
        # the same way twice and is not reported
        if mm(t.GetLength()) >= a.short:
            continue
        cs, ce = corner(t, s0), corner(t, e0)
        if not cs or not ce:
            continue
        d = (e0.x - s0.x, e0.y - s0.y)
        a_in = (s0.x - cs[1].x, s0.y - cs[1].y)      # into s0 from the previous segment
        a_out = (ce[1].x - e0.x, ce[1].y - e0.y)     # out of e0 to the next segment
        t1 = a_in[0] * d[1] - a_in[1] * d[0]
        t2 = d[0] * a_out[1] - d[1] * a_out[0]
        if t1 * t2 < 0:
            mid = pcbnew.VECTOR2I((s0.x + e0.x) // 2, (s0.y + e0.y) // 2)
            found.append(f"ZIGZAG {where(t, mid)}  segment {mm(t.GetLength()):.3f} mm")

    for t in segs:
        names = t.GetNet().GetNetClassName().split(",")
        want = max(classes.get(n, classes["Default"]) for n in names)
        if t.GetWidth() < want - 1000:
            # a neck-down is fine only while it stays inside one courtyard
            inside = any(c.OutlineCount() and c.Contains(t.GetStart()) and c.Contains(t.GetEnd())
                         for c in courtyards)
            if not inside:
                s, e = t.GetStart(), t.GetEnd()
                found.append(f"NARROW {t.GetNetname():14s} {b.GetLayerName(t.GetLayer()):5s} "
                             f"({mm(s.x):7.2f}; {mm(s.y):7.2f})-({mm(e.x):7.2f}; {mm(e.y):7.2f})  "
                             f"w {mm(t.GetWidth()):.3f} < {mm(want):.3f}, L {mm(t.GetLength()):.2f}")

    for line in sorted(found, key=lambda s: (s.split()[1], s)):
        print(line)
    kinds = collections.Counter(s.split()[0] for s in found)
    print("total:", dict(kinds) or "none")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

"""L3 (In2.Cu) power zones: +3V3 on the left, /VTREF on the right, 1 mm apart.

The divide follows the voltage domains: it runs under U5/U6 (A side +3V3, B side
VTref). It is a straight line at x = 145.5 mm:
U7, C19, the OE pull-ups and the LEDs are all on the left, the test points on the
right. BOUNDARY is the centre line of the gap, in mm from the
board's top-left corner (100; 100).

Both zones stay EDGE_PULLBACK inside the outline (power plane pulled back from
the GND plane of L2 and clear of the GND ring vias). Zone settings are
those of the author's GND zone on In1.Cu (clearance 0.5, min width 0.25, thermal
reliefs 0.5/0.5); islands below 1 mm2 are removed, larger ones kept, because L3
has no vias yet.

Then every +3V3 and /VTREF pad is checked: its centre must lie in its own zone
and not in the gap or in the other zone (exit code 1 otherwise, nothing saved).

Re-run after moving parts: it first removes its own zones (name starts with TAG).
Zones are left unfilled (the pcbnew zone filler crashes in KiCad 10.0.4): kicad-cli pcb drc --refill-zones --save-board.

Usage: python3 l3_zones.py path/to/board.kicad_pcb
"""
import sys

import pcbnew

TAG = "l3_"
ORIGIN = (100.0, 100.0)
GAP = 1.0            # mm between the two zones (author, 2026-11-14)
EDGE_PULLBACK = 1.5  # mm from the board outline
FAR = 200.0          # mm, "outside the board" for the half-plane polygon
BOUNDARY = [         # top to bottom; +3V3 is on the left of this line (one straight line)
    (45.5, -FAR),    # under U5/U6 between A and B pins (centres x 43.5); R32-R34, C19, C21, C23 and U7 on the
    (45.5, FAR),     # left (+3V3), C20/C22/C24, pulls, series R, U8/U9, J2/J3, TP5/TP6 on the right (VTREF)
]
NETS = ("+3V3", "/VTREF")


def mm(v):
    return pcbnew.FromMM(v)


def poly(points):
    chain = pcbnew.SHAPE_LINE_CHAIN()
    for x, y in points:
        chain.Append(mm(ORIGIN[0] + x), mm(ORIGIN[1] + y))
    chain.SetClosed(True)
    s = pcbnew.SHAPE_POLY_SET()
    s.AddOutline(chain)
    return s


def regions(board):
    outline = pcbnew.SHAPE_POLY_SET()
    if not board.GetBoardPolygonOutlines(outline, False):
        sys.exit("Edge.Cuts outline is not closed")
    inner = pcbnew.SHAPE_POLY_SET(outline)
    inner.Inflate(-mm(EDGE_PULLBACK), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.005))
    left = poly(BOUNDARY + [(-FAR, FAR), (-FAR, -FAR)])
    gap = pcbnew.SHAPE_POLY_SET()
    h = GAP / 2
    for (ax, ay), (bx, by) in zip(BOUNDARY, BOUNDARY[1:]):
        gap.BooleanAdd(poly([(min(ax, bx) - h, min(ay, by) - h), (max(ax, bx) + h, min(ay, by) - h),
                             (max(ax, bx) + h, max(ay, by) + h), (min(ax, bx) - h, max(ay, by) + h)]))
    v3 = pcbnew.SHAPE_POLY_SET(inner)
    v3.BooleanIntersection(left)
    v3.BooleanSubtract(gap)
    vt = pcbnew.SHAPE_POLY_SET(inner)
    vt.BooleanSubtract(left)
    vt.BooleanSubtract(gap)
    return {"+3V3": v3, "/VTREF": vt}


_removed = []   # removed items stay alive: freeing them from Python crashes (pcbnew, KiCad 10.0.4)


def remove_old(board):
    for z in list(board.Zones()):
        if z.GetZoneName().startswith(TAG):
            board.Remove(z)
            z.thisown = False
            _removed.append(z)


def zone(board, shape, netname):
    z = pcbnew.ZONE(board)
    z.SetLayer(pcbnew.In2_Cu)
    outline = pcbnew.SHAPE_POLY_SET(shape)
    outline.thisown = False   # ZONE::SetOutline takes ownership
    z.SetOutline(outline)
    z.SetZoneName(TAG + netname.strip("/+").lower())
    z.SetNet(board.FindNet(netname))
    z.SetIsFilled(False)
    z.SetAssignedPriority(0)
    z.SetLocalClearance(mm(0.5))
    z.SetMinThickness(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.5))
    z.SetThermalReliefSpokeWidth(mm(0.5))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_AREA)
    z.SetMinIslandArea(int(mm(1.0)) * int(mm(1.0)))
    board.Add(z)


def check(board, reg):
    bad = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            n = p.GetNetname()
            if n not in NETS:
                continue
            pos = p.GetPosition()
            own = reg[n].Contains(pos)
            other = reg[NETS[1 - NETS.index(n)]].Contains(pos)
            if not own or other:
                bad.append(f"{fp.GetReference()}.{p.GetNumber()} {n} at "
                           f"({pcbnew.ToMM(pos.x) - ORIGIN[0]:.2f}; {pcbnew.ToMM(pos.y) - ORIGIN[1]:.2f})"
                           f" {'in the other zone' if other else 'outside its zone'}")
    return bad


def main(path):
    board = pcbnew.LoadBoard(path)
    reg = regions(board)
    bad = check(board, reg)
    if bad:
        sys.exit("pads on the wrong side, nothing saved:\n  " + "\n  ".join(bad))
    remove_old(board)
    for n in NETS:
        zone(board, reg[n], n)
    pcbnew.SaveBoard(path, board)
    area = {n: reg[n].Area() / 1e12 for n in NETS}
    print("L3 zones: " + ", ".join(f"{n} {reg[n].OutlineCount()} outline(s) {area[n]:.0f} mm2" for n in NETS)
          + "; not filled")


if __name__ == "__main__":
    main(sys.argv[1])

"""Exposed GND ring along the board edge.

Adds to a .kicad_pcb, with KiCad closed:
- one GND copper zone on F.Cu and B.Cu, a band from RING_IN to RING_OUT
  millimetres inside the Edge.Cuts outline;
- one zone on F.Mask and B.Mask with the same band (mask opening);
- GND stitching vias along the middle of the band, skipping mounting holes.

Re-run after changing the outline: it first removes what it added before
(items whose name or group starts with TAG).

Usage: python3 edge_ring.py path/to/board.kicad_pcb
"""
import math
import sys

import pcbnew

TAG = "edge_ring"
RING_OUT = 0.3     # mm from the edge to the ring (JLCPCB copper to routed edge: 0.2 min)
RING_IN = 1.1      # mm from the edge to the inner side of the ring
VIA_PITCH = 4.0    # mm between stitching vias
VIA_DRILL, VIA_PAD = 0.3, 0.5   # mm, JLCPCB without surcharge: hole >= 0.3, pad >= 0.45
HOLE_KEEPOUT = 2.0  # mm from a mounting-hole centre's nearest point, no via there
NET = "GND"


def mm(v):
    return pcbnew.FromMM(v)


def band(board):
    outline = pcbnew.SHAPE_POLY_SET()
    if not board.GetBoardPolygonOutlines(outline, False):
        sys.exit("Edge.Cuts outline is not closed")
    err = mm(0.005)
    outer = pcbnew.SHAPE_POLY_SET(outline)
    outer.Inflate(-mm(RING_OUT), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, err)
    inner = pcbnew.SHAPE_POLY_SET(outline)
    inner.Inflate(-mm(RING_IN), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, err)
    mid = pcbnew.SHAPE_POLY_SET(outline)
    mid.Inflate(-mm((RING_OUT + RING_IN) / 2), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, err)
    outer.BooleanSubtract(inner)
    return outer, mid


_removed = []   # removed items stay alive: freeing them from Python crashes (pcbnew, KiCad 10.0.4)


def _drop(board, item):
    board.Remove(item)
    item.thisown = False
    _removed.append(item)


def remove_old(board):
    # Read the groups first: after a Remove() the Groups() wrappers lose their
    # type (plain SwigPyObject, no GetName) in KiCad 10.0.4.
    groups = [g for g in board.Groups() if g.GetName().startswith(TAG)]
    for z in list(board.Zones()):
        if z.GetZoneName().startswith(TAG):
            _drop(board, z)
    for g in groups:
        for item in list(g.GetItems()):
            _drop(board, item)
        _drop(board, g)


def zone(board, poly, layers, name, net=None):
    z = pcbnew.ZONE(board)
    z.SetLayerSet(layers)
    outline = pcbnew.SHAPE_POLY_SET(poly)
    outline.thisown = False   # ZONE::SetOutline takes ownership; without this SaveBoard crashes
    z.SetOutline(outline)
    z.SetZoneName(name)
    z.SetIsFilled(False)
    if net is not None:
        z.SetNet(net)
        z.SetAssignedPriority(10)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        z.SetLocalClearance(mm(0.2))
        z.SetMinThickness(mm(0.2))
    board.Add(z)
    return z


def walk(chain, pitch):
    """Points every `pitch` along a closed polyline (SHAPE_LINE_CHAIN)."""
    pts = [chain.CPoint(i) for i in range(chain.PointCount())]
    pts.append(pts[0])
    out, carry = [], 0.0
    for a, b in zip(pts, pts[1:]):
        ax, ay, bx, by = (pcbnew.ToMM(v) for v in (a.x, a.y, b.x, b.y))
        seg = math.hypot(bx - ax, by - ay)
        d = carry
        while d < seg:
            t = d / seg
            out.append((ax + (bx - ax) * t, ay + (by - ay) * t))
            d += pitch
        carry = d - seg
    return out


def main(path):
    board = pcbnew.LoadBoard(path)
    remove_old(board)
    net = board.FindNet(NET)
    if net is None:
        net = pcbnew.NETINFO_ITEM(board, NET)
        board.Add(net)
    ring, mid = band(board)

    cu = pcbnew.LSET()
    cu.AddLayer(pcbnew.F_Cu)
    cu.AddLayer(pcbnew.B_Cu)
    mask = pcbnew.LSET()
    mask.AddLayer(pcbnew.F_Mask)
    mask.AddLayer(pcbnew.B_Mask)
    zone(board, ring, cu, TAG + "_cu", net)
    zone(board, ring, mask, TAG + "_mask")

    holes = [fp.GetPosition() for fp in board.GetFootprints()
             if fp.GetFPIDAsString().startswith("MountingHole:")]
    group = pcbnew.PCB_GROUP(board)
    group.SetName(TAG + "_vias")
    board.Add(group)
    n = 0
    for x, y in walk(mid.COutline(0), VIA_PITCH):
        if any(math.hypot(x - pcbnew.ToMM(h.x), y - pcbnew.ToMM(h.y)) < HOLE_KEEPOUT + 1.25
               for h in holes):
            continue
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        v.SetDrill(mm(VIA_DRILL))
        v.SetWidth(mm(VIA_PAD))
        v.SetNet(net)
        board.Add(v)
        group.AddItem(v)
        n += 1

    # ZONE_FILLER crashes from Python in KiCad 10.0.4: zones are left unfilled.
    # Fill them in KiCad (B) or with: kicad-cli pcb drc --refill-zones --save-board
    pcbnew.SaveBoard(path, board)
    print(f"ring {RING_OUT}-{RING_IN} mm, {n} vias; zones not filled")


if __name__ == "__main__":
    main(sys.argv[1])

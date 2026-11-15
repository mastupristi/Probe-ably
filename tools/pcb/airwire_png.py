"""Placement review picture: pads, courtyards, references and airwires (minimum spanning tree per net)
of the signal nets; plane nets (GND, +3V3, +1V8, /VTREF) are left out, they go to vias.
Read-only on the board. Needs matplotlib.
Usage: python3 airwire_png.py board.kicad_pcb out.png [x1 y1 x2 y2]   (window in mm, default whole board)"""
import math
import sys

import matplotlib
import pcbnew

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402

PLANES = {"GND", "+3V3", "+1V8", "/VTREF", ""}
COLORS = {"/T_TMS": "#c0392b", "/T_TCK": "#1f5fbf", "/T_TDO": "#1e8449", "/T_TDI": "#d35400",
          "/TMS_B": "#c0392b", "/SWDIO_WR_B": "#c0392b", "/SWDIO_RD_B": "#c0392b", "/TCK_B": "#1f5fbf",
          "/TDO_B": "#1e8449", "/TDI_B": "#d35400", "/FT_TMS": "#c0392b", "/FT_TCK": "#1f5fbf",
          "/FT_TDI": "#d35400", "/FT_TDO": "#1e8449", "/TDO_A": "#1e8449", "/SWDIO_RD_A": "#c0392b"}


def M(v):
    return pcbnew.ToMM(v)


def mst(points):
    n = len(points)
    if n < 2:
        return []
    inside, edges = {0}, []
    while len(inside) < n:
        best = min(((math.dist(points[i], points[j]), i, j) for i in inside for j in range(n) if j not in inside))
        edges.append((points[best[1]], points[best[2]]))
        inside.add(best[2])
    return edges


def main(path, out, win=None):
    b = pcbnew.LoadBoard(path)
    fig, ax = plt.subplots(figsize=(22, 11) if not win else (16, 16 * (win[3] - win[1]) / (win[2] - win[0])))
    for d in b.GetDrawings():
        if d.GetLayerName() == "Edge.Cuts":
            ax.plot([M(d.GetStart().x), M(d.GetEnd().x)], [M(d.GetStart().y), M(d.GetEnd().y)], "k-", lw=1)
    nets = {}
    for f in b.GetFootprints():
        c = f.GetCourtyard(pcbnew.F_CrtYd)
        for k in range(c.OutlineCount()):
            o = c.Outline(k)
            pts = [(M(o.CPoint(i).x), M(o.CPoint(i).y)) for i in range(o.PointCount())]
            ax.add_patch(Polygon(pts, closed=True, fill=False, ec="#d070d0", lw=0.6))
        for p in f.Pads():
            bb = p.GetBoundingBox()
            net = p.GetNetname()
            col = "#b0b0b0" if net in PLANES else "#e8a0a0"
            ax.add_patch(Rectangle((M(bb.GetX()), M(bb.GetY())), M(bb.GetWidth()), M(bb.GetHeight()), fc=col, ec="none"))
            if net not in PLANES:
                nets.setdefault(net, []).append((M(p.GetPosition().x), M(p.GetPosition().y)))
        pos = f.GetPosition()
        ax.text(M(pos.x), M(pos.y), f.GetReference(), ha="center", va="center", fontsize=6 if win else 4, color="#203060")
    for net, pts in nets.items():
        col = COLORS.get(net, "#7a7a7a")
        for (x1, y1), (x2, y2) in mst(pts):
            ax.plot([x1, x2], [y1, y2], "-", color=col, lw=1.2 if net in COLORS else 0.6, alpha=0.9)
    if win:
        ax.set_xlim(win[0], win[2])
        ax.set_ylim(win[3], win[1])
    else:
        ax.set_xlim(99, 175)
        ax.set_ylim(135, 99)
    ax.set_aspect("equal")
    ax.grid(True, lw=0.2, alpha=0.4)
    fig.savefig(out, dpi=110, bbox_inches="tight")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], [float(v) for v in sys.argv[3:7]] if len(sys.argv) > 3 else None)

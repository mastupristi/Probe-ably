"""Routing review picture: pads, tracks by layer (F.Cu red, In1 green, In2 orange, B.Cu blue), vias, the L3
divide line of l3_zones.py, and the still unconnected pairs taken from a kicad-cli DRC JSON report.
Read-only on the board. Needs matplotlib.
Usage: python3 tracks_png.py board.kicad_pcb drc.json out.png [x1 y1 x2 y2]"""
import json
import sys

import matplotlib
import pcbnew

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402

LAYER_COL = {"F.Cu": "#d03030", "In1.Cu": "#30a030", "In2.Cu": "#d08020", "B.Cu": "#3060d0"}
DIVIDE_X = 145.5     # tools/pcb/l3_zones.py


def M(v):
    return pcbnew.ToMM(v)


def main(path, drc, out, win):
    b = pcbnew.LoadBoard(path)
    w = (win[2] - win[0])
    fig, ax = plt.subplots(figsize=(16, 16 * (win[3] - win[1]) / w))
    for d in b.GetDrawings():
        if d.GetLayerName() == "Edge.Cuts":
            ax.plot([M(d.GetStart().x), M(d.GetEnd().x)], [M(d.GetStart().y), M(d.GetEnd().y)], "k-", lw=1)
    ax.axvline(DIVIDE_X, color="#d08020", lw=6, alpha=0.18)
    for f in b.GetFootprints():
        c = f.GetCourtyard(pcbnew.F_CrtYd)
        for k in range(c.OutlineCount()):
            o = c.Outline(k)
            ax.add_patch(Polygon([(M(o.CPoint(i).x), M(o.CPoint(i).y)) for i in range(o.PointCount())],
                                 closed=True, fill=False, ec="#d070d0", lw=0.5))
        for p in f.Pads():
            bb = p.GetBoundingBox()
            ax.add_patch(Rectangle((M(bb.GetX()), M(bb.GetY())), M(bb.GetWidth()), M(bb.GetHeight()),
                                   fc="#f0c8c8", ec="#a08080", lw=0.3))
            if win[0] <= M(p.GetPosition().x) <= win[2] and win[1] <= M(p.GetPosition().y) <= win[3] and p.GetNetname():
                ax.text(M(p.GetPosition().x), M(p.GetPosition().y), p.GetNetname().lstrip("/")[:9],
                        fontsize=3.2, ha="center", va="center", color="#404040")
        pos = f.GetPosition()
        if not (win[0] <= M(pos.x) <= win[2] and win[1] <= M(pos.y) <= win[3]):
            continue
        ax.text(M(pos.x), M(pos.y), f.GetReference(), fontsize=6, ha="center", va="center", color="#203060", weight="bold")
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            ax.add_patch(Circle((M(t.GetPosition().x), M(t.GetPosition().y)), 0.3, fc="#808080", ec="k", lw=0.3))
        else:
            ax.plot([M(t.GetStart().x), M(t.GetEnd().x)], [M(t.GetStart().y), M(t.GetEnd().y)], "-",
                    color=LAYER_COL.get(t.GetLayerName(), "k"), lw=M(t.GetWidth()) * 16 * 72 / 25.4 / w * 4,
                    solid_capstyle="round", alpha=0.8)
    for u in json.load(open(drc))["unconnected_items"]:
        a, c = u["items"][0]["pos"], u["items"][1]["pos"]
        ax.plot([a["x"], c["x"]], [a["y"], c["y"]], "--", color="#00a0a0", lw=0.7)
    ax.set_xlim(win[0], win[2])
    ax.set_ylim(win[3], win[1])
    ax.set_aspect("equal")
    ax.grid(True, lw=0.2, alpha=0.4)
    fig.savefig(out, dpi=130, bbox_inches="tight")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], [float(v) for v in sys.argv[4:8]] if len(sys.argv) > 4 else [99, 99, 175, 135])

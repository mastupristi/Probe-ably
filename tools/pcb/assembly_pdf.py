"""Assembly drawing (disegno di montaggio) from F.Fab, as a PDF.

F.Fab holds each part's body outline, pin-1 mark and reference; it is not
manufactured. This script copies the KiCad project to a temporary folder, and
there (never in the project) sizes and centres every F.Fab reference on its
part (text fitted to the courtyard, vertical on tall parts, 0.35-1.2 mm),
removes the fill of the copper pours (not the edge ring), so that the pads
stay visible, moves the F.Fab body outline of two-pad parts other than diodes off F.Fab,
because it would run through the text (their grey pads show the place; diodes
and LEDs, transistors and ICs keep it, with the pin-1 or cathode mark), hides the values,
and copies the schematic title block (title, revision, company, author) with the
date of the PCB file. It then plots two SVGs on the same A4 page at SCALE: the
pads (F.Cu) recoloured light grey, and Edge.Cuts + F.Fab in black with the
title block; they are stacked and converted to PDF with rsvg-convert.
Nothing in the project changes except the output PDF.

KiCad may stay open: only the saved files are read.

Usage: python3 assembly_pdf.py path/to/Probe-ably.kicad_pcb path/to/output.pdf
"""
import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile

import pcbnew

SCALE = 3.5        # 74 x 34 mm board -> 259 x 119 mm on A4 landscape
MIN_T, MAX_T = 0.35, 1.2   # mm, reference text height
GREY = "#C0C0C0"


def sch_title_block(sch):
    text = open(sch, encoding="utf-8").read()
    block = text[text.index("(title_block"):text.index("(lib_symbols")]
    get = lambda key: (re.search(r'\(' + key + r' "([^"]*)"\)', block) or [None, ""])[1]
    comments = dict(re.findall(r'\(comment (\d) "([^"]*)"\)', block))
    return get("title"), get("rev"), get("company"), comments


def fit_refs(path, sch, date):
    board = pcbnew.LoadBoard(path)
    mm, F = pcbnew.ToMM, pcbnew.FromMM
    title, rev, company, _comments = sch_title_block(sch)
    tb = board.GetTitleBlock()
    tb.SetTitle(title.split(":")[0] + ": assembly drawing, top side")
    tb.SetRevision(rev)
    tb.SetCompany(company)
    tb.SetDate(date)
    tb.SetComment(0, "References from F.Fab; values in the BOM. Bottom side: no parts.")
    # A ground pour on F.Cu (two-layer board) would fill the whole drawing in grey
    # and hide the pads: plot the pads and tracks only. The edge ring stays.
    for zone in board.Zones():
        if not zone.GetIsRuleArea() and not zone.GetZoneName().startswith("edge_ring"):
            zone.UnFill()
    for fp in board.GetFootprints():
        fp.Value().SetVisible(False)
        fp.BuildCourtyardCaches()
        cy = fp.GetCourtyard(pcbnew.F_CrtYd)
        if not cy.OutlineCount():
            continue
        bb = cy.BBox()
        w, h = mm(bb.GetWidth()), mm(bb.GetHeight())
        if len(fp.Pads()) == 2 and not fp.GetReference().startswith("D"):
            for g in fp.GraphicalItems():
                if g.GetLayer() == pcbnew.F_Fab and g.GetClass() != "PCB_TEXT":
                    g.SetLayer(pcbnew.User_9)
        n = len(fp.GetReference())
        size = max(MIN_T, min(MAX_T, max(w, h) * 0.8 / (n * 0.9), min(w, h) * 0.75))
        for t in fp.GraphicalItems():
            if t.GetClass() == "PCB_TEXT" and t.GetLayer() == pcbnew.F_Fab and "REFERENCE" in t.GetText():
                t.SetVisible(True)
                t.SetTextSize(pcbnew.VECTOR2I(F(size), F(size)))
                t.SetTextThickness(F(max(0.06, size * 0.12)))
                t.SetKeepUpright(True)
                t.SetTextAngleDegrees(90 if h > w * 1.3 else 0)
                t.SetPosition(pcbnew.VECTOR2I(bb.Centre().x, bb.Centre().y))
    pcbnew.SaveBoard(path, board)


def main(pcb, out):
    pcb, out = os.path.abspath(pcb), os.path.abspath(out)
    with tempfile.TemporaryDirectory() as tmp:
        proj = os.path.join(tmp, "proj")
        shutil.copytree(os.path.dirname(pcb), proj,
                        ignore=shutil.ignore_patterns("*-backups", "~*.lck", "*.pdf"))
        copy = os.path.join(proj, os.path.basename(pcb))
        sch = os.path.splitext(copy)[0] + ".kicad_sch"
        date = datetime.date.fromtimestamp(os.path.getmtime(pcb)).isoformat()
        fit_refs(copy, sch, date)
        svg = lambda name, layers, sheet: subprocess.run(
            ["kicad-cli", "pcb", "export", "svg", "--mode-single", "--layers", layers,
             "--black-and-white", "--page-size-mode", "0", "--scale", str(SCALE)]
            + ([] if sheet else ["--exclude-drawing-sheet"])
            + ["-o", os.path.join(tmp, name), copy], check=True, capture_output=True)
        svg("pads.svg", "F.Cu", False)
        svg("fab.svg", "Edge.Cuts,F.Fab", True)
        read = lambda name: open(os.path.join(tmp, name), encoding="utf-8").read()
        body = lambda text: text[text.index(">", text.index("<svg")) + 1:text.rindex("</svg>")]
        pads, fab = read("pads.svg").replace("#000000", GREY), read("fab.svg")
        # same page size and scale, so both files share coordinates; pads go underneath
        merged = fab[:fab.index(">", fab.index("<svg")) + 1] + body(pads) + body(fab) + "</svg>"
        with open(os.path.join(tmp, "merged.svg"), "w", encoding="utf-8") as f:
            f.write(merged)
        subprocess.run(["rsvg-convert", "-f", "pdf", "-o", out, os.path.join(tmp, "merged.svg")],
                       check=True, capture_output=True)
    print(f"assembly drawing: {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

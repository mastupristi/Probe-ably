"""Mounting holes H1, H2, H3: MountingHole_2.7mm_M2.5, for the Hammond 1551K. KiCad closed.

Ownership (pcbnew, KiCad 10.0.4): a removed footprint must not be freed by Python (keep thisown False);
a footprint added to the board belongs to the board (thisown False first),
otherwise the script crashes.
"""
import sys, pcbnew
LIB = "/usr/share/kicad/footprints/MountingHole.pretty"
NAME = "MountingHole_2.7mm_M2.5"
path = sys.argv[1]
b = pcbnew.LoadBoard(path)
holes = {"H1": (117.0, 102.75), "H2": (157.0, 131.25), "H3": (110.0, 131.25)}
removed = []
for fp in list(b.GetFootprints()):
    if fp.GetReference() in holes:
        b.Remove(fp)
        fp.thisown = False   # leaked on purpose: freeing it from Python crashes in the GC
        removed.append(fp)
for ref, (x, y) in holes.items():
    fp = pcbnew.FootprintLoad(LIB, NAME)
    print("loaded FPID:", fp.GetFPIDAsString(), flush=True)
    fp.SetFPID(pcbnew.LIB_ID("MountingHole", NAME))
    fp.SetReference(ref)
    fp.SetValue(NAME)
    fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    fp.SetAttributes(0x1c)   # board only, exclude from BOM and position files (as before)
    fp.thisown = False
    b.Add(fp)
pcbnew.SaveBoard(path, b)
for fp in b.GetFootprints():
    if fp.GetReference() in holes:
        print(fp.GetReference(), fp.GetFPIDAsString(), pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y), hex(fp.GetAttributes()), [pcbnew.ToMM(p.GetDrillSize().x) for p in fp.Pads()], flush=True)

# Third-party 3D models

The CERN-OHL-S v2 license of the project does **not** apply to the files in this folder. They belong to their authors, and the conditions of their publication continue to apply. They are here only to show the connectors in the KiCad 3D viewer. The files are not modified. The footprints in `../Probe-ably.pretty/` set the position and the rotation of each model.

| File | Component | Used by | Source | License |
|---|---|---|---|---|
| `HANXIA_HX-JN1.27-2x5-TP-H4.9_C42372555.step` | hanxia HX JN1.27-2x5 TP H4.9, LCSC [C42372555](https://www.lcsc.com/product-detail/C42372555.html) | J2, footprint `BoxHeader_2x05_P1.27mm_SMD` | EasyEDA 3D model for the LCSC part number | Not given in the file: the EasyEDA/LCSC terms of use apply |
| `HANXIA_HX-JN1.27-2x10-TP-H4.9_C42455947.step` | hanxia HX JN1.27-2x10 TP H4.9, LCSC [C42455947](https://www.lcsc.com/product-detail/C42455947.html) | J3, footprint `BoxHeader_2x10_P1.27mm_SMD` | EasyEDA 3D model for the LCSC part number | Not given in the file: the EasyEDA/LCSC terms of use apply |
| `SHF-105-01-L-D-SM-LC.stp` | Samtec SHF-105-01-L-D-SM-LC | Footprint `BoxHeader_2x05_P1.27mm_SMD_Universal`, not used on the board | Samtec, made with CADENAS PARTsolutions (file header) | [CC BY-ND 4.0](https://creativecommons.org/licenses/by-nd/4.0/), given in the file header |

Data from the STEP headers, to find the origin of each file:
- `HANXIA_HX-JN1.27-2x5-TP-H4.9_C42372555.step`: internal name `IDC-SMD_10P-P1.27-3220-10-0300-00.STEP`, SolidWorks 2020. This is the name of a CNC Tech part (3220-10-0300-00). EasyEDA also made the footprint of C42372555 from this part. Thus the geometry can come from CNC Tech, not from hanxia.
- `HANXIA_HX-JN1.27-2x10-TP-H4.9_C42455947.step`: internal name `CONN-TH_16P-P1.27`, SolidWorks 2021.
- `SHF-105-01-L-D-SM-LC.stp`: organization CADENAS, system PARTsolutions, license in the author field.

If the models are not available, KiCad still opens the board. The 3D viewer then does not show J2 and J3.

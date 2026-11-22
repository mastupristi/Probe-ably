# Datasheets

English | [Italiano](datasheets.it.md)

This document gives the documents used for the design of the board, with links to the official sources. The PDF files are not in the repository: the copyright of the manufacturers does not permit their distribution. [component-selection.en.md](component-selection.en.md) describes the selected components, with the reasons and the alternatives.

The "Document" column gives the revision read during the design. If the manufacturer publishes a newer revision, examine the differences before you change the circuit.

## Integrated circuits

| Ref. | Component | Document | Manufacturer | LCSC |
|---|---|---|---|---|
| U4 | FTDI FT2232HL | FT_000061, version 2.10 | [FTDI datasheet list](https://ftdichip.com/document/usb-ic-data-sheets/) | [C27882](https://www.lcsc.com/product-detail/C27882.html) |
| U1 | TECH PUBLIC USBLC6-2SC6 | LCSC datasheet of the part used | - | [C2827654](https://www.lcsc.com/product-detail/C2827654.html) |
| U1 | ST USBLC6-2 (original part, for the layout note on VBUS) | DS4260, rev. 7 | [ST datasheet](https://www.st.com/resource/en/datasheet/usblc6-2.pdf) | - |
| U2 | TI TLV76733DRVR | SLVSE84D | [TI page](https://www.ti.com/product/TLV767), [datasheet](https://www.ti.com/lit/ds/symlink/tlv767.pdf) | [C2848334](https://www.lcsc.com/product-detail/C2848334.html) |
| U3 | Microchip 93LC56BT-I/OT | DS20001794J | [Microchip datasheet](https://ww1.microchip.com/downloads/aemDocuments/documents/MPD/ProductDocuments/DataSheets/93AA56X-93LC56X-93C56X-2-Kbit-Microwire-Compatible-Serial-EEPROM-Data-Sheet.pdf) | [C190271](https://www.lcsc.com/product-detail/C190271.html) |
| U5, U6 | TI SN74AVC4T245PW | SCES576I | [TI page](https://www.ti.com/product/SN74AVC4T245), [datasheet](https://www.ti.com/lit/ds/symlink/sn74avc4t245.pdf) | [C81461](https://www.lcsc.com/product-detail/C81461.html) |
| U7 | TI SN74LVC1G3157DBVR | SCES424O | [TI page](https://www.ti.com/product/SN74LVC1G3157), [datasheet](https://www.ti.com/lit/ds/symlink/sn74lvc1g3157.pdf) | [C10426](https://www.lcsc.com/product-detail/C10426.html) |
| U8, U9 | TI TPD4E02B04DQAR | SLVSD85B | [TI page](https://www.ti.com/product/TPD4E02B04), [datasheet](https://www.ti.com/lit/ds/symlink/tpd4e02b04.pdf) | [C106794](https://www.lcsc.com/product-detail/C106794.html) |

## Transistors, crystal, LEDs, ferrite beads

| Ref. | Component | Document | Manufacturer | LCSC |
|---|---|---|---|---|
| Q1 | hongjiacheng BSS138 | Rev. 2.1 | - | [C7420339](https://www.lcsc.com/product-detail/C7420339.html) |
| Q2 | hongjiacheng MMBT3904 | Rev. 2.0 | - | [C7420353](https://www.lcsc.com/product-detail/C7420353.html) |
| Y1 | ECS ECS-120-10-33B-CKM-TR, 12 MHz | ECS-33B series | [ECS datasheet](https://ecsxtal.com/store/pdf/ECS-33B.pdf) | [C2450718](https://www.lcsc.com/product-detail/C2450718.html) |
| D1, D5 | KENTO KT-0805G, green | LCSC datasheet | - | [C2297](https://www.lcsc.com/product-detail/C2297.html) |
| D2, D3 | NationStar NCD0805R1, red | LCSC datasheet | - | [C84256](https://www.lcsc.com/product-detail/C84256.html) |
| D4 | KENTO KT-0805Y, yellow | LCSC datasheet | - | [C2296](https://www.lcsc.com/product-detail/C2296.html) |
| FB1 | Sunlord GZ2012D601TF | LCSC page | - | [C1017](https://www.lcsc.com/product-detail/C1017.html) |
| FB2, FB3 | Murata BLM18PG121SN1D | LCSC page | - | [C14709](https://www.lcsc.com/product-detail/C14709.html) |

## Connectors

| Ref. | Component | Document | Manufacturer | LCSC |
|---|---|---|---|---|
| J1 | SHOU HAN TYPE-C 16PIN 2MD(073), USB-C | LCSC datasheet | - | [C2765186](https://www.lcsc.com/product-detail/C2765186.html) |
| J2 | hanxia HX JN1.27-2x5 TP H4.9 | LCSC drawing | - | [C42372555](https://www.lcsc.com/product-detail/C42372555.html) |
| J3 | hanxia HX JN1.27-2x10 TP H4.9 | LCSC drawing | - | [C42455947](https://www.lcsc.com/product-detail/C42455947.html) |

## Passive components

For resistors and capacitors, the data on the LCSC page is sufficient.

| Component | LCSC |
|---|---|
| Samsung CL21A475KAQNNNE, 4.7 µF 25 V X5R 0805 | [C1779](https://www.lcsc.com/product-detail/C1779.html) |
| Samsung CL05B104KO5NNNC, 100 nF 16 V X7R 0402 | [C1525](https://www.lcsc.com/product-detail/C1525.html) |
| FH 0402CG150J500NT, 15 pF 50 V C0G 0402 | [C1548](https://www.lcsc.com/product-detail/C1548.html) |
| UNI-ROYAL 0402WGF, 0402 resistors 1% | [C17168](https://www.lcsc.com/product-detail/C17168.html) (0 Ω), [C25092](https://www.lcsc.com/product-detail/C25092.html) (22 Ω), [C25076](https://www.lcsc.com/product-detail/C25076.html) (100 Ω), [C11702](https://www.lcsc.com/product-detail/C11702.html) (1 kΩ), [C25879](https://www.lcsc.com/product-detail/C25879.html) (2.2 kΩ), [C25900](https://www.lcsc.com/product-detail/C25900.html) (4.7 kΩ), [C25905](https://www.lcsc.com/product-detail/C25905.html) (5.1 kΩ), [C25744](https://www.lcsc.com/product-detail/C25744.html) (10 kΩ), [C25752](https://www.lcsc.com/product-detail/C25752.html) (12 kΩ), [C25768](https://www.lcsc.com/product-detail/C25768.html) (22 kΩ), [C25792](https://www.lcsc.com/product-detail/C25792.html) (47 kΩ), [C25741](https://www.lcsc.com/product-detail/C25741.html) (100 kΩ) |

## Application notes and enclosure

| Document | Use | Link |
|---|---|---|
| FTDI AN_129, FT_000183 version 1.1: JTAG with MPSSE | JTAG pin assignment on channel A | [FTDI PDF](https://ftdichip.com/wp-content/uploads/2020/08/AN_129_FTDI_Hi_Speed_USB_To_JTAG_Example.pdf) |
| FTDI AN_121, FT_000162 version 1.0: EEPROM user area | EEPROM type and string space | [FTDI application note list](https://ftdichip.com/document/application-notes/) |
| Hammond 1551K, drawing of 31.08.2023 | PCB shape and mounting holes | [Hammond PDF](https://www.hammfg.com/files/parts/pdf/1551KBK.pdf) |
| Hammond 1591XXM | Alternative enclosure (refer to [component-selection.en.md](component-selection.en.md)) | [Hammond page](https://www.hammfg.com/part/1591XXMBK) |

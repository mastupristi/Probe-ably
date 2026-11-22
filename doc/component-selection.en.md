# Components

English | [Italiano](component-selection.it.md)

This document gives the components of the board, the reason for each selection and the alternatives that were examined. [design.en.md](design.en.md) describes how the circuit operates. The full JLCPCB bill of materials is in [`Probe-ably/production/bom.csv`](../Probe-ably/production/bom.csv). [datasheets.en.md](datasheets.en.md) gives the datasheets used, with links to their sources.

## Criteria

- **Assembly:** JLCPCB assembles all the SMD components, connectors included. Thus each component has an LCSC code, in the `LCSC`, `JLC` and `MFR.Part #` fields of the symbols.
- **Passive components:** 0402 and JLCPCB Basic class where possible. A larger package only for a specified reason. For example, the 4.7 µF capacitors are 0805 parts for 25 V, to decrease the capacitance loss with voltage.
- **Alternatives:** each active component has 2-3 alternatives with their LCSC codes. "Same footprint" tells if you can install an alternative without a change to the PCB.
- **Prices and stock** are not in this document because they change. Examine them on LCSC and JLCPCB before each order.

## FT2232H

| Component | LCSC | Package | Same footprint |
|---|---|---|---|
| **FTDI FT2232HL-REEL (used)** | C27882 | LQFP-64 | - |
| FTDI FT2232HL-TRAY | C1521564 | LQFP-64 | Yes |
| FTDI FT2232HQ | C3025148 | QFN-64 | No |

This is the most expensive component of the board. In the first batch, it is soldered by hand. For this reason, **U4 is not in the JLCPCB BOM** (option "Exclude from bill of materials" on the symbol). To get it assembled by JLCPCB, remove the exclusion and make the production files again. The footprint of U4 has no solder paste (margin −1 mm). If JLCPCB assembles U4, put the paste back.

The QFN-64 version has a center pad and a different symbol. The FT2232H-56Q needs a different symbol and a different pinout.

## EEPROM

| Component | LCSC | Package | Same footprint |
|---|---|---|---|
| **Microchip 93LC56BT-I/OT (used)** | C190271 | SOT-23-6 | - |
| Microchip 93LC46BT-I/SN | C16253 | SOIC-8 | No |
| Microchip 93LC56BT-I/SN | C6164 | SOIC-8 | No |

The FT2232H needs a 16-bit Microwire EEPROM of the 93Cxx family, for 3.0-3.6 V and at least 1 Mbit/s (FT2232H datasheet; FTDI AN_121, §1.2). LCSC shows "SPI" in the interface field, but this is only a catalog label. The Microchip suffix is the important item:

| Series | Voltage | Word | Correct? |
|---|---|---|---|
| 93LCxxB | 2.5-5.5 V | 16 bits | **Yes** |
| 93AAxxB | 1.8-5.5 V | 16 bits | Yes |
| 93LCxxC | 2.5-5.5 V | 8 or 16 bits, ORG pin | Yes, with ORG high |
| 93LCxxA | 2.5-5.5 V | 8 bits | No |
| 93CxxB | **4.5-5.5 V** | 16 bits | No: it does not operate at 3.3 V |

LCSC does not have the 93LC46B in SOT-23. The 93LC56B gives the same string space to the FT2232H (FTDI AN_121), and it operates at 2 MHz above 2.5 V.

## Level translators

| Component | LCSC | Package | Same footprint |
|---|---|---|---|
| **2 × TI SN74AVC4T245PWR (used)** | C81461 | TSSOP-16 | - |
| 2 × Nexperia 74AVC4T245PW,118 | C80082 | TSSOP-16 | Yes, confirm the pinout on the AVC datasheet |
| 2 × Nexperia 74AVCH4T245PW,118 | C426697 | TSSOP-16 | Yes |
| 2 × Diodes 74AVC4T245T16-13 | not on LCSC (Mouser) | TSSOP-16 | Yes, same pinout as TI |

- TI pinout: VCCA 1, 1DIR 2, 2DIR 3, 1A1 4, 1A2 5, 2A1 6, 2A2 7, GND 8 and 9, 2B2 10, 2B1 11, 1B2 12, 1B1 13, 2OE 14, 1OE 15, VCCB 16.
- **Diodes:** VCC 0.8-3.6 V, absolute maximum 4.6 V, IOFF, −40…+125 °C. The delays are almost the same as TI. The calculated maximum TCK changes by 3% or less, and the available MPSSE steps do not change. The datasheet does not give a limit for the input edge rate (TI: 5 ns/V). This part is only useful if you buy it separately and solder it by hand.
- **Nexperia AVCH:** it has bus-hold on the inputs, which keeps the last level. The 100 kΩ resistors would then be unnecessary, but you must examine the effect of bus-hold on TDO and SWDIO.
- **Not selected:** TXU (only necessary for 5 V targets), NLSV4T244 and NLSV2T244 (difficult to get or expensive), 74LVC8T245 (the board would need 4), 74LVC1T45 and 74LVC2T45 (no OE), TXS and TXB (automatic direction, not applicable to JTAG/SWD).

## Data return selector

| Component | LCSC | Package | Same footprint |
|---|---|---|---|
| **TI SN74LVC1G3157DBVR (used)** | C10426 | SOT-23-6 | - |
| UMW SN74LVC1G3157DBVR | C3040658 | SOT-23-6 | Yes (clone, datasheet not read) |
| Nexperia 74LVC1G157GV,125 | C503437 | TSOP-6 | No |

The SN74LVC1G3157 is an SPDT analog switch for 1.65-5.5 V, with a delay of approximately 0.5 ns. In this circuit, it operates as a multiplexer. S low connects A to B1 (pin 3). S high connects A to B2 (pin 1). LCSC does not have the TI SN74LVC1G157.

## ESD on the target side

| Component | LCSC | Package | Same footprint |
|---|---|---|---|
| **2 × TI TPD4E02B04DQAR (used)** | C106794 | USON-10 | - |
| 2 × Tech Public TPD4E02B04DQAR-TP | C2841426 | USON-10 | Yes, to be checked |
| 2 × TI TPD4E1U06DBVR | C124691 | SOT-23-6 | No |

Standoff 3.6 V, 0.25 pF, clamp 8.8 V at 5 A TLP. The TPD4E1U06 has a standoff of 5.5 V and a clamp of 11 V at 1 A, thus it gives less protection to the translators. The USON package is very small: it is difficult to repair by hand.

## Target detection and reset

| Function | Component | LCSC | Notes |
|---|---|---|---|
| Detection (Q2) | **hongjiacheng MMBT3904 (used)** | C7420353 | SOT-23: 1 B, 2 E, 3 C |
| Detection (Q2) | JSMSEMI MMBT3904 | C916374 | Same footprint |
| Detection (Q2) | GOODWORK MMBT3904 | C909754 | Same footprint |
| Reset (Q1) | **hongjiacheng BSS138 (used)** | C7420339 | Rds(on) max 3 Ω at 4.5 V; VGS(th) 0.8-1.6 V |
| Reset (Q1) | onsemi BSS138 | C52895 | Rds(on) max 6 Ω at 4.5 V |
| Reset (Q1) | YANGJIE BSS138 | C400505 | 3 Ω at 4.5 V |
| Reset (Q1) | JSCJ BSS138 | C78284 | 6 Ω at 4.5 V |

- Do not use a MOSFET for the target detection. The threshold of the BSS138 goes up to 1.6 V, which is too near the 1.65 V minimum of VTref.
- Do not use the 2N7002 for the reset. Its threshold can be too near the 3.3 V on the gate.

## 3.3 V LDO

| Component | LCSC | Notes |
|---|---|---|
| **TI TLV76733DRVR (used)**, WSON-6 2 × 2 mm | C2848334 | 1 A; VIN 2.5-16 V, absolute maximum 18 V; dropout 1.4 V max at 1 A (approximately 0.3 V at 220 mA); RθJA 77.7 °C/W |
| TI TLV75533PDRVR, WSON-6 | C2861750 | Same footprint, but pins 2 and 5 are different. **Not selected:** VIN absolute maximum 6 V. The VBUS peak when you connect the cable is higher |
| AMS1117-3.3, SOT-223 | C6186 | Different footprint; dropout 1.1 V, at the limit with VBUS at 4.4 V |

On the TLV76733, pin 2 (SNS) connects to OUT and pin 5 connects to GND. With 0.2 A and 50 °C ambient, the junction is at approximately 84 °C.

## 12 MHz crystal

| Component | LCSC | Load | Capacitors | Notes |
|---|---|---|---|---|
| **ECS ECS-120-10-33B-CKM-TR (used)** | C2450718 | 10 pF | 15 pF, C1548 | ±10 ppm, stability ±10 ppm at −20…+70 °C, ESR 100 Ω, C0 3 pF, drive level 200 µW (estimate approximately 142 µW) |
| TOGNJING XTM32012000JT00351001 | C37635368 | 12 pF | 18 pF, C1549 | ±10/±10 ppm, ESR 80 Ω, drive level 200 µW |
| HCI XC32M4-12.000-F10NNFT | C2842186 | 10 pF | 15 pF, C1548 | ±15 ppm at −30…+85 °C, drive level 300 µW, AEC-Q200 |
| JSCJ CJ13-120001210B20 | C2875246 | 12 pF | 18 pF | **Not selected:** maximum drive level 100 µW, the estimate is approximately 120 µW |
| YXC X322512MSB4SI | C9002 | 20 pF | 33 pF | **Not selected:** estimated drive level up to approximately 330 µW, against 200 µW permitted |

All are SMD 3225 parts with 4 pads. The FT2232H needs ±30 ppm. The load capacitors are approximately 2 × (CL − 3 pF of stray capacitance): 15 pF for a 10 pF load, 18 pF for a 12 pF load.

## USB-C and USB ESD

| Function | Component | LCSC | Notes |
|---|---|---|---|
| Connector | **SHOU HAN TYPE-C 16PIN 2MD(073) (used)** | C2765186 | Already assembled and tested on other boards of the designer |
| Connector | GCT USB4105-GF-A | C3020560 | The part for which the KiCad footprint is drawn |
| Connector | HRO TYPE-C-31-M-12 | C165948 | Different footprint |
| ESD | **TECH PUBLIC USBLC6-2SC6 (used)** | C2827654 | Clone of the ST part |
| ESD | ST USBLC6-2SC6 | C7519 | Same footprint |

Footprint: `Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal`. The table compares the EasyEDA/JLCPCB land pattern of C2765186 with the KiCad footprint (dimensions in mm, y from the peg holes):

| Item | SHOU HAN | KiCad | Result |
|---|---|---|---|
| Pitch and assignment of the 12 contacts | −3.2 … +3.2 | Same | Equal |
| Contact row, y | −3.675 | −3.68 | Equal |
| Signal contacts | 0.3 × 1.1 | 0.3 × 1.15 | Equal |
| Power contacts | 0.55 × 1.1 | 0.6 × 1.15 | Footprint slightly wider |
| Peg holes, x | ±2.89 | ±2.89 | Equal |
| Peg holes, diameter | approximately 0.7 | 0.65 | Slightly smaller in KiCad |
| Shield, x | ±4.325 | ±4.32 | Equal |
| Rear shield, y | −3.125 | −3.105 | 0.02 difference |
| Front shield, y | +1.075 | +1.075 | Equal |

The name of the shield is `SH` in the KiCad 10 symbol and footprint.

## Target connectors

**J2, 10 pins, 1.27 mm:**

| Component | LCSC | Notes |
|---|---|---|
| **hanxia HX JN1.27-2x5 TP H4.9 (used)** | C42372555 | Shrouded header with notch, body 12.65 × 5.0 mm, height 5.2 mm, no pegs. The recommended pad is 0.74 × 2.50 mm, inside the footprint pads. "Flash" gold contacts |
| Samtec SHF-105-01-L-D-SM | C5188550 | Gold, no pegs: it fits the same footprint |

**J3, 20 pins, 1.27 mm:** hanxia HX JN1.27-2x10 TP H4.9, `C42455947`, the same series as the 10-pin part: body 19.0 × 5.0 mm, height 5.2 mm, no pegs.

- The footprint `Probe-ably:BoxHeader_2x05_P1.27mm_SMD` has pads from 0.635 mm to 3.425 mm from the center of the connector, 0.74 mm wide, and **no holes**. It is correct for the parts without pegs (hanxia, Samtec SHF without `-LC`, CNC Tech 3220-10-0300-00, Würth 62731020621). It is not correct for Samtec `-LC` or FTSH `-A`. The library also keeps the old footprint `..._Universal` with holes, which is not used.
- A solid triangle on the silkscreen, above the outer corner of pad 1, shows pin 1. **The notch of the connector goes on that side**, the odd-pin side. The hanxia drawing does not give pin numbers, thus examine the rotation in the JLCPCB preview.
- The original connector of the Olimex ARM-JTAG-20-10, All Connectors HAB-VCR-010-LF, is not on LCSC. CNC Tech and Würth are also not on LCSC.
- Test the mating with Samtec FFSD cables. The dimensions are compatible, but the insertion depth is not verified.
- 3D models: hanxia from EasyEDA for J2 and J3, Samtec for SHF, in `Probe-ably/3dModels/`.

## Passive components

One code is sufficient for each passive component, because there are many equivalent parts.

| Value | Where | LCSC |
|---|---|---|
| 100 Ω 0402 | Series on the 6 signals to the target (R15-R20) and on the reset drain (R30) | C25076 |
| 22 Ω 0402 1% | Series on VTref (R27) | C25092 |
| 10 kΩ 0402 | OE pull-ups (R32-R34), EEPROM pull-ups (R5-R7); pull-downs of FT_TCK, FT_TDI, FT_TMS (R37-R39) and of TDO_A (R12); green LEDs (R3, R44) | C25744 |
| 4.7 kΩ 0402 | Pull-down of the reset gate (R29); user LEDs (R35, R40) | C25900 |
| 22 kΩ 0402 | Pull-up of nRESET to VTREF (R36) | C25768 |
| 100 kΩ 0402 | Target-side nodes (R21-R23, R25), SWDIO_RD_A (R13), VTREF (R28), target detection (R42, R43). R24 and R26 not fitted | C25741 |
| 47 kΩ 0402 | Base of the target detection (R41) | C25792 |
| 1 kΩ 0402 | RESET# of the FT2232H (R10), activity LED (R4), SWO (R11) | C11702 |
| 0 Ω 0402 | Pin 9 of the connector to ground (R31) | C17168 |
| 2.2 kΩ 0402 | EEPROM, DO-DI (R8) | C25879 |
| 5.1 kΩ 0402 | CC1, CC2 (R1, R2) | C25905 |
| 12 kΩ 0402 1% | REF of the FT2232H (R9) | C25752 |
| 15 pF 0402 C0G | Crystal load (C4, C5) | C1548 |
| 100 nF 0402 | Bypass, LDO input (C25), VBUS near the USB ESD part (C26) | C1525 |
| 1 µF 0402 | VTREF (C24), **not fitted** | C52923 |
| 4.7 µF 0805 25 V X5R | LDO input and output (C1, C2), VCORE (C14), VPHY (C15), VPLL (C17) | C1779 |
| Ferrite bead 0805, 600 Ω | VBUS (FB1) | C1017 |
| Ferrite bead 0603, 120 Ω | VPHY, VPLL (FB2, FB3) | C14709 |
| LED 0805 green | Power (D1), VTref (D5): KT-0805G | C2297 |
| LED 0805 red | Activity (D2), user 1 (D3): NCD0805R1 | C84256 |
| LED 0805 yellow | User 2 (D4): KT-0805Y | C2296 |

The red LED is much more efficient than the green LED. For this reason, the user LEDs, which can stay on, have 4.7 kΩ, and the green LEDs have 10 kΩ. The brightness changes much from one LED to another.

## Enclosure

The PCB is **74 × 34 mm, with two opposite corners cut**. This is the maximum PCB size for the **Hammond 1551K** plastic enclosure (80 × 40 × 20 mm). The end walls of the enclosure also hold the board in position. The USB-C connector is on the left short edge.

| Enclosure | Outside (mm) | Does the PCB fit? | Attachment |
|---|---|---|---|
| **Hammond 1551K** (BK, GY, FL) | 80 × 40 × 20 | Yes, exactly | H1 and H2 are on the #2 posts of the enclosure, self-tapping screws 1551ATS100 |
| **Hammond 1591XXM** (BK, GY) | 86.2 × 57.0 × 28.8 | Yes: there are 35.5 mm between the corner posts, and the USB side touches the wall | The PCB posts are below the board edge: cut them and use spacers |

- **Holes:** H1-H4, Ø2.7 mm, not plated. Use #2 screws in the posts of the 1551K, and M2.5 spacers in the other cases.
- **J2 and J3 are vertical:** the cable goes in from the top. A closed enclosure needs a slot in the lid above the connectors.
- **USB-C:** the front of the connector body is at the PCB edge. In the 1551K, the receptacle is approximately 2.4 mm behind the outer surface of the wall. Make the hole as wide as the molded part of the plug.
- **LEDs:** you see them through holes or light pipes in the lid.
- Other enclosures were also examined: Takachi PF8 (the PCB does not fit: 72.3-72.8 mm available), OKW Soft-Case S (too low) and the Hammond 1455 aluminum boxes (they would need a rectangular PCB, 39 mm wide). No enclosure with holes for USB-C and 1.27 mm connectors is available. The alternatives are a 3D-printed enclosure or a lid made as a PCB.

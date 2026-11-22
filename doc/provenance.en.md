# Origin of each part of the design

English | [Italiano](provenance.it.md)

For each block of the circuit, this document gives the board or the document that it comes from, and how much confidence it has. The comparisons use the netlists and the configuration files of the reference boards. **Nobody has built the full board yet.** A block copied from a board that operates decreases the risk, but it does not prove the combination.

[design.en.md](design.en.md) describes the circuit. Block diagram: [block-diagram.en.svg](block-diagram.en.svg), in Italian [block-diagram.it.svg](block-diagram.it.svg).

## Confidence level

| Level | Meaning |
|---|---|
| **Copied** | Same circuit as a board that exists |
| **Same topology** | Same idea on a different board, with different components or values |
| **From standard** | It follows a published standard, for example an Arm pinout |
| **From datasheet** | It follows the datasheet, but no reference board does it |
| **Original** | A decision of this design, to be tested on the bench |

## Reference boards and documents

| Reference | What was read | Notes |
|---|---|---|
| `FlexiSwitch-USB` | Netlist and symbols | A different board of the designer, built and operational |
| [Steppenprobe](https://github.com/diegoherranz/steppenprobe) | Netlist exported from its `.kicad_sch`, `steppenprobe.cfg` | Open source, with its cfg in OpenOCD. It is the nearest reference to Probe-ably |
| [Neofoxx JTAG-SWD-adapter V4](https://github.com/Neofoxx/JTAG-SWD-adapter) | Netlist of `HW/V4` | Open source, with Gerber files and BOM |
| [ach-jtag](https://github.com/lipro/ach-jtag/wiki) | Pin table in the wiki | Documentation only, no schematic |
| [OpenOCD](https://github.com/openocd-org/openocd) | `src/jtag/drivers/ftdi.c`, the cfg files in `tcl/interface/ftdi/` | The code that really controls the board |
| TI SN74AVC4T245 (SCES576) | Datasheet | Primary source for the translators |
| [Olimex ARM-JTAG-SWD](https://www.olimex.com/Products/ARM/JTAG/ARM-JTAG-SWD/), ARM-USB-TINY-H, ARM-USB-OCD | Schematic of ARM-JTAG-SWD rev. A, manual of ARM-USB-TINY-H, pin assignment of ARM-USB-OCD | Commercial products with cfg files in OpenOCD. Olimex does not publish the schematic of its FT2232H probes. The ARM-JTAG-SWD adapter confirms the SWD topology |
| [arm8686 FT2232HL-Board](https://github.com/arm8686/FT2232HL-Board) | Schematic V3.6 and OpenOCD manual | A development board, not a probe: no block comes from it. It gave the idea of a PCB made for an enclosure |

## Block by block

| Block | Level | Origin | Differences |
|---|---|---|---|
| USB-C, 5.1 kΩ on CC | Copied | `FlexiSwitch-USB` | None |
| USBLC6-2SC6, with the data lines through the component | Copied | `FlexiSwitch-USB`, with separate nets on the two sides | None |
| LEDs, symbols and values | Copied | `FlexiSwitch-USB` | Footprint `LED_0805_2012Metric`; yellow D4 added with the same circuit as D3; D5 (VTref) is on the target detection |
| FT2232H: REF, EEPROM, LC filters, crystal | Copied | FTDI datasheet, with the same structure as Steppenprobe | 2.2 kΩ against 2 kΩ on the EEPROM; 15 pF calculated for the selected crystal, against 27 pF; RESET# with 1 kΩ against 10 kΩ |
| 100 Ω in series with the signals to the target | Copied | Steppenprobe, same value on all the signals | None |
| Reset with a MOSFET | Same topology | Steppenprobe: gate on an ADBUS pin with 10 kΩ to ground, drain with 100 Ω to the target. In OpenOCD, `xt_kc705_ml605.cfg` uses the same line `nSRST -ndata 0x0020` | BSS138 against 2N7002; 4.7 kΩ against 10 kΩ on the gate; 22 kΩ pull-up to the target against 10 kΩ |
| SWDIO write: channel from TDI with its own OE | Same topology | Steppenprobe: buffer from TDI to TMS with OE on ADBUS6, `SWDIO_OE -ndata 0x0040`: **same pin and same polarity**. Olimex ARM-JTAG-SWD: same circuit with 74LVC126 | A translator instead of a single buffer |
| TMS and TDI off in SWD mode | Same topology | Steppenprobe: OE on `SWD_EN` | ADBUS7 against ADBUS5, same `-data` polarity |
| TDO/SWDIO selector to ADBUS2 | Same topology | Steppenprobe: 74LVC1G125 + 1G126. Neofoxx: 74LVC157A | **The 1G3157 analog switch is an original decision.** The signal does not go through a second buffer |
| SWO on BDBUS1 | Same topology | Steppenprobe: a switch selects RX or TDO to BDBUS1. ach-jtag: same pin, RXD/SWO. Olimex ARM-JTAG-SWD connects SWO to RTCK (ADBUS7), where OpenOCD does not read it | R11 (1 kΩ) always fitted, with R12 (10 kΩ), instead of the switch |
| ESD on the signals to the target | Same topology | Neofoxx: SRV05-4. Steppenprobe has no ESD on the target side | TPD4E02B04, selected for its 3.6 V standoff |
| 10-pin target connector, pin 9 with 0 Ω | Copied | Olimex ARM-JTAG-20-10 | New footprint |
| 20-pin target connector in parallel | From standard | Arm Cortex Debug+ETM pinout | No reference board has the two connectors together |
| 74AVC4T245 with fixed DIR pins | From datasheet | TI, function table. No reference board uses it in this way | The reference boards use single buffers. Steppenprobe reads at 3.3 V: with a 1.8 V target, a 74LVC does not guarantee the high level. The dual-supply translator solves this problem |
| 10 kΩ pull-ups on the OE inputs, nOE_MAIN | From datasheet | TI recommends a pull-up on OE. Steppenprobe has the same pull-up on `SWDIO_OE_N` | In Steppenprobe, TCK is always enabled |
| Target detection (Q2 on ACBUS6) | **Original** | ach-jtag uses ACBUS0-2 as detection inputs, but it does not describe the circuit. NPN with a divider on the base: a usual circuit, values simulated with ngspice | Test with VTref at 1.65 V and at 3.6 V |
| 100 kΩ resistors on the target-side nodes | **Original** | TI rule: the inputs are always active and must not float. No reference board has them | Pull-down on TCK and TDO, pull-up to VTref on TMS/SWDIO and TDI. Examine the value on the bench |
| VTref: 22 Ω in series and 100 kΩ to ground | Same topology | Steppenprobe: 100 Ω to Vdrive | Different value; the 100 kΩ to ground is original |
| TLV76733 LDO | From datasheet | Thermal calculation and simulation of the VBUS peak when you connect the cable | Steppenprobe uses an XC6206 |

## Items without a reference board

Examine these items first on the bench:

1. The 74AVC4T245 on a debug interface, with the maximum TCK speed.
2. The 1G3157 analog switch on the TDO path.
3. The 100 kΩ resistors on the target-side nodes.
4. The target detection.

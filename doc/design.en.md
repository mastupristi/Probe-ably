# Circuit description

English | [Italiano](design.it.md)

Probe-ably is a JTAG/SWD probe with an FTDI FT2232H. It operates with the `ftdi` driver of OpenOCD. This document describes the circuit and the reasons for each design decision. The components and their alternatives are in [component-selection.en.md](component-selection.en.md). The boards that each block comes from are in [provenance.en.md](provenance.en.md).

Schematic: [`Probe-ably/Probe-ably.pdf`](../Probe-ably/Probe-ably.pdf). Block diagram: [block-diagram.en.svg](block-diagram.en.svg), in Italian [block-diagram.it.svg](block-diagram.it.svg).

**Status:** the design is complete. Nobody has built or tested the board yet. The values of speed, current and temperature are calculations from the datasheets, not measurements.

## Range of use

- **Targets from 1.65 V to 3.6 V** (VTref), JTAG and SWD. The probe does not support 5 V targets: the translators have an absolute maximum of 4.6 V, and 5 V causes damage to them. The silkscreen shows this limit (`MAX 3.6V`).
- **The probe does not supply power to the target.** VTref is only a voltage reference for the target side of the translators.
- **Connect one target at a time:** J2 (10 pins) and J3 (20 pins) are in parallel.
- **The probe is not isolated:** the ground of the target connects to the ground of the PC (refer to "Noisy targets and isolation").
- The probe is compatible with **OpenOCD 0.12.0** and with the development version. The configuration file is [`tools/openocd/probe-ably.cfg`](../tools/openocd/probe-ably.cfg).

## Structure

```
USB-C ── ESD ── FT2232H ── 74AVC4T245 translators ── 100 Ω ── ESD ── J2 (10 pins) / J3 (20 pins)
  │              │  channel A: MPSSE (JTAG/SWD)          ▲
  └─ LDO 3.3 V   │  channel B: serial port (SWO)         └─ VTref from the target
                 └─ EEPROM 93LC56B, 12 MHz crystal
```

Side A of the translators is at 3.3 V. VTref supplies side B, thus the signal levels to the target follow the target voltage. The FT2232H never connects directly to the target.

## Translators and signal paths

There are two SN74AVC4T245 (U5, U6). **Each direction has its own channel, and the DIR pins have fixed connections.** Thus there is no direction logic and no contention on the FT2232H side. Three GPIO pins of the FT2232H control the OE inputs.

| Chip | Channel | Signal | J2 pin | Direction | OE |
|---|---|---|---|---|---|
| U5 | 1A1 → 1B1 | TCK/SWCLK | 4 | to the target | nOE_MAIN |
| U5 | 1A2 → 1B2 | spare, inputs to ground | - | - | nOE_MAIN |
| U5 | 2B1 → 2A1 | TDO/SWO, to the selector | 6 | to the probe | nOE_MAIN |
| U5 | 2B2 → 2A2 | SWDIO read, to the selector | 2 | to the probe | nOE_MAIN |
| U6 | 1A1 → 1B1 | SWDIO write, from TDI of the FT2232H | 2 | to the target | nOE_SWD |
| U6 | 1A2 → 1B2 | spare, inputs to ground | - | - | nOE_SWD |
| U6 | 2A1 → 2B1 | TMS | 2 | to the target | nOE_JTAG |
| U6 | 2A2 → 2B2 | TDI | 8 | to the target | nOE_JTAG |

- **Data return selector (U7, SN74LVC1G3157):** an analog switch connects ADBUS2 (TDO of the MPSSE) to TDO in JTAG mode or to SWDIO in SWD mode. nOE_JTAG controls the S input: low (JTAG) selects TDO, high (SWD) selects SWDIO.
- **Bidirectional SWDIO:** SWDIO uses two channels, one for each direction. The read channel (U5) is always on. nOE_SWD (ADBUS6) turns on the write channel (U6). OpenOCD controls ADBUS6 at each transaction with the `SWDIO_OE` signal. No chip changes its direction: the probe only turns off an output.
- **Pin 2 of the connector (TMS/SWDIO):** three channels connect to this pin: TMS, SWDIO write and SWDIO read. Each channel has its own 100 Ω resistor.
- **TDI is separate from SWDIO:** in SWD mode, pin 8 stays in high impedance. If TDI used the SWDIO channel, it would continue to switch. It could then fight with a target that uses JTDI as a GPIO.
- **Without a target:** R28 (100 kΩ) keeps VTref at 0 V. When a supply is at 0 V, the 74AVC4T245 sets both ports to high impedance.
- **100 Ω series resistors** are on all the signals to the target (R15-R20, and R30 on nRESET). If a pin has a short circuit to 3.6 V, the current stays below 36 mA. This is in the ±50 mA absolute maximum of the outputs. With 47 Ω, the current would be more than this limit.
- **ESD:** two TPD4E02B04 (U8, U9) are on the connector side of all the lines, VTref included. Standoff 3.6 V, 0.25 pF.

### Resistors on the target-side nodes

The inputs of the 74AVC4T245 are always active, also on the disabled side. Do not let them float. For this reason, each B node has a 100 kΩ resistor. The A-side nodes also have resistors:

| Node | Resistor | To | Reason |
|---|---|---|---|
| TCK, TDO | R21, R22 | GND | Low idle level |
| TMS/SWDIO, TDI | R23, R25 | VTREF | IEEE 1149.1 and SWD specify these signals at 1 when no device drives them. A pull-down would fight with the pull-up of the target |
| TMS/SWDIO, the other two channels | R24, R26 | - | **Not fitted:** pin 2 joins the three nodes, thus one resistor is sufficient |
| SWDIO read, side A | R13 | GND | The selector input does not float |
| TDO, side A | R12 (10 kΩ) | GND | It is stronger than the internal pull-up of BDBUS1 (refer to "SWO") |
| TCK, TDI, TMS, side A | R37-R39 (10 kΩ) | GND | At power-up, the MPSSE outputs of the FT2232H are inputs. The resistors prevent floating inputs on the translators |

Side B never has a pull-up to +3V3. Without a target, such a pull-up would supply power to the target through its pins. A 100 kΩ resistor is weak enough to have no effect on the target. Confirm this on the bench.

## Target reset

nRESET (pin 10) is open-drain. ADBUS5 controls the gate of a BSS138 (Q1), with R29 (4.7 kΩ) to ground. The drain goes to the connector through R30 (100 Ω) and the ESD part. R36 (22 kΩ to VTREF) is the pull-up. The probe never drives the reset line high.

In OpenOCD, the signal is `nSRST -ndata 0x0020 -oe 0x0020`. Because `-oe` is equal to `-ndata`, both `srst_push_pull` and `srst_open_drain` operate. `srst_open_drain` is the OpenOCD default and it requests the `z` state. Without `-oe`, this state gives the error "interface can't tri-state". Thus the reset operates also when the cfg of a target changes `reset_config`.

The probe does not read the reset state (`nSRST -input`). OpenOCD does not need it to drive the reset.

## Target detection

An NPN transistor (Q2, MMBT3904) reads VTref. R41 (47 kΩ) connects VTREF to the base, R42 (100 kΩ) connects the base to ground, and R43 (100 kΩ) connects the collector to +3V3. The collector goes to ACBUS6 (`TGT_SENSE`): **low = target present**.

- The threshold is approximately 0.8-1.4 V from −40 °C to 85 °C, with the LED D5 on the collector. With VTref at 1.65 V, the collector goes down to less than 0.12 V. This is an ngspice simulation (`tools/spice/tgt_sense_led.py`) with hFE 40 and the worst-case internal pull-up of ACBUS6.
- Load on VTref: less than 65 µA for the detection circuit; approximately 0.12 mA at idle with the pull-ups of side B.
- In OpenOCD: `ftdi layout_signal TGT_PRESENT -ninput 0x4000`. After `init`, `ftdi get_signal TGT_PRESENT` returns `0x4000` with a target connected and `0` without a target.
- The green LED D5 (with R44, 10 kΩ) connects from +3V3 to the collector of Q2. It comes on when VTref is present.

## LEDs

| LED | Color | Control | Resistor |
|---|---|---|---|
| D1 | green | +3V3 present | R3, 10 kΩ |
| D5 | green | VTref present (collector of Q2) | R44, 10 kΩ |
| D2 | red | activity, ACBUS3 (`LED`) | R4, 1 kΩ |
| D3 | red | user 1, ACBUS2 (`LED_USER1`) | R35, 4.7 kΩ |
| D4 | yellow | user 2, ACBUS5 (`LED_USER2`) | R40, 4.7 kΩ |

- **`LED`:** `ftdi.c` in OpenOCD turns it on and off automatically around each command queue. It flashes in short pulses, thus it has the lowest resistor value.
- **`LED_USER1` and `LED_USER2`** change only with `ftdi set_signal`. To connect them to an action, use the target events in the target cfg or in the board cfg. Do not use the probe cfg, because OpenOCD reads it before the target exists. Examples: `gdb-attach`/`gdb-detach` for a connected GDB, `gdb-flash-write-start`/`gdb-flash-write-end` for a flash write, `halted`/`resume-start` for a halted core. The comments in `probe-ably.cfg` give an example.
- Limits of OpenOCD 0.12.0:
  - one command for each event and each target (`configure -event` replaces the command from the target cfg);
  - the `gdb-flash-*` events do not occur with the `program` command;
  - there are no probe events (start, exit, USB), and the LEDs keep their state when OpenOCD stops;
  - the `halted` event comes at the poll, approximately each 100 ms.

## FT2232H pin assignment

Each GPIO used as an output is an **input in the default state** of the FT2232H (UART mode, blank EEPROM). Thus the chip does not enable the outputs before OpenOCD starts. For this reason, the design does not use ADBUS4: in that mode it is DTR#, an output. The 10 kΩ pull-ups on the OE inputs (R32-R34) keep the translators off at power-up. The internal pull-up of approximately 75 kΩ has the same direction. TI recommends a pull-up on OE.

| Pin | Default state | Function | OpenOCD mask |
|---|---|---|---|
| ADBUS0-3 | - | TCK, TDI, TDO, TMS (MPSSE) | `0x000F` |
| ADBUS5 | DSR#, input | Gate of Q1, reset | `0x0020` |
| ADBUS6 | DCD#, input | nOE_SWD | `0x0040` |
| ADBUS7 | RI#, input | nOE_JTAG and S of the selector | `0x0080` |
| ACBUS1 | input with pull-up | nOE_MAIN | `0x0200` |
| ACBUS2 | input with pull-up | User LED 1 (D3) | `0x0400` |
| ACBUS3 | RXLED#, output | Activity LED (D2) | `0x0800` |
| ACBUS5 | input with pull-up | User LED 2 (D4) | `0x2000` |
| ACBUS6 | input with pull-up | `TGT_SENSE`, low = target present | `0x4000`, input only |
| BDBUS1 | RXD, input | SWO, through R11 (1 kΩ) | channel B |

In the 16-bit masks of OpenOCD, the high byte is ACBUS. The syntax of the cfg is checked with OpenOCD 0.12.0, in SWD and in JTAG mode. The logic model in `tools/board_model` compares the cfg with the schematic. Nobody has tested the cfg on a real board yet.

### SWO

Channel B of the FT2232H is a virtual serial port (`chb_vcp=true` in the EEPROM). It is available also when OpenOCD uses channel A. R11 (1 kΩ) connects the TDO signal, already translated to 3.3 V, to BDBUS1 (RXD). Thus you can read SWO as a UART. R12 (10 kΩ) keeps TDO_A low against the internal pull-up of BDBUS1 when the translator is off.

## TCK speed

This is a worst-case calculation (`cd tools && python3 -m board_model --timing`). Maximum delays from the datasheets:

- TDO setup of the FT2232H: 11 ns;
- 74AVC4T245 with VCCA 3.3 V, to the target: 4.5 / 3.3 / 2.9 ns, and to the probe: 3.4 / 3.0 / 2.8 ns, for VTref 1.8 / 2.5 / 3.3 V;
- selector: 0.8 ns.

Assumptions: 15 cm cable (5.5 ns/m), 10 pF on the target pin, 7 pF at the probe input, 100 Ω in series.

The table gives the maximum TCK in MHz as "limit / highest MPSSE step below the limit". The columns are the response time of the target (TCK edge → valid TDO or SWDIO).

| Mode | VTref | 10 ns | 20 ns | 30 ns | 50 ns |
|---|---|---|---|---|---|
| JTAG, sample on the rising edge (default) | 1.8 V | 15.4 / 15 | 11.8 / 10 | 9.5 / 7.5 | 6.9 / 6 |
| | 3.3 V | 16.5 / 15 | 12.4 / 10 | 9.9 / 7.5 | 7.1 / 6 |
| JTAG with `ftdi tdo_sample_edge falling`, and SWD | 1.8 V | 30.7 / 30 | 23.5 / 15 | 19.0 / 15 | 13.8 / 10 |
| | 3.3 V | 33.0 / 30 | 24.8 / 15 | 19.9 / 15 | 14.2 / 10 |

- **5 MHz in the cfg:** this speed is safe also with a 30 cm cable and a target that replies in 50 ns at 1.8 V (limit 6.7 MHz).
- **Above 10 MHz in JTAG,** use `ftdi tdo_sample_edge falling`, as OpenOCD also recommends. A sample on the falling edge makes the time window two times larger.
- **SWD:** the target changes SWDIO on the rising edge, and the probe samples it on the next rising edge. Thus the probe has the full period.
- The translators become enabled (in up to 8 ns) between two MPSSE commands, when the clock is stopped. This time is not in the calculation.
- **Slow edges:** the 74AVC4T245 needs input edges of 5 ns/V or faster, and it has no Schmitt trigger. With long cables or slow targets on TDO, examine the signals with an oscilloscope.

## Power supply

- **USB-C** with 5.1 kΩ on CC1 and CC2 (R1, R2): the probe is a USB 2.0 device. A 600 Ω ferrite bead (FB1) is on VBUS. C26 (100 nF) is on VBUS, near the USB ESD part (U1, USBLC6-2SC6).
- **3.3 V LDO: TLV76733 (U2), 1 A.** The input accepts up to 16 V, with an absolute maximum of 18 V. A simulation of the cable connection gives a peak on VBUS of approximately 9 V. This is more than the 6 V limit of many 5 V LDOs. At the input there are C1 (4.7 µF 0805) and C25 (100 nF) near the pin. At the output there is C2 (4.7 µF 0805).
- **FT2232H:** VREGOUT supplies +1.8 V to VCORE (C14, 4.7 µF). VPHY and VPLL have an LC filter (FB2 and FB3, 120 Ω; C15 and C17, 4.7 µF). The 4.7 µF capacitors are 0805 parts for 25 V, to decrease the capacitance loss with voltage. The other parts follow the FTDI datasheet: REF with 12 kΩ 1% (R9), RESET# with 1 kΩ to +3V3 (R10), and a 12 MHz crystal with 15 pF on each side (C4, C5) for a 10 pF load.
- **Estimated current on +3V3** (`python3 -m board_model --power`): approximately 105 mA typical, 225 mA worst case. The EEPROM declares 300 mA to the host. The LDO junction is at approximately 84 °C with 223 mA, VBUS 5.25 V and 50 °C ambient (RθJA 77.7 °C/W, with vias under the pad).
- **USB shield:** it connects directly to GND.

## EEPROM

- **93LC56B** (U3, SOT-23-6) on EECS, EECLK and EEDATA. It is a 16-bit Microwire bus, as FTDI specifies. R8 (2.2 kΩ) is between DO and DI, and 10 kΩ pull-ups are on CS, CLK and DO (R5-R7). The FT2232H does not accept I2C EEPROMs (24Cxx) or SPI EEPROMs (25xxx).
- Be careful with the Microchip suffix. These parts are correct: 93LCxxB and 93AAxxB (16 bits), and 93LCxxC with ORG high. These parts are **not** correct: 93LCxxA (8 bits) and 93CxxB (4.5-5.5 V only).
- The SOT-23 pinout is different from the SOIC pinout: DO 1, VSS 2, DI 3, CLK 4, CS 5, VCC 6.
- **Contents:** the FTDI VID/PID `0403:6010`, the product name, a serial number for each board, the maximum current, channel A with the D2XX driver (for OpenOCD) and channel B as a serial port. To make the images, use `cd tools && python3 -m eeprom_image` with the configuration `tools/eeprom_image/probe-ably.conf`. With the 93C56, the image has 256 bytes (type `0x56`). If the FT2232H does not read the configuration, examine this first.
- The probe also operates with a blank EEPROM, but without a serial number. With more than one probe connected, OpenOCD cannot identify them (`adapter serial`).
- Space for the strings: `ftdi_eeprom` keeps 86 bytes, 2 for each character. This is approximately 43 characters in total for the manufacturer, the product and the serial number. A larger EEPROM adds only user area, not space for the strings.

## Target connectors

- **J2, 10 pins, 1.27 mm** (Arm 10-pin, as on the Olimex ARM-JTAG-20-10): 1 VTref, 2 TMS/SWDIO, 3 and 5 GND, 4 TCK/SWCLK, 6 TDO/SWO, 7 key, 8 TDI, 9 GND through R31, 10 nRESET.
- **Pin 9:** it connects to ground through R31 (0 Ω), as on the Olimex adapter. Remove R31 for compatibility with J-Link, which uses this pin as GNDDetect.
- **J3, 20 pins, 1.27 mm** (Arm Cortex Debug+ETM): pins 1-10 are in parallel with J2. Pins 11 and 13 (GND or target power) are not connected. The even pins from 12 to 20 (trace) are not used. Pins 15, 17 and 19 are GND.
- **Orientation:** the notch of the connector goes on the odd-pin side. This is the side of the pin-1 triangle on the silkscreen.

## Noisy targets and isolation

**Probe-ably is not isolated:** the ground of the target connects to the ground of the PC through the probe and the USB cable.

- **When you need an isolator:** for targets with mains power, with power stages (motors, inverters, switching power supplies), or with a ground at a different potential from the PC ground. In these conditions, the ground loop PC - probe - target carries common-mode currents. Only isolation stops them. Microcontroller boards on the bench, with power from USB or from a laboratory power supply, usually do not need an isolator. If the target operates at dangerous voltages that are not referred to earth, isolation is a safety function. Select an isolator with the correct isolation voltage.
- **How:** put a USB isolator between the PC and the probe. The FT2232H also operates at full speed, thus full-speed isolators are also satisfactory (ADuM3160/4160 and similar), with a slower probe. High-speed isolators (ISOUSB211, ADuM3165/3166) are more expensive.
- **Current:** the isolator must supply approximately 105 mA typical to the probe, and up to approximately 225 mA in the worst case.
- **Noise on VTref:** R27 (22 Ω) with C20 and C22 (100 nF) already filters it. You do not need an isolator for this. The footprint of C24 (1 µF) is on the board, but the part is not fitted.

## Bench checks

Nobody has built the board yet. Examine first the parts that no reference board has already tested (refer to [provenance.en.md](provenance.en.md)):

1. The real maximum TCK frequency, with and without `ftdi tdo_sample_edge falling`. The edges on an oscilloscope, also with slow targets on TDO.
2. The 74AVC4T245 with fixed DIR pins, and the 1G3157 analog selector on the TDO path.
3. The values of the 100 kΩ resistors on the target-side nodes.
4. The threshold of the target detection with VTref at 1.65 V and at 3.6 V.
5. The pin states after OpenOCD stops: the outputs can stay enabled.
6. The current on +3V3 and the LDO temperature. The LDO start-up at full load.
7. The peak on VBUS when you connect the cable, with different cables and power supplies.
8. The brightness of the LEDs.

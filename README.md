# Probe-ably

English | [Italiano](README.it.md)

**An open hardware JTAG/SWD probe with the FTDI FT2232H, for the `ftdi` driver of OpenOCD. Target voltage from 1.65 V to 3.6 V, set automatically by VTref.**

![Rendering of Probe-ably](img/rendering.png)

## Status

The design is complete: schematic, PCB layout and JLCPCB production files. **Nobody has built or tested the board yet.** The values of speed, current and temperature in the documentation are calculations from the datasheets, not measurements. [doc/design.en.md](doc/design.en.md) gives the list of bench checks.

## Motivation

For many years, the Amontec **JTAGkey** and **JTAGkey-Tiny** were the usual FT2232 probes for OpenOCD. Amontec does not operate any more, and these probes are not available as new parts. The JTAGkey-Tiny also has no level translators.

The probes that you can buy today have some limits:

- [Olimex ARM-USB-TINY-H](https://www.olimex.com/Products/ARM/JTAG/ARM-USB-TINY-H/): targets from 2.0 V to 5.0 V. Olimex does not recommend it for 1.8 V targets.
- [Olimex ARM-USB-OCD-H](https://www.olimex.com/Products/ARM/JTAG/ARM-USB-OCD-H/): targets from 1.65 V to 5.0 V. Both Olimex probes have a 20-pin 2.54 mm connector. For SWD you must add the [ARM-JTAG-SWD](https://www.olimex.com/Products/ARM/JTAG/ARM-JTAG-SWD/) adapter, and for the 10-pin 1.27 mm connector the [ARM-JTAG-20-10](https://www.olimex.com/Products/ARM/JTAG/ARM-JTAG-20-10/) adapter.
- [Tigard](https://github.com/tigard-tools/tigard): an open hardware FT2232H tool for many protocols. A switch selects the voltage of the level translators, and a second switch selects the SWD mode.
- Generic FT2232H boards, for example the [FT2232HL-Board](https://github.com/arm8686/FT2232HL-Board): development boards without level translators, thus only for 3.3 V targets and with no protection.

Probe-ably is a dedicated probe. JTAG and SWD are available without adapters or switches, on the 10-pin and 20-pin 1.27 mm connectors that most Arm Cortex boards use. The signal levels follow VTref automatically.

## Key features

- **FTDI FT2232H**: channel A in MPSSE mode for JTAG and SWD, channel B as a serial port for **SWO**.
- **Targets from 1.65 V to 3.6 V.** Two **SN74AVC4T245** dual-supply translators get their target-side supply from VTref. **No jumpers or switches.** The FT2232H never connects directly to the target.
- **The probe does not supply power to the target.** VTref is only a voltage reference.
- **JTAG and SWD** with the same probe and the same connector. A **SN74LVC1G3157** analog switch selects TDO or SWDIO. OpenOCD controls the mode.
- **Protection** on all the target signals: 100 Ω series resistors and **TPD4E02B04** ESD arrays, VTref included.
- **Target reset** (nRESET) open-drain, with a BSS138.
- **Target detection**: a transistor reads VTref, and OpenOCD can read the result (`TGT_PRESENT`). A green LED shows it.
- **LEDs**: power, target present, activity, and two user LEDs that you can control from OpenOCD scripts.
- **Two target connectors, 1.27 mm, in parallel**: Arm 10-pin (J2) and Arm Cortex Debug+ETM 20-pin (J3).
- **USB-C**, TLV76733 LDO, EEPROM 93LC56B for the serial number of each probe.
- **Hammond 1551K** enclosure: the PCB is 74 × 34 mm, the maximum size for that enclosure.
- **Compatible with OpenOCD 0.12.0** and with the development version: [`tools/openocd/probe-ably.cfg`](tools/openocd/probe-ably.cfg).
- Every symbol has the fields for **JLCPCB assembly** (LCSC code, manufacturer part number).

## Block diagram

![Block diagram](doc/block-diagram.en.svg)

## Target connectors

J2 (10 pins) and J3 (20 pins) are in parallel. **Connect one target at a time.**

| Pin | Signal | Pin | Signal |
|---|---|---|---|
| 1 | VTref | 2 | TMS / SWDIO |
| 3 | GND | 4 | TCK / SWCLK |
| 5 | GND | 6 | TDO / SWO |
| 7 | key, not connected | 8 | TDI |
| 9 | GND through R31 (0 Ω) | 10 | nRESET |

- **J3:** pins 1-10 are the same as J2. Pins 11 and 13 are not connected. The trace pins (12, 14, 16, 18, 20) are not used. Pins 15, 17 and 19 are GND.
- **Pin 9:** remove R31 for compatibility with J-Link, which uses this pin as GNDDetect.
- **Orientation:** the notch of the connector is on the odd-pin side, the side of the pin-1 triangle on the silkscreen.
- **Do not connect 5 V targets.** The translators have an absolute maximum of 4.6 V. The silkscreen shows `MAX 3.6V`.

## Use with OpenOCD

SWD, for example with an STM32F4:

```
openocd -f tools/openocd/probe-ably.cfg -c "transport select swd" -f target/stm32f4x.cfg
```

JTAG:

```
openocd -f tools/openocd/probe-ably.cfg -c "transport select jtag" -f target/stm32f4x.cfg
```

- The cfg sets 5 MHz. This speed is safe also with a 1.8 V target and a 30 cm cable. For more speed, refer to "TCK speed" in [doc/design.en.md](doc/design.en.md).
- With more than one probe, select one with `adapter serial`. The serial number is in the EEPROM.
- **EEPROM:** `cd tools && python3 -m eeprom_image --out DIR --first 1 --count 5` makes and checks one image for each board. The tool gives the `ftdi_eeprom --flash-eeprom ...` command for each board. The probe also operates with a blank EEPROM, but without a serial number.

## SWO

SWO (Serial Wire Output) sends trace data from the target, for example `printf` text through the ITM, on pin 6 of the connector. Probe-ably supports SWO in the hardware. **It is not tested yet.**

How it operates:

- In SWD mode, pin 6 (TDO/SWO) goes through the same translator as TDO. R11 (1 kΩ) connects it to the RXD input of **channel B** of the FT2232H.
- With the EEPROM image of this project, channel B is a serial port of the PC (for example `/dev/ttyUSB1` on Linux). It is available while OpenOCD uses channel A.
- OpenOCD with the `ftdi` driver does not read SWO. OpenOCD only sets the TPIU of the target, and a serial program on the PC reads the data.

Example with an STM32F4 at 168 MHz and SWO at 2 Mbit/s:

```
openocd -f tools/openocd/probe-ably.cfg -c "transport select swd" -f target/stm32f4x.cfg \
  -c "stm32f4x.tpiu configure -protocol uart -output external -traceclk 168000000 -pin-freq 2000000" \
  -c "stm32f4x.tpiu enable"
```

```
stty -F /dev/ttyUSB1 2000000 raw
```

Then decode the ITM packets with a tool that reads a serial port, for example [orbuculum](https://github.com/orbcode/orbuculum) or `itmdump` from the OpenOCD sources.

Limits and rules:

- Use only the `uart` (NRZ) protocol. The FT2232H UART cannot decode Manchester.
- Use a SWO frequency that the FT2232H can make exactly: 12 MHz divided by an integer, for example 2, 3, 6 or 12 Mbit/s.
- NRZ does not send a clock. The target and the serial port of the PC must use the same bit rate before the transmission starts. The target divides its trace clock by an integer prescaler: thus `-traceclk` divided by `-pin-freq` must be an integer.
- `-traceclk` must be the real clock of the target core. If the target uses an internal RC oscillator, its frequency error adds to the error of the bit rate. Above approximately 2 %, the UART cannot decode the data.
- SWO is not available in JTAG mode, because pin 6 is TDO.
- SWO stops when OpenOCD stops, because OpenOCD then disables the translators.

Planned work: tests on the bench up to 12 Mbit/s, and a helper in `tools/` that sets the serial port and shows the ITM text.

## Manufacturing (JLCPCB)

The files for JLCPCB are in [`Probe-ably/production/`](Probe-ably/production/):

- [`PROBE-ABLY_1.0.zip`](Probe-ably/production/PROBE-ABLY_1.0.zip): Gerber and drill files, ready to upload;
- [`bom.csv`](Probe-ably/production/bom.csv): bill of materials with the LCSC codes;
- [`positions.csv`](Probe-ably/production/positions.csv): component positions for the assembly (top side only).

Two layers, 1.6 mm, with the standard JLCPCB stackup (JLC0216A). The top and the bottom layer have a ground pour. The USB pair is a coplanar pair with the top ground pour: 0.2205 mm tracks, 0.127 mm between D+ and D− and 0.127 mm to the pour. The JLCPCB impedance calculator gives 90 Ω for these values. The four-layer version of the board is on the `master` branch.

JLCPCB assembles all the SMD components, connectors included. **The FT2232HL (U4) is not in the BOM:** it is the most expensive part, and you can buy it from a distributor and solder it by hand. To get it assembled by JLCPCB, remove the "Exclude from bill of materials" option from the symbol and make the production files again.

## Offline checks

There is no hardware yet. Thus some tools in [`tools/`](tools/) check the design without the board:

- `board_model`: a logic model of the board. It compares the OpenOCD cfg with the netlist of the schematic, in JTAG and SWD mode, and calculates the TCK speed and the power budget.
- `fake_ftdi`: a simulated FT2232H. OpenOCD 0.12.0 can operate on it and send the real commands of the cfg to the model.
- `spice`: ngspice simulations of the VBUS peak when you connect the cable, and of the target detection.
- `footprint_check`: compares the pins and the footprints with the EasyEDA data of the LCSC parts.
- `eeprom_image`: makes and checks the EEPROM images.

Commands, from the `tools/` folder:

```
python3 -m board_model -v                 # logic model, all scenarios
python3 -m board_model --replay-openocd   # also the real OpenOCD on the simulated FT2232H (needs gcc and the libusb headers)
python3 -m board_model --timing           # TCK speed
python3 -m board_model --power            # power budget and USB limits
python3 -m footprint_check                # pins and footprints against EasyEDA
python3 spice/vbus_hotplug.py             # VBUS peak (ngspice)
python3 spice/tgt_sense_led.py            # target detection (ngspice)
python3 -m pytest board_model/tests eeprom_image/tests -q   # all the tests (needs pytest)
```

The model uses only the Python standard library. It exports the netlist with `kicad-cli` from a temporary copy of the project. The EEPROM tests need `ftdi_eeprom` (package `ftdi-eeprom`).

## Documentation

| Document | Contents |
|---|---|
| [doc/design.en.md](doc/design.en.md) | The circuit, the reasons for each decision, OpenOCD masks, TCK speed, power, bench checks |
| [doc/component-selection.en.md](doc/component-selection.en.md) | Components, reasons and alternatives with LCSC codes, enclosure |
| [doc/provenance.en.md](doc/provenance.en.md) | The reference board or document of each block, and the confidence level |
| [doc/datasheets.en.md](doc/datasheets.en.md) | Datasheets used, with links to the official sources |
| [doc/rt1xxx-openocd.en.md](doc/rt1xxx-openocd.en.md) | Plan for flash and debug of NXP i.MX RT102x and RT117x with OpenOCD 0.12.0 |

Each document is also available in Italian (`.it.md`).

## Repository contents

- [`Probe-ably/`](Probe-ably/): KiCad 10 project (schematic, PCB, local libraries), schematic PDF [`Probe-ably.pdf`](Probe-ably/Probe-ably.pdf), assembly drawing [`Probe-ably-assembly.pdf`](Probe-ably/Probe-ably-assembly.pdf);
- [`Probe-ably/production/`](Probe-ably/production/): JLCPCB files;
- [`Probe-ably/3dModels/`](Probe-ably/3dModels/): 3D models of the connectors, with their sources and licenses;
- [`doc/`](doc/): documentation and block diagram;
- [`tools/`](tools/): OpenOCD cfg, EEPROM images, offline checks, PCB scripts.

## Design tools

KiCad 10.0. OpenOCD 0.12.0 for the cfg. Python 3 and ngspice for the checks.

## License

This project is licensed under the **CERN Open Hardware Licence Version 2 - Strongly Reciprocal (CERN-OHL-S v2)**. Refer to the [LICENSE](LICENSE) file. The third-party 3D models in `Probe-ably/3dModels/` have their own licenses: refer to [their README](Probe-ably/3dModels/README.md).

## Acknowledgments

These projects and documents were a reference for the design ([doc/provenance.en.md](doc/provenance.en.md) gives the details):

- [Steppenprobe](https://github.com/diegoherranz/steppenprobe): FT2232H probe with SWD, reset and SWO. It is the nearest reference;
- [Neofoxx JTAG-SWD-adapter](https://github.com/Neofoxx/JTAG-SWD-adapter): USB-C, buffers and ESD;
- [ach-jtag](https://github.com/lipro/ach-jtag/wiki): pin assignment, SWO on channel B;
- [Olimex ARM-JTAG-SWD](https://www.olimex.com/Products/ARM/JTAG/ARM-JTAG-SWD/): SWD topology;
- [OpenOCD](https://openocd.org/): the `ftdi` driver and its configuration files.

## Contributions

Open an issue or a pull request for errors, suggestions and test results. Results of tests on a real board are particularly useful.

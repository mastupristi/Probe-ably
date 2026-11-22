# Flash and debug of i.MX RT1xxx with OpenOCD (planned)

English | [Italiano](rt1xxx-openocd.it.md)

**Status:** software design only. Nobody has written or tested the software yet. This document describes the objective, the selected architecture and the items to verify. The Probe-ably hardware does not change.

In this text: **data** = verified on a source; **to be verified** = general knowledge. Before you use it, examine it in the Reference Manual (RM) or in the NXP SDK.

## Objective

With Probe-ably and OpenOCD, do **flash** and **debug** of:
- **i.MX RT102x** (RT1021, RT1024; one Cortex-M7);
- **i.MX RT117x, the Cortex-M7 only.** The Cortex-M4 is not in the scope for now.

Means: OpenOCD configuration files for the targets, and a **flashloader** that runs in the RAM of the chip. OpenOCD stays the standard version 0.12.0, without patches or a new build. The probe only has to supply SWD/JTAG, nRESET and VTref from 1.65 V to 3.6 V.

## Initial conditions

- **OpenOCD 0.12.0 does not know the i.MX RT1xxx** (data). The target cfg files include only the application i.MX processors (`imx6`, `imx7`, `imx8m`…), and there is no FlexSPI driver. In the development version, the only documented i.MX RT is the RT685, for the Xtensa DSP.
- **The debug is generic.** The cores are standard Cortex-M7. With a DAP and a `cortex_m` target, halt, step, breakpoints, memory access and GDB operate. Only the cfg is missing.
- **The problem is the flash.** The RT1xxx have no internal flash. The code is in an external QSPI/Octal NOR on the **FlexSPI** controller, mapped for read on the AHB bus (XIP). The debugger cannot write it as memory. On RT1024 and RT1064 the flash is in the package, but it always connects to the FlexSPI (to be verified).
- **pyOCD is not an alternative with this probe.** pyOCD can flash the RT1xxx, but it only uses probes with a high-level protocol (CMSIS-DAP, J-Link, ST-Link). It has no FTDI/MPSSE backend.

## Architecture

```
GDB / cortex-debug ──► OpenOCD 0.12.0 ──(ftdi driver)──► Probe-ably ──SWD──► RT1xxx
                          │
                          ├─ probe-ably.cfg            (probe)
                          ├─ rt102x.cfg / rt117x.cfg   (DAP, cortex_m target, work area, reset)
                          └─ rt_flash.tcl              (rt_flash_erase / rt_flash_write / rt_flash_verify)
                                   │ loads and runs in RAM
                                   ▼
                              flashloader ──► FlexSPI ──► external NOR
```

### Target cfg, one for each family

- `dap create` and `target create <chip>.cm7 cortex_m -dap … -ap-num …`. Confirm the AP number with `dap info` on the real chip. On RT117x, the M7 and the M4 are on different APs (to be verified).
- `-work-area-phys` in a RAM that is available after reset: DTCM or OCRAM (table below).
- `reset_config srst_only` or `srst_nogate`, with the reset sequences in "Sensitive items".
- A low `adapter speed` at the start, 1-5 MHz.

### Tcl commands (`rt_flash.tcl`)

They use only standard OpenOCD 0.12.0 commands: `halt`, `load_image`, `reg`, `resume`, `wait_halt`, `read_memory`, `write_memory`, `verify_image`. `read_memory` and `write_memory` are target commands. Confirm that they are available in 0.12.0 with a defined target. The alternatives are `mem2array` and `array2mem`, which are deprecated.

Sequence of `rt_flash_write file.bin 0x30000000`:
1. `reset halt`, stop the watchdog, load the flashloader into the work area.
2. **Init:** arguments in `r0`…`r3`, `sp` at the top of a free RAM area, `lr` on the `BKPT` instruction of the flashloader, `pc` on the `init` function. Then `resume` and `wait_halt`. The return code is in `r0`.
3. **Erase** the necessary sectors, with the same type of call.
4. **Program in blocks:** put a block of the file into the RAM buffer, then call `program(addr, len, buf)`. Do this until the end of the file.
5. **Verify:** `verify_image` on the AHB area (`0x30000000` or `0x60000000`). If the cache is on, invalidate it first. An alternative is a CRC in the flashloader.
6. Reset and start, or `reset halt` for debug.

This is the convention of the CMSIS flash algorithms (`Init`, `EraseSector`, `ProgramPage`, return on `BKPT`). With this convention, you can also use the `.FLM` algorithms of the NXP packs.

### The flashloader: three options

| Option | How | Advantages | Disadvantages |
|---|---|---|---|
| **A. FlexSPI NOR ROM API** | The flashloader calls the functions in the chip ROM (`flexspi_nor_get_config`, `flexspi_nor_flash_init`, erase, page program) through the API table | A few hundred bytes. The ROM knows the FlexSPI and identifies the flash automatically (SFDP). Thus it also operates with flash parts different from the EVK flash | Not all RT1xxx have the ROM API: verify on the RM of each chip. Get the table address and the function signatures from the RM and from `fsl_romapi.h` in the SDK |
| **B. `.FLM` algorithms of the NXP CMSIS packs** | An offline script extracts the code and the addresses of `Init`/`EraseSector`/`ProgramPage` from the `.FLM` file (an ELF). The sequence above runs them | The algorithms are already tested (pyOCD and Keil use them) | They are configured for the EVK flash: with a different NOR, they can fail. Read the license of the pack |
| **C. Flashloader with the `fsl_flexspi` driver of the SDK** | Our own code with the FlexSPI driver and the NOR commands (LUT) | It operates on all the RT1xxx | More code; a LUT and a configuration for each flash model; we must set the FlexSPI clock |

Initial selection: option A on RT117x. On RT102x, option A if the chip has the ROM API, otherwise option C. Option B is for a first prototype on an EVK, and as a reference to compare the results. With the CMSIS convention, you can change from one option to another without a change to `rt_flash.tcl`.

### Use with GDB and with the IDE

- The GDB `load` command writes to the XIP address, but OpenOCD has no `flash bank` there, thus it fails. Use these commands instead:
  - from the command line: `openocd … -c "rt_flash_write app.bin 0x30000000; reset; shutdown"`;
  - from GDB: `monitor rt_flash_write app.bin 0x30000000`, then `monitor reset halt`. In VS Code with cortex-debug, use `overrideLaunchCommands` or `preLaunchCommands`.
- The command starts from a `.bin` file, thus Tcl does not have to read an ELF file. To convert an ELF file, use `arm-none-eabi-objcopy`.
- A native `flash bank` driver in OpenOCD would give `flash write_image` and `load`. But it needs a patch and a new build, which is not in the objective.

## Data for each family (to be verified on the RM)

| | RT102x (RT1021, RT1024) | RT117x (M7 only) |
|---|---|---|
| Core | 1 × Cortex-M7, up to 500 MHz | Cortex-M7 at 1 GHz and Cortex-M4 at 400 MHz. The M4 is off at start, and the M7 turns it on |
| AHB address of the FlexSPI NOR | `0x60000000` | FlexSPI1 `0x30000000`, FlexSPI2 `0x60000000` |
| Boot header in the NOR | FCB at offset `0x000`, IVT at `0x1000` | FCB at offset `0x400`, IVT at `0x1000` |
| FlexSPI NOR ROM API | RT1024 yes; RT1021 possibly no | Yes, table at `0x0021001C` |
| RAM for flashloader and buffer | DTCM `0x20000000`, OCRAM `0x20200000`; the fuses set the FlexRAM partition | DTCM `0x20000000`, OCRAM1 `0x20240000` |
| Debug pins | SWD/JTAG on GPIO_AD_B0, NVCC_GPIO domain | SWD/JTAG in the LPSR domain, at 1.8 V or 3.3 V: in the Probe-ably range |

Necessary sources: RM and datasheet of RT1020, RT1024 and RT1170; `fsl_romapi.h`, `fsl_flexspi` and the `romapi` examples of the MCUXpresso SDK; for option B, the CMSIS-DFP packs of the three chips.

## Sensitive items

1. **Reset and halt.** After reset, the boot ROM runs, initializes the FlexSPI and jumps to the application. `reset halt` stops the core in the ROM, before the application. To stop at the program entry, read the entry point from the IVT and set a hardware breakpoint there. On RT117x, `SYSRESETREQ` possibly does not reset the full chip. This is the item with the highest risk, and you can only test it on the real chip. The alternative is the reset through nRESET.
2. **Watchdog.** After reset, some watchdogs can be active. Stop them before a long erase, otherwise the chip resets.
3. **Blank flash or incorrect image.** The ROM goes into the serial downloader and does not initialize the FlexSPI. Thus the flashloader always calls `init`.
4. **Cache and XIP.** During the write, no code runs from the NOR. Before `verify_image`, invalidate the D-cache if it is on.
5. **Boot header.** The flashloader writes only the bytes of the file. The image must already contain the FCB and the IVT (in the SDK: `XIP_BOOT_HEADER_ENABLE=1`, `XIP_EXTERNAL_FLASH=1`). With option A, the ROM can also make the FCB from the identified flash. This would be an option of the command.
6. **Boot pins and fuses.** They do not depend on the probe. On custom boards, make it possible to enter the serial downloader: it is the recovery procedure.
7. **Speed.** With the `ftdi` driver, the estimated RAM write speed through SWD is a few hundred kB/s. For images of some MB, some tens of seconds are sufficient. A large buffer (16-64 kB) decreases the number of `resume`/`wait_halt` cycles.

## Tests

- Without hardware: write the cfg files and `rt_flash.tcl`, and check their syntax with `openocd -f tools/openocd/probe-ably.cfg -f <cfg> -c shutdown`. Compile the flashloader with `arm-none-eabi-gcc`. For option B, extract and examine the `.FLM` files with a script.
- Only on the real chip: AP, reset, watchdog, ROM API, times. You need an EVK (MIMXRT1020-EVK or MIMXRT1024-EVK, MIMXRT1170-EVK) or a board with these chips. You can start with any probe that OpenOCD supports, because the target cfg and the flashloader do not depend on the probe.

## Location of the files

- `tools/openocd/target/rt102x.cfg`, `tools/openocd/target/rt117x.cfg`, `tools/openocd/rt_flash.tcl`;
- `tools/flashloader/`: flashloader sources, Makefile and generated binaries;
- software license not decided yet. The repository uses CERN-OHL-S v2, which is a hardware license. The NXP SDK drivers are BSD-3-Clause (to be verified).

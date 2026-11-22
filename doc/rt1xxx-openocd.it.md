# Flash e debug di i.MX RT1xxx con OpenOCD (in progetto)

[English](rt1xxx-openocd.en.md) | Italiano

**Stato:** progetto del software, non ancora scritto né provato. Questo documento descrive l'obiettivo, l'architettura scelta e i punti da verificare. L'hardware di Probe-ably non cambia.

Nel testo: **dato** = verificato su una fonte; **da verificare** = conoscenza generale da controllare sul Reference Manual (RM) o sull'SDK NXP prima di usarla.

## Obiettivo

Con Probe-ably e OpenOCD, sia **flash** sia **debug** di:
- **i.MX RT102x** (RT1021, RT1024; un solo Cortex-M7);
- **i.MX RT117x, solo il Cortex-M7.** Il Cortex-M4 per ora no.

Mezzi: file di configurazione OpenOCD per i target e un **flashloader** che gira nella RAM del chip. OpenOCD resta quello standard, 0.12.0, senza patch né ricompilazione. Dalla sonda servono solo SWD/JTAG, nRESET e VTref da 1,65 a 3,6 V.

## Situazione di partenza

- **OpenOCD 0.12.0 non conosce gli i.MX RT1xxx** (dato). Tra le cfg dei target ci sono solo gli i.MX applicativi (`imx6`, `imx7`, `imx8m`…) e nessun driver FlexSPI. Nella versione di sviluppo l'unico i.MX RT documentato è l'RT685, per il DSP Xtensa.
- **Il debug è generico.** I core sono Cortex-M7 standard: con una DAP e un target `cortex_m` funzionano halt, step, breakpoint, accesso alla memoria e GDB. Manca solo la cfg.
- **Il problema è la flash.** Gli RT1xxx non hanno flash interna: il codice sta in una NOR QSPI/Octal esterna sul controller **FlexSPI**, mappata in lettura sul bus AHB (XIP). Il debugger non può scriverla come se fosse memoria. Su RT1024 e RT1064 la flash è nel package, ma è sempre collegata alla FlexSPI (da verificare).
- **pyOCD non è un'alternativa con questa sonda:** pyOCD flasha gli RT1xxx, ma usa solo sonde con un protocollo ad alto livello (CMSIS-DAP, J-Link, ST-Link) e non ha un backend FTDI/MPSSE.

## Architettura

```
GDB / cortex-debug ──► OpenOCD 0.12.0 ──(driver ftdi)──► Probe-ably ──SWD──► RT1xxx
                          │
                          ├─ probe-ably.cfg            (sonda)
                          ├─ rt102x.cfg / rt117x.cfg   (DAP, target cortex_m, work area, reset)
                          └─ rt_flash.tcl              (rt_flash_erase / rt_flash_write / rt_flash_verify)
                                   │ carica ed esegue in RAM
                                   ▼
                              flashloader ──► FlexSPI ──► NOR esterna
```

### Cfg del target, una per famiglia

- `dap create` e `target create <chip>.cm7 cortex_m -dap … -ap-num …`. Il numero dell'AP va confermato con `dap info` sul chip vero; su RT117x l'M7 e l'M4 sono su AP diversi (da verificare).
- `-work-area-phys` in una RAM disponibile dopo il reset: DTCM o OCRAM (tabella sotto).
- `reset_config srst_only` oppure `srst_nogate`, con le sequenze di reset descritte in "Punti delicati".
- `adapter speed` basso per iniziare, 1-5 MHz.

### Comandi Tcl (`rt_flash.tcl`)

Usano solo comandi standard di OpenOCD 0.12.0: `halt`, `load_image`, `reg`, `resume`, `wait_halt`, `read_memory`, `write_memory`, `verify_image`. `read_memory` e `write_memory` sono comandi del target: da confermare che ci siano nella 0.12.0 con un target definito; in alternativa ci sono `mem2array` e `array2mem`, deprecati.

Sequenza di `rt_flash_write file.bin 0x30000000`:
1. `reset halt`, spegnimento del watchdog, caricamento del flashloader nella work area.
2. **Init:** argomenti in `r0`…`r3`, `sp` in cima a una zona di RAM libera, `lr` all'istruzione `BKPT` del flashloader, `pc` alla funzione `init`; poi `resume` e `wait_halt`. Il codice di ritorno è in `r0`.
3. **Erase** dei settori interessati, con la stessa chiamata.
4. **Program a blocchi:** un blocco del file nel buffer in RAM, poi `program(addr, len, buf)`, fino alla fine del file.
5. **Verifica:** `verify_image` sulla zona AHB (`0x30000000` o `0x60000000`), dopo aver invalidato la cache se è attiva; in alternativa un CRC nel flashloader.
6. Reset e avvio, oppure `reset halt` per il debug.

È la convenzione degli algoritmi flash CMSIS (`Init`, `EraseSector`, `ProgramPage`, ritorno su `BKPT`): seguirla permette di usare anche gli algoritmi `.FLM` dei pack NXP.

### Il flashloader: tre strade

| Strada | Come | Pro | Contro |
|---|---|---|---|
| **A. ROM API FlexSPI NOR** | Il flashloader chiama le funzioni della ROM del chip (`flexspi_nor_get_config`, `flexspi_nor_flash_init`, erase, page program) tramite la tabella delle API | Poche centinaia di byte. La ROM conosce la FlexSPI e riconosce da sola la flash (SFDP), quindi va bene anche con flash diverse da quella della EVK | Non tutti gli RT1xxx hanno le ROM API: da verificare sul RM di ogni chip. Indirizzo della tabella e firme delle funzioni da RM e da `fsl_romapi.h` dell'SDK |
| **B. Algoritmi `.FLM` dei pack CMSIS NXP** | Codice e indirizzi di `Init`/`EraseSector`/`ProgramPage` estratti dal file `.FLM` (un ELF) con uno script offline, eseguiti con la sequenza sopra | Algoritmi già provati (sono quelli di pyOCD e Keil) | Configurati per la flash della EVK: con un'altra NOR possono non funzionare. Licenza del pack da leggere |
| **C. Flashloader con il driver `fsl_flexspi` dell'SDK** | Codice proprio con il driver FlexSPI e i comandi (LUT) della NOR | Funziona su tutti gli RT1xxx | Più codice; LUT e configurazione per ogni modello di flash; il clock della FlexSPI va impostato da noi |

Scelta di partenza: strada A su RT117x; su RT102x strada A se il chip ha le ROM API, altrimenti C. La strada B serve per un primo prototipo su una EVK e come riferimento per confrontare i risultati. Con la convenzione CMSIS le tre strade si scambiano senza cambiare `rt_flash.tcl`.

### Uso con GDB e con l'IDE

- `load` di GDB scrive sull'indirizzo XIP, ma OpenOCD non ha un `flash bank` lì, quindi fallisce. Al suo posto:
  - dalla riga di comando: `openocd … -c "rt_flash_write app.bin 0x30000000; reset; shutdown"`;
  - da GDB: `monitor rt_flash_write app.bin 0x30000000`, poi `monitor reset halt`. In VS Code con cortex-debug si usano `overrideLaunchCommands` o `preLaunchCommands`.
- Il comando parte da un `.bin`, così non serve leggere un ELF in Tcl. Un ELF si converte con `arm-none-eabi-objcopy`.
- Un driver `flash bank` nativo dentro OpenOCD darebbe `flash write_image` e `load`, ma richiede una patch e una ricompilazione: è fuori dall'obiettivo.

## Dati per famiglia (da verificare sul RM)

| | RT102x (RT1021, RT1024) | RT117x (solo M7) |
|---|---|---|
| Core | 1 × Cortex-M7, fino a 500 MHz | Cortex-M7 a 1 GHz e Cortex-M4 a 400 MHz; l'M4 parte spento e lo accende l'M7 |
| Indirizzo AHB della NOR FlexSPI | `0x60000000` | FlexSPI1 `0x30000000`, FlexSPI2 `0x60000000` |
| Header di boot nella NOR | FCB a offset `0x000`, IVT a `0x1000` | FCB a offset `0x400`, IVT a `0x1000` |
| ROM API FlexSPI NOR | RT1024 sì; RT1021 forse no | Sì, tabella a `0x0021001C` |
| RAM per flashloader e buffer | DTCM `0x20000000`, OCRAM `0x20200000`; la FlexRAM è ripartita dai fuse | DTCM `0x20000000`, OCRAM1 `0x20240000` |
| Pin di debug | SWD/JTAG su GPIO_AD_B0, dominio NVCC_GPIO | SWD/JTAG nel dominio LPSR, a 1,8 o 3,3 V: dentro il campo di Probe-ably |

Fonti necessarie: RM e datasheet di RT1020, RT1024 e RT1170; `fsl_romapi.h`, `fsl_flexspi` e gli esempi `romapi` dell'SDK MCUXpresso; per la strada B i pack CMSIS-DFP dei tre chip.

## Punti delicati

1. **Reset e halt.** Dopo il reset gira la ROM di boot, che inizializza la FlexSPI e salta all'applicazione. `reset halt` ferma il core nella ROM, prima dell'applicazione; per fermarsi all'ingresso del programma va letto l'entry point dall'IVT e messo lì un breakpoint hardware. Su RT117x `SYSRESETREQ` potrebbe non resettare tutto il chip. È il punto più rischioso e si prova solo sul chip vero; in alternativa c'è il reset con nRESET.
2. **Watchdog.** Dopo il reset alcuni watchdog possono essere attivi: vanno spenti prima di una cancellazione lunga, altrimenti il chip si resetta.
3. **Flash vuota o immagine non valida.** La ROM va in serial downloader e lascia la FlexSPI non inizializzata: il flashloader chiama sempre `init`.
4. **Cache e XIP.** Durante la scrittura non si esegue codice dalla NOR; prima di `verify_image` va invalidata la D-cache, se attiva.
5. **Header di boot.** Il flashloader scrive i byte del file e basta: l'immagine deve già contenere FCB e IVT (nell'SDK `XIP_BOOT_HEADER_ENABLE=1`, `XIP_EXTERNAL_FLASH=1`). Con la strada A la ROM può anche generare l'FCB dalla flash riconosciuta: sarebbe un'opzione del comando.
6. **Boot pin e fuse.** Non dipendono dalla sonda. Sulle schede custom conviene prevedere l'ingresso in serial downloader, che serve come recupero.
7. **Velocità.** Con il driver `ftdi` la scrittura in RAM via SWD è stimata in qualche centinaio di kB/s: per immagini di qualche MB bastano decine di secondi. Un buffer grande (16-64 kB) riduce i cicli `resume`/`wait_halt`.

## Prove

- Senza hardware: scrivere le cfg e `rt_flash.tcl` e controllarne la sintassi con `openocd -f tools/openocd/probe-ably.cfg -f <cfg> -c shutdown`; compilare il flashloader con `arm-none-eabi-gcc`; per la strada B, estrarre e controllare gli `.FLM` con uno script.
- Solo sul chip vero: AP, reset, watchdog, ROM API, tempi. Serve una EVK (MIMXRT1020-EVK o MIMXRT1024-EVK, MIMXRT1170-EVK) o una scheda con questi chip. Si può iniziare con qualsiasi sonda supportata da OpenOCD, perché la cfg del target e il flashloader non dipendono dalla sonda.

## Dove andranno i file

- `tools/openocd/target/rt102x.cfg`, `tools/openocd/target/rt117x.cfg`, `tools/openocd/rt_flash.tcl`;
- `tools/flashloader/`: sorgenti del flashloader, Makefile e binari generati;
- licenza del software da definire: il repository è CERN-OHL-S v2, pensata per l'hardware; i driver dell'SDK NXP sono BSD-3-Clause (da verificare).

# Da dove viene ogni parte del progetto

[English](provenance.en.md) | Italiano

Per ogni blocco del circuito: da quale scheda o documento è preso e quanto ci si può fidare. I confronti sono fatti sulle netlist e sui file di configurazione delle schede di riferimento. **La scheda intera non è ancora stata costruita:** un blocco copiato da una scheda funzionante riduce il rischio, ma non prova la combinazione.

Il circuito è descritto in [design.it.md](design.it.md); diagramma a blocchi in [block-diagram.it.svg](block-diagram.it.svg), in inglese [block-diagram.en.svg](block-diagram.en.svg).

## Grado di fiducia

| Grado | Significato |
|---|---|
| **Copiato** | Stesso circuito di una scheda che esiste |
| **Stessa topologia** | Stessa idea su un'altra scheda, con componenti o valori diversi |
| **Da standard** | Segue uno standard pubblicato, come un pinout Arm |
| **Da datasheet** | Segue il datasheet, ma nessuna delle schede di riferimento lo fa |
| **Originale** | Scelta di questo progetto, da provare al banco |

## Schede e documenti di riferimento

| Riferimento | Cosa è stato letto | Note |
|---|---|---|
| `FlexiSwitch-USB` | Netlist e simboli | Un'altra scheda dell'autore, costruita e funzionante |
| [Steppenprobe](https://github.com/diegoherranz/steppenprobe) | Netlist esportata dal suo `.kicad_sch`, `steppenprobe.cfg` | Open source, con la cfg dentro OpenOCD. È il riferimento più vicino a Probe-ably |
| [Neofoxx JTAG-SWD-adapter V4](https://github.com/Neofoxx/JTAG-SWD-adapter) | Netlist di `HW/V4` | Open source, con Gerber e BOM |
| [ach-jtag](https://github.com/lipro/ach-jtag/wiki) | Tabella dei pin nella wiki | Solo documentazione, nessuno schema |
| [OpenOCD](https://github.com/openocd-org/openocd) | `src/jtag/drivers/ftdi.c`, le cfg in `tcl/interface/ftdi/` | Il codice che comanda davvero la scheda |
| TI SN74AVC4T245 (SCES576) | Datasheet | Fonte primaria per i traslatori |
| [Olimex ARM-JTAG-SWD](https://www.olimex.com/Products/ARM/JTAG/ARM-JTAG-SWD/), ARM-USB-TINY-H, ARM-USB-OCD | Schema di ARM-JTAG-SWD rev. A, manuale di ARM-USB-TINY-H, assegnazione dei pin di ARM-USB-OCD | Prodotti commerciali con cfg in OpenOCD. Lo schema delle sonde FT2232H di Olimex non è pubblicato; l'adattatore ARM-JTAG-SWD conferma la topologia SWD |
| [arm8686 FT2232HL-Board](https://github.com/arm8686/FT2232HL-Board) | Schema V3.6 e manuale OpenOCD | Scheda di sviluppo, non una sonda: nessun blocco viene da qui. Ha dato l'idea di un PCB su misura per un contenitore |

## Blocco per blocco

| Blocco | Grado | Da dove viene | Differenze |
|---|---|---|---|
| USB-C, 5,1 kΩ su CC | Copiato | `FlexiSwitch-USB` | Nessuna |
| USBLC6-2SC6, con i dati che passano dentro il componente | Copiato | `FlexiSwitch-USB`, con le reti separate ai due lati | Nessuna |
| LED, simboli e valori | Copiato | `FlexiSwitch-USB` | Footprint `LED_0805_2012Metric`; D4 giallo aggiunto con lo stesso schema di D3; D5 (VTref) è sul sense del target |
| FT2232H: REF, EEPROM, filtri LC, quarzo | Copiato | Datasheet FTDI, con la stessa struttura di Steppenprobe | 2,2 kΩ contro 2 kΩ sull'EEPROM; 15 pF calcolati sul quarzo scelto, contro 27 pF; RESET# con 1 kΩ contro 10 kΩ |
| 100 Ω in serie ai segnali verso il target | Copiato | Steppenprobe, stesso valore su tutti i segnali | Nessuna |
| Reset con MOSFET | Stessa topologia | Steppenprobe: gate su un pin ADBUS con 10 kΩ a massa, drain con 100 Ω verso il target. In OpenOCD `xt_kc705_ml605.cfg` usa la stessa riga `nSRST -ndata 0x0020` | BSS138 contro 2N7002; 4,7 kΩ contro 10 kΩ sul gate; pull-up verso il target da 22 kΩ contro 10 kΩ |
| SWDIO in scrittura: canale da TDI con OE proprio | Stessa topologia | Steppenprobe: buffer da TDI a TMS con OE su ADBUS6, `SWDIO_OE -ndata 0x0040`: **stesso pin e stessa polarità**. Olimex ARM-JTAG-SWD: stesso schema con 74LVC126 | Traslatore invece di un buffer singolo |
| TMS e TDI spenti in SWD | Stessa topologia | Steppenprobe: OE su `SWD_EN` | ADBUS7 contro ADBUS5, stessa polarità `-data` |
| Selettore TDO/SWDIO verso ADBUS2 | Stessa topologia | Steppenprobe: 74LVC1G125 + 1G126. Neofoxx: 74LVC157A | **L'interruttore analogico 1G3157 è una scelta originale.** Il segnale non viene bufferizzato una seconda volta |
| SWO su BDBUS1 | Stessa topologia | Steppenprobe: un deviatore sceglie RX o TDO verso BDBUS1. ach-jtag: stesso pin, RXD/SWO. Olimex ARM-JTAG-SWD porta invece SWO su RTCK (ADBUS7), dove OpenOCD non lo legge | R11 da 1 kΩ sempre montata, con R12 da 10 kΩ, invece del deviatore |
| ESD sui segnali verso il target | Stessa topologia | Neofoxx: SRV05-4. Steppenprobe non ha ESD verso il target | TPD4E02B04, scelto per lo standoff da 3,6 V |
| Connettore target 10 poli, pin 9 con 0 Ω | Copiato | Olimex ARM-JTAG-20-10 | Footprint nuovo |
| Connettore target 20 poli in parallelo | Da standard | Pinout Arm Cortex Debug+ETM | Nessuna scheda di riferimento ha i due connettori insieme |
| 74AVC4T245 con DIR fissi | Da datasheet | TI, tabella delle funzioni. Nessuna scheda di riferimento lo usa così | Le schede di riferimento usano buffer singoli. Steppenprobe legge a 3,3 V: con un target a 1,8 V un 74LVC non garantisce il livello alto. Il traslatore a doppia alimentazione risolve il problema |
| Pull-up da 10 kΩ sugli OE, nOE_MAIN | Da datasheet | TI raccomanda il pull-up su OE. Steppenprobe ha lo stesso pull-up su `SWDIO_OE_N` | In Steppenprobe TCK resta sempre abilitato |
| Sense della presenza del target (Q2 su ACBUS6) | **Originale** | ach-jtag usa ACBUS0-2 come ingressi di sense, ma non descrive il circuito. NPN con partitore sulla base: circuito comune, valori simulati con ngspice | Da provare con VTref a 1,65 e 3,6 V |
| Resistenze da 100 kΩ sui nodi del lato target | **Originale** | Regola TI: gli ingressi sono sempre attivi e non vanno lasciati flottanti. Nessuna scheda di riferimento le ha | Pull-down su TCK e TDO, pull-up verso VTref su TMS/SWDIO e TDI. Valore da verificare al banco |
| VTref: 22 Ω in serie e 100 kΩ a massa | Stessa topologia | Steppenprobe: 100 Ω verso Vdrive | Valore diverso; i 100 kΩ a massa sono originali |
| LDO TLV76733 | Da datasheet | Calcolo termico e simulazione del picco su VBUS all'inserimento del cavo | Steppenprobe usa un XC6206 |

## Cosa non ha una scheda di riferimento

Sono i punti da guardare per primi al banco:

1. Il 74AVC4T245 su un'interfaccia di debug, compresa la velocità massima di TCK.
2. L'interruttore analogico 1G3157 sul percorso di TDO.
3. Le resistenze da 100 kΩ sui nodi del lato target.
4. Il sense della presenza del target.

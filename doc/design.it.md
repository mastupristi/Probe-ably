# Descrizione del circuito

[English](design.en.md) | Italiano

Probe-ably è una sonda JTAG/SWD con FTDI FT2232H, usata con il driver `ftdi` di OpenOCD. Questo documento descrive come è fatto il circuito e perché. Componenti e alternative sono in [component-selection.it.md](component-selection.it.md); le schede da cui vengono i singoli blocchi sono in [provenance.it.md](provenance.it.md).

Schema: [`Probe-ably/Probe-ably.pdf`](../Probe-ably/Probe-ably.pdf). Diagramma a blocchi: [block-diagram.it.svg](block-diagram.it.svg), in inglese [block-diagram.en.svg](block-diagram.en.svg).

**Stato:** progetto completo, scheda non ancora costruita né provata al banco. I valori di velocità, corrente e temperatura sono calcoli dai datasheet, non misure.

## Campo d'uso

- **Target da 1,65 a 3,6 V** (VTref), JTAG e SWD. I target a 5 V non sono supportati: i traslatori hanno 4,6 V di massimo assoluto e verrebbero danneggiati. Il limite è scritto in serigrafia (`MAX 3.6V`).
- **La sonda non alimenta il target.** VTref serve solo come riferimento di tensione per il lato target dei traslatori.
- **Un target alla volta:** J2 (10 poli) e J3 (20 poli) sono in parallelo.
- **Sonda non isolata:** la massa del target è collegata a quella del PC (vedi "Target rumorosi").
- Compatibile con **OpenOCD 0.12.0** e con la versione di sviluppo. La configurazione è [`tools/openocd/probe-ably.cfg`](../tools/openocd/probe-ably.cfg).

## Struttura

```
USB-C ── ESD ── FT2232H ── traslatori 74AVC4T245 ── 100 Ω ── ESD ── J2 (10 poli) / J3 (20 poli)
  │              │  canale A: MPSSE (JTAG/SWD)        ▲
  └─ LDO 3,3 V   │  canale B: porta seriale (SWO)     └─ VTref dal target
                 └─ EEPROM 93LC56B, quarzo 12 MHz
```

Il lato A dei traslatori è a 3,3 V; il lato B è alimentato da VTref, quindi i livelli verso il target seguono la sua tensione. Il FT2232H non vede mai direttamente il target.

## Traslatori e percorsi dei segnali

Due SN74AVC4T245 (U5, U6). **Ogni direzione ha il suo canale e i pin DIR sono collegati fissi**: non c'è logica di direzione e il lato FT2232H non ha contese. Gli OE si comandano da tre GPIO del FT2232H.

| Chip | Canale | Segnale | Pin di J2 | Verso | OE |
|---|---|---|---|---|---|
| U5 | 1A1 → 1B1 | TCK/SWCLK | 4 | verso il target | nOE_MAIN |
| U5 | 1A2 → 1B2 | riserva, ingressi a massa | - | - | nOE_MAIN |
| U5 | 2B1 → 2A1 | TDO/SWO, al selettore | 6 | verso la sonda | nOE_MAIN |
| U5 | 2B2 → 2A2 | SWDIO in lettura, al selettore | 2 | verso la sonda | nOE_MAIN |
| U6 | 1A1 → 1B1 | SWDIO in scrittura, da TDI del FT2232H | 2 | verso il target | nOE_SWD |
| U6 | 1A2 → 1B2 | riserva, ingressi a massa | - | - | nOE_SWD |
| U6 | 2A1 → 2B1 | TMS | 2 | verso il target | nOE_JTAG |
| U6 | 2A2 → 2B2 | TDI | 8 | verso il target | nOE_JTAG |

- **Selettore del ritorno dati (U7, SN74LVC1G3157):** un interruttore analogico porta su ADBUS2 (TDO del MPSSE) TDO in JTAG o SWDIO in SWD. Il comando S è nOE_JTAG: basso (JTAG) sceglie TDO, alto (SWD) sceglie SWDIO.
- **SWDIO bidirezionale:** usa due canali, uno per verso. La lettura (U5) è sempre accesa. La scrittura (U6) si accende con nOE_SWD, cioè ADBUS6, che OpenOCD comanda a ogni transazione con il segnale `SWDIO_OE`. Nessun chip inverte la direzione: si spegne un'uscita.
- **Pin 2 del connettore (TMS/SWDIO):** tre canali, TMS, SWDIO in scrittura e SWDIO in lettura, ognuno con la sua resistenza da 100 Ω.
- **TDI separato da SWDIO:** in SWD il pin 8 resta in alta impedenza. Se TDI fosse sul canale di SWDIO continuerebbe a commutare, e potrebbe scontrarsi con un target che usa JTDI come GPIO.
- **Senza target:** VTref è tenuta a 0 V da R28 (100 kΩ). Con un'alimentazione a 0 V i 74AVC4T245 mettono entrambe le porte in alta impedenza.
- **Resistenze serie da 100 Ω** su tutti i segnali verso il target (R15-R20, R30 su nRESET). Con un pin in corto verso 3,6 V la corrente resta sotto 36 mA, dentro i ±50 mA di massimo assoluto delle uscite. Con 47 Ω il limite verrebbe superato.
- **ESD:** due TPD4E02B04 (U8, U9) sul lato connettore di tutte le linee, VTref compresa. Standoff 3,6 V, 0,25 pF.

### Resistenze sui nodi del lato target

Gli ingressi dei 74AVC4T245 sono sempre attivi, anche sul lato disabilitato, e non vanno lasciati flottanti. Per questo ogni nodo B ha una resistenza da 100 kΩ, e anche i nodi del lato A hanno la loro:

| Nodo | Resistenza | Verso | Motivo |
|---|---|---|---|
| TCK, TDO | R21, R22 | GND | Livello di riposo basso |
| TMS/SWDIO, TDI | R23, R25 | VTREF | IEEE 1149.1 e SWD vogliono questi segnali a 1 quando nessuno li pilota; un pull-down lotterebbe con il pull-up del target |
| TMS/SWDIO, altri due canali | R24, R26 | - | **Non montate:** sui tre nodi uniti dal pin 2 basta una sola resistenza |
| SWDIO in lettura, lato A | R13 | GND | Ingresso del selettore non flottante |
| TDO, lato A | R12 (10 kΩ) | GND | Vince il pull-up interno di BDBUS1 (vedi "SWO") |
| TCK, TDI, TMS, lato A | R37-R39 (10 kΩ) | GND | All'accensione le uscite MPSSE del FT2232H sono ingressi: gli ingressi dei traslatori non restano flottanti |

Sul lato B non c'è mai un pull-up verso +3V3: senza target alimenterebbe il target attraverso i suoi pin. Il valore di 100 kΩ è abbastanza debole da non disturbare il target; va confermato al banco.

## Reset del target

nRESET (pin 10) è open-drain: ADBUS5 comanda il gate di un BSS138 (Q1), con R29 da 4,7 kΩ a massa; il drain va al connettore attraverso R30 da 100 Ω e l'ESD. Il pull-up è R36, 22 kΩ verso VTREF. La sonda non forza mai il reset alto.

In OpenOCD il segnale è `nSRST -ndata 0x0020 -oe 0x0020`. Con `-oe` uguale a `-ndata` funzionano sia `srst_push_pull` sia `srst_open_drain`: il secondo, predefinito in OpenOCD, chiede lo stato `z`, che senza `-oe` darebbe l'errore "interface can't tri-state". Così il reset funziona anche se la cfg di un target cambia `reset_config`.

La sonda non legge lo stato del reset (`nSRST -input`): OpenOCD non ne ha bisogno per pilotarlo.

## Presenza del target

Un NPN (Q2, MMBT3904) legge VTref: R41 (47 kΩ) da VTREF alla base, R42 (100 kΩ) dalla base a massa, R43 (100 kΩ) dal collettore a +3V3. Il collettore va su ACBUS6 (`TGT_SENSE`): **basso = target presente**.

- Soglia circa 0,8-1,4 V da −40 a 85 °C, con il LED D5 sul collettore; con VTref a 1,65 V il collettore scende sotto 0,12 V (simulazione ngspice `tools/spice/tgt_sense_led.py`, con hFE 40 e il pull-up interno di ACBUS6 nel caso peggiore).
- Carico su VTref: meno di 65 µA per il sense; circa 0,12 mA a riposo con i pull-up del lato B.
- In OpenOCD: `ftdi layout_signal TGT_PRESENT -ninput 0x4000`. Dopo `init`, `ftdi get_signal TGT_PRESENT` restituisce `0x4000` con il target collegato e `0` senza.
- Il LED verde D5 (con R44, 10 kΩ) è collegato dal +3V3 al collettore di Q2: si accende quando c'è VTref.

## LED

| LED | Colore | Comando | Resistenza |
|---|---|---|---|
| D1 | verde | +3V3 presente | R3, 10 kΩ |
| D5 | verde | VTref presente (collettore di Q2) | R44, 10 kΩ |
| D2 | rosso | attività, ACBUS3 (`LED`) | R4, 1 kΩ |
| D3 | rosso | utente 1, ACBUS2 (`LED_USER1`) | R35, 4,7 kΩ |
| D4 | giallo | utente 2, ACBUS5 (`LED_USER2`) | R40, 4,7 kΩ |

- **`LED`:** `ftdi.c` di OpenOCD lo accende e lo spegne da solo attorno a ogni coda di comandi. Lampeggia a impulsi brevi, per questo ha la resistenza più bassa.
- **`LED_USER1` e `LED_USER2`** cambiano solo con `ftdi set_signal`. Per legarli a quello che succede si usano gli eventi del target, nella cfg del target o della scheda (non in quella della sonda, letta prima che il target esista). Esempi: `gdb-attach`/`gdb-detach` per GDB collegato, `gdb-flash-write-start`/`gdb-flash-write-end` per la scrittura della flash, `halted`/`resume-start` per il core fermo. Un esempio è nei commenti di `probe-ably.cfg`.
- Limiti di OpenOCD 0.12.0:
  - un solo comando per evento e per target (`configure -event` sostituisce quello della cfg del target);
  - gli eventi `gdb-flash-*` non scattano con il comando `program`;
  - non esistono eventi della sonda (avvio, uscita, USB), e all'uscita i LED restano come sono;
  - `halted` arriva al poll, circa ogni 100 ms.

## Assegnazione dei pin del FT2232H

Ogni GPIO usato come uscita è un **ingresso nello stato predefinito** del FT2232H (modo UART, EEPROM vuota). Così il chip non abilita le uscite prima che OpenOCD parta. Per questo ADBUS4 non è usato: in quel modo è DTR#, un'uscita. I pull-up da 10 kΩ sugli OE (R32-R34) tengono spenti i traslatori all'accensione; il pull-up interno da circa 75 kΩ va nello stesso verso, e TI raccomanda il pull-up su OE.

| Pin | Stato predefinito | Funzione | Maschera OpenOCD |
|---|---|---|---|
| ADBUS0-3 | - | TCK, TDI, TDO, TMS (MPSSE) | `0x000F` |
| ADBUS5 | DSR#, ingresso | Gate di Q1, reset | `0x0020` |
| ADBUS6 | DCD#, ingresso | nOE_SWD | `0x0040` |
| ADBUS7 | RI#, ingresso | nOE_JTAG e S del selettore | `0x0080` |
| ACBUS1 | ingresso con pull-up | nOE_MAIN | `0x0200` |
| ACBUS2 | ingresso con pull-up | LED utente 1 (D3) | `0x0400` |
| ACBUS3 | RXLED#, uscita | LED di attività (D2) | `0x0800` |
| ACBUS5 | ingresso con pull-up | LED utente 2 (D4) | `0x2000` |
| ACBUS6 | ingresso con pull-up | `TGT_SENSE`, basso = target presente | `0x4000`, solo ingresso |
| BDBUS1 | RXD, ingresso | SWO, tramite R11 (1 kΩ) | canale B |

Nelle maschere a 16 bit di OpenOCD il byte alto è ACBUS. La cfg è stata controllata nella sintassi con OpenOCD 0.12.0, in SWD e in JTAG, e confrontata con lo schema dal modello logico in `tools/board_model`. Il comportamento sulla scheda vera non è ancora provato.

### SWO

Il canale B del FT2232H è una porta seriale virtuale (`chb_vcp=true` nell'EEPROM), disponibile anche mentre OpenOCD usa il canale A. R11 (1 kΩ) porta su BDBUS1 (RXD) il TDO già tradotto a 3,3 V: SWO si legge come una UART. R12 (10 kΩ) tiene basso TDO_A contro il pull-up interno di BDBUS1 quando il traslatore è spento.

## Velocità di TCK

Calcolo nel caso peggiore (`cd tools && python3 -m board_model --timing`). Ritardi massimi dai datasheet:

- setup di TDO del FT2232H: 11 ns;
- 74AVC4T245 con VCCA 3,3 V, verso il target 4,5 / 3,3 / 2,9 ns e verso la sonda 3,4 / 3,0 / 2,8 ns, per VTref 1,8 / 2,5 / 3,3 V;
- selettore: 0,8 ns.

Ipotesi: cavo da 15 cm (5,5 ns/m), 10 pF sul pin del target, 7 pF all'ingresso della sonda, 100 Ω in serie.

TCK massima in MHz, come "limite / passo MPSSE più alto sotto il limite", al variare del tempo di risposta del target (fronte di TCK → TDO o SWDIO valido):

| Modo | VTref | 10 ns | 20 ns | 30 ns | 50 ns |
|---|---|---|---|---|---|
| JTAG, campionamento sul fronte di salita (predefinito) | 1,8 V | 15,4 / 15 | 11,8 / 10 | 9,5 / 7,5 | 6,9 / 6 |
| | 3,3 V | 16,5 / 15 | 12,4 / 10 | 9,9 / 7,5 | 7,1 / 6 |
| JTAG con `ftdi tdo_sample_edge falling`, e SWD | 1,8 V | 30,7 / 30 | 23,5 / 15 | 19,0 / 15 | 13,8 / 10 |
| | 3,3 V | 33,0 / 30 | 24,8 / 15 | 19,9 / 15 | 14,2 / 10 |

- **5 MHz della cfg:** restano sicuri anche con 30 cm di cavo e un target che risponde in 50 ns a 1,8 V (limite 6,7 MHz).
- **Sopra 10 MHz in JTAG** serve `ftdi tdo_sample_edge falling`, come suggerisce OpenOCD stesso: campionare sul fronte di discesa raddoppia la finestra.
- **SWD:** il target cambia SWDIO sul fronte di salita e la sonda campiona sul fronte di salita successivo, quindi ha già tutto il periodo.
- L'abilitazione dei traslatori (fino a 8 ns) avviene tra un comando MPSSE e l'altro, con il clock fermo: non entra nel calcolo.
- **Fronti lenti:** il 74AVC4T245 vuole ingressi con pendenza entro 5 ns/V e non ha trigger di Schmitt. Con cavi lunghi o target lenti su TDO, controllare all'oscilloscopio.

## Alimentazione

- **USB-C** con 5,1 kΩ su CC1 e CC2 (R1, R2): la sonda si presenta come dispositivo USB 2.0. Ferrite da 600 Ω (FB1) su VBUS; C26 da 100 nF su VBUS accanto all'ESD USB (U1, USBLC6-2SC6).
- **LDO 3,3 V: TLV76733 (U2), 1 A.** Ingresso fino a 16 V, 18 V di massimo assoluto. La simulazione dell'inserimento del cavo dà un picco su VBUS fino a circa 9 V, oltre i 6 V ammessi da molti LDO a 5 V. In ingresso C1 (4,7 µF 0805) e C25 (100 nF) vicino al pin, in uscita C2 (4,7 µF 0805).
- **FT2232H:** VREGOUT genera +1,8 V per VCORE (C14, 4,7 µF); VPHY e VPLL hanno un filtro LC (FB2, FB3 da 120 Ω, C15 e C17 da 4,7 µF). I condensatori da 4,7 µF sono 0805 da 25 V, per limitare il calo di capacità con la tensione. Il resto come nel datasheet FTDI: REF con 12 kΩ 1% (R9), RESET# con 1 kΩ verso +3V3 (R10), quarzo da 12 MHz con 15 pF per lato (C4, C5) per un carico di 10 pF.
- **Consumo stimato sul +3V3** (`python3 -m board_model --power`): circa 105 mA tipici, 225 mA nel caso peggiore; l'EEPROM dichiara 300 mA all'host. LDO a circa 84 °C di giunzione con 223 mA, VBUS 5,25 V e 50 °C ambiente (RθJA 77,7 °C/W con le via sotto il pad).
- **Schermo USB:** collegato direttamente a GND.

## EEPROM

- **93LC56B** (U3, SOT-23-6) su EECS, EECLK, EEDATA: bus Microwire a 16 bit, come chiede FTDI; 2,2 kΩ tra DO e DI (R8) e pull-up da 10 kΩ su CS, CLK e DO (R5-R7). Il FT2232H non accetta EEPROM I2C (24Cxx) né SPI (25xxx).
- Attenzione al suffisso Microchip: vanno bene 93LCxxB e 93AAxxB (16 bit) e 93LCxxC con ORG alto; **non** 93LCxxA (8 bit) né 93CxxB (solo 4,5-5,5 V).
- Il pinout SOT-23 è diverso dal SOIC: DO 1, VSS 2, DI 3, CLK 4, CS 5, VCC 6.
- **Contenuto:** VID/PID di FTDI `0403:6010`, nome del prodotto, numero di serie per scheda, corrente massima, canale A con driver D2XX (per OpenOCD) e canale B porta seriale. Le immagini si generano con `cd tools && python3 -m eeprom_image` dalla configurazione `tools/eeprom_image/probe-ably.conf`. Con la 93C56 l'immagine è da 256 byte (tipo `0x56`): se il FT2232H non legge la configurazione, controllare per prima cosa questo.
- La sonda funziona anche con l'EEPROM vuota, ma senza numero di serie: con più sonde collegate OpenOCD non le distingue (`adapter serial`).
- Spazio per le stringhe: `ftdi_eeprom` riserva 86 byte, 2 per carattere, cioè circa 43 caratteri in tutto tra produttore, prodotto e numero di serie. Una EEPROM più grande aggiunge solo area utente, non spazio per le stringhe.

## Connettori verso il target

- **J2, 10 poli 1,27 mm** (Arm 10-pin, come Olimex ARM-JTAG-20-10): 1 VTref, 2 TMS/SWDIO, 3 e 5 GND, 4 TCK/SWCLK, 6 TDO/SWO, 7 chiave, 8 TDI, 9 GND tramite R31, 10 nRESET.
- **Pin 9:** a massa tramite R31 da 0 Ω, come su Olimex. Va tolta per la compatibilità con J-Link, che usa il pin come GNDDetect.
- **J3, 20 poli 1,27 mm** (Arm Cortex Debug+ETM): pin 1-10 in parallelo a J2. 11 e 13 (GND o alimentazione del target) sono lasciati liberi, i pari da 12 a 20 (traccia) non sono usati, 15, 17 e 19 sono GND.
- **Verso:** la tacca del connettore va sul lato dei pin dispari, quello del triangolo del pin 1 in serigrafia.

## Target rumorosi e isolamento

**Probe-ably non è isolata:** la massa del target è collegata a quella del PC attraverso la sonda e il cavo USB.

- **Quando serve un isolatore:** target alimentati da rete, con stadi di potenza (motori, inverter, alimentatori switching) o con la massa a un potenziale diverso da quella del PC. Lì l'anello di massa PC - sonda - target porta correnti di modo comune, e solo l'isolamento lo taglia. Con le schede a microcontrollore sul banco, alimentate da USB o da un alimentatore da laboratorio, di norma non serve. Se il target lavora a tensioni pericolose non riferite a terra, l'isolamento è una questione di sicurezza: scegliere un isolatore con la tensione di isolamento adatta.
- **Come:** un isolatore USB tra PC e sonda. Il FT2232H funziona anche in full-speed, quindi vanno bene anche gli isolatori full-speed (ADuM3160/4160 e simili), con la sonda più lenta. Gli isolatori high-speed (ISOUSB211, ADuM3165/3166) costano di più.
- **Corrente:** l'isolatore deve dare alla sonda circa 105 mA tipici e fino a circa 225 mA nel caso peggiore.
- **Disturbi su VTref:** li filtrano già R27 (22 Ω) con C20 e C22 (100 nF); non serve un isolatore per questo. Il footprint di C24 (1 µF) è previsto ma non montato.

## Da verificare al banco

La scheda non è ancora stata costruita. Le parti senza una scheda di riferimento che le abbia già provate (vedi [provenance.it.md](provenance.it.md)) sono le prime da guardare:

1. Frequenza massima di TCK reale, con e senza `ftdi tdo_sample_edge falling`; fronti all'oscilloscopio, anche con target lenti su TDO.
2. Il 74AVC4T245 con DIR fissi e il selettore analogico 1G3157 sul percorso di TDO.
3. I valori delle resistenze da 100 kΩ sui nodi del lato target.
4. Soglia del sense del target con VTref a 1,65 V e 3,6 V.
5. Stato dei pin dopo l'uscita di OpenOCD: le uscite potrebbero restare abilitate.
6. Corrente sul +3V3 e temperatura dell'LDO; avvio dell'LDO a pieno carico.
7. Picco su VBUS all'inserimento del cavo, con cavi e alimentatori diversi.
8. Luminosità dei LED.

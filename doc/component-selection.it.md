# Componenti

[English](component-selection.en.md) | Italiano

Componenti della scheda, con il motivo della scelta e le alternative valutate. Come lavora il circuito è descritto in [design.it.md](design.it.md). La distinta completa per JLCPCB è in [`Probe-ably/production/bom.csv`](../Probe-ably/production/bom.csv). I datasheet usati, con i link alle fonti, sono elencati in [datasheets.it.md](datasheets.it.md).

## Criteri

- **Montaggio:** JLCPCB monta tutti i componenti SMD, connettori compresi. Ogni componente ha quindi un codice LCSC, scritto nei campi `LCSC`, `JLC` e `MFR.Part #` dei simboli.
- **Passivi:** 0402 e classe JLCPCB Basic dove possibile. Package più grandi solo con un motivo: ad esempio i 4,7 µF sono 0805 da 25 V, per limitare il calo di capacità con la tensione.
- **Alternative:** per i componenti attivi ci sono 2-3 alternative con il codice LCSC. "Stessa impronta" dice se un'alternativa si monta senza cambiare il PCB.
- **Prezzi e giacenze** non sono riportati: cambiano, vanno controllati su LCSC e JLCPCB prima di ogni ordine.

## FT2232H

| Componente | LCSC | Package | Stessa impronta |
|---|---|---|---|
| **FTDI FT2232HL-REEL (in uso)** | C27882 | LQFP-64 | - |
| FTDI FT2232HL-TRAY | C1521564 | LQFP-64 | Sì |
| FTDI FT2232HQ | C3025148 | QFN-64 | No |

È il componente più caro della scheda. Nel primo lotto è saldato a mano e per questo **U4 è escluso dalla BOM di JLCPCB** (opzione "Escludi dalla distinta" sul simbolo). Per farlo montare da JLCPCB basta togliere l'esclusione e rigenerare i file di produzione. La pasta saldante su U4 è tolta dall'impronta (margine −1 mm): se lo monta JLCPCB va rimessa.

La versione QFN-64 ha il pad centrale e un altro simbolo; FT2232H-56Q richiederebbe un altro simbolo e un'altra piedinatura.

## EEPROM

| Componente | LCSC | Package | Stessa impronta |
|---|---|---|---|
| **Microchip 93LC56BT-I/OT (in uso)** | C190271 | SOT-23-6 | - |
| Microchip 93LC46BT-I/SN | C16253 | SOIC-8 | No |
| Microchip 93LC56BT-I/SN | C6164 | SOIC-8 | No |

Il FT2232H vuole una EEPROM Microwire della famiglia 93Cxx a 16 bit, da 3,0-3,6 V e almeno 1 Mbit/s (datasheet FT2232H; FTDI AN_121, §1.2). LCSC scrive "SPI" nel campo interfaccia, ma è un'etichetta di catalogo. Il suffisso Microchip decide tutto:

| Serie | Tensione | Parola | Va bene? |
|---|---|---|---|
| 93LCxxB | 2,5-5,5 V | 16 bit | **Sì** |
| 93AAxxB | 1,8-5,5 V | 16 bit | Sì |
| 93LCxxC | 2,5-5,5 V | 8 o 16 bit, pin ORG | Sì, con ORG alto |
| 93LCxxA | 2,5-5,5 V | 8 bit | No |
| 93CxxB | **4,5-5,5 V** | 16 bit | No: non funziona a 3,3 V |

La 93LC46B in SOT-23 non è su LCSC; la 93LC56B ha lo stesso spazio per le stringhe del FT2232H (FTDI AN_121) e arriva a 2 MHz sopra 2,5 V.

## Traslatori di livello

| Componente | LCSC | Package | Stessa impronta |
|---|---|---|---|
| **2 × TI SN74AVC4T245PWR (in uso)** | C81461 | TSSOP-16 | - |
| 2 × Nexperia 74AVC4T245PW,118 | C80082 | TSSOP-16 | Sì, piedinatura da confermare sul datasheet AVC |
| 2 × Nexperia 74AVCH4T245PW,118 | C426697 | TSSOP-16 | Sì |
| 2 × Diodes 74AVC4T245T16-13 | non su LCSC (Mouser) | TSSOP-16 | Sì, piedinatura identica a TI |

- Piedinatura TI: VCCA 1, 1DIR 2, 2DIR 3, 1A1 4, 1A2 5, 2A1 6, 2A2 7, GND 8 e 9, 2B2 10, 2B1 11, 1B2 12, 1B1 13, 2OE 14, 1OE 15, VCCB 16.
- **Diodes:** VCC 0,8-3,6 V, massimi assoluti 4,6 V, IOFF, −40…+125 °C. I ritardi sono quasi uguali a TI: la TCK massima calcolata cambia al massimo del 3% e i passi MPSSE raggiungibili non cambiano. Non dichiara un limite di pendenza degli ingressi (TI: 5 ns/V). Ha senso solo comprato a parte e saldato a mano.
- **Nexperia AVCH:** ha il bus-hold sugli ingressi, che tiene l'ultimo livello. Le resistenze da 100 kΩ diventerebbero inutili, ma il bus-hold va valutato su TDO e SWDIO.
- **Scartati:** TXU (servivano solo per i target a 5 V), NLSV4T244 e NLSV2T244 (poco reperibili o cari), 74LVC8T245 (ne servirebbero 4), 74LVC1T45 e 74LVC2T45 (senza OE), TXS e TXB (a direzione automatica, inadatti a JTAG/SWD).

## Selettore del ritorno dati

| Componente | LCSC | Package | Stessa impronta |
|---|---|---|---|
| **TI SN74LVC1G3157DBVR (in uso)** | C10426 | SOT-23-6 | - |
| UMW SN74LVC1G3157DBVR | C3040658 | SOT-23-6 | Sì (clone, datasheet non letto) |
| Nexperia 74LVC1G157GV,125 | C503437 | TSOP-6 | No |

Il SN74LVC1G3157 è un interruttore analogico SPDT da 1,65-5,5 V con circa 0,5 ns di ritardo: qui equivale a un multiplexer. S basso collega A a B1 (pin 3), S alto a B2 (pin 1). Il TI SN74LVC1G157 non è su LCSC.

## ESD verso il target

| Componente | LCSC | Package | Stessa impronta |
|---|---|---|---|
| **2 × TI TPD4E02B04DQAR (in uso)** | C106794 | USON-10 | - |
| 2 × Tech Public TPD4E02B04DQAR-TP | C2841426 | USON-10 | Sì, da verificare |
| 2 × TI TPD4E1U06DBVR | C124691 | SOT-23-6 | No |

Standoff 3,6 V, 0,25 pF, clamp 8,8 V a 5 A TLP. Il TPD4E1U06 ha standoff 5,5 V e clamp 11 V a 1 A: protegge meno i traslatori. Il package USON è molto piccolo: difficile da riparare a mano.

## Sense del target e reset

| Funzione | Componente | LCSC | Note |
|---|---|---|---|
| Sense (Q2) | **hongjiacheng MMBT3904 (in uso)** | C7420353 | SOT-23: 1 B, 2 E, 3 C |
| Sense (Q2) | JSMSEMI MMBT3904 | C916374 | Stessa impronta |
| Sense (Q2) | GOODWORK MMBT3904 | C909754 | Stessa impronta |
| Reset (Q1) | **hongjiacheng BSS138 (in uso)** | C7420339 | Rds(on) max 3 Ω a 4,5 V; VGS(th) 0,8-1,6 V |
| Reset (Q1) | onsemi BSS138 | C52895 | Rds(on) max 6 Ω a 4,5 V |
| Reset (Q1) | YANGJIE BSS138 | C400505 | 3 Ω a 4,5 V |
| Reset (Q1) | JSCJ BSS138 | C78284 | 6 Ω a 4,5 V |

- Per il sense un MOSFET non va: la soglia del BSS138 arriva a 1,6 V, troppo vicina al minimo di 1,65 V di VTref.
- Per il reset evitare il 2N7002: la sua soglia può arrivare troppo vicina ai 3,3 V del gate.

## LDO 3,3 V

| Componente | LCSC | Note |
|---|---|---|
| **TI TLV76733DRVR (in uso)**, WSON-6 2 × 2 mm | C2848334 | 1 A; VIN 2,5-16 V, massimo assoluto 18 V; dropout 1,4 V max a 1 A (circa 0,3 V a 220 mA); RθJA 77,7 °C/W |
| TI TLV75533PDRVR, WSON-6 | C2861750 | Stessa impronta ma pin 2 e 5 diversi; **scartato:** VIN massimo assoluto 6 V, superato dal picco su VBUS all'inserimento del cavo |
| AMS1117-3.3, SOT-223 | C6186 | Altra impronta; dropout 1,1 V, al limite con VBUS a 4,4 V |

Sul TLV76733 il pin 2 (SNS) va su OUT e il pin 5 su GND. Con 0,2 A e 50 °C ambiente la giunzione arriva a circa 84 °C.

## Quarzo 12 MHz

| Componente | LCSC | Carico | Condensatori | Note |
|---|---|---|---|---|
| **ECS ECS-120-10-33B-CKM-TR (in uso)** | C2450718 | 10 pF | 15 pF, C1548 | ±10 ppm, stabilità ±10 ppm a −20…+70 °C, ESR 100 Ω, C0 3 pF, drive level 200 µW (stima circa 142 µW) |
| TOGNJING XTM32012000JT00351001 | C37635368 | 12 pF | 18 pF, C1549 | ±10/±10 ppm, ESR 80 Ω, drive level 200 µW |
| HCI XC32M4-12.000-F10NNFT | C2842186 | 10 pF | 15 pF, C1548 | ±15 ppm a −30…+85 °C, drive level 300 µW, AEC-Q200 |
| JSCJ CJ13-120001210B20 | C2875246 | 12 pF | 18 pF | **Scartato:** drive level massimo 100 µW, la stima arriva a circa 120 µW |
| YXC X322512MSB4SI | C9002 | 20 pF | 33 pF | **Scartato:** drive level stimato fino a circa 330 µW contro 200 µW ammessi |

Tutti SMD 3225 a 4 piazzole; il FT2232H chiede ±30 ppm. I condensatori di carico valgono circa 2 × (CL − 3 pF di parassite): 15 pF per 10 pF di carico, 18 pF per 12 pF.

## USB-C e ESD USB

| Funzione | Componente | LCSC | Note |
|---|---|---|---|
| Connettore | **SHOU HAN TYPE-C 16PIN 2MD(073) (in uso)** | C2765186 | Già montato e funzionante su altre schede dell'autore |
| Connettore | GCT USB4105-GF-A | C3020560 | Il componente per cui è disegnato il footprint KiCad |
| Connettore | HRO TYPE-C-31-M-12 | C165948 | Altra impronta |
| ESD | **TECH PUBLIC USBLC6-2SC6 (in uso)** | C2827654 | Clone della ST |
| ESD | ST USBLC6-2SC6 | C7519 | Stessa impronta |

Footprint: `Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal`. Confronto tra l'impronta EasyEDA/JLCPCB del C2765186 e il footprint KiCad (quote in mm, y riferita ai fori dei pioli):

| Elemento | SHOU HAN | KiCad | Esito |
|---|---|---|---|
| Passo e assegnazione dei 12 contatti | −3,2 … +3,2 | Uguali | Coincidono |
| Fila dei contatti, y | −3,675 | −3,68 | Coincide |
| Contatti di segnale | 0,3 × 1,1 | 0,3 × 1,15 | Coincide |
| Contatti di potenza | 0,55 × 1,1 | 0,6 × 1,15 | Footprint leggermente più largo |
| Fori dei pioli, x | ±2,89 | ±2,89 | Coincide |
| Fori dei pioli, diametro | circa 0,7 | 0,65 | Leggermente più stretto in KiCad |
| Schermo, x | ±4,325 | ±4,32 | Coincide |
| Schermo posteriore, y | −3,125 | −3,105 | Scarto 0,02 |
| Schermo anteriore, y | +1,075 | +1,075 | Coincide |

Lo schermo si chiama `SH` sia nel simbolo sia nel footprint di KiCad 10.

## Connettori verso il target

**J2, 10 poli 1,27 mm:**

| Componente | LCSC | Note |
|---|---|---|
| **hanxia HX JN1.27-2x5 TP H4.9 (in uso)** | C42372555 | Vaschetta con tacca, corpo 12,65 × 5,0 mm, alto 5,2 mm, senza pioli; piazzola consigliata 0,74 × 2,50 mm, dentro quelle del footprint. Contatti dorati "flash" |
| Samtec SHF-105-01-L-D-SM | C5188550 | Oro, senza pioli: entra nello stesso footprint |

**J3, 20 poli 1,27 mm:** hanxia HX JN1.27-2x10 TP H4.9, `C42455947`, stessa serie del 10 poli: corpo 19,0 × 5,0 mm, alto 5,2 mm, senza pioli.

- Il footprint `Probe-ably:BoxHeader_2x05_P1.27mm_SMD` ha le piazzole dal centro del connettore da 0,635 a 3,425 mm, larghe 0,74 mm, e **nessun foro**: va bene per le parti senza pioli (hanxia, Samtec SHF senza `-LC`, CNC Tech 3220-10-0300-00, Würth 62731020621), non per Samtec `-LC` né per FTSH `-A`. Nella libreria resta anche la vecchia impronta `..._Universal`, con i fori, non usata.
- Il pin 1 è segnato da un triangolo pieno in serigrafia sopra l'angolo esterno della piazzola 1. **La tacca del connettore va da quel lato**, il lato dei pin dispari: il disegno hanxia non numera i pin, quindi va controllata la rotazione nell'anteprima di JLCPCB.
- Il connettore originale della Olimex ARM-JTAG-20-10, All Connectors HAB-VCR-010-LF, non è su LCSC, come CNC Tech e Würth.
- L'accoppiamento con i cavi Samtec FFSD va provato: le quote sono compatibili, la profondità d'inserzione non è verificata.
- Modelli 3D: hanxia da EasyEDA per J2 e J3, Samtec per SHF, in `Probe-ably/3dModels/`.

## Passivi

Per i passivi basta un codice: gli equivalenti sono molti.

| Valore | Dove | LCSC |
|---|---|---|
| 100 Ω 0402 | Serie sui 6 segnali verso il target (R15-R20) e sul drain del reset (R30) | C25076 |
| 22 Ω 0402 1% | Serie su VTref (R27) | C25092 |
| 10 kΩ 0402 | Pull-up degli OE (R32-R34), dell'EEPROM (R5-R7); pull-down di FT_TCK, FT_TDI, FT_TMS (R37-R39) e di TDO_A (R12); LED verdi (R3, R44) | C25744 |
| 4,7 kΩ 0402 | Pull-down del gate del reset (R29); LED utente (R35, R40) | C25900 |
| 22 kΩ 0402 | Pull-up di nRESET verso VTREF (R36) | C25768 |
| 100 kΩ 0402 | Nodi del lato target (R21-R23, R25), SWDIO_RD_A (R13), VTREF (R28), sense del target (R42, R43). R24 e R26 non montate | C25741 |
| 47 kΩ 0402 | Base del sense del target (R41) | C25792 |
| 1 kΩ 0402 | RESET# del FT2232H (R10), LED di attività (R4), SWO (R11) | C11702 |
| 0 Ω 0402 | Pin 9 del connettore a massa (R31) | C17168 |
| 2,2 kΩ 0402 | EEPROM, DO-DI (R8) | C25879 |
| 5,1 kΩ 0402 | CC1, CC2 (R1, R2) | C25905 |
| 12 kΩ 0402 1% | REF del FT2232H (R9) | C25752 |
| 15 pF 0402 C0G | Carico del quarzo (C4, C5) | C1548 |
| 100 nF 0402 | Bypass, ingresso dell'LDO (C25), VBUS accanto all'ESD USB (C26) | C1525 |
| 1 µF 0402 | VTREF (C24), **non montato** | C52923 |
| 4,7 µF 0805 25 V X5R | Ingresso e uscita dell'LDO (C1, C2), VCORE (C14), VPHY (C15), VPLL (C17) | C1779 |
| Ferrite 0805, 600 Ω | VBUS (FB1) | C1017 |
| Ferrite 0603, 120 Ω | VPHY, VPLL (FB2, FB3) | C14709 |
| LED 0805 verde | Alimentazione (D1), VTref (D5): KT-0805G | C2297 |
| LED 0805 rosso | Attività (D2), utente 1 (D3): NCD0805R1 | C84256 |
| LED 0805 giallo | Utente 2 (D4): KT-0805Y | C2296 |

Il LED rosso è molto più efficiente del verde: per questo i LED utente, che possono restare accesi fissi, hanno 4,7 kΩ contro i 10 kΩ dei verdi. La luminosità varia molto da un esemplare all'altro.

## Contenitore

Il PCB misura **74 × 34 mm con due angoli opposti scantonati**: è la misura massima del PCB per il contenitore in plastica **Hammond 1551K** (80 × 40 × 20 mm), le cui pareti di testa fanno anche da battuta. L'USB-C è sul lato corto sinistro.

| Contenitore | Esterno (mm) | Il PCB entra? | Fissaggio |
|---|---|---|---|
| **Hammond 1551K** (BK, GY, FL) | 80 × 40 × 20 | Sì, esatto | H1 e H2 sono sulle colonnine #2 del contenitore, viti autofilettanti 1551ATS100 |
| **Hammond 1591XXM** (BK, GY) | 86,2 × 57,0 × 28,8 | Sì: tra le colonnine d'angolo restano 35,5 mm, il lato USB arriva alla parete | Le colonnine del PCB cadono sotto il bordo della scheda: vanno tagliate, e si usano distanziali |

- **Fori:** H1-H4, Ø2,7 mm, non metallizzati: viti #2 nelle colonnine del 1551K, distanziali M2,5 negli altri casi.
- **J2 e J3 sono verticali:** il cavo entra dall'alto. In un contenitore chiuso serve una feritoia nel coperchio sopra i connettori.
- **USB-C:** il fronte del corpo è sul bordo del PCB. Nel 1551K la presa resta circa 2,4 mm dietro la superficie esterna della parete: il foro va fatto largo quanto la parte stampata della spina.
- **LED:** vanno visti da fori o guide di luce nel coperchio.
- Sono stati valutati anche Takachi PF8 (il PCB non entra: 72,3-72,8 mm utili), OKW Soft-Case S (troppo basso) e le scatole in alluminio Hammond 1455 (servirebbe un PCB rettangolare largo 39 mm). Contenitori già forati per USB-C e connettori da 1,27 mm non ne esistono: le alternative sono la stampa 3D o un coperchio fatto come PCB.

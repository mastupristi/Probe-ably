# Datasheet

[English](datasheets.en.md) | Italiano

Documenti usati per progettare la scheda, con i link alle fonti ufficiali. I PDF non sono nel repository: sono protetti dal diritto d'autore dei costruttori e non si possono ridistribuire. I componenti scelti, con il motivo e le alternative, sono descritti in [component-selection.it.md](component-selection.it.md).

La colonna "Documento" indica la revisione letta durante il progetto. Se il costruttore ne pubblica una più recente, controllare le differenze prima di cambiare il circuito.

## Circuiti integrati

| Rif. | Componente | Documento | Costruttore | LCSC |
|---|---|---|---|---|
| U4 | FTDI FT2232HL | FT_000061, versione 2.10 | [Elenco dei datasheet FTDI](https://ftdichip.com/document/usb-ic-data-sheets/) | [C27882](https://www.lcsc.com/product-detail/C27882.html) |
| U1 | TECH PUBLIC USBLC6-2SC6 | Datasheet LCSC del codice in uso | - | [C2827654](https://www.lcsc.com/product-detail/C2827654.html) |
| U1 | ST USBLC6-2 (originale, per la nota di layout su VBUS) | DS4260, rev. 7 | [Datasheet ST](https://www.st.com/resource/en/datasheet/usblc6-2.pdf) | - |
| U2 | TI TLV76733DRVR | SLVSE84D | [Pagina TI](https://www.ti.com/product/TLV767), [datasheet](https://www.ti.com/lit/ds/symlink/tlv767.pdf) | [C2848334](https://www.lcsc.com/product-detail/C2848334.html) |
| U3 | Microchip 93LC56BT-I/OT | DS20001794J | [Datasheet Microchip](https://ww1.microchip.com/downloads/aemDocuments/documents/MPD/ProductDocuments/DataSheets/93AA56X-93LC56X-93C56X-2-Kbit-Microwire-Compatible-Serial-EEPROM-Data-Sheet.pdf) | [C190271](https://www.lcsc.com/product-detail/C190271.html) |
| U5, U6 | TI SN74AVC4T245PW | SCES576I | [Pagina TI](https://www.ti.com/product/SN74AVC4T245), [datasheet](https://www.ti.com/lit/ds/symlink/sn74avc4t245.pdf) | [C81461](https://www.lcsc.com/product-detail/C81461.html) |
| U7 | TI SN74LVC1G3157DBVR | SCES424O | [Pagina TI](https://www.ti.com/product/SN74LVC1G3157), [datasheet](https://www.ti.com/lit/ds/symlink/sn74lvc1g3157.pdf) | [C10426](https://www.lcsc.com/product-detail/C10426.html) |
| U8, U9 | TI TPD4E02B04DQAR | SLVSD85B | [Pagina TI](https://www.ti.com/product/TPD4E02B04), [datasheet](https://www.ti.com/lit/ds/symlink/tpd4e02b04.pdf) | [C106794](https://www.lcsc.com/product-detail/C106794.html) |

## Transistori, quarzo, LED, ferriti

| Rif. | Componente | Documento | Costruttore | LCSC |
|---|---|---|---|---|
| Q1 | hongjiacheng BSS138 | Rev. 2.1 | - | [C7420339](https://www.lcsc.com/product-detail/C7420339.html) |
| Q2 | hongjiacheng MMBT3904 | Rev. 2.0 | - | [C7420353](https://www.lcsc.com/product-detail/C7420353.html) |
| Y1 | ECS ECS-120-10-33B-CKM-TR, 12 MHz | Serie ECS-33B | [Datasheet ECS](https://ecsxtal.com/store/pdf/ECS-33B.pdf) | [C2450718](https://www.lcsc.com/product-detail/C2450718.html) |
| D1, D5 | KENTO KT-0805G, verde | Datasheet LCSC | - | [C2297](https://www.lcsc.com/product-detail/C2297.html) |
| D2, D3 | NationStar NCD0805R1, rosso | Datasheet LCSC | - | [C84256](https://www.lcsc.com/product-detail/C84256.html) |
| D4 | KENTO KT-0805Y, giallo | Datasheet LCSC | - | [C2296](https://www.lcsc.com/product-detail/C2296.html) |
| FB1 | Sunlord GZ2012D601TF | Pagina LCSC | - | [C1017](https://www.lcsc.com/product-detail/C1017.html) |
| FB2, FB3 | Murata BLM18PG121SN1D | Pagina LCSC | - | [C14709](https://www.lcsc.com/product-detail/C14709.html) |

## Connettori

| Rif. | Componente | Documento | Costruttore | LCSC |
|---|---|---|---|---|
| J1 | SHOU HAN TYPE-C 16PIN 2MD(073), USB-C | Datasheet LCSC | - | [C2765186](https://www.lcsc.com/product-detail/C2765186.html) |
| J2 | hanxia HX JN1.27-2x5 TP H4.9 | Disegno LCSC | - | [C42372555](https://www.lcsc.com/product-detail/C42372555.html) |
| J3 | hanxia HX JN1.27-2x10 TP H4.9 | Disegno LCSC | - | [C42455947](https://www.lcsc.com/product-detail/C42455947.html) |

## Passivi

Per resistenze e condensatori bastano i dati della pagina LCSC.

| Componente | LCSC |
|---|---|
| Samsung CL21A475KAQNNNE, 4,7 µF 25 V X5R 0805 | [C1779](https://www.lcsc.com/product-detail/C1779.html) |
| Samsung CL05B104KO5NNNC, 100 nF 16 V X7R 0402 | [C1525](https://www.lcsc.com/product-detail/C1525.html) |
| FH 0402CG150J500NT, 15 pF 50 V C0G 0402 | [C1548](https://www.lcsc.com/product-detail/C1548.html) |
| UNI-ROYAL 0402WGF, resistenze 0402 1% | [C17168](https://www.lcsc.com/product-detail/C17168.html) (0 Ω), [C25092](https://www.lcsc.com/product-detail/C25092.html) (22 Ω), [C25076](https://www.lcsc.com/product-detail/C25076.html) (100 Ω), [C11702](https://www.lcsc.com/product-detail/C11702.html) (1 kΩ), [C25879](https://www.lcsc.com/product-detail/C25879.html) (2,2 kΩ), [C25900](https://www.lcsc.com/product-detail/C25900.html) (4,7 kΩ), [C25905](https://www.lcsc.com/product-detail/C25905.html) (5,1 kΩ), [C25744](https://www.lcsc.com/product-detail/C25744.html) (10 kΩ), [C25752](https://www.lcsc.com/product-detail/C25752.html) (12 kΩ), [C25768](https://www.lcsc.com/product-detail/C25768.html) (22 kΩ), [C25792](https://www.lcsc.com/product-detail/C25792.html) (47 kΩ), [C25741](https://www.lcsc.com/product-detail/C25741.html) (100 kΩ) |

## Note applicative e contenitore

| Documento | Uso | Link |
|---|---|---|
| FTDI AN_129, FT_000183 versione 1.1: JTAG con MPSSE | Assegnazione dei pin di JTAG sul canale A | [PDF FTDI](https://ftdichip.com/wp-content/uploads/2020/08/AN_129_FTDI_Hi_Speed_USB_To_JTAG_Example.pdf) |
| FTDI AN_121, FT_000162 versione 1.0: area utente della EEPROM | Tipo di EEPROM e spazio per le stringhe | [Elenco delle note applicative FTDI](https://ftdichip.com/document/application-notes/) |
| Hammond 1551K, disegno del 31.08.2023 | Forma del PCB e fori di fissaggio | [PDF Hammond](https://www.hammfg.com/files/parts/pdf/1551KBK.pdf) |
| Hammond 1591XXM | Contenitore alternativo (vedere [component-selection.it.md](component-selection.it.md)) | [Pagina Hammond](https://www.hammfg.com/part/1591XXMBK) |

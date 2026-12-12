# Probe-ably

[English](README.md) | Italiano

**Sonda JTAG/SWD open hardware con FTDI FT2232H, per il driver `ftdi` di OpenOCD. Tensione del target da 1,65 V a 3,6 V, presa automaticamente da VTref.**

![Rendering di Probe-ably](img/rendering.png)

## Stato

Il progetto è completo: schema, layout del PCB e file di produzione per JLCPCB. **Nessuno ha ancora costruito né provato la scheda.** I valori di velocità, corrente e temperatura nella documentazione sono calcoli dai datasheet, non misure. [doc/design.it.md](doc/design.it.md) elenca le verifiche da fare al banco.

## Motivazione

Per molti anni le Amontec **JTAGkey** e **JTAGkey-Tiny** sono state le sonde FT2232 più usate con OpenOCD. Amontec non è più attiva e queste sonde non si trovano più nuove. La JTAGkey-Tiny, inoltre, non ha traslatori di livello.

Le sonde che si comprano oggi hanno qualche limite:

- [Olimex ARM-USB-TINY-H](https://www.olimex.com/Products/ARM/JTAG/ARM-USB-TINY-H/): target da 2,0 V a 5,0 V. Olimex non la consiglia per target a 1,8 V.
- [Olimex ARM-USB-OCD-H](https://www.olimex.com/Products/ARM/JTAG/ARM-USB-OCD-H/): target da 1,65 V a 5,0 V. Le due sonde Olimex hanno un connettore a 20 poli passo 2,54 mm. Per SWD serve l'adattatore [ARM-JTAG-SWD](https://www.olimex.com/Products/ARM/JTAG/ARM-JTAG-SWD/), per il connettore a 10 poli passo 1,27 mm l'adattatore [ARM-JTAG-20-10](https://www.olimex.com/Products/ARM/JTAG/ARM-JTAG-20-10/).
- [Tigard](https://github.com/tigard-tools/tigard): strumento open hardware con FT2232H per molti protocolli. Un selettore sceglie la tensione dei traslatori di livello, un secondo selettore la modalità SWD.
- Schede FT2232H generiche, per esempio la [FT2232HL-Board](https://github.com/arm8686/FT2232HL-Board): schede di sviluppo senza traslatori di livello, quindi solo per target a 3,3 V e senza protezioni.

Probe-ably è una sonda dedicata. JTAG e SWD sono disponibili senza adattatori né selettori, sui connettori a 10 e 20 poli passo 1,27 mm che usa la maggior parte delle schede Arm Cortex. I livelli dei segnali seguono VTref automaticamente.

## Caratteristiche principali

- **FTDI FT2232H**: canale A in modo MPSSE per JTAG e SWD, canale B come porta seriale per lo **SWO**.
- **Target da 1,65 V a 3,6 V.** Due traslatori a doppia alimentazione **SN74AVC4T245** prendono da VTref l'alimentazione del lato target. **Nessun ponticello né selettore.** Il FT2232H non è mai collegato direttamente al target.
- **La sonda non alimenta il target.** VTref serve solo come riferimento di tensione.
- **JTAG e SWD** con la stessa sonda e lo stesso connettore. Un interruttore analogico **SN74LVC1G3157** sceglie TDO o SWDIO. La modalità la comanda OpenOCD.
- **Protezioni** su tutti i segnali verso il target: resistenze serie da 100 Ω e array ESD **TPD4E02B04**, VTref compreso.
- **Reset del target** (nRESET) open-drain, con un BSS138.
- **Rilevamento del target**: un transistor legge VTref e OpenOCD può leggerne il risultato (`TGT_PRESENT`). Un LED verde lo mostra.
- **LED**: alimentazione, target presente, attività e due LED utente comandabili dagli script di OpenOCD.
- **Due connettori target passo 1,27 mm, in parallelo**: Arm a 10 poli (J2) e Arm Cortex Debug+ETM a 20 poli (J3).
- **USB-C**, LDO TLV76733, EEPROM 93LC56B per il numero di serie di ogni sonda.
- Contenitore **Hammond 1551K**: il PCB misura 74 × 34 mm, la dimensione massima per quel contenitore.
- **Compatibile con OpenOCD 0.12.0** e con la versione di sviluppo: [`tools/openocd/probe-ably.cfg`](tools/openocd/probe-ably.cfg).
- Ogni simbolo ha i campi per il **montaggio da JLCPCB** (codice LCSC, codice del costruttore).

## Diagramma a blocchi

![Diagramma a blocchi](doc/block-diagram.it.svg)

## Connettori target

J2 (10 poli) e J3 (20 poli) sono in parallelo. **Collegare un solo target alla volta.**

| Pin | Segnale | Pin | Segnale |
|---|---|---|---|
| 1 | VTref | 2 | TMS / SWDIO |
| 3 | GND | 4 | TCK / SWCLK |
| 5 | GND | 6 | TDO / SWO |
| 7 | chiave, non collegato | 8 | TDI |
| 9 | GND tramite R31 (0 Ω) | 10 | nRESET |

- **J3:** i pin 1-10 sono uguali a quelli di J2. I pin 11 e 13 non sono collegati. I pin di trace (12, 14, 16, 18, 20) non sono usati. I pin 15, 17 e 19 sono GND.
- **Pin 9:** togliere R31 per la compatibilità con J-Link, che usa questo pin come GNDDetect.
- **Verso:** la tacca del connettore è sul lato dei pin dispari, il lato del triangolo del pin 1 in serigrafia.
- **Non collegare target a 5 V.** I traslatori hanno un massimo assoluto di 4,6 V. La serigrafia riporta `MAX 3.6V`.

## Uso con OpenOCD

SWD, per esempio con un STM32F4:

```
openocd -f tools/openocd/probe-ably.cfg -c "transport select swd" -f target/stm32f4x.cfg
```

JTAG:

```
openocd -f tools/openocd/probe-ably.cfg -c "transport select jtag" -f target/stm32f4x.cfg
```

- La cfg imposta 5 MHz. Questa velocità è sicura anche con un target a 1,8 V e un cavo da 30 cm. Per andare più veloci, vedere "Velocità di TCK" in [doc/design.it.md](doc/design.it.md).
- Con più sonde collegate, sceglierne una con `adapter serial`. Il numero di serie è nella EEPROM.
- **EEPROM:** `cd tools && python3 -m eeprom_image --out DIR --first 1 --count 5` crea e verifica un'immagine per ogni scheda. Lo strumento dà il comando `ftdi_eeprom --flash-eeprom ...` per ciascuna. La sonda funziona anche con la EEPROM vuota, ma senza numero di serie.

## SWO

Lo SWO (Serial Wire Output) manda dati di trace dal target, per esempio testo di `printf` tramite l'ITM, sul pin 6 del connettore. L'hardware di Probe-ably supporta lo SWO. **Non è ancora provato.**

Come funziona:

- In modalità SWD il pin 6 (TDO/SWO) passa dallo stesso traslatore di TDO. R11 (1 kΩ) lo collega all'ingresso RXD del **canale B** del FT2232H.
- Con l'immagine della EEPROM di questo progetto, il canale B è una porta seriale del PC (per esempio `/dev/ttyUSB1` su Linux). È disponibile mentre OpenOCD usa il canale A.
- OpenOCD con il driver `ftdi` non legge lo SWO. OpenOCD imposta solo il TPIU del target, e un programma seriale sul PC legge i dati.

Esempio con un STM32F4 a 168 MHz e SWO a 2 Mbit/s:

```
openocd -f tools/openocd/probe-ably.cfg -c "transport select swd" -f target/stm32f4x.cfg \
  -c "stm32f4x.tpiu configure -protocol uart -output external -traceclk 168000000 -pin-freq 2000000" \
  -c "stm32f4x.tpiu enable"
```

```
stty -F /dev/ttyUSB1 2000000 raw
```

Poi decodificare i pacchetti ITM con uno strumento che legge una porta seriale, per esempio [orbuculum](https://github.com/orbcode/orbuculum) o `itmdump` dei sorgenti di OpenOCD.

Limiti e regole:

- Usare solo il protocollo `uart` (NRZ). La UART del FT2232H non decodifica il Manchester.
- Usare una frequenza SWO che il FT2232H genera esattamente: 12 MHz diviso un intero, per esempio 2, 3, 6 o 12 Mbit/s.
- L'NRZ non trasmette il clock. Il target e la porta seriale del PC devono usare la stessa velocità, decisa prima di trasmettere. Il target divide il suo clock di trace per un prescaler intero: quindi `-traceclk` diviso `-pin-freq` deve essere un intero.
- `-traceclk` deve essere il clock reale del core del target. Se il target usa un oscillatore RC interno, il suo errore di frequenza si somma all'errore della velocità. Oltre circa il 2 % la UART non decodifica i dati.
- In modalità JTAG lo SWO non c'è, perché il pin 6 è TDO.
- Lo SWO si ferma quando si ferma OpenOCD, perché OpenOCD allora disabilita i traslatori.

Lavoro previsto: prove al banco fino a 12 Mbit/s e uno strumento in `tools/` che imposta la porta seriale e mostra il testo dell'ITM.

## Produzione (JLCPCB)

I file per JLCPCB sono in [`Probe-ably/production/`](Probe-ably/production/):

- [`PROBE-ABLY_1.0.zip`](Probe-ably/production/PROBE-ABLY_1.0.zip): file Gerber e di foratura, pronti da caricare;
- [`bom.csv`](Probe-ably/production/bom.csv): distinta base con i codici LCSC;
- [`positions.csv`](Probe-ably/production/positions.csv): posizioni dei componenti per il montaggio (solo lato superiore).

Due strati, 1,6 mm, con lo stackup standard di JLCPCB (JLC0216A). Lo strato superiore e quello inferiore hanno una colata di massa. La coppia USB è una coppia complanare con la colata di massa dello strato superiore: piste da 0,2205 mm, 0,127 mm tra D+ e D− e 0,127 mm dalla colata. Il calcolatore di impedenza di JLCPCB dà 90 Ω per questi valori. La versione a quattro strati della scheda è nel branch `master`.

JLCPCB monta tutti i componenti SMD, connettori compresi. **Il FT2232HL (U4) non è nella distinta:** è il componente più costoso, e si può comprare da un distributore e saldare a mano. Per farlo montare da JLCPCB, togliere l'opzione "Exclude from bill of materials" dal simbolo e rifare i file di produzione.

## Verifiche senza hardware

L'hardware non c'è ancora. Per questo alcuni strumenti in [`tools/`](tools/) verificano il progetto senza la scheda:

- `board_model`: modello logico della scheda. Confronta la cfg di OpenOCD con la netlist dello schema, in modalità JTAG e SWD, e calcola la velocità di TCK e il bilancio di alimentazione.
- `fake_ftdi`: un FT2232H simulato. OpenOCD 0.12.0 può lavorarci sopra e mandare al modello i comandi reali della cfg.
- `spice`: simulazioni ngspice del picco su VBUS quando si collega il cavo e del rilevamento del target.
- `footprint_check`: confronta pin e impronte con i dati EasyEDA dei componenti LCSC.
- `eeprom_image`: crea e verifica le immagini della EEPROM.

Comandi, dalla cartella `tools/`:

```
python3 -m board_model -v                 # modello logico, tutti gli scenari
python3 -m board_model --replay-openocd   # anche OpenOCD vero sul FT2232H simulato (servono gcc e gli header di libusb)
python3 -m board_model --timing           # velocità di TCK
python3 -m board_model --power            # bilancio di alimentazione e limiti USB
python3 -m footprint_check                # pin e impronte contro EasyEDA
python3 spice/vbus_hotplug.py             # picco su VBUS (ngspice)
python3 spice/tgt_sense_led.py            # rilevamento del target (ngspice)
python3 -m pytest board_model/tests eeprom_image/tests -q   # tutti i test (serve pytest)
```

Il modello usa solo la libreria standard di Python. Esporta la netlist con `kicad-cli` da una copia temporanea del progetto. I test della EEPROM richiedono `ftdi_eeprom` (pacchetto `ftdi-eeprom`).

## Documentazione

| Documento | Contenuto |
|---|---|
| [doc/design.it.md](doc/design.it.md) | Il circuito, il motivo di ogni scelta, maschere OpenOCD, velocità di TCK, alimentazione, verifiche al banco |
| [doc/component-selection.it.md](doc/component-selection.it.md) | Componenti, motivi e alternative con i codici LCSC, contenitore |
| [doc/provenance.it.md](doc/provenance.it.md) | La scheda o il documento di riferimento di ogni blocco, e il livello di confidenza |
| [doc/datasheets.it.md](doc/datasheets.it.md) | Datasheet usati, con i link alle fonti ufficiali |
| [doc/rt1xxx-openocd.it.md](doc/rt1xxx-openocd.it.md) | Piano per flash e debug di NXP i.MX RT102x e RT117x con OpenOCD 0.12.0 |

Ogni documento esiste anche in inglese (`.en.md`).

## Contenuto del repository

- [`Probe-ably/`](Probe-ably/): progetto KiCad 10 (schema, PCB, librerie locali), PDF dello schema [`Probe-ably.pdf`](Probe-ably/Probe-ably.pdf), disegno di montaggio [`Probe-ably-assembly.pdf`](Probe-ably/Probe-ably-assembly.pdf);
- [`Probe-ably/production/`](Probe-ably/production/): file per JLCPCB;
- [`Probe-ably/3dModels/`](Probe-ably/3dModels/): modelli 3D dei connettori, con fonti e licenze;
- [`doc/`](doc/): documentazione e diagramma a blocchi;
- [`tools/`](tools/): cfg di OpenOCD, immagini della EEPROM, verifiche senza hardware, script per il PCB.

## Strumenti di progetto

KiCad 10.0. OpenOCD 0.12.0 per la cfg. Python 3 e ngspice per le verifiche.

## Licenza

Il progetto è rilasciato con la **CERN Open Hardware Licence Version 2 - Strongly Reciprocal (CERN-OHL-S v2)**. Vedere il file [LICENSE](LICENSE). I modelli 3D di terzi in `Probe-ably/3dModels/` hanno licenze proprie: vedere il [loro README](Probe-ably/3dModels/README.md), in inglese.

## Ringraziamenti

Questi progetti e documenti sono stati un riferimento per il progetto (dettagli in [doc/provenance.it.md](doc/provenance.it.md)):

- [Steppenprobe](https://github.com/diegoherranz/steppenprobe): sonda FT2232H con SWD, reset e SWO. È il riferimento più vicino;
- [Neofoxx JTAG-SWD-adapter](https://github.com/Neofoxx/JTAG-SWD-adapter): USB-C, buffer ed ESD;
- [ach-jtag](https://github.com/lipro/ach-jtag/wiki): assegnazione dei pin, SWO sul canale B;
- [Olimex ARM-JTAG-SWD](https://www.olimex.com/Products/ARM/JTAG/ARM-JTAG-SWD/): topologia SWD;
- [OpenOCD](https://openocd.org/): il driver `ftdi` e i suoi file di configurazione.

## Contributi

Aprire una issue o una pull request per errori, suggerimenti e risultati di prove. I risultati di prove su una scheda reale sono particolarmente utili.

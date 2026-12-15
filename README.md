# TIDashboard

![QGIS 4](https://img.shields.io/badge/QGIS-4.0+-green)
![License](https://img.shields.io/badge/license-GPL--2.0--or--later-blue)
![Status](https://img.shields.io/badge/status-experimental-orange)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)

Plugin QGIS per i dati della **misurazione ufficiale svizzera**, modello ticinese
`MD01MUTI7MN95`. Importa un file INTERLIS/ITF, applica la simbologia prescritta
dalle istruzioni federali e produce planimetrie stampabili e file DXF.

> **Sperimentale.** La conformità alla norma è stata verificata sul testo delle
> istruzioni, **non** con un confronto affiancato a un estratto ufficiale né con
> una validazione dell'autorità competente. Ogni foglio prodotto riporta la
> dicitura «Riproduzione senza valore legale».

[Rapporto tecnico 1.4.0 e verifiche UX001–UX010](docs/UX001-UX010.md)

[Analisi SonarPython e limiti del controllo automatico](docs/SonarPython.md)

![La scheda Planimetria](docs/immagini/finestra-planimetria.png)

*La scheda Planimetria: formato, scala fra le otto ammesse dal cap. 1.5.1,
rotazione del foglio, ricerca del fondo e fattore di proporzionalità del
cap. 1.5.2 con il suo limite di leggibilità.*

<details>
<summary>Le altre schede</summary>

![La scheda Importazione](docs/immagini/finestra-importazione.png)

*Importazione: il modello INTERLIS è in dotazione, l'ITF si può scaricare
direttamente dal portale cantonale («Scarica dal Cantone…»), e ogni campo dice se il
percorso è valido prima di far partire qualcosa che dura minuti.*

![La scheda Conversione DXF](docs/immagini/finestra-dxf.png)

*Conversione DXF: il traduttore è quello in dotazione, allineato al modello
ticinese. Il DXF prodotto viene riletto da GDAL prima di dichiarare fatto il
passo.*

</details>

## Cosa c'è qui

| | |
|---|---|
| `tidashboard/` | il plugin QGIS — è la cartella che si installa |
| `av2geobau_src/` | sorgente Java del traduttore DXF, versione adattata al modello ticinese (LGPL 2.1) |
| `tests/`, `esegui_prove.py` | le suite di test e chi le esegue |
| `crea_zip_plugin.py` | costruisce lo ZIP installabile e lo verifica |
| `.github/workflows/` | la CI: test, pacchetto con impronta, pubblicazione |

## Installazione

Serve **QGIS 4.0 o superiore** e **Java 8** o superiore installato a parte.

> ⚠️ **Non usare *Code → Download ZIP*.** Quell'archivio non è un pacchetto
> QGIS: ha sempre una cartella in più in cima, `TIDashboard-main`. QGIS usa il
> nome della cartella come nome di modulo Python, e un trattino non è un nome
> valido — l'installazione finisce con
> `ModuleNotFoundError: No module named 'TIDashboard-main/tidashboard'`.
> Non è aggiustabile da questo lato: è come GitHub confeziona quel file.
> Usare uno dei due modi qui sotto.

### 1. Dire a QGIS dove trovarlo (consigliato)

Una volta sola, in QGIS: *Estensioni → Gestisci ed installa estensioni →
Impostazioni → Aggiungi…*, un nome a piacere e questo indirizzo:

```
https://raw.githubusercontent.com/orsettobubu6-dotcom/TIDashboard/main/plugins.xml
```

Poi attivare *Mostra anche le estensioni sperimentali* (il plugin è marcato
sperimentale: senza quella spunta non compare). Da lì TIDashboard si installa
come qualunque altra estensione, e QGIS avvisa da solo quando esce una
versione nuova.

Il catalogo `plugins.xml` è **generato** da `metadata.txt` a ogni costruzione
del pacchetto, e indirizza il file del tag corrispondente: se la Release di
quella versione non esiste ancora, il download fallisce invece di servire di
nascosto un pacchetto diverso da quello dichiarato.

### 2. Scaricare il pacchetto e installarlo da ZIP

**[⬇ Ultima versione](https://github.com/orsettobubu6-dotcom/TIDashboard/releases/latest/download/tidashboard.zip)**
— oppure il file con la versione nel nome dalla pagina
[Releases](https://github.com/orsettobubu6-dotcom/TIDashboard/releases).
Poi in QGIS: *Estensioni → Gestisci ed installa estensioni → Installa da ZIP*,
sempre con *Mostra anche le estensioni sperimentali* attivo.

> Il collegamento con nome fisso esiste **dalla 1.2.2 in poi**; per le versioni
> precedenti si prende il file `tidashboard_<versione>.zip` dalla pagina delle
> Releases.

### 3. Costruirlo in locale

Serve un Python qualunque, non quello di QGIS. Lo ZIP finisce in `dist/` con
accanto il suo `.sha256`:

```bash
python crea_zip_plugin.py
```

L'archivio è riproducibile — date, permessi, fine riga, ordine delle voci e
sistema dichiarato sono fissati apposta — quindi l'impronta di quello scaricato
e quella di uno ricostruito dallo stesso tag devono coincidere; se non
coincidono, c'è qualcosa da guardare.

> Il confronto va fatto su un **checkout pulito del tag**, non sulla propria
> copia di lavoro: `.gitattributes` normalizza i fine riga quando si committa,
> ma non riscrive i file già presenti sul disco. Ricostruendo da una copia di
> lavoro dove si è appena editato qualcosa l'impronta non torna, e non è segno
> di nulla. In pratica:
> `git worktree add --detach /tmp/prova v1.2.7 && cd /tmp/prova && python crea_zip_plugin.py`

> Vale **dalla 1.2.4 in poi**, ed è stato misurato prima di essere scritto: una
> ricostruzione su Windows produce lo stesso archivio, byte per byte, di quello
> costruito dalla CI su Linux. Le versioni precedenti erano state dichiarate
> verificabili due volte prima che lo fossero: le cause erano tre — fine riga
> (fino alla 1.2.0), ordine delle voci (fino alla 1.2.2) e sistema dichiarato
> nell'archivio (fino alla 1.2.3) — e ogni volta la prima tolta è stata
> scambiata per l'ultima. Per quelle versioni il confronto non torna, e non è
> segno di manomissione.

## Documentazione

- **[tidashboard/README.md](tidashboard/README.md)** — cosa fa, come si usa, limiti noti
- **[tidashboard/NORME.md](tidashboard/NORME.md)** — documenti normativi di riferimento, con indirizzi verificati e **su quale versione** è costruita la rappresentazione
- **[tidashboard/CREDITI.md](tidashboard/CREDITI.md)** — componenti di terze parti e relative licenze
- **[CHANGELOG.md](CHANGELOG.md)** — le versioni con le loro date

## Prova

Le suite stanno in `tests/`, fuori dal pacchetto che si installa, e si
eseguono per ambiente:

```bash
python esegui_prove.py puro          # senza QGIS, con un Python qualunque
python esegui_prove.py qgis          # con l'interprete Python di QGIS
python esegui_prove.py interfaccia   # con QGIS: costruisce la finestra vera
python esegui_prove.py --elenca      # chi gira dove
```

Ogni suite dichiara nelle prime righe dove può girare (`# AMBIENTE: puro, qgis`)
e `esegui_prove.py` le trova da solo: per aggiungerne una basta creare
`tests/test_<nome>.py` con quella riga. Una suite senza dichiarazione fa
fallire l'esecuzione, così non può restare fuori dalla CI.

Una suite si può sempre lanciare da sola: `python tests/test_planimetria.py`.

## Licenza

**GPL-2.0-or-later** — vedi [LICENSE](LICENSE). È la
convenzione dei plugin QGIS ed è compatibile con i componenti LGPL 2.1
distribuiti insieme.

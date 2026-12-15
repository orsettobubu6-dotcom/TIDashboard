# Diario delle versioni

Cosa è cambiato in ogni versione, in breve. Il racconto esteso delle versioni
fino alla 1.4.1 — come è stato trovato ogni difetto, le misure, le ragioni
delle scelte — è conservato nel
[diario dettagliato](https://github.com/orsettobubu6-dotcom/TIDashboard/blob/main/docs/CHANGELOG-dettagliato.md).

Le voci sono divise in **Aggiunto**, **Cambiato** e **Corretto**. I capitoli
citati sono quelli delle istruzioni federali (circolare 154, allegato 2).

## In sviluppo

### Cambiato

- Il pacchetto installabile non contiene più le suite di test.

## 1.4.1 — 15 dicembre 2026 — sperimentale

Prima versione pubblicata della serie 1.4: la 1.4.0 non è uscita (vedi sotto).

### Aggiunto

- La guida ai requisiti, la ricerca del centro e il registro si possono
  richiudere; il centro agganciato e i contatori restano visibili.
- Il pacchetto verifica che il traduttore DXF incluso coincida, per impronta
  SHA-256, con quello sorgente.
- Analisi SonarPython e controllo dedicato dell'interfaccia nella CI.

### Cambiato

- Le sei schede scorrono indipendentemente dalla testata. Prodotto e comune
  restano accessibili anche senza un archivio. I pulsanti seguono il tema Qt.
- Importazione singola e da cartella sono affiancate.
- Nella scheda DXF il pulsante per cambiare ITF compare solo scegliendo un
  altro file.
- La consegna distingue il layout PB-MU dalla cartella per QGIS Server.
- Relazioni, analisi degli errori di importazione, nomi dei layer, verifica
  del GeoPackage e avviso di capienza del foglio sono usciti dalla finestra
  in moduli propri, ciascuno con le sue prove.

### Corretto

- L'orientamento dei simboli non arrivava sui punti: il join che lo portava
  veniva scartato in silenzio da QGIS. Sul comune di prova, 9 460 punti di
  confine e 640 punti giurisdizionali erano disegnati tutti dritti.
- Al primo avvio, senza archivio, il pulsante di eliminazione resta
  disabilitato.
- Nomi e diagnosi provenienti dai dati non vengono più interpretati come
  markup nelle etichette della finestra.

## 1.4.0 — 13 dicembre 2026 — non pubblicata

La CI del tag è caduta su un rilievo di `ruff`. Il contenuto è uscito con la
1.4.1; il tag `v1.4.0` non è stato spostato.

## 1.3.3 — 29 agosto 2026 — sperimentale

Prima versione pubblicata dopo la 1.3.1: la 1.3.2 non è uscita (vedi sotto).

### Aggiunto

- Scheda «4. Consegna» per le due uscite, *Crea layout PB-MU* e *Consegna per
  QGIS Server*. Sotto ogni pulsante spento è scritto perché è spento.
- Il `LEGGIMI.txt` della consegna dichiara cosa si perde su QGIS Server 3.34
  LTR (che non annuncia EPSG:2056) e che il GeoPackage consegnato contiene
  tutti i comuni dell'archivio, non solo quello attivo.
- La verifica della consegna prova se la cartella distingue maiuscole e
  minuscole nei nomi dei file, invece di dedurlo dal sistema operativo.

### Cambiato

- Il pulsante che svuota l'archivio sta su una riga sua, più piccolo e
  separato da quelli di importazione.
- L'avviso sulla data è una riga; la riserva completa sta nel suggerimento.
- L'elenco dei risultati della ricerca compare solo dopo una ricerca.

### Corretto

- Il progetto consegnato portava in `homePath` il percorso assoluto della
  macchina che l'aveva prodotto: su un server Linux i simboli non si
  trovavano.

## 1.3.2 — 29 agosto 2026 — non pubblicata

La CI è caduta su quattro rilievi di `ruff`. Il contenuto è uscito con la
1.3.3; il tag `v1.3.2` non è stato spostato.

## 1.3.1 — 27 agosto 2026 — sperimentale

Chi usa la 1.3.0 con più comuni dovrebbe passare a questa.

### Cambiato

- Il selettore del comune attivo è salito in una barra sopra le schede,
  insieme al nome dell'archivio e al numero di comuni. Nella planimetria resta
  l'indicazione del comune a cui il piano sarà intestato.
- Le opzioni di tolleranza dell'importazione nascono spente e nascoste. Il
  titolo del riquadro dice quante sono attive, e lo si ripete sopra il
  pulsante di importazione. Una scelta già salvata resta com'era.

### Corretto

- Con più comuni, la data «stato al» del cartiglio era quella del file ITF
  indicato nel campo, uguale per tutti e spesso di nessuno.
- Cambiando comune dalla tendina, il cartiglio teneva la data del comune
  precedente.
- Due righe verdi erano illeggibili sul tema scuro. Una dice se il piano
  rispetta la proporzione della norma.

## 1.3.0 — 27 agosto 2026 — sperimentale

**Archivio a più comuni.** Fino alla 1.2 il plugin lavorava su un comune per
volta.

> Un GeoPackage creato con una versione precedente va **rifatto**: le sue
> tabelle non hanno la colonna che tiene separati i comuni. Il plugin lo
> riconosce e lo dice, invece di rovinarlo.

### Aggiunto

- Più comuni nello stesso GeoPackage, tenuti separati per `T_datasetname`.
  Misurato: 11 secondi e 6,5 MB per comune.
- Importazione di una cartella intera di `.itf`, in coda. I comuni già
  presenti si saltano, un file che fallisce non ferma gli altri, e due file
  per lo stesso comune vengono rifiutati.
- Comando esplicito per svuotare l'archivio. La conferma nomina i comuni che
  verranno eliminati, e non si cancella un file che non sia un archivio del
  plugin.

### Cambiato

- Mappa, estensione del foglio e intestazione seguono il comune scelto nella
  tendina. Con un comune solo il comportamento è quello di prima.

### Corretto

- Importare un secondo comune cancellava il primo: il GeoPackage veniva
  ricreato a ogni importazione. Ora un comune nuovo si aggiunge e uno già
  presente si sostituisce, lasciando intatti gli altri.
- Con più comuni, la data del piano era quella di un altro comune e il foglio
  si centrava sull'unione di tutti.
- Il contorno del fondo usciva sempre vuoto: i fondi ticinesi sono
  `CURVEPOLYGON`, un tipo che il lettore non conosceva. Ora si leggono anche
  gli archi.
- La ricerca del fondo rispondeva «nessun fondo trovato» anche quando non
  aveva potuto cercare (GeoPackage danneggiato, assente o senza le tabelle
  dei fondi).
- Con più comuni il DXF usciva senza legenda: il manifest veniva scritto
  accanto all'ITF dell'importazione, non a quello della conversione.

## 1.2.9.3 — 27 agosto 2026 — sperimentale

### Aggiunto

- Dopo la conversione si misura lo scarto fra le coordinate dell'ITF e quelle
  del DXF, e lo si riporta. Rileva spostamenti uniformi, arrotondamenti e
  scambi fra X e Y; non rileva pochi punti isolati spostati.
- Gli archi del DXF vengono riletti: si segnalano quelli il cui scostamento
  supera 0,1 mm.

## 1.2.9.2 — 25 agosto 2026 — sperimentale

### Aggiunto

- Il controllo del DXF segnala gli archi scritti con troppe poche cifre per
  la loro corda (soglia 0,1 mm sul terreno).

### Corretto

- Il *bulge* degli archi nel DXF era scritto con tre decimali: scostamenti
  fino a 37 mm su corde di 150 m, e archi molto piatti ridotti a segmenti.
  Ora ha otto decimali.
- `$ANGBASE` era espresso in radianti in un campo in gradi. Ora vale 90.
- `$TDCREATE` era una data fissa. Ora è il momento in cui il file viene
  scritto.

## 1.2.9.1 — 25 agosto 2026 — sperimentale

### Corretto

- Nel DXF gli allineamenti verticali `Base` e `Bottom` dei testi erano
  scambiati: il 71,7 % delle iscrizioni del comune di prova usciva spostato in
  verticale. Si segue la specifica DXF, come la legge ezdxf; GDAL legge i due
  codici al contrario. **Da verificare in un CAD** (AutoCAD o BricsCAD).
- La conversione si ferma se il DXF di destinazione coincide con l'ITF, con
  il modello `.ili` o con il traduttore: prima li avrebbe sovrascritti.

## 1.2.9 — 25 agosto 2026 — sperimentale

Gli ultimi difetti segnalati da una valutazione esterna del codice: con questa
versione sono chiusi tutti e otto.

### Corretto

- Il cenno del cartiglio sugli spostamenti permanenti di terreno (cap. 1.5.7)
  si decideva dal nome del layer: bastava un layer qualunque chiamato
  «movimento» per farlo comparire. Ora si guarda la tabella del modello.
- Dopo un cambio di scala nel compositore, il cartiglio dichiarava il nuovo
  fattore di proporzionalità (cap. 1.5.2) mentre i layer disegnavano ancora
  con il vecchio.
- Un file INTERLIS 2 (`.xtf`, anche rinominato `.itf`) passava come «non
  verificabile». Ora viene riconosciuto dal contenuto e bloccato.
- Un DXF senza tabella LAYER passava il controllo in silenzio.
- Un GeoPackage corrotto poteva provocare un `MemoryError` invece di un
  errore di lettura.

## 1.2.8 — 25 agosto 2026 — sperimentale

Quattro difetti segnalati da una valutazione esterna del codice.

### Corretto

- L'avviso per un font mancante o corrotto sollevava a sua volta
  un'eccezione.
- Le coordinate incollate da un PDF o da una pagina web, separate da uno
  spazio unificatore, venivano rifiutate.
- Una data in formato svizzero (`12.03.2024`) nelle tabelle di
  attualizzazione faceva fallire la lettura.
- Il pacchetto non verificava la presenza del file `LICENSE`.

## 1.2.7 — 21 agosto 2026 — sperimentale

### Corretto

- Ogni nome della nomenclatura veniva scritto due volte, sul punto di
  iscrizione e sul poligono dell'area: 658 scritte di troppo sul comune di
  prova. Resta quella sul punto.
- Il servizio WMS della consegna dichiarava come estensione tutta la
  Svizzera. Ora si calcola dalle geometrie.

Nota per chi pubblica su un server: senza i font Cadastra installati il
servizio risponde regolarmente ma disegna i simboli dei punti come lettere.
QGIS Server su Windows non è adatto a questo scopo.

## 1.2.6 — 21 agosto 2026 — sperimentale

### Aggiunto

- Spunta «nomi di località in maiuscolo» nella scheda *Planimetria*
  (raccomandazione del cap. 5.7), spenta di serie. Agisce sul disegno, non
  sui dati, e vale per l'intera classe `Nome_di_localita`.

## 1.2.5 — 21 agosto 2026 — sperimentale

### Aggiunto

- Pulsante «Consegna per QGIS Server»: scrive in una cartella progetto, dati,
  font, simboli e un `LEGGIMI.txt`, poi la riapre e la controlla. Il progetto
  della sessione non viene modificato.

### Corretto

- Il controllo della consegna trattava come file mancanti i layer temporanei
  e quelli di rete.
- Il promemoria sui font compariva solo quando la consegna era riuscita senza
  rilievi.

## 1.2.4 — 21 agosto 2026 — sperimentale

### Corretto

- Il pacchetto costruito su Windows e quello costruito su Linux differivano
  per il campo «sistema di origine» di ogni voce dello ZIP. **Da questa
  versione l'impronta SHA-256 pubblicata con la Release si può verificare
  ricostruendo il pacchetto dallo stesso tag.**

## 1.2.3 — 21 agosto 2026 — sperimentale

### Corretto

- L'ordine delle voci nello ZIP dipendeva dal filesystem. Ora è alfabetico e
  viene verificato.

## 1.2.2 — 21 agosto 2026 — sperimentale

### Aggiunto

- Catalogo `plugins.xml`: aggiunto una volta in QGIS, il plugin si installa e
  si aggiorna come qualunque estensione. Lo scarico da *Code → Download ZIP*
  di GitHub non può funzionare con QGIS.
- Le Release portano anche una copia a nome fisso, `tidashboard.zip`.
- Modulo `pubblica_progetto.py` per la consegna a QGIS Server (collegato a un
  pulsante dalla 1.2.5).

### Corretto

- Il controllo del pacchetto verificava 11 moduli su 17. Ora l'elenco si
  ricava dagli `import` del plugin.

## 1.2.1 — 21 agosto 2026 — sperimentale

### Aggiunto

- Prove sul contenuto del piano (cap. 1.5.3): temi esclusi, temi
  rappresentati, oggetti in progetto.

### Corretto

- Il limite inferiore del fattore di proporzionalità (cap. 1.5.2) valeva 0,80
  invece di 0,67: alle scale ridotte si disegnava il 20 % più grande del
  necessario.
- I fine riga dei file di testo dipendevano dal sistema: ora sono fissati a
  LF, primo passo verso un pacchetto riproducibile (completato nella 1.2.4).

## 1.2.0 — 19 agosto 2026 — sperimentale

### Aggiunto

- Scaricamento dei dati ufficiali dal portale cantonale **data.geo.ti.ch**:
  scelta del comune, scarico, estrazione e verifica dell'impronta MD5.
- Controllo del modello dei dati a ogni passo (scelta del file, inventario,
  importazione, conversione DXF, caricamento del GeoPackage). Un modello
  diverso ferma il lavoro; uno non dichiarato produce un avviso.
- Il DXF prodotto viene riletto con GDAL: ogni entità scritta deve tornare
  una feature sullo stesso layer.

### Cambiato

- La scala del layout del piano di base si sceglie dal menu «Scala» invece di
  essere fissata a 1:5000.

### Corretto

- I simboli dei punti uscivano al 75 % della misura prescritta.
- Due grandezze di scrittura erano sbagliate (cap. 5.5 e 5.6): numero di
  edificio a 1,5 mm invece di 1,8, nome degli oggetti singoli a 2,2 invece
  di 2,5.
- Chiudere la finestra durante una conversione poteva sollevare un errore.

## 1.1.1 — 7 agosto 2026 — sperimentale

Prima versione preparata per la pubblicazione. Rinominata da «Cadastra
Dashboard» a **TIDashboard**.

### Aggiunto

- Fattore di proporzionalità del cap. 1.5.2, con scala di riferimento propria
  per ciascun prodotto: 1:1000 per il piano RF, 1:5000 per il piano di base.
- Reticolo di coordinate, cartiglio con le iscrizioni obbligatorie, barra di
  scala, freccia nord agganciata alla rotazione e dicitura «Riproduzione
  senza valore legale».
- Anteprima dell'ingombro del foglio sulla mappa.
- Interfaccia in tre schede con avanzamento, convalida dei percorsi, console
  filtrabile e memoria delle impostazioni.

### Cambiato

- Esclusi dal piano i temi che il cap. 1.5.3 non rappresenta.
- Trame di roccia e pietraia affiancate senza spaziatura (cap. 4).
- Colori del piano di base allineati ai CMYK del Weisung.
- Traduttore DXF e modello INTERLIS sono in dotazione e non più
  selezionabili.

### Corretto

- Il centro della planimetria finiva a 150 km dai dati quando il GeoPackage
  dichiarava un'estensione segnaposto.
- Il foglio stampava anche i layer spenti nell'albero.
- La console interpretava come HTML il testo proveniente dai dati.
- Il modello INTERLIS veniva scaricato via HTTP in chiaro.

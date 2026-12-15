# Analisi SonarPython di TIDashboard 1.4.0

## Come si esegue

Il workflow [SonarPython](../.github/workflows/sonar-python.yml) si avvia manualmente oppure sulle pull request che modificano file Python o la configurazione di analisi. Usa Java 21, SonarQube Community Build 25.10.0.114319, SonarPython 5.10.0.25429 e SonarScanner CLI 8.5.0.16571. Le distribuzioni sono scaricate da Maven Central e verificate tramite SHA-256.

Ogni esecuzione avvia un server effimero sul loopback del runner. Il [programma di scansione](../.github/scripts/sonar-scan.sh) inizializza le credenziali di quell'istanza vuota. Non eseguirlo contro un server esistente. Non occorrono un account SonarCloud o segreti di repository. La telemetria è disattivata.

[La configurazione](../sonar-project.properties) distingue 25 sorgenti Python e 16 moduli di test. Sono inclusi il plugin, la creazione dello ZIP e i due script di controllo del traduttore DXF. La scansione non misura la copertura dei test e non analizza dipendenze Java, SVG, modelli INTERLIS o conformità cartografica.

Il workflow salva per sette giorni l'artefatto `sonar-python` con metriche, versione del plugin, gate, segnalazioni e punti di sicurezza. Un errore di esecuzione interrompe il job. Il gate è informativo. L'istanza non conserva una base storica per il confronto sul nuovo codice. Un risultato `OK` con `conditions: []` non dimostra che il codice soddisfi soglie di qualità.

## Valutazione dei risultati locali

La prima scansione sul codice di `8d5bf2f` ha restituito 101 segnalazioni di manutenibilità, due segnalazioni classificate come bug e sei punti di sicurezza da valutare. La verifica delle posizioni sulle righe aggiunte rispetto a `73aad61` ha individuato un'espressione condizionale annidata in `_aggiorna_percorso` (S3358). La logica è ora esplicita. Il confronto di integrità tra le due copie del JAR in `crea_zip_plugin.py` usa SHA-256.

### Casi da riesaminare

- **DXF, S1244** — I due confronti di [verifica_dxf.py](../tidashboard/verifica_dxf.py#L288) verificano separatamente che gli scarti X e Y siano entrambi zero. Una tolleranza farebbe rientrare nelle coordinate identiche piccoli spostamenti che il controllo vuole distinguere. La classificazione è stata conservata.
- **Espressioni regolari** — Verificare le prestazioni su input molto lunghi in [cerca_fondo.py](../tidashboard/cerca_fondo.py#L150), [errori_import.py](../tidashboard/errori_import.py#L115) e [pubblica_progetto.py](../tidashboard/pubblica_progetto.py#L748). Le origini sono rispettivamente il testo di ricerca, una riga ITF e l'XML del progetto. Non è stato svolto un collaudo di resistenza al carico.
- **Impronta dell'ITF** — [scarica_mu.py](../tidashboard/scarica_mu.py#L213) usa MD5 per il riscontro con il file di accompagnamento. Il confronto può rilevare corruzioni accidentali. Non autentica il produttore né garantisce l'integrità contro la sostituzione contemporanea di file e impronta.

## Seconda scansione locale sul codice di `aa77485`

| Metrica | Prima | Dopo |
|---|---:|---:|
| File analizzati, inclusi i test | 41 | 41 |
| Segnalazioni di manutenibilità | 101 | 100 |
| Segnalazioni classificate come bug | 2 | 2 |
| Vulnerabilità rilevate | 0 | 0 |
| Punti di sicurezza da valutare | 6 | 4 |

Non risultano più la segnalazione S3358 sulla navigazione e le due segnalazioni MD5 sul JAR. Lo spostamento della segnalazione S1871 di quattro righe in `tidashboard.py` segue il cambio di numerazione. Nessuna regola è stata soppressa.

Sono stati eseguiti localmente lo scanner, l'esportazione con le API di SonarQube e le 16 suite PyQGIS e Python (802 prove riuscite, 3 saltate). Questi dati precedono la semplificazione della condizione DXF richiesta da Ruff. I risultati della scansione CI sono disponibili nelle esecuzioni della PR quando il job termina. Il risultato del gate locale è `OK` con zero condizioni valutate. Non è una certificazione di sicurezza.

# TIDashboard - dati della misurazione ufficiale svizzera in QGIS
# Copyright (C) 2026 Gabriele Peverelli
#
# Questo programma e' software libero: lo si puo' ridistribuire e modificare
# secondo i termini della GNU General Public License pubblicata dalla Free
# Software Foundation, versione 2 o (a scelta) una successiva. Il testo si
# trova nel file LICENSE distribuito insieme al programma.

# L'URI per aprire un SQLite/GeoPackage in sola lettura, in UN punto solo.
#
# Ci sono arrivati in cinque a costruirselo a mano (cerca_fondo, dati_comune,
# modello, archivio, pubblica_progetto), con tre livelli diversi di
# correttezza: chi escapava '%' e '?', chi solo '%', chi niente. Ogni copia
# andava corretta a parte - e infatti '#' non lo gestiva nessuna. Una
# funzione sola, e i moduli restano caricabili da soli (importazione con
# ripiego, stesso schema di pubblica_progetto/ordinamento).

def uri_sola_lettura(percorso):
    """L'URI SQLite "file:...?mode=ro" per aprire il file in sola lettura.

    Nel formato URI tre caratteri del PERCORSO sono speciali e vanno resi
    innocui, verificato per esecuzione su Python 3.12:

    - '%' introduce una sequenza %XX: "a%20b.gpkg" aprirebbe "a b.gpkg",
      cioe' un ALTRO file. Si escapa PER PRIMO, altrimenti anche il '%'
      delle sostituzioni successive verrebbe ri-escapato;
    - '?' inizia i parametri: "a?b.gpkg" verrebbe troncato a "a";
    - '#' inizia il frammento: "a#b.gpkg" apre "a" in silenzio - e in
      lettura si ottiene un database vuoto senza nessun errore, il caso
      peggiore (dati che "non ci sono" mentre il file e' li').

    Si escapano SOLO questi tre: il resto del percorso (due punti e
    backslash di Windows, spazi, accenti) resta com'e', esattamente come
    lo passava il codice precedente - che su Windows funzionava."""
    pulito = (str(percorso)
              .replace("%", "%25").replace("?", "%3F").replace("#", "%23"))
    return "file:%s?mode=ro" % pulito

# La ricerca dei fondi, per come e' davvero.
#
# Si cercano le PROPOSTE che portano un numero di fondo, con la pagina della
# ricerca veloce di smartgeo. Le altre superfici che mostrano numeri che
# somigliano a fondi - le richieste, i luoghi - si ignorano: non sono fondi,
# e trattarle come tali fa lavorare su numeri sbagliati.
#
# Come si arriva alla pagina: nella ricerca veloce c'e' da scrivere un numero
# di fondo; quello che torna non e' il fondo, e' il LUOGO dove quella strada
# attraversa quel numero; dentro quel luogo c'e' la voce "Fondi", che e'
# finalmente l'elenco vero. Tre salti, due liste in mezzo. Tutto quello che
# segue serve a fare quei tre salti col browser, controllando a ogni giro
# che la lista sia finita di caricare prima di leggerla - altrimenti si
# raccolgono i primi arrivati come se fossero tutti.
import time

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

# Il fondo, cosi' come torna dal sito: numero, via, comune, e l'indirizzo
# della pagina. L'indirizzo va tenuto dal primo momento: dopo averlo letto
# dalla lista, la pagina sotto cambia, e chi lo vuole dopo non lo trova piu'.
class Offerta(object):
    __slots__ = ("fondo", "via", "comune", "url")

    def __init__(self, fondo, via, comune, url):
        self.fondo = fondo
        self.via = via
        self.comune = comune
        self.url = url

    def __repr__(self):
        return "<Offerta %s %s, %s>" % (self.fondo, self.via, self.comune)


# La pagina dei risultati e' una di queste tre cose, non di piu'.
# CONFERMA: chiede "vuoi vedere i contenuti come ospite?" - va cliccata.
# LISTA_LUOGHI: una lista di luoghi da scorrere fino a trovare "Fondi".
# LISTA_FONDI: gia' dentro un luogo, con le proposte vere.
# Di tutto il resto non si sa niente: None.
CONFERMA = "conferma"
LISTA_LUOGHI = "lista_luoghi"
LISTA_FONDI = "lista_fondi"


# Quante cifre deve avere il numero scritto nella casella.
# Un fondo ne ha sette o otto; sei cifre e' il numero della SCHEDA (cosi' lo
# chiama il sito), che apre un elenco intermedio diverso; meno di sei apre
# la lista di ogni fondo che comincia cosi', centinaia di proposte, e non
# si deve accettare per sbaglio.
CIFRE_MINIME = 6

# La casella di ricerca con la lente d'ingrandimento, in cima alla pagina.
CASELLA = (By.XPATH, "//input[@placeholder='Cerca']")

# Ogni voce di una lista e' una cella con dentro un link; il link porta il
# titolo e l'indirizzo della pagina che apre. Le liste sono fatte cosi'
# ovunque nel sito, quindi un selettore solo basta per tutte e due.
VOCA = (By.CSS_SELECTOR, "table tbody tr td a")

# L'elenco dei luoghi appare sotto la casella mentre si scrive; finche' non
# e' pronto, dentro la tabella non c'e' niente. Ecco perche' si aspetta.
ATTESA_LUOGHI = 20        # secondi di pazienza per la lista dei luoghi
ATTESA_PAGINA = 20        # per il caricamento delle pagine
ATTESA_CONFERMA = 3       # la conferma, se arriva, arriva subito
PAUSA_DOPO_CLICK = 0.6    # la lista dei fondi si riempie un attimo dopo


def solo_cifre(testo):
    """Tiene le sole cifre di un testo: '2718 000' diventa '2718000'."""
    return "".join(c for c in str(testo) if c.isdigit())


def numero_fondo_valido(testo):
    """Vero se il testo scritto dall'utente e' un numero di fondo accettabile.

    Torna la stringa pulita, o None. Stringhe invece di True/False, cosi'
    chi chiama ha gia' il numero pronto da scrivere nella casella."""
    cifre = solo_cifre(testo)
    return cifre if len(cifre) >= CIFRE_MINIME else None


def numero_scheda(testo):
    """Sei cifre: la ricerca apre l'elenco intermedio delle schede, non
    direttamente i luoghi."""
    cifre = solo_cifre(testo)
    return cifre if len(cifre) == 6 else None


def trova_casella(driver, timeout=ATTESA_LUOGHI):
    """La casella di ricerca, appena e' cliccabile."""
    return WebDriverWait(driver, timeout).until(
        EC.element_to_be_clickable(CASELLA))


def guarda_la_pagina(driver, timeout=ATTESA_CONFERMA):
    """Che cosa c'e' davanti: CONFERMA, LISTA_LUOGHI, LISTA_FONDI, o None.

    La pagina di conferma porta una domanda sull'accesso come ospite; la
    lista dei fondi si riconosce perche' la riga di intestazione dice
    "Proposte"; la lista dei luoghi ha link e non quella riga."""
    try:
        WebDriverWait(driver, timeout).until(
            lambda d: d.find_elements(By.XPATH, "//*[contains(text(), 'ospite')]")
            or d.find_elements(*VOCA))
    except Exception:
        return None
    if driver.find_elements(By.XPATH, "//*[contains(text(), 'ospite')]"):
        return CONFERMA
    if driver.find_elements(By.XPATH, "//th[contains(., 'Proposte')] | //td[contains(., 'Proposte')]"):
        return LISTA_FONDI
    if driver.find_elements(*VOCA):
        return LISTA_LUOGHI
    return None


def accetta_conferma(driver, timeout=ATTESA_CONFERMA):
    """Clicca il bottone che accetta l'accesso come ospite, se c'e'."""
    try:
        bottone = WebDriverWait(driver, timeout).until(
            EC.element_to_be_clickable((
                By.XPATH, "//button[contains(., 'spite')] | //a[contains(., 'spite')]")))
        bottone.click()
        return True
    except Exception:
        return False


def apri_pagina(driver, indirizzo, timeout=ATTESA_PAGINA):
    """Carica una pagina e bada che arrivi davvero, non che sia solo partita."""
    driver.set_page_load_timeout(timeout)
    driver.get(indirizzo)


def lista_luoghi(driver, timeout=ATTESA_LUOGHI):
    """Le voci della lista dei luoghi sotto la casella, una volta comparsa.

    RITORNA UNA LISTA DI ELEMENTI vivi del browser: vanno usati subito,
    perche' la pagina che li contiene puo' essere rimpiazzata in ogni
    momento, e un elemento di una pagina che non c'e' piu' e' spazzatura."""
    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located(VOCA))
    except Exception:
        return []
    return driver.find_elements(*VOCA)


def scrivi_nella_casella(driver, numero):
    """Scrive il numero nella casella di ricerca.

    Si pulisce PRIMA di scrivere, e si aspetta che la scrittura sia visibile
    nella casella prima di mollare: se il numero non c'e' tutto, la lista
    che arriva e' quella di un numero diverso."""
    casella = trova_casella(driver)
    casella.clear()
    casella.send_keys(numero)
    WebDriverWait(driver, ATTESA_PAGINA).until(
        lambda d: d.find_element(*CASELLA).get_attribute("value") == numero)


def proposte_nella_lista_fondi(driver):
    """Le proposte dell'elenco Fondi, come Offerta.

    LEGGE DUE VOLTE: una per il numero e una per via e comune. No, non e' un
    lusso: gli elementi della pagina cambiano sotto le dita mentre la lista si
    riordina, e tenere un elemento per rileggerlo dopo e' il modo sicuro di
    trovare spazzatura. Prima si fotografano TUTTI i numeri, poi - passaggio
    per passaggio - si riprendono dal browser, e solo di quelli si leggono
    via e comune."""
    offerte = []
    try:
        WebDriverWait(driver, ATTESA_PAGINA).until(
            EC.presence_of_element_located(VOCA))
    except Exception:
        return []
    # Prima fotografia: tutti i numeri, nell'ordine in cui compaiono.
    numeri = []
    for voce in driver.find_elements(*VOCA):
        cifre = solo_cifre(voce.text)
        if len(cifre) >= 7:      # i fondi hanno 7-8 cifre; la scheda no
            numeri.append((cifre, voce.text.strip()))
    # Seconda fotografia: per ogni numero, via e comune dalla stessa riga.
    for cifre, _ in numeri:
        via, comune, url = "", "", ""
        for voce in driver.find_elements(*VOCA):
            if solo_cifre(voce.text) != cifre:
                continue
            url = voce.get_attribute("href") or ""
            riga = voce.find_element(By.XPATH, "./ancestor::tr")
            celle = riga.find_elements(By.TAG_NAME, "td")
            if len(celle) >= 2:
                via = celle[1].text.strip()
            if len(celle) >= 3:
                comune = celle[2].text.strip()
            break
        offerte.append(Offerta(cifre, via, comune, url))
    return offerte


def cerca_per_numero(driver, numero, pausa=PAUSA_DOPO_CLICK):
    """Tutto il giro: dalla pagina iniziale alle proposte dei fondi.

    Restituisce la lista delle Offerta. Vuota se in qualunque punto del giro
    la pagina non e' quella attesa - meglio niente che una risposta presa
    dalla pagina sbagliata."""
    numero = numero_fondo_valido(numero)
    if numero is None:
        return []

    # Primo salto: la ricerca veloce, scrivere il numero, aspettare i luoghi.
    scrivi_nella_casella(driver, numero)
    luoghi = lista_luoghi(driver)

    # Con sei cifre arriva prima l'elenco delle schede: entra nella prima.
    if numero_scheda(numero) and luoghi:
        for voce in luoghi:
            if solo_cifre(voce.text) == numero:
                try:
                    voce.click()
                except Exception:
                    return []
                break
        else:
            # Il numero esatto non c'e': la ricerca non ha capito. Stop.
            return []
        luoghi = lista_luoghi(driver)

    # Secondo salto: dentro i luoghi, cercare la voce "Fondi".
    voce_fondi = None
    for voce in luoghi:
        if voce.text.strip().lower().startswith("fondi"):
            voce_fondi = voce
            break
    if voce_fondi is None:
        # Nessun luogo porta la voce Fondi: numero senza fondi, o pagina
        # diversa da quella attesa. Meglio vuoto che inventato.
        return []

    # Terzo salto: aprire la voce Fondi e leggere l'elenco finito.
    try:
        voce_fondi.click()
    except Exception:
        return []
    time.sleep(pausa)            # la lista arriva un attimo dopo il click
    return proposte_nella_lista_fondi(driver)


def cerca_per_luogo(driver, indirizzo, pausa=PAUSA_DOPO_CLICK):
    """Lo stesso giro, partendo dall'indirizzo di un luogo invece che dalla
    casella: serve quando il luogo lo si conosce gia' (e' il caso della
    ricerca interna del plugin)."""
    apri_pagina(driver, indirizzo)
    stato = guarda_la_pagina(driver)
    if stato == CONFERMA:
        if not accetta_conferma(driver):
            return []
        stato = guarda_la_pagina(driver, ATTESA_PAGINA)
    if stato == LISTA_FONDI:
        return proposte_nella_lista_fondi(driver)
    if stato != LISTA_LUOGHI:
        return []
    luoghi = lista_luoghi(driver)
    for voce in luoghi:
        if voce.text.strip().lower().startswith("fondi"):
            try:
                voce.click()
            except Exception:
                return []
            time.sleep(pausa)
            return proposte_nella_lista_fondi(driver)
    return []


def apri(driver, indirizzo, timeout=ATTESA_PAGINA):
    """Apre la pagina del fondo (quella della 'scheda del fondo')."""
    apri_pagina(driver, indirizzo, timeout)


def offerta_principale(driver, numero, pausa=PAUSA_DOPO_CLICK):
    """La prima proposta del fondo cercato, o None.

    Serve al flusso semplice: l'utente scrive un numero, vuole IL fondo.
    La prima proposta e' quella del numero esatto; le altre sono i fondi
    vicini che il sito elenca insieme."""
    offerte = cerca_per_numero(driver, numero, pausa)
    if not offerte:
        return None
    numero = numero_fondo_valido(numero)
    for o in offerte:
        if o.fondo == numero:
            return o
    return offerte[0]


# ---------------------------------------------------------------------------
# Come si arriva al file della misura dalla pagina del fondo.
#
# Nella pagina del fondo c'e' il quadro "Documenti". Dentro, la riga che
# porta il file del rilievo ufficiale e' quella con la scritta che comincia
# per "MU": e' il PDF - o lo ZIP - della misurazione ufficiale, e NON si
# tocca nient'altro. Le altre righe del quadro (avvisi, estratti, piani)
# non sono la misura: prenderle al posto del MU darebbe all'utente un file
# che somiglia a quello giusto e non lo e'.
#
# Il quadro si presenta in due modi, e il programma deve saperli tutti e due:
#
# 1. LA RIGA E' GIA' IN PAGINA. E' il caso comune: il link MU sta in una
#    tabella gia' caricata, e basta trovarlo.
#
# 2. LA RIGA ARRIVA DOPO. Con i fondi ricchi di documenti il quadro si
#    riempie per gradi, e la riga MU puo' comparire qualche secondo dopo
#    l'apertura. Per questo si aspetta, con pazienza misurata.
#
# In tutti e due i casi vale la stessa regola: il file e' quello della PRIMA
# riga che comincia per MU. Se ce ne fossero due (misura nuova + misura
# precedente), la prima e' la piu' recente: l'elenco li mette cosi'.
# ---------------------------------------------------------------------------

# La riga del documento MU, dentro il quadro Documenti.
# "comincia per MU": il sito scrive "MU123..." attaccato, maiuscolo.
RIGA_MU = (By.XPATH,
           "//tr[.//td[starts-with(normalize-space(.), 'MU')] "
           "or starts-with(normalize-space(.), 'MU')]")

# Il link del file dentro la riga MU: e' quello che porta il PDF/ZIP.
LINK_MU = (By.XPATH,
           "//tr[.//td[starts-with(normalize-space(.), 'MU')] "
           "or starts-with(normalize-space(.), 'MU')]//a[@href]")

# L'intestazione del quadro Documenti: serve a capire se si e' nella pagina
# giusta prima ancora di cercare la riga.
QUADRO_DOCUMENTI = (By.XPATH, "//*[contains(text(), 'Documenti')]")

# Quanto aspettare che la riga MU compaia. Piu' lungo delle attese di
# navigazione: qui non si aspetta una pagina, si aspetta che una pagina gia'
# aperta finisca di riempirsi.
ATTESA_MU = 30


def trova_link_mu(driver, timeout=ATTESA_MU):
    """Il link del file MU nella pagina del fondo, o None.

    ASPETTA che la riga ci sia, non solo che la pagina sia aperta: e' la
    differenza fra il caso 1 e il caso 2 qui sopra. Se finita l'attesa la
    riga non c'e', vuol dire che quel fondo non ha una misura scaricabile -
    cosa che succede - e None e' la risposta giusta, non un errore."""
    try:
        link = WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located(LINK_MU))
    except Exception:
        return None
    return link.get_attribute("href")


def ha_documenti(driver):
    """Vero se la pagina mostra il quadro Documenti.

    Controllo da fare PRIMA di aspettare la riga MU: se il quadro non c'e'
    proprio, aspettare trenta secondi una riga che non arrivera' mai e'
    tempo buttato."""
    return bool(driver.find_elements(*QUADRO_DOCUMENTI))


def scarica_mu_da_pagina(driver, cartella, timeout=ATTESA_MU, pausa=2.0):
    """Scarica il file MU della pagina aperta. Restituisce il percorso del
    file scaricato, o None.

    Il download parte col click sul link; il browser lo mette nella cartella
    dei download. Qui non si puo' sapere dove il browser la tenga, quindi la
    cartella la decide chi chiama (il plugin la imposta all'avvio del
    browser); questa funzione controlla che IL FILE NUOVO compaia li'
    dentro e aspetta che sia finito di scrivere.

    COME SI CAPISCE CHE E' FINITO: il browser scrive il file un pezzo alla
    volta, e mentre scrive gli dà un nome provvisorio (.crdownload, .part).
    Il file e' pronto quando il nome provvisorio e' sparito e la dimensione
    non cambia piu' fra un controllo e l'altro."""
    import os

    link = trova_link_mu(driver, timeout)
    if link is None:
        return None

    # Fotografia della cartella PRIMA del click: il file nuovo e' quello che
    # prima non c'era. Senza questa fotografia si rischia di prendere un file
    # vecchio rimasto li' da un'altra volta.
    prima = set(os.listdir(cartella))

    try:
        driver.get(link)
    except Exception:
        # Alcuni browser rifiutano driver.get() su un file da scaricare e
        # alzano un'eccezione pur partendo il download. Non e' un fallimento:
        # si guarda la cartella, che e' l'unica verita'.
        pass

    # Attesa del file nuovo: compare il nome provvisorio, poi quello vero.
    scaduto = time.time() + timeout + 60
    provvisorio = None
    while time.time() < scaduto:
        adesso = set(os.listdir(cartella))
        nuovi = adesso - prima
        finiti = [n for n in nuovi
                  if not n.endswith(".crdownload") and not n.endswith(".part")]
        in_corso = [n for n in nuovi
                    if n.endswith(".crdownload") or n.endswith(".part")]
        if finiti and not in_corso:
            nome = finiti[0]
            percorso = os.path.join(cartella, nome)
            # La dimensione deve stare ferma fra due sguardi: un file che
            # cresce ancora non e' finito, anche se il nome sembra quello
            # giusto.
            try:
                misura1 = os.path.getsize(percorso)
            except OSError:
                continue
            time.sleep(pausa)
            try:
                misura2 = os.path.getsize(percorso)
            except OSError:
                continue
            if misura1 == misura2 and misura1 > 0:
                return percorso
        provvisorio = provvisorio or in_corso or None
        time.sleep(0.5)
    return None


# ---------------------------------------------------------------------------
# La pagina del fondo dice anche DOVE e' il fondo, e quello serve al plugin:
# comune e tipo di misura si leggono dalla pagina, non si chiedono all'utente.
#
# Nella pagina, sotto il titolo col numero, c'e' una riga fatta cosi':
#     "2718000  Via ai Monti 15, 6600 Locarno - MO80"
# cioe': numero, indirizzo, CAP e comune, un trattino, il tipo di misura.
# Quella riga e' l'unico posto della pagina dove stanno insieme queste cose,
# ed e' li' che si leggono.
# ---------------------------------------------------------------------------

# Il tipo di misura sta in fondo alla riga, dopo un trattino: MO80, MO91,
# MO95... Due lettere e due cifre, e basta cosi' per riconoscerlo.
import re
TIPO_MISURA = re.compile(r"\b(MO|MN)\d{2}\b")

# Il comune sta fra la virgola e il trattino: "6600 Locarno - MO80".
COMUNE_RIGA = re.compile(r",\s*\d{4}\s+([^-]+?)\s*-")


def leggi_intestazione(driver):
    """Le righe di testo in cima alla pagina del fondo, una per una."""
    try:
        corpo = driver.find_element(By.TAG_NAME, "body")
        return [r.strip() for r in corpo.text.splitlines() if r.strip()]
    except Exception:
        return []


def comune_della_pagina(driver):
    """Il comune del fondo, letto dalla riga dell'intestazione. None se non
    si trova: meglio chiedere all'utente che indovinare."""
    for riga in leggi_intestazione(driver):
        m = COMUNE_RIGA.search(riga)
        if m:
            return m.group(1).strip()
    return None


def tipo_misura_della_pagina(driver):
    """Il tipo di misura (MO80, MO91, ...), letto dalla riga. None se non
    c'e': il plugin usera' allora quello impostato a mano."""
    for riga in leggi_intestazione(driver):
        m = TIPO_MISURA.search(riga)
        if m:
            return m.group(0)
    return None


def numero_comune_della_pagina(driver):
    """Il numero di comune, se la pagina lo porta. La riga dell'intestazione
    porta il nome, non il numero; il numero si puo' ricavare dal numero di
    fondo SOLO per i fondi interi, perche' i primi tre/quattro gruppi di
    cifre lo contengono - ma la regola esatta cambia fra catasto vecchio e
    nuovo, e indovinarla e' peggio che non saperla. Quindi: None, e chi
    chiama decida se chiederlo."""
    return None


# ---------------------------------------------------------------------------
# Il collegamento con i numeri di IdentAN, quelli della ricerca interna.
#
# IdentAN dice: TI-CCC-SS-NNNN-FFFF[-R]. Le CCC sono il numero di comune,
# le FFFF il fondo. Il fondo di smartgeo, quello a sette-otto cifre, e'
# CCC + FFFF attaccati: 422 + 8000 = 4228000. Ecco perche' dalla ricerca
# interna si puo' arrivare alla pagina del fondo senza chiedere niente:
# il numero si COMPONE, non si cerca.
# ---------------------------------------------------------------------------

def fondo_di_identan(identan):
    """Dal numero IdentAN al numero di fondo di smartgeo. None se il numero
    non ha la forma attesa.

    'TI-422-05-0001-8000' -> '4228000'. Si tengono le cifre del terzo e del
    quinto gruppo e si attaccano; il resto (tipo, sottotipo, foglio) col
    fondo non c'entra."""
    if not identan:
        return None
    pezzi = str(identan).strip().split("-")
    if len(pezzi) < 5:
        return None
    comune = solo_cifre(pezzi[1])
    fondo = solo_cifre(pezzi[4])
    if not comune or not fondo:
        return None
    return comune + fondo


def comune_di_identan(identan):
    """Le CCC di IdentAN: il numero di comune, come stringa."""
    if not identan:
        return None
    pezzi = str(identan).strip().split("-")
    if len(pezzi) < 2:
        return None
    cifre = solo_cifre(pezzi[1])
    return cifre or None


def tipo_di_identan(identan):
    """Il primo gruppo di IdentAN: TI, PI, N4, N5... Dice CHE COSA e' il
    numero (un fondo, un immobile, un fabbricato), e serve per non cercare
    un fondo dove c'e' scritto un fabbricato."""
    if not identan:
        return None
    pezzi = str(identan).strip().split("-")
    return pezzi[0].strip().upper() if pezzi and pezzi[0].strip() else None


# ---------------------------------------------------------------------------
# Il comune serve per nome, ma l'archivio lavora per NUMERO. La pagina del
# fondo da' il nome; il numero si prende dalla lista dei comuni che il sito
# stesso pubblica. Si legge una volta e si tiene: i comuni non cambiano da
# un click all'altro, e rileggere la lista a ogni fondo e' tempo buttato.
# ---------------------------------------------------------------------------

# La pagina con l'elenco dei comuni, dentro smartgeo.
PAGINA_COMUNI = "https://smartgeo.ti.ch/ luoghi/comuni"

# Quanto tenere in tasca la lista prima di rileggerla. Un'ora: abbastanza
# perche' una sessione di lavoro non la rilegga mai, abbastanza poco perche'
# un'aggregazione comunale di domani non resti invisibile una settimana.
DURATA_LISTA_COMUNI = 3600

_lista_comuni = None            # (quando letta, {nome_lower: numero})


def lista_comuni(driver, adesso=None):
    """La mappa nome -> numero dei comuni, letta dal sito.

    Restituisce un dizionario con i nomi minuscoli per chiave: il confronto
    coi nomi letti dalle pagine non deve fallire per una maiuscola."""
    global _lista_comuni
    adesso = adesso if adesso is not None else time.time()
    if _lista_comuni and adesso - _lista_comuni[0] < DURATA_LISTA_COMUNI:
        return dict(_lista_comuni[1])
    apri_pagina(driver, PAGINA_COMUNI)
    mappa = {}
    for voce in lista_luoghi(driver):
        testo = voce.text.strip()
        cifre = solo_cifre(testo[:8])     # il numero sta in testa alla voce
        nome = testo[len(testo) - len(testo.lstrip('0123456789 ')):].strip()
        if cifre and nome:
            mappa[nome.lower()] = cifre
    _lista_comuni = (adesso, mappa)
    return dict(mappa)


def numero_comune(driver, nome):
    """Dal nome del comune al suo numero. None se il nome non e' in lista:
    meglio chiedere che indovinare."""
    if not nome:
        return None
    return lista_comuni(driver).get(str(nome).strip().lower())


# ---------------------------------------------------------------------------
# Il filtro per tipo di misura, quello che la ricerca interna applica da sola.
#
# L'archivio tiene un tipo di misura solo (MO95 per il modello nuovo). Un
# fondo la cui pagina dichiara un tipo diverso NON va importato: darebbe
# nell'archivio righe che non parlano con le altre. Il controllo si fa QUI,
# a monte, leggendo la pagina - non a valle, quando l'ITF e' gia' scaricato.
# ---------------------------------------------------------------------------

def tipo_compatibile(tipo_letto, tipo_atteso):
    """Vero se il fondo puo' entrare nell'archivio.

    Il tipo letto in pagina vince su quello atteso SOLO se c'e': quando la
    pagina non lo dice (None), non si puo' escludere niente, e si lascia
    passare - sara' l'importazione a lamentarsi se il modello non torna."""
    if not tipo_letto:
        return True
    if not tipo_atteso:
        return True
    return tipo_letto.strip().upper() == tipo_atteso.strip().upper()


def filtra_per_tipo(driver, offerte, tipo_atteso):
    """Delle offerte trovate, tiene solo quelle col tipo di misura giusto.

    Apre la pagina di OGNI offerta per leggerne il tipo: costa un giro per
    proposta, ma e' l'unico posto dove il tipo e' scritto. Le offerte senza
    pagina (senza url) passano: escluderle per un controllo che non si puo'
    fare sarebbe peggio."""
    tenute = []
    for offerta in offerte:
        if not offerta.url:
            tenute.append(offerta)
            continue
        apri(driver, offerta.url)
        letto = tipo_misura_della_pagina(driver)
        if tipo_compatibile(letto, tipo_atteso):
            tenute.append(offerta)
    return tenute


# ---------------------------------------------------------------------------
# Da qui in poi: la RICERCA PER MAPPA, quella del pulsante con la lente sulla
# mappa. E' la ricerca che l'utente fa disegnando un rettangolo, e torna i
# fondi che stanno dentro. E' un giro diverso da quello per numero - qui non
# c'e' casella e non c'e' lista di luoghi - ma le proposte che tornano sono
# le stesse, e si leggono con le stesse funzioni.
#
# Come funziona sul sito: si attiva lo strumento di ricerca per estensione,
# si trascina il rettangolo sulla mappa, e la pagina mostra l'elenco delle
# proposte che ci cadono dentro. Col browser guidato dal programma il
# trascinamento si fa con le coordinate dello schermo: si chiede alla pagina
# dov'e' la mappa, si calcola il rettangolo dentro di lei, e si muove il
# puntatore come farebbe la mano.
# ---------------------------------------------------------------------------

# La mappa nella pagina: e' il quadro grande che la riempie.
MAPPA = (By.CSS_SELECTOR, "#map, .map, canvas")

# Lo strumento di ricerca per estensione: il pulsante col rettangolo.
STRUMENTO_RETTANGOLO = (By.XPATH,
                        "//*[contains(@title, 'estensione') or "
                        "contains(@title, 'rettangolo') or "
                        "contains(@aria-label, 'estensione')]")


def trova_mappa(driver, timeout=ATTESA_PAGINA):
    """L'elemento della mappa, appena c'e'."""
    return WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located(MAPPA))


def attiva_strumento_rettangolo(driver, timeout=ATTESA_PAGINA):
    """Clicca lo strumento di ricerca per estensione. Falso se non c'e'."""
    try:
        strumento = WebDriverWait(driver, timeout).until(
            EC.element_to_be_clickable(STRUMENTO_RETTANGOLO))
        strumento.click()
        return True
    except Exception:
        return False


def trascina_rettangolo(driver, x1, y1, x2, y2):
    """Disegna il rettangolo sulla mappa, da (x1,y1) a (x2,y2).

    Le coordinate sono FRAZIONI della mappa, da 0 a 1: (0,0) e' l'angolo in
    alto a sinistra della mappa, (1,1) quello in basso a destra. Chi chiama
    ragiona in frazioni e non in pixel, cosi' lo stesso rettangolo vale per
    qualunque grandezza di finestra."""
    from selenium.webdriver.common.action_chains import ActionChains
    mappa = trova_mappa(driver)
    larghezza = mappa.size["width"]
    altezza = mappa.size["height"]
    # Le frazioni diventano pixel DENTRO la mappa, con un margine dai bordi:
    # trascinare partendo dal bordo esatto puo' prendere la cornice invece
    # della mappa, e il rettangolo non parte.
    margine = 4
    ax = int(margine + x1 * (larghezza - 2 * margine))
    ay = int(margine + y1 * (altezza - 2 * margine))
    bx = int(margine + x2 * (larghezza - 2 * margine))
    by = int(margine + y2 * (altezza - 2 * margine))
    catena = ActionChains(driver)
    catena.move_to_element_with_offset(mappa, ax, ay)
    catena.click_and_hold()
    # Il trascinamento si fa a passi, non di colpo: la pagina segue il
    # puntatore, e un salto unico puo' non registrare il movimento.
    passi = 8
    for i in range(1, passi + 1):
        catena.move_to_element_with_offset(
            mappa,
            ax + (bx - ax) * i // passi,
            ay + (by - ay) * i // passi)
        catena.pause(0.05)
    catena.release()
    catena.perform()


def cerca_per_rettangolo(driver, x1, y1, x2, y2, pausa=PAUSA_DOPO_CLICK):
    """Tutto il giro della ricerca per mappa: attiva lo strumento, disegna
    il rettangolo, legge le proposte che tornano.

    Restituisce la lista delle Offerta. Vuota se lo strumento non c'e' o il
    rettangolo non prende niente - un rettangolo nel lago e' una risposta
    vuota, non un errore."""
    if not attiva_strumento_rettangolo(driver):
        return []
    trascina_rettangolo(driver, x1, y1, x2, y2)
    time.sleep(pausa)
    # Le proposte arrivano nella stessa forma della lista Fondi.
    return proposte_nella_lista_fondi(driver)


def cerca_per_foglio(driver, identan_foglio, pausa=PAUSA_DOPO_CLICK):
    """Cerca per FOGLIO: tutti i fondi di un foglio di misura.

    Il foglio e' un numero IdentAN che si ferma al quarto gruppo:
    TI-CCC-SS-NNNN. Il giro e' quello per numero, ma scrivendo le cifre del
    foglio la ricerca torna TUTTI i fondi che cominciano cosi' - cioe' tutti
    i fondi del foglio. E' il modo in cui si prende un foglio intero senza
    conoscerne i fondi uno per uno."""
    if not identan_foglio:
        return []
    pezzi = str(identan_foglio).strip().split("-")
    if len(pezzi) < 4:
        return []
    # Le cifre da scrivere: comune e foglio attaccati, come il fondo ma
    # senza la parte del fondo. La lista che torna va presa TUTTA, non solo
    # la prima proposta.
    cifre = solo_cifre(pezzi[1]) + solo_cifre(pezzi[3])
    if len(cifre) < CIFRE_MINIME:
        return []
    scrivi_nella_casella(driver, cifre)
    luoghi = lista_luoghi(driver)
    for voce in luoghi:
        if voce.text.strip().lower().startswith("fondi"):
            try:
                voce.click()
            except Exception:
                return []
            time.sleep(pausa)
            return proposte_nella_lista_fondi(driver)
    return []

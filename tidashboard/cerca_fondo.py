# TIDashboard - dati della misurazione ufficiale svizzera in QGIS
# Copyright (C) 2026 Gabriele Peverelli
#
# Questo programma e' software libero: lo si puo' ridistribuire e modificare
# secondo i termini della GNU General Public License pubblicata dalla Free
# Software Foundation, versione 2 o (a scelta) una successiva. Il testo si
# trova nel file LICENSE distribuito insieme al programma.

# Ricerca di un fondo nel GeoPackage, modello MD01MUTI7MN95, TOPIC
# Beni_immobili.
#
# QUI NON SI IMPORTA QGIS. La ricerca e' interrogazione di un GeoPackage,
# cioe' di un file SQLite: tenerla separata dall'interfaccia la rende
# provabile senza costruire una finestra, ed e' il motivo per cui anche le
# estensioni si calcolano leggendo il formato invece di chiedere a QGIS.
#
# LE DUE COSE DA SAPERE SUL MODELLO
#
# 1. La chiave di un fondo NON e' il numero: e' la coppia (IdentAN, Numero).
#    IdentAN e' composto TICCCSS, dove CCC e' il numero del comune (quello
#    fiscale cantonale, cfr. Comune.Nofisc) e SS il numero di SEZIONE. Molti
#    comuni ticinesi hanno piu' sezioni, e lo stesso numero si ripete in
#    ognuna: su Mendrisio (TI632, dieci sezioni) il numero 99 esiste in tutte
#    e dieci. Per questo cerca() restituisce SEMPRE una lista e non il primo
#    risultato: scegliere per conto dell'utente vorrebbe dire portarlo sul
#    fondo sbagliato nove volte su dieci, senza dirglielo.
#
# 2. Il Fondo NON ha geometria. La geometria sta sulle sue parti -
#    Bene_immobile, DPSSP, Miniera - e un fondo puo' averne piu' d'una
#    (Superficie_totale nel modello esiste proprio per quel caso), quindi
#    l'estensione e' l'unione delle parti. Se non ce n'e' nessuna si ripiega
#    su PosFondo, che e' il punto di iscrizione del numero: non e' la
#    geometria del fondo, ma dice dove si trova, ed e' meglio di niente.
import math
import os
import re
import sqlite3
import struct

# Numero massimo di risultati restituiti. Non e' una preferenza: senza,
# cercare un numero frequente su un cantone intero riempirebbe l'elenco di
# migliaia di righe che nessuno scorre.
LIMITE_RISULTATI = 50

# Suffissi delle tabelle. Non si cablano i nomi completi: ili2gpkg li compone
# da topic e classe e la regola e' cambiata fra le versioni (vedi la stessa
# scelta in dati_comune.py). Si cercano per forma.
SUFFISSO_FONDO = "_fondo"
SUFFISSI_PARTI = ("_bene_immobile", "_dpssp", "_miniera")
SUFFISSO_POSFONDO = "_posfondo"
SUFFISSO_COMUNE = "_comune"
# Il nome della sezione. Area_di_numerazione NON ha un campo nome - ha solo
# Ct, NumeroAN e IncartoTecnico - ma Nome_di_localita porta un IdentAN e un
# Nome, e in Ticino le sezioni di un comune aggregato sono gli ex comuni.
# Su Mendrisio: TI63203 -> Arzo, TI63209 -> Ligornetto, e cosi' via.
SUFFISSO_LOCALITA = "nome_di_localita"

# Gli oggetti "in progetto" non fanno parte del contenuto del piano (cap.
# 1.5.3) e non sono un fondo esistente: si escludono per difetto.
SUFFISSO_PROG = "prog"


class FondoTrovato(object):
    """Un fondo, con quanto serve per mostrarlo e per andarci sopra.

    'extent' e 'centro' sono in EPSG:2056 e possono essere None: un fondo
    senza geometria ne' PosFondo esiste nei dati ma non si sa dove sia, e
    dirlo e' piu' onesto che centrarsi su coordinate inventate."""

    __slots__ = ("identan", "numero", "sezione", "sezione_nome",
                 "comune_nr", "comune",
                 "egrid", "validita", "integralita", "genere", "superficie",
                 "extent", "centro", "origine_geometria", "n_parti",
                 "contorno")

    def __init__(self, **kw):
        for nome in self.__slots__:
            setattr(self, nome, kw.get(nome))

    @property
    def etichetta(self):
        """Riga da mostrare nell'elenco. La SEZIONE viene per prima dopo il
        numero: e' l'informazione che distingue due risultati altrimenti
        identici, e metterla in fondo la renderebbe invisibile."""
        pezzi = ["Fondo %s" % (self.numero or "?")]
        if self.sezione:
            pezzi.append("sezione %s%s" % (self.sezione,
                         " %s" % self.sezione_nome if self.sezione_nome else ""))
        # Il comune non si ripete se e' gia' il nome della sezione: la
        # sezione principale di un comune aggregato porta il nome del comune
        # stesso, e "sezione 01 Mendrisio · Mendrisio" e' solo rumore.
        if self.comune and self.comune != self.sezione_nome:
            pezzi.append(self.comune)
        if self.superficie:
            pezzi.append("%s m²" % self.superficie)
        if self.validita and self.validita != "in_vigore":
            pezzi.append(self.validita)
        if self.extent is None:
            pezzi.append("senza geometria")
        return " · ".join(pezzi)

    def __repr__(self):
        return "<FondoTrovato %s/%s>" % (self.identan, self.numero)


def sezione_di(identan):
    """Le ultime due cifre di IdentAN (TICCCSS). None se non e' della forma
    attesa: meglio nessuna sezione che una inventata tagliando una stringa
    di lunghezza diversa."""
    if not identan:
        return None
    testo = str(identan).strip()
    if len(testo) < 3 or not testo[-2:].isdigit():
        return None
    return testo[-2:]


def comune_di(identan):
    """Le cifre del comune in IdentAN (TICCCSS): quanto sta fra il prefisso
    cantonale e le due cifre di sezione."""
    if not identan:
        return None
    testo = str(identan).strip()
    cifre = "".join(c for c in testo if c.isdigit())
    if len(cifre) < 3:
        return None
    return cifre[:-2] or None


def normalizza_numero(numero):
    """Forma di confronto del numero di fondo.

    Gli zeri iniziali si tolgono SOLO se il numero e' tutto cifre: '0452' e
    '452' sono lo stesso fondo, ma un numero che contiene lettere (parti di
    fondo, casi cantonali) va confrontato per come e' scritto, altrimenti
    '0A' e 'A' verrebbero confusi."""
    if numero is None:
        return None
    testo = str(numero).strip()
    if not testo:
        return None
    if testo.isdigit():
        return str(int(testo))
    return testo


# "452-01", "452 / 01", "452/1", "452.01": numero e sezione in un campo solo.
# Il separatore e' uno qualunque fra - / . spazio, con spazi facoltativi
# attorno; la sezione e' di una o due cifre.
_SEPARATO = re.compile(r"^\s*(?P<numero>[0-9A-Za-z]+)\s*[-/.\s]\s*(?P<sezione>\d{1,2})\s*$")


def analizza_ricerca(testo):
    """Divide un testo di ricerca in (numero, sezione).

    Serve perche' il modo naturale di scrivere un fondo di un comune con
    sezioni e' "452-01", non due campi separati. Se non c'e' separatore la
    sezione resta None e la ricerca la cerchera' in tutte."""
    if not testo:
        return None, None
    testo = str(testo).strip()
    if not testo:
        return None, None
    m = _SEPARATO.match(testo)
    if m:
        return m.group("numero"), m.group("sezione").zfill(2)
    return testo, None


# --- lettura del GeoPackage ------------------------------------------------

def _tabelle(con):
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")]


def _colonne(con, tabella):
    return [r[1].lower() for r in con.execute('PRAGMA table_info("%s")' % tabella)]


def _senza_prog(nomi):
    return [n for n in nomi if not n.lower().endswith(SUFFISSO_PROG)]


def _trova_tabelle(con, includi_prog=False):
    """Individua per forma le tabelle che servono. Ritorna un dizionario;
    'fondo' e' l'unica indispensabile."""
    tutte = _tabelle(con)
    def per_suffisso(suffisso):
        trovate = [t for t in tutte if t.lower().endswith(suffisso)]
        return trovate if includi_prog else _senza_prog(trovate)

    fondo = None
    for t in per_suffisso(SUFFISSO_FONDO):
        # La tabella giusta e' quella con la chiave del modello: cosi' non si
        # confonde con eventuali omonimie (p.es. una vista o PosFondo).
        col = _colonne(con, t)
        if "identan" in col and "numero" in col:
            fondo = t
            break
    parti = []
    for suffisso in SUFFISSI_PARTI:
        for t in per_suffisso(suffisso):
            col = _colonne(con, t)
            riferimento = [c for c in col if c.endswith("_di")]
            if "geometria" in col and riferimento:
                parti.append((t, riferimento[0]))
    posfondo = None
    for t in per_suffisso(SUFFISSO_POSFONDO):
        col = _colonne(con, t)
        if "pos" in col and any(c.endswith("_di") for c in col):
            posfondo = (t, [c for c in col if c.endswith("_di")][0])
            break
    comune = None
    for t in tutte:
        if t.lower().endswith(SUFFISSO_COMUNE) and "nome" in _colonne(con, t):
            comune = t
            break
    localita = None
    for t in tutte:
        if t.lower().endswith(SUFFISSO_LOCALITA):
            col = _colonne(con, t)
            if "identan" in col and "nome" in col:
                localita = t
                break
    return {"fondo": fondo, "parti": parti, "posfondo": posfondo,
            "comune": comune, "localita": localita}


def _envelope(blob):
    """Estensione di una geometria GeoPackage, letta dall'INTESTAZIONE del
    blob invece che decodificando la geometria.

    Il formato GPKG mette un envelope facoltativo subito dopo l'intestazione
    di 8 byte; il bit 0 dei flag da' l'ordine dei byte e i bit 1-3 dicono
    quante coordinate ha (1 = xy, cioe' quattro double: minx, maxx, miny,
    maxy). Verificato sui dati reali: flag 0x02 -> big endian, envelope xy, e
    i byte 4-7 valgono 2056, cioe' proprio EPSG:2056.

    Ritorna (xmin, ymin, xmax, ymax) oppure None se l'envelope non c'e' -
    caso ammesso dal formato, e in quel caso non si prova a decodificare la
    geometria: si ripiega piu' in alto su PosFondo."""
    if not blob or len(blob) < 8:
        return None
    b = bytes(blob)
    if b[0:2] != b"GP":
        return None
    flag = b[3]
    ordine = "<" if (flag & 1) else ">"
    codice = (flag >> 1) & 7
    if codice != 1:                      # 0 = assente; 2..4 = con z/m
        if codice in (2, 3, 4):
            n = {2: 6, 3: 6, 4: 8}[codice]
            # L'intestazione dichiara l'envelope, ma un blob troncato
            # (conversione interrotta, copia parziale) non lo contiene
            # tutto: senza il controllo struct.unpack_from solleva, e
            # struct.error non e' una sqlite3.Error - usciva dallo slot
            # di ricerca senza messaggio.
            if len(b) < 8 + 8 * n:
                return None
            valori = struct.unpack_from(ordine + "%dd" % n, b, 8)
            return (valori[0], valori[2], valori[1], valori[3])
        return None
    if len(b) < 40:                      # 8 di intestazione + 4 double
        return None
    minx, maxx, miny, maxy = struct.unpack_from(ordine + "4d", b, 8)
    return (minx, miny, maxx, maxy)


def _punto(blob):
    """Coordinate di un POINT GeoPackage, per il ripiego su PosFondo. Se
    l'envelope c'e' lo si usa; altrimenti si legge il WKB, che per un punto
    e' corto e sicuro da decodificare."""
    est = _envelope(blob)
    if est:
        return (est[0], est[1])
    if not blob or len(blob) < 8:
        return None
    b = bytes(blob)
    flag = b[3]
    codice = (flag >> 1) & 7
    salta = 8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get(codice, 0)
    if len(b) < salta + 21:
        return None
    ordine = "<" if b[salta] else ">"
    tipo = struct.unpack_from(ordine + "I", b, salta + 1)[0]
    if tipo % 1000 != 1:                 # non e' un punto
        return None
    x, y = struct.unpack_from(ordine + "2d", b, salta + 5)
    return (x, y)


def _salto_intestazione(b):
    """Quanti byte occupa l'intestazione GeoPackage prima del WKB."""
    codice = (b[3] >> 1) & 7
    return 8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get(codice, 0)


def _contorno(blob):
    """I vertici del contorno esterno di un POLYGON o MULTIPOLYGON.

    L'envelope basta per sapere se un fondo ci sta nel foglio, ma non per
    sapere se ci starebbe GIRANDO il foglio: un fondo lungo e stretto in
    diagonale ha un envelope molto piu' grande di se stesso. Per quello
    servono i vertici veri.

    Si leggono solo gli anelli ESTERNI: i buchi stanno dentro, e per l'ingombro
    non contano. Ritorna una lista di (x, y), vuota se la geometria non e' un
    poligono o se il WKB e' troncato - caso che capita davvero, l'envelope e'
    facoltativo ma il WKB puo' esserci a meta'."""
    if not blob or len(blob) < 8:
        return []
    b = bytes(blob)
    if b[0:2] != b"GP":
        return []
    p = _salto_intestazione(b)
    fuori = []
    try:
        ordine = "<" if b[p] else ">"
        tipo = struct.unpack_from(ordine + "I", b, p + 1)[0]
        p += 5
        if tipo % 1000 == 6:                       # MULTIPOLYGON
            n = struct.unpack_from(ordine + "I", b, p)[0]
            p += 4
            for _ in range(n):
                # ogni poligono di un multi riporta il proprio ordine di byte
                ordine = "<" if b[p] else ">"
                p += 5
                p = _leggi_anelli(b, p, ordine, fuori)
        elif tipo % 1000 == 3:                     # POLYGON
            _leggi_anelli(b, p, ordine, fuori)
        elif tipo % 1000 == 10:                    # CURVEPOLYGON
            _leggi_anelli_curvi(b, p, ordine, fuori)
        elif tipo % 1000 == 12:                    # MULTISURFACE
            n = struct.unpack_from(ordine + "I", b, p)[0]
            p += 4
            if n > len(b) - p:
                return []
            for _ in range(n):
                if len(b) - p < 5:
                    break
                ordine = "<" if b[p] else ">"
                sotto = struct.unpack_from(ordine + "I", b, p + 1)[0]
                p += 5
                p = (_leggi_anelli_curvi(b, p, ordine, fuori)
                     if sotto % 1000 == 10
                     else _leggi_anelli(b, p, ordine, fuori))
        else:
            return []
    except (struct.error, IndexError):
        return []
    return fuori


def _leggi_anelli(b, p, ordine, fuori):
    """Legge gli anelli di un poligono, tiene solo il primo (l'esterno) e
    ritorna la posizione dopo l'ultimo.

    IL CONTEGGIO SI CONTROLLA PRIMA DI USARLO. n_anelli e n_punti sono numeri
    LETTI DAL FILE, e in un blob corrotto (o troncato) possono valere
    qualunque cosa fino a 4 miliardi. La stringa di formato veniva composta
    prima di guardare quanti byte restassero davvero: struct provava ad
    allocare per quel numero di punti, e su un valore assurdo il risultato non
    e' un errore di lettura ma un MemoryError, cioe' un guasto che sembra del
    programma e non del dato.

    Qui si confronta con lo spazio residuo del buffer. Un blob che promette
    piu' punti di quanti ce ne stiano e' rotto, e si smette di leggerlo: la
    ricerca perde quella geometria, non l'intero processo."""
    if len(b) - p < 4:
        return len(b)
    n_anelli = struct.unpack_from(ordine + "I", b, p)[0]
    p += 4
    for i in range(n_anelli):
        if len(b) - p < 4:
            return len(b)
        n_punti = struct.unpack_from(ordine + "I", b, p)[0]
        p += 4
        if 16 * n_punti > len(b) - p:
            return len(b)       # il blob promette piu' di quanto contiene
        if i == 0:
            valori = struct.unpack_from(ordine + "%dd" % (2 * n_punti), b, p)
            fuori.extend(zip(valori[0::2], valori[1::2]))
        p += 16 * n_punti
    return p


# Scostamento massimo fra l'arco vero e la spezzata che lo sostituisce, in
# metri. Un centimetro: il contorno serve a decidere se un fondo ci sta nel
# foglio girandolo, e a 1:500 - la scala piu' grande della norma - un
# centimetro sul terreno e' due centesimi di millimetro sulla carta.
SCOSTAMENTO_ARCO = 0.01
# Quanti pezzi al massimo per un arco solo. E' una valvola di sicurezza contro
# un arco patologico, non un modo di risparmiare: quando scatta, la tolleranza
# qui sopra NON e' piu' garantita, e degrada in silenzio.
#
# Il valore viene da quanto serve al caso peggiore realistico. Con 64 il tetto
# scattava gia' su mezzo giro di raggio 50 m - una rotonda, cioe' niente di
# esotico - e lo scostamento saliva a 1.5 cm invece del centimetro promesso:
# trovato da una prova che misurava la saetta invece di fidarsi della formula.
# Mezzo giro di raggio 500 m ne chiede 249, ed e' il piu' grande che abbia
# senso su un confine di fondo.
PEZZI_ARCO_MAX = 256


def _doppi_per_punto(tipo):
    """Quante coordinate porta un punto, secondo il tipo WKB.

    1000+ = Z, 2000+ = M, 3000+ = ZM. Serve per saltare i punti della
    lunghezza giusta: leggerli come XY su una geometria con quota
    scambierebbe la Z del primo punto per la X del secondo, e ne uscirebbero
    coordinate verosimili e sbagliate."""
    return 2 + (1 if 1000 <= tipo < 3000 else 0) + (1 if tipo >= 2000 else 0)


def _punti(b, p, ordine, n_punti, doppi):
    """Legge n punti e ritorna (lista di (x,y), posizione dopo).

    Il conteggio si controlla contro lo spazio residuo prima di usarlo: vedi
    la nota in _leggi_anelli, e' lo stesso guasto (MemoryError su un blob
    corrotto)."""
    passo = 8 * doppi
    if n_punti < 0 or passo * n_punti > len(b) - p:
        return None, len(b)
    valori = struct.unpack_from(ordine + ("%dd" % (doppi * n_punti)), b, p)
    return [(valori[i * doppi], valori[i * doppi + 1])
            for i in range(n_punti)], p + passo * n_punti


def _densifica_arco(p0, pm, p1, tolleranza=SCOSTAMENTO_ARCO):
    """I punti che sostituiscono l'arco per p0, pm, p1. Esclude p0, include p1.

    IL CATASTO E' PIENO DI ARCHI e INTERLIS li conserva: sui dati veri il 15%
    dei pezzi di contorno e' un CIRCULARSTRING. Tenere solo i tre punti
    darebbe una spezzata che taglia la curva, con un errore pari alla saetta -
    la stessa grandezza che ci ha morso sul bulge del DXF.

    Se i tre punti sono allineati - o coincidono - non c'e' nessun cerchio da
    ricostruire e si torna il segmento dritto, che li' e' la risposta giusta."""
    (x0, y0), (xm, ym), (x1, y1) = p0, pm, p1
    d = 2.0 * (x0 * (ym - y1) + xm * (y1 - y0) + x1 * (y0 - ym))
    if abs(d) < 1e-12:
        return [p1]                       # allineati: e' un segmento
    q0, qm, q1 = x0 * x0 + y0 * y0, xm * xm + ym * ym, x1 * x1 + y1 * y1
    cx = (q0 * (ym - y1) + qm * (y1 - y0) + q1 * (y0 - ym)) / d
    cy = (q0 * (x1 - xm) + qm * (x0 - x1) + q1 * (xm - x0)) / d
    raggio = math.hypot(x0 - cx, y0 - cy)
    if raggio <= 0.0:
        return [p1]
    a0 = math.atan2(y0 - cy, x0 - cx)
    am = math.atan2(ym - cy, xm - cx)
    a1 = math.atan2(y1 - cy, x1 - cx)
    due = 2.0 * math.pi
    # Il verso e' quello che PASSA PER IL PUNTO DI MEZZO: e' l'unica cosa che
    # distingue l'arco corto dall'arco lungo, che hanno gli stessi estremi.
    giro = (a1 - a0) % due
    if (am - a0) % due > giro:
        giro -= due                       # si va dall'altra parte
    if abs(giro) < 1e-12:
        return [p1]
    passo_max = (2.0 * math.acos(max(-1.0, 1.0 - tolleranza / raggio))
                 if tolleranza < raggio else math.pi)
    if passo_max <= 0.0:
        return [p1]
    pezzi = min(PEZZI_ARCO_MAX, max(1, int(math.ceil(abs(giro) / passo_max))))
    return [(cx + raggio * math.cos(a0 + giro * i / float(pezzi)),
             cy + raggio * math.sin(a0 + giro * i / float(pezzi)))
            for i in range(1, pezzi + 1)]


def _leggi_pezzo_di_curva(b, p, fuori):
    """Un pezzo di contorno - LINESTRING o CIRCULARSTRING - con la sua
    intestazione. Ritorna la posizione dopo."""
    if len(b) - p < 5:
        return len(b)
    ordine = "<" if b[p] else ">"
    tipo = struct.unpack_from(ordine + "I", b, p + 1)[0]
    p += 5
    if len(b) - p < 4:
        return len(b)
    n_punti = struct.unpack_from(ordine + "I", b, p)[0]
    p += 4
    punti, p = _punti(b, p, ordine, n_punti, _doppi_per_punto(tipo))
    if punti is None:
        return len(b)
    if tipo % 1000 == 8:                  # CIRCULARSTRING
        # I punti vanno a terne incatenate: p0 pm p1 pm p2 ... Il primo punto
        # dell'arco successivo E' l'ultimo del precedente.
        if not punti:
            return p
        if not fuori:
            fuori.append(punti[0])
        for i in range(0, len(punti) - 2, 2):
            fuori.extend(_densifica_arco(punti[i], punti[i + 1], punti[i + 2]))
    else:                                 # LINESTRING e tutto il resto
        for punto in punti:
            if not fuori or fuori[-1] != punto:
                fuori.append(punto)
    return p


def _leggi_anello_curvo(b, p, fuori):
    """Un anello di CURVEPOLYGON: e' una geometria a se', con la sua
    intestazione, e puo' essere LINESTRING, CIRCULARSTRING o COMPOUNDCURVE.
    Sui dati ticinesi veri e' sempre COMPOUNDCURVE."""
    if len(b) - p < 5:
        return len(b)
    ordine = "<" if b[p] else ">"
    tipo = struct.unpack_from(ordine + "I", b, p + 1)[0]
    if tipo % 1000 != 9:                  # non e' un COMPOUNDCURVE
        return _leggi_pezzo_di_curva(b, p, fuori)
    p += 5
    if len(b) - p < 4:
        return len(b)
    n_pezzi = struct.unpack_from(ordine + "I", b, p)[0]
    p += 4
    if n_pezzi > len(b) - p:              # piu' pezzi che byte residui: rotto
        return len(b)
    for _ in range(n_pezzi):
        p = _leggi_pezzo_di_curva(b, p, fuori)
        if p >= len(b):
            break
    return p


def _leggi_anelli_curvi(b, p, ordine, fuori):
    """Gli anelli di un CURVEPOLYGON: si tiene solo il primo, l'esterno, come
    per i poligoni dritti."""
    if len(b) - p < 4:
        return len(b)
    n_anelli = struct.unpack_from(ordine + "I", b, p)[0]
    p += 4
    if n_anelli > len(b) - p:
        return len(b)
    for i in range(n_anelli):
        if i == 0:
            p = _leggi_anello_curvo(b, p, fuori)
        else:
            p = _leggi_anello_curvo(b, p, [])     # i buchi si saltano
        if p >= len(b):
            break
    return p


def _unione(estensioni):
    valide = [e for e in estensioni if e]
    if not valide:
        return None
    return (min(e[0] for e in valide), min(e[1] for e in valide),
            max(e[2] for e in valide), max(e[3] for e in valide))


def _nomi_comune(con, tabella):
    """{numero fiscale: nome} dalla tabella dei comuni. Il numero fiscale e'
    il CCC di IdentAN, quindi permette di dare un nome alla sezione trovata."""
    if not tabella:
        return {}
    col = _colonne(con, tabella)
    if "nofisc" not in col:
        return {}
    fuori = {}
    for nofisc, nome in con.execute('SELECT nofisc, nome FROM "%s"' % tabella):
        if nofisc is not None:
            fuori[str(nofisc)] = nome
    return fuori


def _nomi_sezione(con, tabella):
    """{IdentAN: nome della sezione} da Nome_di_localita.

    La chiave e' l'IdentAN INTERO, non due cifre ritagliate: cosi' il nome
    resta corretto qualunque sia la forma di IdentAN, che il modello
    definisce come Ct + NumeroAN con NumeroAN TEXT*10 - nei dati reali si
    incontrano anche "CH0100000001" e "TI02000000TI", non solo TICCCSS.

    Il modello ammette PIU' localita' per area (IDENT IdentAN, Numero): in
    quel caso non si sceglie, si lascia la sezione senza nome. Mostrarne una
    a caso vorrebbe dire attribuire alla sezione un nome che non e' il suo."""
    if not tabella:
        return {}
    per_identan = {}
    for identan, nome in con.execute(
            'SELECT identan, nome FROM "%s"' % tabella):
        if identan and nome:
            per_identan.setdefault(str(identan).strip(), set()).add(nome.strip())
    return {k: list(v)[0] for k, v in per_identan.items() if len(v) == 1}


def sezioni_disponibili(percorso_gpkg):
    """Sezioni presenti, come coppie (codice, nome), ordinate per codice.

    Il nome viene da Nome_di_localita e puo' essere None. Sono le sezioni
    USATE DAI FONDI, non tutte le aree di numerazione del file: una consegna
    ne contiene anche di cantonali e nazionali (CH0100000001) che non sono
    sezioni di un comune.

    Non c'e' alcun limite a dieci: il numero di sezioni e' quello che si
    trova nei dati."""
    con = _apri(percorso_gpkg)
    if con is None:
        return []
    try:
        t = _trova_tabelle(con)
        if not t["fondo"]:
            return []
        nomi = _nomi_sezione(con, t.get("localita"))
        viste = {}
        for (identan,) in con.execute('SELECT DISTINCT identan FROM "%s"' % t["fondo"]):
            codice = sezione_di(identan)
            if not codice:
                continue
            nome = nomi.get(str(identan).strip())
            # Se due IdentAN diversi dessero lo stesso codice con nomi
            # diversi (piu' comuni nella stessa consegna) il nome diventa
            # ambiguo e si toglie, invece di far vincere l'ultimo letto.
            if codice in viste and viste[codice] != nome:
                viste[codice] = None
            else:
                viste[codice] = nome
        return sorted(viste.items())
    except sqlite3.Error:
        return []
    finally:
        con.close()


class Risultati(list):
    """I fondi trovati, e - quando non se ne sono potuti cercare - il perche'.

    E' UNA LISTA, cosi' chi la usa non cambia: si itera, si conta, e vale []
    quando e' vuota. Ma porta anche 'problema', che distingue "quel fondo non
    c'e'" da "non ho potuto cercare".

    Serviva perche' la distinzione era sparita: un GeoPackage senza le tabelle
    dei fondi, uno corrotto e un percorso inesistente davano tutti e tre la
    lista vuota, cioe' la stessa risposta di una ricerca andata a buon fine e
    senza esiti. L'utente leggeva "Nessun fondo trovato. Controlla numero,
    sezione e comune" e andava a controllare dei dati che erano giusti.

    E' lo stesso principio gia' applicato al controllo di deviazione del DXF:
    un controllo che non ha potuto controllare niente non ha trovato niente di
    buono."""

    def __init__(self, iterabile=(), problema=None):
        list.__init__(self, iterabile)
        self.problema = problema

    @property
    def cercato_davvero(self):
        return self.problema is None


try:
    from .sqlite_uri import uri_sola_lettura
except ImportError:
    from sqlite_uri import uri_sola_lettura


def _apri(percorso_gpkg):
    if not percorso_gpkg or not os.path.isfile(str(percorso_gpkg)):
        return None
    try:
        # Sola lettura: la ricerca non deve poter toccare i dati.
        return sqlite3.connect(uri_sola_lettura(percorso_gpkg), uri=True)
    except sqlite3.Error:
        return None


def cerca(percorso_gpkg, numero=None, sezione=None, comune=None, egrid=None,
          solo_in_vigore=True, includi_prog=False, limite=LIMITE_RISULTATI):
    """Cerca i fondi che corrispondono ai criteri indicati.

    Ritorna SEMPRE una lista, anche con un solo risultato: la
    disambiguazione fra sezioni e' obbligatoria (vedi la nota in testa al
    modulo) e restituire un oggetto solo inviterebbe a saltarla.

    'numero'  numero del fondo; accetta anche "452-01" (vedi analizza_ricerca)
    'sezione' due cifre; se indicata vince su quella dedotta dal numero
    'comune'  nome o numero fiscale del comune
    'egrid'   identificatore federale; se indicato basta da solo
    'solo_in_vigore' esclude i fondi contestati
    'includi_prog'   include gli oggetti in progetto (per difetto no)
    """
    if not percorso_gpkg:
        return Risultati(problema="Non e' indicato nessun GeoPackage in cui "
                                  "cercare.")
    if not os.path.isfile(str(percorso_gpkg)):
        return Risultati(problema="Il GeoPackage non esiste: %s"
                                  % percorso_gpkg)
    con = _apri(percorso_gpkg)
    if con is None:
        return Risultati(problema="Il GeoPackage non si e' potuto aprire: %s"
                                  % percorso_gpkg)
    try:
        return _cerca(con, numero, sezione, comune, egrid, solo_in_vigore,
                      includi_prog, limite)
    except sqlite3.Error as e:
        # SI DICE, non si ingoia. Prima qui usciva una lista vuota, che
        # l'interfaccia mostrava come "Nessun fondo trovato": un errore di
        # lettura diventava indistinguibile da un fondo che non c'e'.
        return Risultati(problema="Errore leggendo il GeoPackage: %s. I dati "
                                  "potrebbero essere danneggiati." % e)
    finally:
        con.close()


def _cerca(con, numero, sezione, comune, egrid, solo_in_vigore, includi_prog,
           limite):
    t = _trova_tabelle(con, includi_prog)
    if not t["fondo"]:
        return Risultati(problema=(
            "In questo GeoPackage non c'e' la tabella dei fondi: o non e' un "
            "archivio della misurazione ufficiale, o l'importazione non e' "
            "arrivata in fondo. Non e' che il fondo non ci sia: non si e' "
            "potuto cercare."))
    col_fondo = _colonne(con, t["fondo"])

    # Il numero puo' portarsi dietro la sezione ("452-01"): si divide qui, e
    # una sezione indicata a parte ha comunque la precedenza.
    numero_pulito, sezione_dal_numero = analizza_ricerca(numero)
    sezione = (sezione or sezione_dal_numero or "").strip() or None
    if sezione:
        sezione = sezione.zfill(2)

    # I CRITERI DI RICERCA sono il numero e l'EGRID; sezione, comune e
    # validita' sono FILTRI, cioe' restringono un risultato, non lo cercano.
    # Senza questa distinzione una ricerca a campi vuoti passava comunque
    # (bastava il filtro sulla validita' a rendere la clausola non vuota) e
    # restituiva i primi 50 fondi del comune, come se li avesse trovati.
    if not (numero and str(numero).strip()) and not (egrid and str(egrid).strip()):
        return Risultati(problema=(
            "Non e' stato chiesto niente: serve il numero del fondo oppure "
            "l'EGRID. Sezione, comune e validita' restringono una ricerca, "
            "non ne fanno una."))

    dove, valori = [], []
    if egrid and "egris_egrid" in col_fondo:
        dove.append("UPPER(egris_egrid) = ?")
        valori.append(str(egrid).strip().upper())
    if numero_pulito:
        # Il confronto e' sulla forma normalizzata, ma il numero e' TEXT nel
        # modello: si confronta anche la forma grezza, cosi' un numero non
        # numerico continua a trovarsi.
        norm = normalizza_numero(numero_pulito)
        dove.append("(numero = ? OR numero = ? OR "
                    "(numero GLOB '[0-9]*' AND NOT numero GLOB '*[^0-9]*' "
                    " AND CAST(numero AS INTEGER) = CAST(? AS INTEGER)))")
        valori += [str(numero_pulito).strip(), norm, norm]
    if sezione:
        dove.append("substr(identan, -2) = ?")
        valori.append(sezione)
    if solo_in_vigore and "validita" in col_fondo:
        dove.append("validita = 'in_vigore'")
    if comune:
        nomi = _nomi_comune(con, t["comune"])
        testo = str(comune).strip()
        numeri = [k for k, v in nomi.items()
                  if v and v.lower() == testo.lower()] or [testo]
        segnaposti = ",".join("?" for _ in numeri)
        # CCC di IdentAN: tutto quello che sta fra "TI" e le due cifre finali.
        dove.append("substr(identan, 3, length(identan) - 4) IN (%s)" % segnaposti)
        valori += [str(n) for n in numeri]

    if not dove:
        # Criterio dato ma nessuna clausola costruita: succede quando si cerca
        # per EGRID e la colonna egris_egrid in questi dati non c'e'. Non e'
        # "non trovato", e' "qui non si puo' cercare cosi'".
        return Risultati(problema=(
            "Con i criteri dati non si e' potuta costruire nessuna ricerca su "
            "questi dati: se hai cercato per EGRID, questo GeoPackage non "
            "porta la colonna egris_egrid."))

    sql = ('SELECT T_Id, identan, numero, %s, %s, %s, %s, %s FROM "%s" WHERE %s '
           'ORDER BY identan, numero LIMIT ?'
           % ("egris_egrid" if "egris_egrid" in col_fondo else "NULL",
              "validita" if "validita" in col_fondo else "NULL",
              "integralita" if "integralita" in col_fondo else "NULL",
              "genere" if "genere" in col_fondo else "NULL",
              "superficie_totale" if "superficie_totale" in col_fondo else "NULL",
              t["fondo"], " AND ".join(dove)))
    righe = con.execute(sql, valori + [int(limite)]).fetchall()
    if not righe:
        # QUESTO SI' E' UN "non c'e'": la ricerca e' stata fatta davvero e non
        # ha trovato niente. Nessun problema da segnalare.
        return Risultati()

    nomi = _nomi_comune(con, t["comune"])
    nomi_sez = _nomi_sezione(con, t.get("localita"))
    ids = [r[0] for r in righe]
    estensioni, quante, contorni = _estensioni_parti(con, t["parti"], ids)
    mancanti = [i for i in ids if i not in estensioni]
    ripiego = _estensioni_posfondo(con, t["posfondo"], mancanti)

    fuori = []
    for (tid, identan, num, egr, val, integ, gen, sup) in righe:
        est = estensioni.get(tid)
        origine = "geometria" if est else None
        if est is None:
            est = ripiego.get(tid)
            origine = "posizione del numero" if est else None
        centro = None
        if est:
            centro = ((est[0] + est[2]) / 2.0, (est[1] + est[3]) / 2.0)
        cnum = comune_di(identan)
        fuori.append(FondoTrovato(
            identan=identan, numero=num, sezione=sezione_di(identan),
            sezione_nome=nomi_sez.get(str(identan).strip() if identan else ""),
            comune_nr=cnum, comune=nomi.get(cnum), egrid=egr, validita=val,
            integralita=integ, genere=gen, superficie=sup,
            extent=est, centro=centro, origine_geometria=origine,
            n_parti=quante.get(tid, 0), contorno=contorni.get(tid) or []))
    return Risultati(fuori)


def _estensioni_parti(con, parti, ids):
    """Estensione di ogni fondo come UNIONE delle sue parti: un fondo puo'
    essere fatto di piu' Bene_immobile/DPSSP/Miniera, e prendere solo il
    primo darebbe un'estensione che non contiene il resto."""
    per_id, quante, contorni = {}, {}, {}
    if not ids:
        return per_id, quante, contorni
    segnaposti = ",".join("?" for _ in ids)
    for tabella, riferimento in parti:
        sql = ('SELECT "%s", geometria FROM "%s" WHERE "%s" IN (%s)'
               % (riferimento, tabella, riferimento, segnaposti))
        for tid, blob in con.execute(sql, ids):
            # Il conteggio delle parti viene PRIMA del ripiego sull'envelope:
            # una parte senza envelope resta una parte, e saltarla col
            # continue faceva tornare un numero di parti piu' basso del vero.
            quante[tid] = quante.get(tid, 0) + 1
            est = _envelope(blob)
            if not est:
                continue
            per_id[tid] = _unione([per_id.get(tid), est])
            # I vertici servono solo a sapere se il fondo ci starebbe GIRANDO
            # il foglio. Se il WKB e' troncato si resta con il solo envelope,
            # cioe' con quello che si aveva prima: non e' un errore.
            punti = _contorno(blob)
            if punti:
                contorni.setdefault(tid, []).extend(punti)
    return per_id, quante, contorni


def _estensioni_posfondo(con, posfondo, ids):
    """Ripiego: il punto di iscrizione del numero. Non e' la geometria del
    fondo - e' dove si scrive il suo numero - ma dice in che parte del piano
    si trova."""
    fuori = {}
    if not posfondo or not ids:
        return fuori
    tabella, riferimento = posfondo
    segnaposti = ",".join("?" for _ in ids)
    sql = ('SELECT "%s", pos FROM "%s" WHERE "%s" IN (%s)'
           % (riferimento, tabella, riferimento, segnaposti))
    for tid, blob in con.execute(sql, ids):
        p = _punto(blob)
        if p:
            fuori[tid] = (p[0], p[1], p[0], p[1])
    return fuori

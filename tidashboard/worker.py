# TIDashboard - dati della misurazione ufficiale svizzera in QGIS
# Copyright (C) 2026 Gabriele Peverelli
#
# Questo programma e' software libero: lo si puo' ridistribuire e modificare
# secondo i termini della GNU General Public License pubblicata dalla Free
# Software Foundation, versione 2 o (a scelta) una successiva. Il testo si
# trova nel file LICENSE distribuito insieme al programma.

# I lavori che non devono fermare la finestra: un QThread ciascuno.
#
# PERCHE' FUORI DA tidashboard.py. Nessuna di queste classi tocca un widget:
# ricevono un comando o un percorso, lavorano, ed emettono un segnale. Stavano
# nel file della finestra solo perche' e' li' che sono nate.
#
# tidashboard.py le RI-ESPORTA: chi le cercava li' (le prove, che in tre casi
# sostituiscono tidashboard.JavaWorker con uno finto) le trova ancora.
import os
import subprocess

from qgis.PyQt.QtCore import QThread, pyqtSignal

try:
    from . import inventario as _inventario
    from . import scarica_mu as _scarica_mu
    from . import verifica_dxf as _verifica_dxf
except ImportError:
    # Come in tidashboard.py: test_style_logic importa i moduli del plugin
    # come top-level, e li' l'import relativo fallisce.
    import inventario as _inventario
    import scarica_mu as _scarica_mu
    import verifica_dxf as _verifica_dxf


def _vivo(oggetto):
    """L'oggetto Qt esiste ancora, o e' solo un guscio Python?

    Con parent Qt e deleteLater il C++ puo' sparire mentre l'attributo Python
    che lo teneva resta: da quel momento QUALSIASI chiamata su quel guscio
    solleva RuntimeError. sip.isdeleted lo dice senza toccarlo; se sip non e'
    disponibile si ripiega su una chiamata innocua dentro un try."""
    if oggetto is None:
        return False
    # In PyQt6 sip sta sotto il pacchetto (PyQt6.sip), non piu' al primo
    # livello: cercarlo solo come "sip" fallisce in silenzio e si finirebbe
    # sempre sul ripiego.
    for modulo in ("PyQt6.sip", "PyQt5.sip", "sip"):
        try:
            sip = __import__(modulo, fromlist=["isdeleted"])
            return not sip.isdeleted(oggetto)
        except (ImportError, AttributeError):
            continue
    try:
        oggetto.objectName()
        return True
    except RuntimeError:
        return False


class JavaWorker(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(int, str)

    def __init__(self, command, task_type, parent=None):
        # Il PADRE Qt e' quello che impedisce a PyQt di distruggere il thread
        # quando l'attributo che lo teneva viene riassegnato al lavoro
        # successivo: senza, Qt chiama abort() su un thread in corso e QGIS si
        # chiude. Stessa correzione gia' fatta su InventarioWorker.
        super().__init__(parent)
        self.command = command
        self.task_type = task_type
        # Riferimento al Popen in corso, per poterlo terminare da fuori il
        # thread (vedi cancel() / closeEvent della dialog).
        self._proc = None
        # cancel() puo' arrivare PRIMA che run() abbia fatto Popen: chiudendo
        # la finestra subito dopo l'avvio, _proc e' ancora None e il processo
        # java resterebbe in giro. Il flag lo fa terminare appena esiste.
        self._annullato = False

    def run(self):
        try:
            # CREATE_NO_WINDOW su Windows: senza questo flag ogni lancio di
            # java apre una finestra console nera sopra QGIS (stesso flag gia'
            # usato da _probe_java_version). Fuori Windows il flag non esiste:
            # si passa 0 (nessun flag).
            self._proc = subprocess.Popen(
                self.command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace', bufsize=1,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            if self._annullato:
                self._proc.terminate()
            with self._proc as process:
                for line in process.stdout:
                    if line:
                        self.log_signal.emit(line.strip())
            self.finished_signal.emit(process.returncode, self.task_type)
        except Exception as e:
            self.log_signal.emit(f"❌ ERRORE CRITICO: {e!s}")
            self.finished_signal.emit(-1, self.task_type)

    def cancel(self):
        """Termina il processo Java in corso, se ancora attivo (chiamato dalla
        dialog alla chiusura della finestra). terminate() chiude lo stdout del
        processo: il ciclo di lettura in run() finisce da solo e il thread
        termina regolarmente (poi il chiamante fa wait() per sincronizzarsi)."""
        self._annullato = True
        proc = self._proc
        if proc is not None and proc.poll() is None:
            proc.terminate()


class InventarioWorker(QThread):
    """Conta cosa c'e' nell'ITF senza bloccare la finestra.

    Misurato sul comune di prova: 2.5 secondi per 733 527 oggetti. Poco per
    un'attesa, troppo per farlo nel thread dell'interfaccia mentre l'utente
    sta ancora scegliendo i file - la finestra resterebbe ferma proprio
    mentre ci si clicca dentro."""

    fatto = pyqtSignal(object, object, str)      # classi, totale, errore

    def __init__(self, percorso, parent=None):
        # Il PADRE non e' un dettaglio: con un padre Qt la proprieta'
        # dell'oggetto passa a Qt, e perdere il riferimento Python non lo
        # distrugge piu'. Senza, PyQt lo raccoglie mentre gira e il processo
        # muore con codice 127 (verificato). E' quello che rende inutile
        # tenersi una lista di thread vivi.
        super().__init__(parent)
        self._percorso = percorso

    def run(self):
        try:
            classi, totale = _inventario.leggi_inventario(self._percorso)
        except Exception as e:                   # anche gli errori GDAL nativi
            self.fatto.emit(None, None, str(e))
            return
        self.fatto.emit(classi, totale, "")


class VerificaDxfWorker(QThread):
    """Rilegge il DXF appena prodotto con GDAL, in un thread.

    Misurato sul DXF di Mendrisio, 209 MB: 13 secondi. Poco rispetto ai minuti
    della conversione, troppo per farlo nel thread dell'interfaccia - la
    finestra resterebbe ferma proprio mentre mostra l'esito."""

    fatto = pyqtSignal(object, str)             # esito, errore

    def __init__(self, percorso, parent=None):
        super().__init__(parent)
        self._percorso = percorso

    def run(self):
        try:
            self.fatto.emit(_verifica_dxf.verifica(self._percorso), "")
        except Exception as e:                  # anche gli errori nativi di GDAL
            self.fatto.emit(None, str(e))


class IndiceMuWorker(QThread):
    """Legge l'elenco dei comuni dal portale cantonale.

    Sta su un thread perche' e' una chiamata di rete: su una linea lenta, o con
    il portale giu', la finestra resterebbe congelata fino al timeout (30 s)."""

    fatto = pyqtSignal(object, str)              # elenco, errore

    def __init__(self, parent=None):
        super().__init__(parent)

    def run(self):
        try:
            self.fatto.emit(_scarica_mu.scarica_indice(), "")
        except Exception as e:
            self.fatto.emit(None, str(e))


class ScaricaMuWorker(QThread):
    """Scarica l'archivio di un comune, lo estrae e ne verifica l'impronta."""

    avanzamento = pyqtSignal(int, int)           # byte fatti, byte totali
    fatto = pyqtSignal(str, str)                 # percorso itf, errore

    def __init__(self, comune, cartella, parent=None):
        super().__init__(parent)
        self._comune = comune
        self._cartella = cartella
        self._annullato = False

    def annulla(self):
        self._annullato = True

    def run(self):
        percorso_zip = None
        try:
            percorso_zip = _scarica_mu.scarica_archivio(
                self._comune, self._cartella,
                progresso=lambda f, t: self.avanzamento.emit(f, t),
                annullato=lambda: self._annullato)
            itf = _scarica_mu.estrai_itf(percorso_zip, self._cartella)
        except _scarica_mu.InterruttoDallUtente:
            self.fatto.emit("", "")              # annullato: nessun errore da mostrare
            return
        except Exception as e:
            self.fatto.emit("", str(e))
            return
        finally:
            # L'archivio ha gia' dato quel che doveva: tenerlo raddoppia lo
            # spazio occupato (Bellinzona: 31 MB di zip per 130 MB di ITF).
            if percorso_zip and os.path.exists(percorso_zip):
                try:
                    os.remove(percorso_zip)
                except OSError:
                    pass
        self.fatto.emit(itf, "")

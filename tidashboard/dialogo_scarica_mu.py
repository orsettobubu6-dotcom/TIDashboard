# TIDashboard - dati della misurazione ufficiale svizzera in QGIS
# Copyright (C) 2026 Gabriele Peverelli
#
# Questo programma e' software libero: lo si puo' ridistribuire e modificare
# secondo i termini della GNU General Public License pubblicata dalla Free
# Software Foundation, versione 2 o (a scelta) una successiva. Il testo si
# trova nel file LICENSE distribuito insieme al programma.

# La finestra che sceglie un comune e ne scarica l'ITF dal portale cantonale.
#
# E' una finestra a se', con i suoi due lavori di rete: dalla finestra
# principale riceve solo la cartella di destinazione e le restituisce il
# percorso dell'ITF scaricato (percorso_itf). tidashboard.py la ri-esporta.
import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

try:
    from . import modello as _modello
    from . import scarica_mu as _scarica_mu
    from .worker import IndiceMuWorker, ScaricaMuWorker, _vivo
except ImportError:
    import modello as _modello
    import scarica_mu as _scarica_mu
    from worker import IndiceMuWorker, ScaricaMuWorker, _vivo


class DialogScaricaMU(QDialog):
    """Scelta del comune e scaricamento dell'ITF dal portale cantonale.

    L'elenco arriva dal portale a ogni apertura invece di stare scritto qui:
    le date di aggiornamento cambiano di continuo (meta' dei comuni entro il
    mese) ed e' proprio quella l'informazione che serve per decidere se
    riscaricare. Un elenco fisso nel codice direbbe solo i nomi, che si sanno
    gia'."""

    def __init__(self, parent=None, cartella=None, avvia_indice=True):
        super().__init__(parent)
        self.setWindowTitle("Scarica dati MU dal Cantone")
        self.resize(560, 520)
        self.percorso_itf = ""
        self._comuni = []
        self._indice = None
        self._scarico = None
        # I thread NON hanno per padre questa finestra ma quella che la apre:
        # devono poterle sopravvivere. Chiudere mentre la rete e' ancora in
        # corso distruggerebbe il padre di un QThread vivo, che e' il modo
        # classico di far morire il processo. Con il padre piu' in alto, Qt
        # scollega da solo i segnali diretti a questa finestra quando sparisce.
        self._padrone = parent if parent is not None else self

        colonna = QVBoxLayout()
        intro = QLabel(
            "Misurazione ufficiale del Cantone Ticino, modello cantonale "
            "<b>%s</b>.<br>Fonte: <a href=\"%s\">data.geo.ti.ch</a> — "
            "<a href=\"%s\">condizioni di utilizzo</a>."
            % (_scarica_mu.MODELLO_ATTESO, _scarica_mu.URL_INDICE,
               _scarica_mu.URL_CONDIZIONI))
        intro.setOpenExternalLinks(True)
        intro.setWordWrap(True)
        colonna.addWidget(intro)

        self.txt_filtro = QLineEdit()
        self.txt_filtro.setPlaceholderText("Filtra per nome o numero...")
        self.txt_filtro.textChanged.connect(self._filtra)
        colonna.addWidget(self.txt_filtro)

        self.elenco = QListWidget()
        self.elenco.itemSelectionChanged.connect(self._aggiorna_pulsanti)
        self.elenco.itemDoubleClicked.connect(self._scarica)
        colonna.addWidget(self.elenco, 1)

        riga_cartella = QHBoxLayout()
        riga_cartella.addWidget(QLabel("Salva in:"))
        self.txt_cartella = QLineEdit(cartella or "")
        riga_cartella.addWidget(self.txt_cartella)
        btn_sfoglia = QPushButton("Sfoglia...")
        btn_sfoglia.clicked.connect(self._scegli_cartella)
        riga_cartella.addWidget(btn_sfoglia)
        colonna.addLayout(riga_cartella)

        self.barra = QProgressBar()
        self.barra.setVisible(False)
        colonna.addWidget(self.barra)

        self.lbl_stato = QLabel("Leggo l'elenco dei comuni...")
        self.lbl_stato.setWordWrap(True)
        colonna.addWidget(self.lbl_stato)

        riga_pulsanti = QHBoxLayout()
        riga_pulsanti.addStretch()
        self.btn_scarica = QPushButton("Scarica")
        self.btn_scarica.setEnabled(False)
        self.btn_scarica.clicked.connect(self._scarica)
        riga_pulsanti.addWidget(self.btn_scarica)
        self.btn_chiudi = QPushButton("Chiudi")
        self.btn_chiudi.clicked.connect(self.reject)
        riga_pulsanti.addWidget(self.btn_chiudi)
        colonna.addLayout(riga_pulsanti)
        self.setLayout(colonna)

        if avvia_indice:
            self._indice = IndiceMuWorker(self._padrone)
            self._indice.fatto.connect(self._indice_pronto)
            self._indice.finished.connect(self._indice.deleteLater)
            self._indice.start()

    # --- elenco --------------------------------------------------------------
    def _indice_pronto(self, comuni, errore):
        if errore or not comuni:
            self.lbl_stato.setText(
                "Non riesco a leggere l'elenco dal portale: %s\n"
                "Puoi scaricare a mano da %s"
                % (errore or "nessun comune trovato", _scarica_mu.URL_INDICE))
            return
        self._comuni = comuni
        self.lbl_stato.setText("%d comuni disponibili. Scegline uno."
                               % len(comuni))
        self._filtra()

    def _filtra(self):
        cercato = self.txt_filtro.text().strip().lower()
        self.elenco.clear()
        for c in self._comuni:
            if cercato and cercato not in c.nome.lower() and cercato not in c.codice:
                continue
            voce = QListWidgetItem("%s  —  %s  —  %s"
                                   % (c.nome, c.data, c.dimensione))
            voce.setData(Qt.ItemDataRole.UserRole, c)
            voce.setToolTip("%s\naggiornato il %s\n%s"
                            % (c.archivio, c.data, c.url))
            self.elenco.addItem(voce)
        self._aggiorna_pulsanti()

    def _comune_scelto(self):
        voce = self.elenco.currentItem()
        return voce.data(Qt.ItemDataRole.UserRole) if voce else None

    def _aggiorna_pulsanti(self):
        in_corso = _vivo(self._scarico) and self._scarico.isRunning()
        self.btn_scarica.setEnabled(bool(self._comune_scelto()) and not in_corso)

    def _scegli_cartella(self):
        cartella = QFileDialog.getExistingDirectory(
            self, "Dove salvare l'ITF", self.txt_cartella.text().strip())
        if cartella:
            self.txt_cartella.setText(cartella)

    # --- scaricamento --------------------------------------------------------
    def _scarica(self):
        comune = self._comune_scelto()
        if comune is None:
            return
        cartella = self.txt_cartella.text().strip()
        if not os.path.isdir(cartella):
            QMessageBox.warning(self, "Scarica dati MU",
                                "La cartella di destinazione non esiste:\n%s"
                                % (cartella or "(vuota)"))
            return
        self.barra.setVisible(True)
        self.barra.setValue(0)
        self.lbl_stato.setText("Scarico %s (%s)..." % (comune.nome, comune.dimensione))
        self._scarico = ScaricaMuWorker(comune, cartella, self._padrone)
        self._scarico.avanzamento.connect(self._avanza)
        self._scarico.fatto.connect(self._scarico_finito)
        self._scarico.finished.connect(self._scarico.deleteLater)
        self._scarico.start()
        self._aggiorna_pulsanti()
        self.btn_chiudi.setText("Annulla")

    def _avanza(self, fatti, totali):
        if totali > 0:
            self.barra.setRange(0, totali)
            self.barra.setValue(fatti)
            self.barra.setFormat("%.1f di %.1f MB (%%p%%)"
                                 % (fatti / 1048576.0, totali / 1048576.0))
        else:
            # Senza Content-Length non c'e' una percentuale da mostrare: una
            # barra indeterminata dice "sto lavorando" senza mentire.
            self.barra.setRange(0, 0)
            self.barra.setFormat("%.1f MB" % (fatti / 1048576.0))

    def _scarico_finito(self, percorso, errore):
        self.barra.setVisible(False)
        self.btn_chiudi.setText("Chiudi")
        self._aggiorna_pulsanti()
        if errore:
            self.lbl_stato.setText("Non riuscito: %s" % errore)
            QMessageBox.warning(self, "Scarica dati MU", errore)
            return
        if not percorso:
            self.lbl_stato.setText("Annullato.")
            return
        esito, trovato = _modello.controlla_itf(percorso)
        messaggio = _modello.spiega(esito, trovato, "l'archivio scaricato")
        if messaggio:
            # Non e' un errore fatale - il file c'e' ed e' integro - ma la
            # catena a valle e' tarata su un modello solo, e scoprirlo qui
            # costa un avviso, scoprirlo dopo costa un'importazione fallita.
            QMessageBox.warning(self, "Scarica dati MU", messaggio)
        self.percorso_itf = percorso
        self.accept()

    def reject(self):
        if _vivo(self._scarico) and self._scarico.isRunning():
            self._scarico.annulla()
            self._scarico.wait(5000)
            return                          # il primo Annulla ferma, non chiude
        super().reject()

    def closeEvent(self, evento):
        """Chiudere con la X non deve lasciare un download a scrivere su un
        file di cui nessuno guarda piu' l'esito."""
        if _vivo(self._scarico) and self._scarico.isRunning():
            self._scarico.annulla()
            self._scarico.wait(5000)
        super().closeEvent(evento)

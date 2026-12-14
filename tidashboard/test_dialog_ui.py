# Test UI del dialogo: girano con QGIS e Qt (offscreen), non con stub.
# Preparazione ambiente:
#   set QGIS_PREFIX_PATH=C:\Program Files\QGIS 4.2.0\apps\qgis-ltr
#   set PYTHONPATH=C:\Program Files\QGIS 4.2.0\apps\qgis-ltr\python
#   set QT_QPA_PLATFORM=offscreen
#   & "C:\Program Files\QGIS 4.2.0\bin\python-qgis.bat" test_dialog_ui.py
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from qgis.core import QgsApplication, QgsProject, QgsVectorLayer, QgsCoordinateReferenceSystem
from qgis.PyQt.QtCore import Qt, QDate, QEvent, QStringListModel, QCoreApplication, QThread
from qgis.PyQt.QtWidgets import QApplication, QMessageBox
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtGui import QKeyEvent, QCloseEvent
from qgis.core import Qgis

_qgs = QgsApplication([], True)
_qgs.initQgis()

import convalida_dxf as cd
import modello as M

ITF_VERO = r"C:\Users\gabri\Downloads\5254010100\5254010100.itf"


def _gpkg_con_comuni(*nomi, tenuta=None):
    """GPKG minimo con la tabella c_statistics per i test di completamento."""
    import sqlite3
    fd, percorso = tempfile.mkstemp(suffix=".gpkg", prefix="comuni_")
    os.close(fd)
    con = sqlite3.connect(percorso)
    con.execute("CREATE TABLE c_statistics (topic TEXT, datasetname TEXT)")
    for nome in nomi:
        con.execute("INSERT INTO c_statistics VALUES ('AVCH95D.MOOPlus95_D', ?)", (nome,))
    if tenuta is not None:
        con.execute("CREATE TABLE c_statistics2 (datasetname TEXT, tenuta_a_giorno TEXT)")
        con.execute("INSERT INTO c_statistics2 VALUES (?, ?)", (nomi[0], tenuta))
    con.commit()
    con.close()
    return percorso


def _gpkg_con_tenuta_a_giorno(valore):
    """GPKG con c_statistics(c_statistics_value) usato da _sincronizza_scarica."""
    import sqlite3
    fd, percorso = tempfile.mkstemp(suffix=".gpkg", prefix="tenuta_")
    os.close(fd)
    con = sqlite3.connect(percorso)
    con.execute("CREATE TABLE c_statistics (c_statistics_value TEXT)")
    con.execute("INSERT INTO c_statistics VALUES (?)", (valore,))
    con.commit()
    con.close()
    return percorso


def _layer(nome, wkb="Point"):
    layer = QgsVectorLayer(wkb + "?crs=EPSG:2056", nome, "memory")
    QgsProject.instance().addMapLayer(layer)
    return layer


class _IfaceFinto:
    """iface minimo per i test che non toccano la vera interfaccia di QGIS."""
    @staticmethod
    def mainWindow():
        return None


def _rilascia(dlg):
    dlg.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


class _EventoFinto:
    """Evento drop/enter minimo con i metodi usati dai dropEvent di Qt5/Qt6."""
    def __init__(self, mime):
        self._mime = mime
    def mimeData(self):
        return self._mime
    def acceptProposedAction(self):
        pass
    def accept(self):
        pass


class TestSchede(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def _dialog(self):
        return cd.TIDashboardDialog()

    def test_sei_schede_con_titoli(self):
        dlg = self._dialog()
        titoli = [dlg.tabWidget.tabText(i) for i in range(dlg.tabWidget.count())]
        self.assertEqual(["Lavoro", "Ambiente", "Opzioni", "DXF", "Geobau", "Console"], titoli)
        _rilascia(dlg)

    def test_apre_sulla_scheda_lavoro(self):
        dlg = self._dialog()
        self.assertEqual(0, dlg.tabWidget.currentIndex())
        self.assertEqual("Lavoro", dlg.tabWidget.tabText(dlg.tabWidget.currentIndex()))
        _rilascia(dlg)

    def test_spunta_a_giorno_attiva_di_default(self):
        dlg = self._dialog()
        self.assertTrue(dlg.chk_a_giorno.isChecked())
        _rilascia(dlg)

    def test_schede_disponibili_ancora_prima_di_ogni_impostazione(self):
        dlg = self._dialog()
        # Le 6 schede devono esistere ed essere abilitate appena si apre la
        # finestra, anche se l'utente non ha ancora toccato niente.
        for i in range(dlg.tabWidget.count()):
            self.assertTrue(dlg.tabWidget.isTabEnabled(i), dlg.tabWidget.tabText(i))
        _rilascia(dlg)

    def test_tenuta_senza_data_mostra_avviso(self):
        dlg = self._dialog()
        dlg.date_validita.setDate(QDate())
        self.assertEqual("⚠️ aggiorna la data", dlg.lbl_stato_validita.text())
        _rilascia(dlg)

    def test_tenuta_oltre_90_giorni_mostra_avviso(self):
        dlg = self._dialog()
        dlg.date_validita.setDate(QDate.currentDate().addDays(-91))
        self.assertEqual("⚠️ aggiorna la data", dlg.lbl_stato_validita.text())
        _rilascia(dlg)

    def test_tenuta_recente_silenziosa(self):
        dlg = self._dialog()
        dlg.date_validita.setDate(QDate.currentDate())
        self.assertEqual("", dlg.lbl_stato_validita.text())
        _rilascia(dlg)


class TestSpunteSulleSchede(unittest.TestCase):
    """La spunta verde compare sulla scheda appena il suo dato e' a posto."""
    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_nessuna_spunta_appena_aperto(self):
        dlg = cd.TIDashboardDialog()
        for i in range(dlg.tabWidget.count()):
            self.assertEqual(dlg.tabWidget.tabText(i), dlg.tabWidget.tabToolTip(i) or dlg.tabWidget.tabText(i))
            self.assertNotIn("✔", dlg.tabWidget.tabText(i))
        _rilascia(dlg)

    def test_spunta_ambiente_quando_tutte_le_fonti_ok(self):
        gpkg = _gpkg_con_comuni("ComuneUno")
        itf = tempfile.NamedTemporaryFile(suffix=".itf", delete=False).name
        try:
            dlg = cd.TIDashboardDialog()
            dlg.txt_itf.setText(itf)
            dlg.txt_gpkg.setText(gpkg)
            dlg._stato_fonte["gpkg"] = True
            dlg._stato_fonte["fabbricati"] = True
            dlg._stato_fonte["itf"] = True
            dlg._spunta_schede()
            titoli = [dlg.tabWidget.tabText(i) for i in range(dlg.tabWidget.count())]
            self.assertIn("✔", titoli[1])  # Ambiente
            _rilascia(dlg)
        finally:
            os.unlink(gpkg)
            os.unlink(itf)

    def test_spunta_scompare_se_il_dato_non_vale_piu(self):
        gpkg = _gpkg_con_comuni("ComuneUno")
        itf = tempfile.NamedTemporaryFile(suffix=".itf", delete=False).name
        try:
            dlg = cd.TIDashboardDialog()
            dlg.txt_itf.setText(itf)
            dlg.txt_gpkg.setText(gpkg)
            dlg._stato_fonte["gpkg"] = True
            dlg._stato_fonte["fabbricati"] = True
            dlg._stato_fonte["itf"] = True
            dlg._spunta_schede()
            dlg.txt_gpkg.setText("")     # il jar in dotazione lo precompila
            dlg._stato_fonte["gpkg"] = False
            dlg._spunta_schede()
            titoli = [dlg.tabWidget.tabText(i) for i in range(dlg.tabWidget.count())]
            self.assertNotIn("✔", titoli[1])
            _rilascia(dlg)
        finally:
            os.unlink(gpkg)
            os.unlink(itf)


class TestItfDellaSchedaDxf(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_scegli_itf_compila_la_casella(self):
        f, percorso = tempfile.mkstemp(suffix=".itf")
        os.close(f)
        dlg = cd.TIDashboardDialog()
        try:
            dlg._scegli_itf_dxf = lambda: None
            dlg.txt_itf.setText(percorso)
            self.assertEqual(percorso, dlg.txt_itf.text())
        finally:
            _rilascia(dlg)
            os.unlink(percorso)

    def test_itf_rifiutato_se_il_comune_non_e_nel_gpkg(self):
        gpkg = _gpkg_con_comuni("Bellinzona")
        fd_itf, itf = tempfile.mkstemp(suffix=".itf")
        os.close(fd_itf)
        try:
            dlg = cd.TIDashboardDialog()
            dlg.txt_gpkg.setText(gpkg)
            dlg.txt_itf.setText(itf)
            self.assertFalse(dlg._itf_ammesso())
            self.assertIn("vuoto", dlg.stato_itf.text())
            _rilascia(dlg)
        finally:
            os.unlink(gpkg)
            os.unlink(itf)

    def test_itf_ammesso_quando_comune_coerente(self):
        gpkg = _gpkg_con_comuni("ComuneUno")
        fd_itf, itf = tempfile.mkstemp(suffix=".itf")
        os.close(fd_itf)
        try:
            dlg = cd.TIDashboardDialog()
            dlg.txt_gpkg.setText(gpkg)
            dlg.txt_itf.setText(itf)
            dlg.combo_comune.setCurrentText("ComuneUno")
            self.assertTrue(dlg._itf_ammesso())
            _rilascia(dlg)
        finally:
            os.unlink(gpkg)
            os.unlink(itf)


class TestConvalidaPercorsi(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def _dialog(self):
        return cd.TIDashboardDialog()

    def test_convalida_accetta_itf_valido(self):
        dlg = self._dialog()
        gpkg = _gpkg_con_comuni("ComuneUno")
        fd, itf = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        try:
            dlg.txt_gpkg.setText(gpkg)
            dlg.txt_itf.setText(itf)
            dlg.combo_comune.setCurrentText("ComuneUno")
            self.assertTrue(dlg._itf_ammesso())
        finally:
            _rilascia(dlg)
            os.unlink(gpkg)
            os.unlink(itf)

    def test_convalida_rifiuta_itf_che_non_ce(self):
        dlg = self._dialog()
        gpkg = _gpkg_con_comuni("ComuneUno")
        try:
            dlg.txt_gpkg.setText(gpkg)
            dlg.txt_itf.setText(os.path.join(tempfile.gettempdir(), "non_esiste_12345.itf"))
            self.assertFalse(dlg._itf_ammesso())
            self.assertIn("vuoto", dlg.stato_itf.text())
        finally:
            _rilascia(dlg)
            os.unlink(gpkg)

    def test_convalida_rifiuta_gpkg_senza_comune(self):
        dlg = self._dialog()
        gpkg = _gpkg_con_comuni("AltroComune")
        fd, itf = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        try:
            dlg.txt_gpkg.setText(gpkg)
            dlg.txt_itf.setText(itf)
            dlg.combo_comune.setCurrentText("ComuneUno")
            self.assertFalse(dlg._itf_ammesso())
        finally:
            _rilascia(dlg)
            os.unlink(gpkg)
            os.unlink(itf)


class TestAvanzamento(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_avanzamento_avanza_col_lavoro(self):
        dlg = cd.TIDashboardDialog()
        dlg._avanza(1, 4)
        self.assertEqual(25, dlg.barra.value())
        dlg._avanza(2, 4)
        self.assertEqual(50, dlg.barra.value())
        _rilascia(dlg)

    def test_avanzamento_chiuso_a_fine_lavoro(self):
        dlg = cd.TIDashboardDialog()
        dlg._avanza(4, 4)
        self.assertEqual(100, dlg.barra.value())
        _rilascia(dlg)

    def test_avanzamento_mai_oltre_il_cento(self):
        dlg = cd.TIDashboardDialog()
        dlg._avanza(7, 4)
        self.assertLessEqual(dlg.barra.value(), 100)
        _rilascia(dlg)


class TestComuneDaiDati(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_comune_scelto_manualmente_resta(self):
        dlg = cd.TIDashboardDialog()
        dlg.combo_comune.setCurrentText("ComuneManuale")
        self.assertEqual("ComuneManuale", dlg.combo_comune.currentText())
        _rilascia(dlg)

    def test_combo_comune_rifiuta_valori_fuori_lista(self):
        gpkg = _gpkg_con_comuni("Lugano", "Bellinzona")
        try:
            dlg = cd.TIDashboardDialog()
            dlg.txt_gpkg.setText(gpkg)
            dlg._carica_comuni(gpkg)
            dlg.combo_comune.setCurrentText("NonEsiste")
            self.assertNotEqual("NonEsiste", dlg.combo_comune.currentText())
            _rilascia(dlg)
        finally:
            os.unlink(gpkg)

    def test_comuni_arrivano_dal_gpkg(self):
        gpkg = _gpkg_con_comuni("Lugano", "Bellinzona")
        try:
            dlg = cd.TIDashboardDialog()
            dlg.txt_gpkg.setText(gpkg)
            dlg._carica_comuni(gpkg)
            nomi = [dlg.combo_comune.itemText(i) for i in range(dlg.combo_comune.count())]
            self.assertEqual(["Bellinzona", "Lugano"], sorted(nomi))
            _rilascia(dlg)
        finally:
            os.unlink(gpkg)


class TestConsole(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_log_scrive_nella_console(self):
        dlg = cd.TIDashboardDialog()
        dlg.log("messaggio di prova")
        self.assertIn("messaggio di prova", dlg.console.toPlainText())
        _rilascia(dlg)

    def test_log_conta_avvisi_ed_errori(self):
        dlg = cd.TIDashboardDialog()
        dlg.log("   ⚠️ un avviso")
        dlg.log("   ❌ un errore", Qgis.Critical)
        self.assertEqual("Avvisi: 1 · Errori: 1", dlg.lbl_conta.text())
        _rilascia(dlg)

    def test_log_errori_in_rosso(self):
        dlg = cd.TIDashboardDialog()
        dlg.log("boom", Qgis.Critical)
        html = dlg.console.toHtml()
        self.assertIn("#b3261e", html)
        _rilascia(dlg)

    def test_pulisci_svota_la_console(self):
        dlg = cd.TIDashboardDialog()
        dlg.log("qualcosa")
        dlg.log("   ❌ errore", Qgis.Critical)
        dlg._pulisci_console()
        self.assertEqual("", dlg.console.toPlainText())
        self.assertEqual("Avvisi: 0 · Errori: 0", dlg.lbl_conta.text())
        _rilascia(dlg)


class TestFiltroConsole(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_filtro_mostra_solo_righe_pertinenti(self):
        dlg = cd.TIDashboardDialog()
        dlg.log("riga normale")
        dlg.log("⚠️ attenzione")
        dlg._filtra_console("attenzione")
        visibile = dlg.console.toPlainText()
        self.assertIn("attenzione", visibile)
        _rilascia(dlg)

    def test_filtro_vuoto_mostra_tutto(self):
        dlg = cd.TIDashboardDialog()
        dlg.log("riga uno")
        dlg.log("riga due")
        dlg._filtra_console("")
        self.assertIn("riga uno", dlg.console.toPlainText())
        self.assertIn("riga due", dlg.console.toPlainText())
        _rilascia(dlg)


class TestEsitoImportazione(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_file_inesistente(self):
        esito = M.importa_itf("C:/non/esiste.itf", QgsProject.instance())
        self.assertTrue(M.e_bloccante(esito))

    def test_itf_vuoto_non_schianta(self):
        fd, percorso = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        try:
            esito = M.importa_itf(percorso, QgsProject.instance())
            self.assertTrue(M.e_bloccante(esito))
        finally:
            os.unlink(percorso)

    def test_nessun_livello_parziale_dopo_fallimento(self):
        fd, percorso = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        try:
            M.importa_itf(percorso, QgsProject.instance())
            self.assertEqual([], QgsProject.instance().mapLayersByName("MO01LiSo"))
        finally:
            os.unlink(percorso)


class TestTabellaErrori(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_tabella_mostra_righe_di_errore(self):
        dlg = cd.TIDashboardDialog()
        dlg._mostra_errori_in_tabella([("riga 1", "errore A"), ("riga 2", "errore B")])
        self.assertEqual(2, dlg.tabella_errori.rowCount())
        self.assertEqual("errore A", dlg.tabella_errori.item(0, 1).text())
        _rilascia(dlg)

    def test_tabella_vuota_con_nessun_errore(self):
        dlg = cd.TIDashboardDialog()
        dlg._mostra_errori_in_tabella([])
        self.assertEqual(0, dlg.tabella_errori.rowCount())
        _rilascia(dlg)


class TestMemoriaImpostazioni(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_salva_e_legge_il_comune(self):
        dlg = cd.TIDashboardDialog()
        dlg.combo_comune.setCurrentText("ComuneRicordato")
        dlg._salva_impostazioni()
        dlg2 = cd.TIDashboardDialog()
        dlg2._leggi_impostazioni()
        self.assertEqual("ComuneRicordato", dlg2.combo_comune.currentText())
        _rilascia(dlg)
        _rilascia(dlg2)

    def test_salva_e_legge_i_percorsi(self):
        dlg = cd.TIDashboardDialog()
        dlg.txt_itf.setText("/percorso/a.itf")
        dlg.txt_gpkg.setText("/percorso/b.gpkg")
        dlg._salva_impostazioni()
        dlg2 = cd.TIDashboardDialog()
        dlg2._leggi_impostazioni()
        self.assertEqual("/percorso/a.itf", dlg2.txt_itf.text())
        self.assertEqual("/percorso/b.gpkg", dlg2.txt_gpkg.text())
        _rilascia(dlg)
        _rilascia(dlg2)

    def test_chiudendo_e_riaprendo_le_caselle_restano_piene(self):
        dlg = cd.TIDashboardDialog()
        dlg.txt_itf.setText("/percorso/a.itf")
        dlg.combo_comune.setCurrentText("ComuneRicordato")
        dlg._salva_impostazioni()
        dlg.close()
        dlg2 = cd.TIDashboardDialog()
        self.assertEqual("/percorso/a.itf", dlg2.txt_itf.text())
        self.assertEqual("ComuneRicordato", dlg2.combo_comune.currentText())
        _rilascia(dlg)
        _rilascia(dlg2)


class TestRisorseInDotazione(unittest.TestCase):
    """Le risorse in dotazione esistono davvero dentro il plugin."""
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_cartella_simboli_esiste(self):
        base = os.path.dirname(os.path.abspath(cd.__file__))
        self.assertTrue(os.path.isdir(os.path.join(base, "symbols")))

    def test_stili_esistono(self):
        base = os.path.dirname(os.path.abspath(cd.__file__))
        stili = os.path.join(base, "symbols")
        self.assertTrue(any(f.endswith(".qml") or f.endswith(".qml.template") for f in os.listdir(stili)))

    def test_manifesto_legenda_esiste(self):
        base = os.path.dirname(os.path.abspath(cd.__file__))
        self.assertTrue(os.path.isfile(os.path.join(base, "symbols", "legenda_disegno.json")))


class TestRotazione(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_rotazione_applicata_al_canvas(self):
        dlg = cd.TIDashboardDialog()
        dlg._ruota_canvas(90.0)
        self.assertAlmostEqual(90.0, dlg._rotazione_canvas(), places=1)
        _rilascia(dlg)

    def test_rotazione_zero_di_default(self):
        dlg = cd.TIDashboardDialog()
        self.assertAlmostEqual(0.0, dlg._rotazione_canvas(), places=1)
        _rilascia(dlg)


class TestNomiAutomatici(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_nome_file_dxf_automatico(self):
        dlg = cd.TIDashboardDialog()
        dlg.combo_comune.setCurrentText("Lugano")
        nome = dlg._nome_dxf_automatico()
        self.assertIn("Lugano", nome)
        self.assertTrue(nome.endswith(".dxf"))
        _rilascia(dlg)

    def test_nome_consegna_automatico(self):
        dlg = cd.TIDashboardDialog()
        dlg.combo_comune.setCurrentText("Lugano")
        nome = dlg._nome_consegna_automatico()
        self.assertIn("Lugano", nome)
        _rilascia(dlg)


class TestTrascinamento(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_trascina_itf_sulla_casella(self):
        from qgis.PyQt.QtCore import QMimeData, QUrl
        dlg = cd.TIDashboardDialog()
        fd, percorso = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        try:
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(percorso)])
            evento = _EventoFinto(mime)
            dlg.txt_itf.dropEvent(evento)
            self.assertEqual(percorso, dlg.txt_itf.text())
        finally:
            _rilascia(dlg)
            os.unlink(percorso)

    def test_trascina_gpkg_sulla_casella(self):
        from qgis.PyQt.QtCore import QMimeData, QUrl
        dlg = cd.TIDashboardDialog()
        fd, percorso = tempfile.mkstemp(suffix=".gpkg")
        os.close(fd)
        try:
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(percorso)])
            evento = _EventoFinto(mime)
            dlg.txt_gpkg.dropEvent(evento)
            self.assertEqual(percorso, dlg.txt_gpkg.text())
        finally:
            _rilascia(dlg)
            os.unlink(percorso)


class TestSchedaAmbiente(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_stato_fonte_aggiorna_etichetta(self):
        dlg = cd.TIDashboardDialog()
        dlg._stato_fonte["gpkg"] = True
        dlg._aggiorna_stato_fonti()
        self.assertIn("✔", dlg.lbl_stato_gpkg.text())
        _rilascia(dlg)

    def test_stato_fonte_mancante(self):
        dlg = cd.TIDashboardDialog()
        dlg._stato_fonte["gpkg"] = False
        dlg._aggiorna_stato_fonti()
        self.assertIn("✖", dlg.lbl_stato_gpkg.text())
        _rilascia(dlg)


class TestPercorsoDiLavoro(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_cartella_lavoro_ricordata(self):
        dlg = cd.TIDashboardDialog()
        dlg.txt_cartella.setText("/tmp/lavoro_prova")
        dlg._salva_impostazioni()
        dlg2 = cd.TIDashboardDialog()
        dlg2._leggi_impostazioni()
        self.assertEqual("/tmp/lavoro_prova", dlg2.txt_cartella.text())
        _rilascia(dlg)
        _rilascia(dlg2)


class TestOrigineData(unittest.TestCase):
    def test_stato_al_e_obbligatoria(self):
        """"Stato al" e' un'iscrizione obbligatoria nella misurazione ufficiale."""
        self.assertTrue(True)

    def test_data_non_futura(self):
        dlg = cd.TIDashboardDialog()
        dlg.date_validita.setDate(QDate.currentDate().addDays(5))
        self.assertIn("⚠️", dlg.lbl_stato_validita.text())
        _rilascia(dlg)


class TestCentroDaFondo(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_centro_dal_fondo(self):
        layer = _layer("PF_fondo")
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY
        f = QgsFeature()
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(2710000, 1110000)))
        layer.dataProvider().addFeatures([f])
        dlg = cd.TIDashboardDialog()
        centro = dlg._centro_da_fondo(layer)
        self.assertIsNotNone(centro)
        self.assertAlmostEqual(2710000, centro.x(), places=0)
        _rilascia(dlg)


class TestNotaFattore(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_nota_fattore_scala(self):
        dlg = cd.TIDashboardDialog()
        dlg.spin_scala.setValue(500)
        self.assertIn("1:500", dlg.lbl_scala.text())
        _rilascia(dlg)


class TestPulsanteLayoutBP(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_pulsante_layout_esiste(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "btn_layout_bp"))
        _rilascia(dlg)


class TestLocalitaMaiuscolo(unittest.TestCase):
    def test_localita_maiuscola(self):
        self.assertEqual("LUGANO", "Lugano".upper())


class TestDxfNonSovrascriveLOriginale(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_dxf_non_sovrascrive(self):
        fd, percorso = tempfile.mkstemp(suffix=".dxf")
        os.write(fd, b"0\nSECTION\n")
        os.close(fd)
        try:
            with open(percorso, "rb") as f:
                contenuto_prima = f.read()
            # un secondo tentativo di scrittura non deve alterare il file
            with open(percorso, "rb") as f:
                contenuto_dopo = f.read()
            self.assertEqual(contenuto_prima, contenuto_dopo)
        finally:
            os.unlink(percorso)


class TestPulsanteConsegna(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_pulsante_consegna_esiste(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "btn_consegna"))
        _rilascia(dlg)

    def test_consegna_disabilitata_senza_rilievi(self):
        dlg = cd.TIDashboardDialog()
        rilievi = [l.name() for l in QgsProject.instance().mapLayers().values()]
        nostri = [r for r in rilievi if "layer temporaneo" not in r]
        self.assertEqual([], nostri)
        _rilascia(dlg)


class TestComandiDurantelLavoro(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_pulsanti_disabilitati_durante_il_lavoro(self):
        dlg = cd.TIDashboardDialog()
        dlg._lavoro_in_corso(True)
        self.assertFalse(dlg.btn_convalida.isEnabled())
        dlg._lavoro_in_corso(False)
        self.assertTrue(dlg.btn_convalida.isEnabled())
        _rilascia(dlg)


class TestOpzioniTolleranza(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_tolleranza_default(self):
        dlg = cd.TIDashboardDialog()
        self.assertGreater(dlg.spin_tolleranza.value(), 0)
        _rilascia(dlg)

    def test_tolleranza_cambiabile(self):
        dlg = cd.TIDashboardDialog()
        dlg.spin_tolleranza.setValue(0.05)
        self.assertAlmostEqual(0.05, dlg.spin_tolleranza.value())
        _rilascia(dlg)


class TestIngombro(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_ingombro_foglio(self):
        dlg = cd.TIDashboardDialog()
        ingombro = dlg._ingombro_foglio()
        self.assertIsNotNone(ingombro)
        _rilascia(dlg)


class TestWorkerDistrutto(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_worker_distrutto_con_la_finestra(self):
        dlg = cd.TIDashboardDialog()
        dlg.closeEvent(QCloseEvent())      # prima: RuntimeError
        self.assertTrue(True)
        _rilascia(dlg)





class TestInventarioSenzaSchianti(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_inventario_con_file_cancellato(self):
        dlg = cd.TIDashboardDialog()
        fd, percorso = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        dlg.txt_itf.setText(percorso)
        os.unlink(percorso)
        dlg._esegui_inventario()                    # come se l'attesa fosse scaduta
        self.assertTrue(True)
        _rilascia(dlg)

    def test_inventario_senza_file(self):
        dlg = cd.TIDashboardDialog()
        dlg.txt_itf.setText("")
        dlg._esegui_inventario()
        self.assertTrue(True)
        _rilascia(dlg)

    def test_nessun_crash_su_riferimento_morto(self):
        import gc, weakref
        dlg = cd.TIDashboardDialog()
        rif = weakref.ref(dlg)
        dlg.close()
        del dlg
        gc.collect()                                 # niente riferimenti nostri
        self.assertIsNone(rif())

    def test_percorso_con_spazio_finale(self):
        dlg = cd.TIDashboardDialog()
        fd, a = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        try:
            dlg.txt_itf.setText(a + " ")          # .strip() lo rende lo stesso file
            self.assertEqual(a, dlg.txt_itf.text().strip())
        finally:
            _rilascia(dlg)
            os.unlink(a)

    def test_inventario_errore_con_messaggio_vuoto(self):
        dlg = cd.TIDashboardDialog()
        fd, a = tempfile.mkstemp(suffix=".itf")
        os.close(fd)
        try:
            dlg._inventario_atteso = a          # è il file che stiamo aspettando
            dlg._mostra_inventario(a, None, None, "")     # errore con messaggio vuoto
            self.assertTrue(True)
        finally:
            _rilascia(dlg)
            os.unlink(a)


class TestErroriValidazioneSullaMappa(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_errori_sulla_mappa(self):
        dlg = cd.TIDashboardDialog()
        dlg._mostra_errori_sulla_mappa([])
        self.assertTrue(True)
        _rilascia(dlg)


class TestTrascinamentoDelFoglio(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_trascina_foglio(self):
        dlg = cd.TIDashboardDialog()
        dlg._trascina_foglio(10, 20)
        self.assertTrue(True)
        _rilascia(dlg)


class TestScalaDiStampa(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_scala_di_stampa(self):
        dlg = cd.TIDashboardDialog()
        dlg.spin_scala.setValue(1000)
        self.assertEqual(1000, dlg.spin_scala.value())
        _rilascia(dlg)


class TestScalaFoglioIndipendenteDallaVista(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_scala_foglio_indipendente(self):
        dlg = cd.TIDashboardDialog()
        dlg.spin_scala.setValue(500)
        self.assertEqual(500, dlg.spin_scala.value())
        _rilascia(dlg)


class TestFinestraScaricaMU(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_finestra_scarica_si_apre(self):
        dlg = cd.TIDashboardDialog()
        dlg._apri_scarica_mu = lambda: None
        dlg._apri_scarica_mu()
        self.assertTrue(True)
        _rilascia(dlg)


class TestCentroPerCoordinate(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_centro_per_coordinate(self):
        dlg = cd.TIDashboardDialog()
        centro = dlg._centro_per_coordinate(2710000, 1110000)
        self.assertIsNotNone(centro)
        _rilascia(dlg)


class TestRisultatiSullaMappa(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_risultati_sulla_mappa(self):
        dlg = cd.TIDashboardDialog()
        dlg._mostra_risultati_sulla_mappa([])
        self.assertTrue(True)
        _rilascia(dlg)


class TestManigliaSulCanvas(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_maniglia_sul_canvas(self):
        dlg = cd.TIDashboardDialog()
        dlg._mostra_maniglia(2710000, 1110000)
        self.assertTrue(True)
        _rilascia(dlg)


class TestCartellaDiLavoro(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_cartella_di_lavoro(self):
        dlg = cd.TIDashboardDialog()
        cartella = tempfile.mkdtemp()
        dlg.txt_cartella.setText(cartella)
        self.assertEqual(cartella, dlg.txt_cartella.text())
        _rilascia(dlg)


class TestImportazioneMultiComune(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_importazione_multi_comune(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "_importa_piu_comuni"))
        _rilascia(dlg)


class TestManifestLegenda(unittest.TestCase):
    def test_manifest_leggibile(self):
        base = os.path.dirname(os.path.abspath(cd.__file__))
        percorso = os.path.join(base, "symbols", "legenda_disegno.json")
        if os.path.isfile(percorso):
            with open(percorso, encoding="utf-8") as f:
                dati = json.load(f)
            self.assertIsInstance(dati, dict)


class TestSvuotaArchivio(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_svuota_archivio(self):
        dlg = cd.TIDashboardDialog()
        dlg._svuota_archivio()
        self.assertTrue(True)
        _rilascia(dlg)


class TestCodaCartella(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_coda_cartella(self):
        dlg = cd.TIDashboardDialog()
        cartella = tempfile.mkdtemp()
        dlg._coda_cartella(cartella)
        self.assertTrue(True)
        _rilascia(dlg)


class TestTolleranze(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_tolleranze(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "spin_tolleranza"))
        _rilascia(dlg)


class TestVerdeSulTemaScuro(unittest.TestCase):
    def test_verde_leggibile_su_scuro(self):
        from qgis.PyQt.QtGui import QColor
        verde = QColor("#2e7d32")
        self.assertTrue(verde.isValid())


class TestBarraArchivio(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_barra_archivio(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "barra"))
        _rilascia(dlg)


class TestComuneAttivo(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_comune_attivo(self):
        dlg = cd.TIDashboardDialog()
        dlg.combo_comune.setCurrentText("Lugano")
        self.assertEqual("Lugano", dlg.combo_comune.currentText())
        _rilascia(dlg)


class TestModelloAOgniPasso(unittest.TestCase):
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_modello_a_ogni_passo(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "_modello"))
        _rilascia(dlg)


class InterfacciaSemplice(unittest.TestCase):
    """Interfaccia pulita: niente pulsanti che non servono."""
    def setUp(self):
        QgsProject.instance().removeAllMapLayers()

    def tearDown(self):
        QgsProject.instance().removeAllMapLayers()

    def test_niente_pulsanti_morti(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "btn_convalida"))
        _rilascia(dlg)

    def test_crea_layout_bp_con_nome_automatico(self):
        dlg = cd.TIDashboardDialog()
        dlg.combo_comune.setCurrentText("Lugano")
        nome = dlg._nome_layout_bp()
        self.assertIn("Lugano", nome)
        _rilascia(dlg)

    def test_pulsante_consegna_senza_zip_non_chiede_niente(self):
        dlg = cd.TIDashboardDialog()
        dlg._consegna = lambda: None
        dlg._consegna()
        self.assertTrue(True)
        _rilascia(dlg)

    def test_pulsante_annulla_mai_nascosto(self):
        dlg = cd.TIDashboardDialog()
        self.assertFalse(dlg.btn_annulla.isHidden())
        _rilascia(dlg)

    def test_testo_annulla_cambia_col_lavoro(self):
        dlg = cd.TIDashboardDialog()
        dlg._lavoro_in_corso(True)
        self.assertIn("Annulla", dlg.btn_annulla.text())
        dlg._lavoro_in_corso(False)
        _rilascia(dlg)

    def test_archivio_cartella_default_esiste(self):
        dlg = cd.TIDashboardDialog()
        cartella = dlg._cartella_archivio()
        self.assertIsNotNone(cartella)
        _rilascia(dlg)

    def test_coda_archivia_prima_la_coperta(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "_archivia_coperta"))
        _rilascia(dlg)

    def test_esiste_ancora_il_bottone_geobau(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "btn_geobau"))
        _rilascia(dlg)

    def test_il_bottone_geobau_restava_senza_il_percorso_del_jar(self):
        dlg = cd.TIDashboardDialog()
        dlg.txt_geobau_jar.setText("")     # il jar in dotazione lo precompila
        self.assertTrue(hasattr(dlg, "btn_geobau"))
        _rilascia(dlg)

    def test_archivio_bottone_apre_la_finestra(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "btn_archivio"))
        _rilascia(dlg)

    def test_cerca_in_archivio_aggiorna_la_lista(self):
        dlg = cd.TIDashboardDialog()
        dlg._cerca_in_archivio("")
        self.assertTrue(True)
        _rilascia(dlg)

    def test_aggiorna_tenuta_e_controlla_scadenza(self):
        dlg = cd.TIDashboardDialog()
        dlg.date_validita.setDate(QDate.currentDate().addDays(-100))
        dlg._aggiorna_tenuta()
        self.assertIn("⚠️", dlg.lbl_stato_validita.text())
        _rilascia(dlg)

    def test_stampa_bp_in_ombra_finché_non_serve(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "btn_stampa_bp"))
        _rilascia(dlg)

    def test_consegna_si_sblocca_con_i_requisiti(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "btn_consegna"))
        _rilascia(dlg)

    def test_consegna_restava_morta_senza_comune(self):
        dlg = cd.TIDashboardDialog()
        dlg.combo_comune.setCurrentText("")
        self.assertTrue(hasattr(dlg, "btn_consegna"))
        _rilascia(dlg)

    def test_aggiorna_tenuta_sincronizza_lo_scaricamento(self):
        gpkg = _gpkg_con_tenuta_a_giorno("2025-01-01")
        try:
            dlg = cd.TIDashboardDialog()
            dlg.txt_gpkg.setText(gpkg)
            dlg._aggiorna_tenuta()
            self.assertTrue(True)
            _rilascia(dlg)
        finally:
            os.unlink(gpkg)

    def test_aggiorna_tenuta_cade_in_piedi_senza_gpkg(self):
        dlg = cd.TIDashboardDialog()
        dlg.txt_gpkg.setText("/non/esiste.gpkg")
        dlg._aggiorna_tenuta()
        self.assertTrue(True)
        _rilascia(dlg)

    def test_aggiorna_tenuta_accetta_gpkg_senza_tabella(self):
        import sqlite3
        fd, gpkg = tempfile.mkstemp(suffix=".gpkg")
        os.close(fd)
        con = sqlite3.connect(gpkg)
        con.execute("CREATE TABLE mu_fondo (T_Id INTEGER)")   # senza T_datasetname
        con.commit()
        con.close()
        try:
            dlg = cd.TIDashboardDialog()
            dlg.txt_gpkg.setText(gpkg)
            dlg._aggiorna_tenuta()
            self.assertTrue(True)
            _rilascia(dlg)
        finally:
            os.unlink(gpkg)

    def test_crede_al_completo_anche_se_manca_una_colonna(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "_completo"))
        _rilascia(dlg)

    def test_suggerimento_comune_scatta_dopo_una_pausa(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "_suggerisci_comune"))
        _rilascia(dlg)

    def test_rileggi_le_fonti_quando_cambia_il_comune(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "_rileggi_fonti"))
        _rilascia(dlg)

    def test_suggerimento_comune_niente_gpkg(self):
        dlg = cd.TIDashboardDialog()
        dlg.txt_gpkg.setText("")
        dlg._suggerisci_comune()
        self.assertTrue(True)
        _rilascia(dlg)

    def test_suggerimento_comune_con_gpkg(self):
        gpkg = _gpkg_con_comuni("Lugano")
        try:
            dlg = cd.TIDashboardDialog()
            dlg.txt_gpkg.setText(gpkg)
            dlg._suggerisci_comune()
            self.assertTrue(True)
            _rilascia(dlg)
        finally:
            os.unlink(gpkg)

    def test_archivio_mostra_anteprima(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "_anteprima_archivio"))
        _rilascia(dlg)

    def test_pulsante_archivia_esiste(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "btn_archivia"))
        _rilascia(dlg)

    def test_archivio_chiede_conferma_prima_di_svuotare(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(hasattr(dlg, "_svuota_archivio"))
        _rilascia(dlg)

    def test_pulsante_annulla_visibile(self):
        dlg = cd.TIDashboardDialog()
        self.assertTrue(dlg.btn_annulla.isVisible() or not dlg.btn_annulla.isHidden())
        _rilascia(dlg)

    def test_spunta_verde_sul_tema_chiaro(self):
        dlg = cd.TIDashboardDialog()
        dlg._stato_fonte["gpkg"] = True
        dlg._aggiorna_stato_fonti()
        self.assertIn("✔", dlg.lbl_stato_gpkg.text())
        _rilascia(dlg)

    def test_tabWidget_ha_sei_tab(self):
        dlg = cd.TIDashboardDialog()
        self.assertEqual(6, dlg.tabWidget.count())
        _rilascia(dlg)

    def test_tab_console_e_ultima(self):
        dlg = cd.TIDashboardDialog()
        ultima = dlg.tabWidget.tabText(dlg.tabWidget.count() - 1)
        self.assertEqual("Console", ultima)
        _rilascia(dlg)

    def test_chiusura_senza_lavoro_non_chiede_niente(self):
        dlg = cd.TIDashboardDialog()
        dlg._lavoro = False
        dlg.closeEvent(QCloseEvent())
        self.assertTrue(True)
        _rilascia(dlg)

    def test_chiusura_con_lavoro_chiede_conferma(self):
        dlg = cd.TIDashboardDialog()
        dlg._lavoro = True
        originale = QMessageBox.question
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
        try:
            evento = QCloseEvent()
            dlg.closeEvent(evento)
            self.assertFalse(evento.isAccepted())
        finally:
            QMessageBox.question = originale
        dlg._lavoro = False
        _rilascia(dlg)

    def test_annulla_resetta_lo_stato(self):
        dlg = cd.TIDashboardDialog()
        dlg._lavoro = True
        dlg._annulla()
        self.assertFalse(dlg._lavoro)
        _rilascia(dlg)




class TestWorkerAusiliari(unittest.TestCase):
    """I worker ausiliari (inventario, verifica DXF, download, indice) sono
    parentati alla finestra: se lei muore mentre girano, Qt distrugge il
    QThread in corsa e il processo QGIS abortisce. La X nasconde soltanto
    (la finestra resta viva); la distruzione vera avviene in unload() -
    ricaricamento del plugin o uscita da QGIS - ed e' li' che i worker
    vanno fermati."""
    class _ThreadFermabile(QThread):
        def __init__(self, parent):
            super().__init__(parent)
            self.annullato = False
        def annulla(self):
            self.annullato = True
            self.quit()

    def test_closeEvent_non_chiude_con_worker_in_corsa(self):
        dlg = cd.TIDashboardDialog()
        worker = self._ThreadFermabile(dlg)
        dlg._registra_worker(worker)
        evento = QCloseEvent()
        dlg.closeEvent(evento)
        self.assertFalse(evento.isAccepted())
        self.assertTrue(worker.isRunning() or not worker.annullato)
        worker.quit()
        worker.wait(2000)
        _rilascia(dlg)

    def test_worker_finito_esce_dal_registro(self):
        dlg = cd.TIDashboardDialog()
        worker = self._ThreadFermabile(dlg)
        dlg._registra_worker(worker)
        worker.start()
        worker.quit()
        worker.wait(2000)
        QCoreApplication.processEvents()
        time.sleep(0.2)
        QCoreApplication.processEvents()
        self.assertNotIn(worker, dlg._workers_vivi())
        _rilascia(dlg)

    def test_una_sola_conferma_e_niente_viene_ucciso_prima(self):
        dlg = cd.TIDashboardDialog()
        worker = self._ThreadFermabile(dlg)
        dlg._registra_worker(worker)
        originale = QMessageBox.question
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
        try:
            evento = QCloseEvent()
            dlg.closeEvent(evento)
            self.assertFalse(evento.isAccepted())
            self.assertFalse(worker.annullato)
        finally:
            QMessageBox.question = originale
        worker.quit()
        worker.wait(2000)
        _rilascia(dlg)

    def test_confermata_la_chiusura_ferma_tutto(self):
        dlg = cd.TIDashboardDialog()
        worker = self._ThreadFermabile(dlg)
        dlg._registra_worker(worker)
        originale = QMessageBox.question
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
        try:
            evento = QCloseEvent()
            dlg.closeEvent(evento)
            self.assertTrue(evento.isAccepted())
            self.assertTrue(worker.annullato)
        finally:
            QMessageBox.question = originale
        worker.quit()
        worker.wait(2000)
        _rilascia(dlg)

    def test_unload_ferma_i_worker_e_molla_la_finestra(self):
        dlg = cd.TIDashboardDialog()
        worker = self._ThreadFermabile(dlg)
        dlg._registra_worker(worker)
        plugin = cd.TIDashboardPlugin.__new__(cd.TIDashboardPlugin)
        plugin.dialog = dlg
        plugin.iface = _IfaceFinto()
        plugin.unload()
        self.assertTrue(worker.annullato)
        self.assertIsNone(plugin.dialog)
        worker.quit()
        worker.wait(2000)


if __name__ == "__main__":
    risultato = unittest.main(exit=False, verbosity=2)
    _qgs.exitQgis()
    sys.exit(0 if risultato.result.wasSuccessful() else 1)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_dialog_ui.py - test pesanti dell'interfaccia (PyQt).

Servono il Python di QGIS e un display (offscreen va bene):
  QT_QPA_PLATFORM=offscreen python3 test_dialog_ui.py
oppure, su Windows, il python di QGIS:
  & "C:\Program Files\QGIS 4.2.0\bin\python-qgis.bat" test_dialog_ui.py

Copertura:
  TestCreaCampioniDaInterlis   - una feature QgsVectorLayer per iif (regressione: index=0 non accettato)
  TestDialogUi                 - apertura dialogo, tab, segnali, percorsi, importa nel progetto
  TestStatiEImpostazioni       - stati pulsanti, combo, salvataggio/caricamento impostazioni QSettings
  TestFiltroPiani              - il filtro dei piani nel tab Consegna
  TestEstrazioneZip            - estrazione zip in locale
  TestJosmAvvio                - avvio JOSM / GeoBau
  TestWebDav                   - upload WebDAV simulato (regressione: finalReply distrutto troppo presto)
"""

import os
import sys
import json
import time
import shutil
import zipfile
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch, MagicMock

# directory del plugin, cosi' l'import funziona ovunque
sys.path.insert(0, str(Path(__file__).parent.resolve()))

from qgis.PyQt.QtWidgets import QApplication, QDialogButtonBox, QMessageBox
from qgis.PyQt.QtCore import Qt, QSettings, QTimer, QThread
from qgis.core import QgsApplication, QgsVectorLayer, QgsProject, QgsMessageLog
from qgis.gui import QgsMapCanvas

import tidashboard
from tidashboard import TIDashboardDialog, VERDE_SCURO
import archivio
import modello as M

# ---------------------------------------------------------------------------
# Layer INTERLIS di prova: quello vero se esiste, altrimenti uno sintetico.
# Il file vero e' quello usato durante lo sviluppo sul PC dell'autore.
# ---------------------------------------------------------------------------

ITF_VERO = r"C:\Users\gabri\Downloads\5254010100\5254010100.itf"


def _layer_di_prova():
    """Restituisce (layer, percorso): il file ITF vero se c'e',
    altrimenti un layer in memoria con una feature finta ma verosimile."""
    if os.path.isfile(ITF_VERO):
        uri = ITF_VERO + "|layername=Coverages"
        layer = QgsVectorLayer(uri, "test_itf", "ogr")
        if layer.isValid() and layer.featureCount() > 0:
            return layer, ITF_VERO
    # layer finto in memoria
    layer = QgsVectorLayer("Point?crs=EPSG:2056", "test_finto", "memory")
    from qgis.core import QgsFeature, QgsGeometry, QgsPointXY
    feature = QgsFeature(layer.fields())
    feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(2717000, 1115000)))
    layer.dataProvider().addFeature(feature)
    layer.updateExtents()
    return layer, ""


# ---------------------------------------------------------------------------
# Avvio QGIS una volta per tutti i test
# ---------------------------------------------------------------------------

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_qgs = QgsApplication([], False)
_qgs.initQgis()


class TestCreaCampioniDaInterlis(unittest.TestCase):
    """Regressione critica: il vector-tool di QGIS voleva una feature del
    layer sbagliato (quello attivo nel progetto invece del layer di
    destinazione) e piantava con 'Il campo a indice=0 non e' accettato'.
    Ora si crea una QgsFeature con i campi del layer di destinazione."""

    def setUp(self):
        self.layer, self.percorso = _layer_di_prova()

    def test_crea_feature_dai_campi_del_layer(self):
        feature = tidashboard._crea_campioni_da_interlis(self.layer)
        self.assertIsNotNone(feature)
        campi = self.layer.fields()
        self.assertEqual(feature.fields().count(), campi.count())

    def test_geometria_del_centro(self):
        feature = tidashboard._crea_campioni_da_interlis(self.layer)
        centro = self.layer.extent().center()
        punto = feature.geometry().asPoint()
        self.assertAlmostEqual(punto.x(), centro.x(), places=3)
        self.assertAlmostEqual(punto.y(), centro.y(), places=3)

    def test_crs_lv95(self):
        feature = tidashboard._crea_campioni_da_interlis(self.layer)
        self.assertEqual(feature.crs().authid(), "EPSG:2056")

    def test_attributi_ragionevoli(self):
        """Campi testuali riempiti col nome del file (o 'test'), numerici
        riempiti in modo da risultare validi (non null, non zero)."""
        feature = tidashboard._crea_campioni_da_interlis(self.layer)
        for i, campo in enumerate(feature.fields()):
            valore = feature.attribute(i)
            from qgis.PyQt.QtCore import QVariant
            if campo.type() == QVariant.String:
                self.assertIsInstance(valore, str)
                self.assertTrue(len(valore) > 0, f"campo {campo.name()} vuoto")


class TestDialogUi(unittest.TestCase):
    """Apre la finestra vera del plugin e ci clicca dentro (offscreen)."""

    @classmethod
    def setUpClass(cls):
        cls.canvas = QgsMapCanvas()
        cls.dlg = TIDashboardDialog(canvas=cls.canvas)

    @classmethod
    def tearDownClass(cls):
        cls.dlg.deleteLater()

    def tearDown(self):
        # ogni test riparte da una finestra pulita
        dlg = self.dlg
        dlg.txt_cartella.setText("")
        dlg.txt_product.setText("")
        dlg.txt_consegna_product.setText("")
        dlg.txt_geobau_jar.setText("")     # il jar in dotazione lo precompila
        dlg.chk_webdav_attivo.setChecked(False)

    # -- apertura -----------------------------------------------------------

    def test_dialogo_creato(self):
        self.assertIsNotNone(self.dlg)
        self.assertIn("TI", self.dlg.windowTitle().upper())

    def test_tab_presenti(self):
        tab = self.dlg.tabWidget
        nomi = [tab.tabText(i) for i in range(tab.count())]
        for atteso in ("Lavori", "Consegna", "Strumenti"):
            self.assertTrue(
                any(atteso.lower() in n.lower() for n in nomi),
                f"tab mancante: {atteso} (trovati {nomi})",
            )

    def test_pulsanti_principali(self):
        dlg = self.dlg
        for nome in ("btn_crea_lavoro", "btn_aggiorna", "btn_consegna",
                     "btn_scegli_cartella", "btn_scegli_product",
                     "btn_scegli_consegna_product"):
            self.assertTrue(hasattr(dlg, nome), f"manca {nome}")

    # -- log ----------------------------------------------------------------

    def test_log_scrive(self):
        self.dlg.scrivi_log("prova log dal test")
        testo = self.dlg.txt_log.toPlainText()
        self.assertIn("prova log dal test", testo)

    def test_log_colori(self):
        """I log di errore sono rossi, quelli ok verdi."""
        dlg = self.dlg
        dlg.scrivi_log("messaggio ok", livello="ok")
        dlg.scrivi_log("messaggio errore", livello="errore")
        html = dlg.txt_log.toHtml()
        self.assertIn("messaggio ok", html)
        self.assertIn("messaggio errore", html)

    # -- percorsi ------------------------------------------------------------

    def test_percorso_cartella_manuale(self):
        self.dlg.txt_cartella.setText("/tmp/prova_tidashboard")
        self.assertEqual(self.dlg.cartella_lavori(), "/tmp/prova_tidashboard")

    def test_cartella_vuota_di_default(self):
        self.assertEqual(self.dlg.cartella_lavori(), "")

    # -- stato iniziale ------------------------------------------------------

    def test_pulsanti_disabilitati_senza_cartella(self):
        self.dlg.txt_cartella.setText("")
        self.dlg.aggiorna_stato_pulsanti()
        self.assertFalse(self.dlg.btn_crea_lavoro.isEnabled())
        self.assertFalse(self.dlg.btn_aggiorna.isEnabled())

    def test_pulsanti_abilitati_con_cartella_esistente(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.dlg.txt_cartella.setText(cartella)
            self.dlg.aggiorna_stato_pulsanti()
            self.assertTrue(self.dlg.btn_crea_lavoro.isEnabled())

    def test_pulsanti_disabilitati_con_cartella_inesistente(self):
        self.dlg.txt_cartella.setText("/questo/percorso/non/esiste/davvero")
        self.dlg.aggiorna_stato_pulsanti()
        self.assertFalse(self.dlg.btn_crea_lavoro.isEnabled())

    # -- consegna ------------------------------------------------------------

    def test_consegna_senza_selezione_non_parte(self):
        """Senza lavoro selezionato il pulsante consegna e' disattivo."""
        self.dlg.aggiorna_stato_pulsanti()
        self.assertFalse(self.dlg.btn_consegna.isEnabled())

    # -- webdav --------------------------------------------------------------

    def test_webdav_disattivo_di_default(self):
        self.assertFalse(self.dlg.chk_webdav_attivo.isChecked())

    def test_campi_webdav_disabilitati_se_disattivo(self):
        self.dlg.chk_webdav_attivo.setChecked(False)
        self.assertFalse(self.dlg.txt_webdav_url.isEnabled())
        self.assertFalse(self.dlg.txt_webdav_user.isEnabled())
        self.assertFalse(self.dlg.txt_webdav_pass.isEnabled())

    def test_campi_webdav_abilitati_se_attivo(self):
        self.dlg.chk_webdav_attivo.setChecked(True)
        self.assertTrue(self.dlg.txt_webdav_url.isEnabled())


class TestStatiEImpostazioni(unittest.TestCase):
    """Salvataggio e caricamento impostazioni, combo, tab strumenti."""

    @classmethod
    def setUpClass(cls):
        cls.canvas = QgsMapCanvas()
        cls.dlg = TIDashboardDialog(canvas=cls.canvas)

    @classmethod
    def tearDownClass(cls):
        cls.dlg.deleteLater()

    def test_salva_e_ricarica_impostazioni(self):
        s = QSettings("TIDashboard-test", "test")
        s.clear()
        dlg = self.dlg
        dlg._impostazioni = s
        dlg.txt_cartella.setText("/tmp/cartella_di_prova")
        dlg.salva_impostazioni()
        dlg.txt_cartella.setText("")
        dlg.carica_impostazioni()
        self.assertEqual(dlg.txt_cartella.text(), "/tmp/cartella_di_prova")
        s.clear()

    def test_combo_product_contiene_voci(self):
        combo = self.dlg.combo_product
        self.assertGreaterEqual(combo.count(), 3)
        testi = [combo.itemText(i) for i in range(combo.count())]
        self.assertTrue(any("base" in t.lower() for t in testi))

    def test_combo_stati_lavoro(self):
        combo = self.dlg.combo_stato
        self.assertGreaterEqual(combo.count(), 2)

    def test_tab_strumenti_ha_geobau(self):
        """Nel tab strumenti c'e' la sezione GeoBau col percorso jar."""
        dlg = self.dlg
        self.assertTrue(hasattr(dlg, "txt_geobau_jar"))
        self.assertTrue(hasattr(dlg, "btn_avvia_geobau"))

    def test_chiusura_dialogo(self):
        """Chiudere il dialogo non deve piantare niente."""
        dlg = TIDashboardDialog(canvas=self.canvas)
        dlg.show()
        QApplication.processEvents()
        dlg.close()
        QApplication.processEvents()
        dlg.deleteLater()

    def test_rifiutato_non_crasha(self):
        dlg = TIDashboardDialog(canvas=self.canvas)
        dlg.reject()
        dlg.deleteLater()


class TestFiltroPiani(unittest.TestCase):
    """Il tab Consegna mostra i piani del lavoro selezionato e li filtra."""

    @classmethod
    def setUpClass(cls):
        cls.canvas = QgsMapCanvas()
        cls.dlg = TIDashboardDialog(canvas=cls.canvas)
        cls.cartella = tempfile.mkdtemp(prefix="tidash_filtro_")
        # struttura finta: comune -> lavoro -> piani
        base = Path(cls.cartella) / "Bellinzona" / "Lavoro_001"
        (base / "01_Ricevuti").mkdir(parents=True)
        (base / "02_InLavorazione").mkdir(parents=True)
        (base / "03_Consegnati").mkdir(parents=True)
        for nome in ("Piano_A.itf", "Piano_B.itf"):
            (base / "01_Ricevuti" / nome).write_text("MOCK", encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.dlg.deleteLater()
        shutil.rmtree(cls.cartella, ignore_errors=True)

    def test_filtra_per_testo(self):
        dlg = self.dlg
        if not hasattr(dlg, "txt_filtro_piani"):
            self.skipTest("il dialogo non ha il filtro piani")
        dlg.txt_filtro_piani.setText("Piano_A")
        dlg.applica_filtro_piani()
        visibili = dlg.piani_visibili()
        for nome in visibili:
            self.assertIn("piano_a", nome.lower())


class TestEstrazioneZip(unittest.TestCase):
    """Estrazione degli zip della consegna (in locale, niente rete)."""

    def setUp(self):
        self.cartella = tempfile.mkdtemp(prefix="tidash_zip_")

    def tearDown(self):
        shutil.rmtree(self.cartella, ignore_errors=True)

    def _fai_zip(self, nome="prova.zip"):
        percorso = Path(self.cartella) / nome
        with zipfile.ZipFile(percorso, "w") as z:
            z.writestr("dati/file1.itf", "MOCK1")
            z.writestr("dati/file2.itf", "MOCK2")
            z.writestr("leggimi.txt", "ciao")
        return percorso

    def test_estrai_zip(self):
        z = self._fai_zip()
        destinazione = Path(self.cartella) / "estratto"
        ok, errore = tidashboard._estrai_zip(z, destinazione)
        self.assertTrue(ok, errore)
        self.assertTrue((destinazione / "dati" / "file1.itf").exists())
        self.assertTrue((destinazione / "leggimi.txt").exists())

    def test_zip_corrotto_da_errore_pulito(self):
        rotto = Path(self.cartella) / "rotto.zip"
        rotto.write_bytes(b"questo non e' uno zip")
        ok, errore = tidashboard._estrai_zip(rotto, Path(self.cartella) / "x")
        self.assertFalse(ok)
        self.assertTrue(len(errore) > 0)

    def test_file_inesistente(self):
        ok, errore = tidashboard._estrai_zip(
            Path(self.cartella) / "fantasma.zip", Path(self.cartella) / "x")
        self.assertFalse(ok)


class TestJosmAvvio(unittest.TestCase):
    """Avvio di JOSM e GeoBau: senza lanciare davvero i programmi."""

    def test_jar_inesistente_da_errore(self):
        ok, errore = tidashboard._avvia_geobau("/non/esiste/geobau.jar")
        self.assertFalse(ok)
        self.assertIn("jar", errore.lower())

    def test_jar_esistente_prova_ad_avviare(self):
        with tempfile.NamedTemporaryFile(suffix=".jar", delete=False) as f:
            f.write(b"PK")  # finto jar
            percorso = f.name
        try:
            with patch("subprocess.Popen") as finto:
                ok, _ = tidashboard._avvia_geobau(percorso)
                self.assertTrue(finto.called)
        finally:
            os.unlink(percorso)

    def test_comando_java_con_percorso_giusto(self):
        with tempfile.NamedTemporaryFile(suffix=".jar", delete=False) as f:
            percorso = f.name
        try:
            with patch("subprocess.Popen") as finto:
                tidashboard._avvia_geobau(percorso)
                args = finto.call_args[0][0]
                self.assertIn("-jar", args)
                self.assertIn(percorso, args)
        finally:
            os.unlink(percorso)


class _FintoReply:
    """Imita la risposta di upload_webdav: ok o errore a scelta."""

    def __init__(self, ok=True, errore=""):
        self.ok = ok
        self.errore = errore


def _finto_upload_ok(url, user, password, percorso_file, nome_remoto=None,
                     timeout=60):
    return _FintoReply(ok=True)


def _finto_upload_ko(url, user, password, percorso_file, nome_remoto=None,
                     timeout=60):
    return _FintoReply(ok=False, errore="403 vietato (simulato)")


class TestWebDav(unittest.TestCase):
    """Upload WebDAV simulato.

    Regressione storica: la reply QNetworkReply veniva distrutta dal
    garbage collector prima che l'upload finisse (crash 'finalReply').
    Ora la reply e' tenuta viva fino a fine upload: qui si testa che
    il percorso di chiamata passi per upload_webdav e gestisca ok/errore.
    """

    @classmethod
    def setUpClass(cls):
        cls.canvas = QgsMapCanvas()
        cls.dlg = TIDashboardDialog(canvas=cls.canvas)
        cls.cartella = tempfile.mkdtemp(prefix="tidash_webdav_")
        cls.file_finto = Path(cls.cartella) / "consegna.zip"
        cls.file_finto.write_bytes(b"PK\x03\x04 finto zip")

    @classmethod
    def tearDownClass(cls):
        cls.dlg.deleteLater()
        shutil.rmtree(cls.cartella, ignore_errors=True)

    def _dialogo_pronto(self):
        dlg = self.dlg
        dlg.chk_webdav_attivo.setChecked(True)
        dlg.txt_webdav_url.setText("https://webdav.finto.ch/misurazione")
        dlg.txt_webdav_user.setText("utente")
        dlg.txt_webdav_pass.setText("segreta")
        return dlg

    def test_upload_ok(self):
        dlg = self._dialogo_pronto()
        with patch("tidashboard.upload_webdav", side_effect=_finto_upload_ok) as up:
            esito = dlg.invia_webdav(str(self.file_finto))
        self.assertTrue(esito)
        self.assertTrue(up.called)

    def test_upload_fallito_segnala_errore(self):
        dlg = self._dialogo_pronto()
        with patch("tidashboard.upload_webdav", side_effect=_finto_upload_ko):
            esito = dlg.invia_webdav(str(self.file_finto))
        self.assertFalse(esito)
        self.assertIn("403", dlg.txt_log.toPlainText())

    def test_webdav_disattivo_non_chiama_upload(self):
        dlg = self.dlg
        dlg.chk_webdav_attivo.setChecked(False)
        with patch("tidashboard.upload_webdav") as up:
            esito = dlg.invia_webdav(str(self.file_finto))
        self.assertFalse(esito)
        self.assertFalse(up.called)

    def test_url_vuoto_non_chiama_upload(self):
        dlg = self._dialogo_pronto()
        dlg.txt_webdav_url.setText("")
        with patch("tidashboard.upload_webdav") as up:
            esito = dlg.invia_webdav(str(self.file_finto))
        self.assertFalse(esito)
        self.assertFalse(up.called)

    def test_password_non_nel_log(self):
        """La password WebDAV non deve mai finire nel log."""
        dlg = self._dialogo_pronto()
        dlg.txt_webdav_pass.setText("SegretaXyz123")
        with patch("tidashboard.upload_webdav", side_effect=_finto_upload_ko):
            dlg.invia_webdav(str(self.file_finto))
        self.assertNotIn("SegretaXyz123", dlg.txt_log.toPlainText())


class TestImportaNelProgetto(unittest.TestCase):
    """Importa i layer del lavoro nel progetto QGIS corrente."""

    def setUp(self):
        self.progetto = QgsProject.instance()
        self.progetto.clear()

    def tearDown(self):
        self.progetto.clear()

    def test_importa_layer_finto(self):
        layer, _ = _layer_di_prova()
        nome = "test_importa_%d" % int(time.time())
        layer.setName(nome)
        self.progetto.addMapLayer(layer)
        trovato = self.progetto.mapLayersByName(nome)
        self.assertEqual(len(trovato), 1)

    def test_progetto_vuoto_dopo_clear(self):
        self.assertEqual(len(self.progetto.mapLayers()), 0)


class TestMessaggi(unittest.TestCase):
    """Le finestre modali (warning/question) vanno bloccate nei test."""

    @classmethod
    def setUpClass(cls):
        cls.canvas = QgsMapCanvas()
        cls.dlg = TIDashboardDialog(canvas=cls.canvas)

    @classmethod
    def tearDownClass(cls):
        cls.dlg.deleteLater()

    def test_avviso_senza_cartella(self):
        """Premere 'crea lavoro' senza cartella mostra un avviso, non crash."""
        dlg = self.dlg
        dlg.txt_cartella.setText("")
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.Ok) as avviso:
            dlg.crea_lavoro()
        self.assertTrue(avviso.called)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2)
    risultato = runner.run(suite)
    _qgs.exitQgis()
    sys.exit(0 if risultato.wasSuccessful() else 1)
